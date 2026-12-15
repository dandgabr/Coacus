"""Pure-stdlib lexical search primitives for Coacus (BM25 + RRF).

Provides deterministic, zero-dependency text normalization, minimal English
plural stemming, Okapi BM25 scoring with optional field weights, and
Reciprocal Rank Fusion (RRF).
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter
from collections.abc import Mapping, Sequence

# Common PT-BR and EN stopwords: never discriminative for retrieval.
STOPWORDS = frozenset(
    """
    a o e de da do das dos em no na nos nas um uma uns umas para por com sem
    que qual quais como onde quando sobre entre ate ao aos se sim nao
    the an and or of to in on for with without that which how where when
    about between until if yes no my your our their this these those it its is
    are be been being was were will would can could should may might do does did
    me you we they he she them us i
    """.split()
)

_TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9+#./-]*")
MIN_TOKEN_LEN = 2


def strip_accents(text: str) -> str:
    """Fold Unicode diacritics to ASCII via NFKD decomposition."""
    return "".join(
        ch
        for ch in unicodedata.normalize("NFKD", text)
        if not unicodedata.combining(ch)
    )


def english_minimal_stem(token: str) -> str:
    """Apply Lucene EnglishMinimalStemmer plural rules with safe guards.

    Only strips simple English plural suffixes on purely alphabetic ASCII
    tokens of length >= 3, preserving words ending in ``-us``, ``-ss``, or
    vowel + ``-es`` (except consonant + ``-ies`` -> ``-y``).
    """
    length = len(token)
    if length < 4 or not token.isascii() or not token.isalpha() or token[-1] != "s":
        return token
    penult = token[-2]
    if penult in ("u", "s"):
        return token
    if penult == "e":
        if length > 3 and token[-3] == "i" and token[-4] not in ("a", "e"):
            return token[:-3] + "y"
        if token[-3] in ("i", "a", "o", "e"):
            return token
    return token[:-1]


def _normalize_token(token: str, *, stem: bool) -> str:
    return english_minimal_stem(token) if stem else token


def tokenize(
    text: str,
    *,
    stem: bool = True,
    drop_stopwords: bool = True,
) -> list[str]:
    """Tokenize text with accent folding, optional stemming, and hyphen fallback.

    Compound tokens containing ``-`` or ``/`` (e.g. ``foo-bar``, ``security/ai``)
    emit both the normalized compound token and each normalized component part
    that meets the minimum length and stopword filters.
    """
    folded = strip_accents(text.lower())
    out: list[str] = []
    for raw in _TOKEN_RE.findall(folded):
        raw_clean = raw.strip("./-")
        if not raw_clean:
            continue
        if len(raw_clean) >= MIN_TOKEN_LEN and (not drop_stopwords or raw_clean not in STOPWORDS):
            norm = _normalize_token(raw_clean, stem=stem)
            if len(norm) >= MIN_TOKEN_LEN and (not drop_stopwords or norm not in STOPWORDS):
                out.append(norm)
        if "-" in raw_clean or "/" in raw_clean:
            for part in re.split(r"[-/]+", raw_clean):
                if len(part) < MIN_TOKEN_LEN:
                    continue
                if drop_stopwords and part in STOPWORDS:
                    continue
                norm_part = _normalize_token(part, stem=stem)
                if len(norm_part) >= MIN_TOKEN_LEN and (
                    not drop_stopwords or norm_part not in STOPWORDS
                ):
                    out.append(norm_part)
    return out


class BM25Index:
    """Okapi BM25 / BM25F index over tokenized documents.

    Documents may be passed as ``(doc_id, tokens)`` or
    ``(doc_id, {field_name: tokens})`` with optional ``field_weights``.
    Uses the strictly non-negative Lucene IDF formula:
    ``log(1 + (N - df + 0.5) / (df + 0.5))``.
    """

    def __init__(
        self,
        documents: Sequence[tuple[str, Sequence[str] | Mapping[str, Sequence[str]]]],
        *,
        k1: float = 1.2,
        b: float = 0.75,
        field_weights: Mapping[str, float] | None = None,
    ) -> None:
        self.k1 = float(k1)
        self.b = float(b)
        self._field_weights = dict(field_weights or {})
        self._doc_ids: list[str] = []
        self._doc_tfs: list[dict[str, float]] = []
        self._doc_lens: list[float] = []
        df: Counter[str] = Counter()

        for doc_id, content in documents:
            tf: dict[str, float] = {}
            dl = 0.0
            if isinstance(content, Mapping):
                for field, tokens in content.items():
                    weight = float(self._field_weights.get(field, 1.0))
                    if weight <= 0.0:
                        continue
                    dl += weight * len(tokens)
                    for tok in tokens:
                        tf[tok] = tf.get(tok, 0.0) + weight
            else:
                dl = float(len(content))
                for tok in content:
                    tf[tok] = tf.get(tok, 0.0) + 1.0

            self._doc_ids.append(doc_id)
            self._doc_tfs.append(tf)
            self._doc_lens.append(dl)
            for term in tf:
                df[term] += 1

        self._num_docs = len(self._doc_ids)
        self._avgdl = (
            sum(self._doc_lens) / self._num_docs if self._num_docs else 1.0
        ) or 1.0
        self._idf: dict[str, float] = {
            term: math.log(1.0 + (self._num_docs - freq + 0.5) / (freq + 0.5))
            for term, freq in df.items()
        }

    def __len__(self) -> int:
        return self._num_docs

    def idf(self, term: str) -> float:
        """Return the IDF weight for ``term`` (0.0 if absent from corpus)."""
        return self._idf.get(term, 0.0)

    def search(
        self,
        query_tokens: Sequence[str],
        *,
        limit: int | None = None,
    ) -> list[tuple[str, float]]:
        """Score all matching documents for ``query_tokens``, best first."""
        if not query_tokens or self._num_docs == 0:
            return []
        q_counts = Counter(query_tokens)
        scored: list[tuple[str, float]] = []
        k1 = self.k1
        b = self.b
        avgdl = self._avgdl

        for doc_id, tf_map, dl in zip(self._doc_ids, self._doc_tfs, self._doc_lens):
            if not tf_map:
                continue
            score = 0.0
            norm_len = 1.0 - b + b * (dl / avgdl)
            for term, q_freq in q_counts.items():
                tf = tf_map.get(term)
                if not tf:
                    continue
                idf = self._idf.get(term, 0.0)
                if idf <= 0.0:
                    continue
                score += q_freq * idf * (tf * (k1 + 1.0)) / (tf + k1 * norm_len)
            if score > 0.0:
                scored.append((doc_id, score))

        scored.sort(key=lambda item: (-item[1], item[0]))
        if limit is not None and limit >= 0:
            scored = scored[:limit]
        return scored


def rrf_fuse(
    rankings: Sequence[Sequence[str]],
    k: int = 60,
    weights: Sequence[float] | None = None,
) -> dict[str, float]:
    """Fuse multiple ranked document-id lists via Reciprocal Rank Fusion.

    Returns a dictionary mapping ``doc_id -> fused_score`` ordered by
    descending score and ascending ``doc_id`` for determinism.
    """
    if k < 0:
        raise ValueError("k must be non-negative")
    if weights is not None and len(weights) != len(rankings):
        raise ValueError("weights length must match rankings length")

    scores: dict[str, float] = {}
    for idx, ranking in enumerate(rankings):
        weight = 1.0 if weights is None else float(weights[idx])
        if weight == 0.0:
            continue
        seen: set[str] = set()
        rank_pos = 0
        for doc_id in ranking:
            if doc_id in seen:
                continue
            seen.add(doc_id)
            rank_pos += 1
            scores[doc_id] = scores.get(doc_id, 0.0) + weight / (k + rank_pos)

    ordered = sorted(scores.items(), key=lambda item: (-item[1], item[0]))
    return dict(ordered)
