"""Validate canonical skill sources (D2/skill-authoring, corpus import contract).

Skills live under two roots sharing one flat name namespace:

- ``knowledge/skills/<category>[/<subcategory>]/<skill>/SKILL.md``
- ``methodology/workflows/<skill>/SKILL.md`` (process skills)

Errors: frontmatter parses; ``name`` is kebab-case and equals the directory;
``description`` present; globally unique slug; correct placement; no nested
SKILL.md; local markdown links resolve.

Description length is enforced by :mod:`engine.validators.skill_quality`.
"""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path

from engine.frontmatter import FrontmatterError, parse

KEBAB = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+?)(?:\s+\"[^\"]*\")?\)")
SKIP_LINK_PREFIXES = ("http://", "https://", "mailto:", "tel:")
_FENCE_OPEN = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
_ATX_HEADING = re.compile(r"^ {0,3}#{1,6}[ \t]+(.+)$")
_TRAILING_HASHES = re.compile(r"[ \t]+#+$")
_MD_LINK = re.compile(r"\[([^\]]+)\]\([^)]*\)")
_HTML_TAG = re.compile(r"<[^>]+>")
_INLINE_CODE = re.compile(r"`[^`]*`")
_EMPHASIS_EDGE_UNDERSCORE = re.compile(r"(?<!\w)_|_(?!\w)")
# root -> allowed depth (number of parts from the root to the skill dir)
SKILL_ROOTS: dict[str, tuple[int, ...]] = {
    "knowledge/skills": (2, 3),  # <category>[/<subcategory>]/<skill>
    "methodology/workflows": (1,),  # <skill>
}


def _strip_fenced_blocks(body: str) -> str:
    """Blank out fenced code blocks (``` and ~~~) while preserving line count."""
    out: list[str] = []
    fence_char: str | None = None
    fence_len = 0
    for line in body.splitlines():
        if fence_char is None:
            match = _FENCE_OPEN.match(line)
            if match:
                fence, info = match.groups()
                if not (fence[0] == "`" and "`" in info):
                    fence_char = fence[0]
                    fence_len = len(fence)
                    out.append("")
                    continue
            out.append(line)
        else:
            close_re = rf"^ {{0,3}}{re.escape(fence_char)}{{{fence_len},}}[ \t]*$"
            if re.match(close_re, line):
                fence_char = None
                fence_len = 0
            out.append("")
    return "\n".join(out)


def _github_slug(heading: str) -> str:
    """Generate a GitHub-flavored Markdown heading slug."""
    text = _MD_LINK.sub(r"\1", heading.strip())
    text = _HTML_TAG.sub("", text)
    text = text.replace("`", "")
    text = text.replace("**", "").replace("__", "").replace("~~", "").replace("*", "")
    text = _EMPHASIS_EDGE_UNDERSCORE.sub("", text)
    text = text.lower()
    kept: list[str] = []
    for ch in text:
        cat = unicodedata.category(ch)
        if ch in (" ", "-", "_") or cat.startswith(("L", "N")):
            kept.append(ch)
    return "".join(kept).replace(" ", "-")


def _heading_slugs(body: str) -> set[str]:
    """Return all GitHub-style heading slugs in ``body``, ignoring fenced blocks."""
    slugs: set[str] = set()
    counts: dict[str, int] = {}
    for line in _strip_fenced_blocks(body).splitlines():
        match = _ATX_HEADING.match(line.rstrip(" \t"))
        if not match:
            continue
        heading = _TRAILING_HASHES.sub("", match.group(1)).rstrip(" \t")
        base = _github_slug(heading)
        if not base:
            continue
        if base not in slugs:
            counts[base] = 0
            slugs.add(base)
        else:
            idx = counts.get(base, 0) + 1
            while f"{base}-{idx}" in slugs:
                idx += 1
            counts[base] = idx
            slugs.add(f"{base}-{idx}")
    return slugs


def _root_for(source: Path, root: Path) -> tuple[str, Path] | None:
    for top in SKILL_ROOTS:
        base = root / top
        try:
            source.relative_to(base)
        except ValueError:
            continue
        return top, base
    return None


def discover_skills(root: Path) -> list[Path]:
    """All ``SKILL.md`` under every skill root."""
    found: list[Path] = []
    for top in SKILL_ROOTS:
        base = root / top
        if base.is_dir():
            found.extend(sorted(base.rglob("SKILL.md")))
    return found


# Directories that may legitimately contain a stray SKILL.md as test/fixture or
# shipped example content, and are not part of the skill corpus.
STRAY_SKILL_EXEMPT = ("templates/", "docs/", "tests/", "evals/", "verticals/", "examples/")


def _stray_skills(root: Path) -> list[Path]:
    """Every ``SKILL.md`` outside the known skill roots.

    A skill outside ``knowledge/skills`` and ``methodology/workflows`` is never
    discovered by the catalog, the discovery manifests or the installer, so it is
    an unregistered, never-installed skill a reader would wrongly believe exists
    (I1). Exempt fixture/example trees are skipped.
    """
    known = {p.resolve() for p in discover_skills(root)}
    stray: list[Path] = []
    for base in (root / "knowledge", root / "methodology"):
        if not base.is_dir():
            continue
        for source in sorted(base.rglob("SKILL.md")):
            if source.resolve() in known:
                continue
            rel = source.relative_to(root).as_posix()
            if "/dist/" in f"/{rel}" or rel.startswith(STRAY_SKILL_EXEMPT):
                continue
            stray.append(source)
    return stray


def validate(root: Path) -> list[str]:
    """Return a list of error strings; empty list means valid."""
    errors: list[str] = []
    for stray in _stray_skills(root):
        rel = stray.relative_to(root).as_posix()
        errors.append(
            f"{rel}: SKILL.md outside a known skill root "
            f"({', '.join(SKILL_ROOTS)}) — it is never registered or installed (I1)"
        )
    discovered = discover_skills(root)
    resolved_root = root.resolve()
    skill_dirs = {source.parent for source in discovered}
    seen: set[str] = set()

    for source in discovered:
        rel = source.relative_to(root).as_posix()
        located = _root_for(source, root)
        if located is None:
            errors.append(f"{rel}: SKILL.md is outside a known skill root")
            continue
        _, base = located
        parts = source.relative_to(base).parts
        allowed = SKILL_ROOTS[located[0]]

        ancestor = source.parent.parent
        nested = False
        while ancestor != base.parent and ancestor != base:
            if ancestor in skill_dirs:
                errors.append(
                    f"{rel}: nested SKILL.md beneath {ancestor.name!r} (not allowed)"
                )
                nested = True
                break
            ancestor = ancestor.parent
        if nested:
            continue

        if len(parts) - 1 not in allowed:  # minus the SKILL.md filename
            errors.append(
                f"{rel}: SKILL.md must live at the right depth for "
                f"'{located[0]}' (expected {allowed})"
            )
            continue

        try:
            doc = parse(source.read_text(encoding="utf-8"))
        except FrontmatterError as exc:
            errors.append(f"{rel}: {exc}")
            continue

        name = str(doc.meta.get("name", ""))
        if not KEBAB.match(name):
            errors.append(f"{rel}: 'name' must be kebab-case, got {name!r}")
        if source.parent.name != name:
            errors.append(
                f"{rel}: directory name {source.parent.name!r} != name {name!r}"
            )
        if name in seen:
            errors.append(f"{rel}: duplicate skill name {name!r} (flat namespace)")
        seen.add(name)
        if not str(doc.meta.get("description", "")).strip():
            errors.append(f"{rel}: 'description' is required")

        prose_body = _INLINE_CODE.sub("", _strip_fenced_blocks(doc.body))
        slugs: set[str] | None = None
        for link in LINK.findall(prose_body):
            if link.startswith(SKIP_LINK_PREFIXES):
                continue
            if link.startswith("#"):
                anchor = link[1:].strip().lower()
                if not anchor:
                    continue
                if slugs is None:
                    slugs = _heading_slugs(doc.body)
                if anchor not in slugs:
                    errors.append(f"{rel}: broken internal anchor link: {link}")
                continue
            path_part = link.split("#", 1)[0]
            if not path_part:
                continue
            target = (source.parent / path_part).resolve()
            if not target.is_relative_to(resolved_root):
                errors.append(f"{rel}: local link escapes repository root: {link}")
            elif not target.exists():
                errors.append(f"{rel}: broken local link: {link}")
    return errors


def warnings(root: Path) -> list[str]:
    """No non-blocking findings are currently defined for skill structure."""
    return []
