"""Deterministic agent router (routing).

Given a user prompt, rank the agents in the routing index and return the best
candidates. This is the lexical, offline scorer:

- **Mode A (automated curation)**: ``rank(prompt)`` scores each agent against the
  prompt and returns the top-N above a minimum threshold.
- **Mode M (manual selection)**: ``resolve(names)`` validates a user's explicit
  list of agent names, returning the matched entries and an error per unknown
  name with close suggestions.

Scoring is a weighted token/phrase overlap without external dependencies:

- a curated trigger phrase (``knowledge/routing/lexicon.json``) weighs most, so
  the bilingual vocabulary is authoritative;
- a term in the agent's name weighs next;
- a term in the description or a skill slug weighs least.

The router never runs the agents and never spawns anything; it only proposes.
Concurrency is the governor's job (orchestration-governance), and ``rank`` accepts
a ``limit`` so a caller can cap the proposal at the free slots.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from difflib import get_close_matches
from pathlib import Path

from engine.generators.routing import ROUTING_PATH
from engine.search import (
    BM25Index,
    MIN_TOKEN_LEN,
    STOPWORDS,
    rrf_fuse,
    strip_accents,
    tokenize,
)

# Weights: curated triggers dominate, then the name, then description/skills.
W_TRIGGER = 5.0
W_NAME = 3.0
W_TEXT = 1.0
# A single match is rarely enough; the default floor keeps noise out.
DEFAULT_MIN_SCORE = 1.0
RRF_K = 60
_RRF_W_LEXICON = 2.0
_RRF_W_BM25 = 1.0
_BM25_FIELD_WEIGHTS = {"name": 3.0, "skills": 1.5, "description": 1.0}

# Small process-local cache keyed by (routing_path, mtime_ns, size).
_INDEX_CACHE: dict[tuple[str, int, int], tuple[list[dict], BM25Index, dict[str, tuple[set[str], set[str], set[str], set[str], list[str]]]]] = {}


@dataclass
class Candidate:
    """One ranked agent proposal."""

    name: str
    category: str
    score: float
    matched: list[str]
    description: str


def _load_index(root: Path) -> list[dict]:
    path = root / ROUTING_PATH
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    entries = data.get("entries", []) if isinstance(data, dict) else []
    return [e for e in entries if isinstance(e, dict)]


def _strip_accents(text: str) -> str:
    """Fold diacritics to ASCII so ``latência`` and ``latencia`` match."""
    return strip_accents(text)


def _tokens(text: str) -> list[str]:
    """Lowercase, accent-folded word tokens, minus stopwords and single chars."""
    return tokenize(text, stem=False, drop_stopwords=True)


def _fold_phrase(text: str) -> str:
    """Accent-folded, whitespace-collapsed lowercase text for phrase matching."""
    return re.sub(r"\s+", " ", strip_accents(text.lower())).strip()


def _agent_terms(
    entry: dict,
) -> tuple[set[str], set[str], set[str], set[str], list[str]]:
    """Term sets for one agent: (trigger_tokens, name_tokens, text_tokens, stemmed_all, trigger_phrases).

    A single-word trigger contributes a token; a multi-word trigger contributes a
    PHRASE that must appear in the prompt, so ``sistema digital`` no longer matches
    a prompt that merely contains ``sistema``.
    """
    trigger_tokens: set[str] = set()
    trigger_phrases: list[str] = []
    for term in entry.get("triggers", []) or []:
        raw = str(term).strip()
        if not raw:
            continue
        if " " in raw:
            trigger_phrases.append(_fold_phrase(raw))
        else:
            trigger_tokens.update(tokenize(raw, stem=False, drop_stopwords=True))
    name_raw = str(entry.get("name", ""))
    desc_raw = str(entry.get("description", ""))
    skill_names = [
        Path(str(skill)).parent.name.replace("-", " ")
        for skill in (entry.get("skills", []) or [])
    ]
    name = set(tokenize(name_raw.replace("-", " "), stem=False, drop_stopwords=True))
    text: set[str] = set(tokenize(desc_raw, stem=False, drop_stopwords=True))
    for sname in skill_names:
        text.update(tokenize(sname, stem=False, drop_stopwords=True))

    stemmed_all: set[str] = set(tokenize(name_raw, stem=True, drop_stopwords=True))
    stemmed_all.update(tokenize(desc_raw, stem=True, drop_stopwords=True))
    for sname in skill_names:
        stemmed_all.update(tokenize(sname, stem=True, drop_stopwords=True))
    return trigger_tokens, name, text, stemmed_all, trigger_phrases


def _build_index_bundle(
    root: Path,
) -> tuple[
    list[dict],
    BM25Index,
    dict[str, tuple[set[str], set[str], set[str], set[str], list[str]]],
]:
    path = root / ROUTING_PATH
    try:
        st = path.stat()
    except OSError:
        return [], BM25Index([]), {}
    cache_key = (str(path.resolve()), st.st_mtime_ns, st.st_size)
    cached = _INDEX_CACHE.get(cache_key)
    if cached is not None:
        return cached

    entries = _load_index(root)
    docs: list[tuple[str, dict[str, list[str]]]] = []
    terms_by_name: dict[str, tuple[set[str], set[str], set[str], set[str], list[str]]] = {}
    for entry in entries:
        agent_name = str(entry.get("name", ""))
        if not agent_name:
            continue
        terms_by_name[agent_name] = _agent_terms(entry)
        skill_tokens: list[str] = []
        for skill in entry.get("skills", []) or []:
            skill_tokens.extend(
                tokenize(Path(str(skill)).parent.name, stem=True, drop_stopwords=True)
            )
        docs.append(
            (
                agent_name,
                {
                    "name": tokenize(agent_name, stem=True, drop_stopwords=True),
                    "skills": skill_tokens,
                    "description": tokenize(
                        str(entry.get("description", "")),
                        stem=True,
                        drop_stopwords=True,
                    ),
                },
            )
        )
    bm25 = BM25Index(docs, k1=1.2, b=0.75, field_weights=_BM25_FIELD_WEIGHTS)
    bundle = (entries, bm25, terms_by_name)
    if len(_INDEX_CACHE) >= 8:
        _INDEX_CACHE.clear()
    _INDEX_CACHE[cache_key] = bundle
    return bundle


def rank(
    root: Path,
    prompt: str,
    limit: int | None = None,
    min_score: float = DEFAULT_MIN_SCORE,
) -> list[Candidate]:
    """Rank agents for ``prompt`` (Mode A); best first, above ``min_score``.

    Fuses curated lexicon/trigger matches with Okapi BM25 over agent name,
    description, and skill slugs via Reciprocal Rank Fusion (``k=60``), while
    keeping a calibrated zero-hit OOS floor so genuinely out-of-scope prompts
    return empty.
    """
    prompt_tokens = set(tokenize(prompt, stem=False, drop_stopwords=True))
    prompt_stemmed = tokenize(prompt, stem=True, drop_stopwords=True)
    prompt_folded = _fold_phrase(prompt)
    if not prompt_tokens and not prompt_stemmed:
        return []

    entries, bm25, terms_by_name = _build_index_bundle(root)
    if not entries:
        return []

    by_name = {str(e.get("name", "")): e for e in entries if e.get("name")}
    lexicon_hits: list[tuple[int, str]] = []
    lexicon_meta: dict[str, tuple[int, set[str], list[str], set[str], set[str]]] = {}

    for agent_name, (triggers, name_toks, text_toks, stemmed_all, phrases) in terms_by_name.items():
        matched_triggers = prompt_tokens & triggers
        matched_phrases = [p for p in phrases if p and p in prompt_folded]
        trigger_count = len(matched_triggers) + len(matched_phrases)
        if trigger_count > 0:
            lexicon_hits.append((trigger_count, agent_name))
        lexicon_meta[agent_name] = (
            trigger_count,
            matched_triggers,
            matched_phrases,
            name_toks,
            text_toks | stemmed_all,
        )

    lexicon_hits.sort(key=lambda item: (-item[0], item[1]))
    lexicon_ranking = [name for _, name in lexicon_hits]

    bm25_results = bm25.search(prompt_stemmed)
    bm25_map = dict(bm25_results)
    bm25_ranking = [name for name, _ in bm25_results]

    admitted = set(lexicon_ranking) | set(bm25_ranking)
    if not admitted:
        return []

    rrf_scores = rrf_fuse(
        [lexicon_ranking, bm25_ranking],
        k=RRF_K,
        weights=[_RRF_W_LEXICON, _RRF_W_BM25],
    )
    max_bm25 = bm25_results[0][1] if bm25_results else 1.0
    max_rrf_bm25 = _RRF_W_BM25 / (RRF_K + 1)

    candidates: list[Candidate] = []
    prompt_stemmed_set = set(prompt_stemmed)
    for agent_name in admitted:
        entry = by_name[agent_name]
        trigger_count, matched_triggers, matched_phrases, name_toks, all_text_toks = lexicon_meta[agent_name]
        matched_name = prompt_tokens & name_toks
        matched_text = prompt_tokens & all_text_toks
        if not matched_text and agent_name in bm25_map:
            matched_text = prompt_stemmed_set & all_text_toks

        lexicon_score = W_TRIGGER * trigger_count
        bm25_raw = bm25_map.get(agent_name, 0.0)
        rrf_val = rrf_scores.get(agent_name, 0.0)

        if bm25_raw <= 0.0:
            score = lexicon_score
        elif trigger_count > 0:
            rel_bm25 = bm25_raw / max_bm25
            score = round(lexicon_score + W_TEXT * rel_bm25 + RRF_K * rrf_val, 4)
        else:
            rel_bm25 = bm25_raw / max_bm25
            rel_rrf = min(1.0, rrf_val / max_rrf_bm25)
            matched_stem_count = len(prompt_stemmed_set & all_text_toks)
            if matched_name:
                score = round(
                    1.0
                    + (W_NAME - 1.0) * 0.5 * (rel_bm25 + rel_rrf)
                    + 0.5 * min(len(matched_name) - 1, 2),
                    4,
                )
            elif (
                len(entries) >= 10
                and len(prompt_stemmed_set) >= 5
                and matched_stem_count <= 1
            ):
                # Calibrated OOS floor: a 5+ token prompt with zero trigger/name
                # matches and at most one incidental description word is noise.
                score = round(0.5 * rel_bm25 * rel_rrf, 4)
            elif len(bm25_results) == 1:
                score = W_TEXT
            else:
                score = round(1.0 + 1.5 * rel_bm25 * rel_rrf, 4)

        if score < min_score:
            continue
        matched = sorted(matched_triggers | matched_name | matched_text) + matched_phrases
        candidates.append(
            Candidate(
                name=agent_name,
                category=str(entry.get("category", "")),
                score=score,
                matched=matched,
                description=str(entry.get("description", "")),
            )
        )
    candidates.sort(key=lambda c: (-c.score, c.name))
    if limit is not None and limit >= 0:
        candidates = candidates[:limit]
    return candidates


def resolve(root: Path, names: list[str]) -> tuple[list[dict], list[str]]:
    """Validate an explicit list of agent names (Mode M).

    Returns ``(matched_entries, errors)``. A name that does not exist yields an
    error carrying close suggestions; matching is exact on the canonical name or
    a case-insensitive trigger alias.
    """
    index = _load_index(root)
    by_name = {str(e.get("name")): e for e in index}
    alias: dict[str, str] = {}
    for entry in index:
        for term in entry.get("triggers", []) or []:
            alias.setdefault(str(term).strip().lower(), str(entry.get("name")))

    matched: list[dict] = []
    errors: list[str] = []
    for raw in names:
        query = raw.strip()
        if not query:
            continue
        canonical = query if query in by_name else alias.get(query.lower())
        if canonical and canonical in by_name:
            matched.append(by_name[canonical])
            continue
        suggestions = get_close_matches(query, list(by_name), n=3, cutoff=0.6)
        hint = f" (did you mean: {', '.join(suggestions)}?)" if suggestions else ""
        errors.append(f"unknown agent {query!r}{hint}")
    return matched, errors


def list_agents(root: Path, category: str | None = None, grep: str | None = None) -> list[dict]:
    """Enumerate the agents for manual browsing (Mode M)."""
    index = _load_index(root)
    needle = (grep or "").lower()
    out: list[dict] = []
    for entry in index:
        if category and str(entry.get("category")) != category:
            continue
        if needle:
            haystack = f"{entry.get('name','')} {entry.get('description','')}".lower()
            if needle not in haystack:
                continue
        out.append(entry)
    return out


def rerank(
    candidates: list[Candidate],
    prompt: str,
    command: str,
) -> list[Candidate]:
    """Re-rank lexical candidates with an external command (Mode A, opt-in).

    The lexical scorer is the offline default; a semantic reranker (embeddings, a
    local model, an LLM) plugs in here without becoming a dependency. The command
    mirrors the eval judge: it reads JSON on stdin
    ``{"prompt": ..., "candidates": [{name, score, matched}, ...]}`` and prints an
    ordered list of agent names, one per line.

    Fails open: an absent or failing command returns the lexical ranking unchanged,
    so routing never breaks because the optional reranker is missing.
    """
    import json
    import shlex
    import subprocess

    payload = json.dumps(
        {
            "prompt": prompt,
            "candidates": [
                {"name": c.name, "score": c.score, "matched": c.matched}
                for c in candidates
            ],
        }
    )
    try:
        argv = shlex.split(command)
    except ValueError:
        return candidates
    if not argv:
        return candidates
    try:
        proc = subprocess.run(
            argv,
            input=payload,
            capture_output=True,
            text=True,
            timeout=30,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        return candidates
    if proc.returncode != 0:
        return candidates
    order = [line.strip() for line in proc.stdout.splitlines() if line.strip()]
    if not order:
        return candidates
    by_name = {c.name: c for c in candidates}
    ranked = [by_name[name] for name in order if name in by_name]
    # Keep any candidate the reranker did not mention, after the ranked ones.
    ranked.extend(c for c in candidates if c.name not in order)
    return ranked

