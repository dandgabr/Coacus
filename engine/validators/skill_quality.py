"""Skill-quality lint beyond the structural contract (skill-authoring).

The structural validator (:mod:`engine.validators.skills`) checks placement,
naming and link resolution. This module checks the authoring-quality contract
that has signal on this corpus:

- ERRORS (safe on the current corpus, catch a regression):
  - ``name`` longer than the Agent Skills limit (64 chars);
  - ``description`` longer than the skill-authoring limit (1024 chars);
  - an unbalanced code fence (a ```` ``` ```` or ``~~~`` block that is never closed).
- WARNINGS (non-blocking):
  - a body over the word budget — depth belongs in ``references/``;
  - a ``description`` that opens with an instruction-to-reader instead of a
    third-person trigger description;
  - a closing code fence whose indentation differs from its opening fence;
  - a vague H1 title (e.g. ``# Overview``, ``# Guide``, ``# Introduction``,
    ``# Documentation``).

The resource-pointer and duplication disciplines are GUIDANCE in
``docs/standards/skill-authoring.md``, not checks: the corpus links reference
directories by name rather than every file, so a per-file pointer check would
fire on hundreds of valid skills and carry no signal.
"""

from __future__ import annotations

import re
from pathlib import Path

from engine.frontmatter import FrontmatterError, parse
from engine.validators.skills import discover_skills

NAME_MAX = 64
DESCRIPTION_MAX = 1024
BODY_WORD_WARN = 3500
BAD_DESCRIPTION_OPENER = re.compile(r"(?i)^\s*(use this skill|load when)\b")
_FENCE_CANDIDATE = re.compile(r"^( *)(`{3,}|~{3,})(.*)$")
_H1_LINE = re.compile(r"^ {0,3}#[ \t]+(.+)$")
_TRAILING_HASHES = re.compile(r"[ \t]+#+$")
VAGUE_H1_TITLES = frozenset(
    {"overview", "guide", "introduction", "documentation", "readme", "untitled"}
)


def _inspect_fences(body: str) -> tuple[list[str], list[str]]:
    """Validate CommonMark fenced code blocks (```` ``` ```` and ``~~~``).

    Returns ``(errors, warnings)``. Errors catch unclosed fences (matching
    character and length); warnings catch mismatched closing-fence indentation.
    """
    errors: list[str] = []
    notes: list[str] = []
    open_char: str | None = None
    open_len = 0
    open_indent = 0
    open_line = 0

    for idx, line in enumerate(body.splitlines(), 1):
        match = _FENCE_CANDIDATE.match(line)
        if open_char is None:
            if not match:
                continue
            indent_str, fence, info = match.groups()
            if len(indent_str) < 4 and not (fence[0] == "`" and "`" in info):
                open_char = fence[0]
                open_len = len(fence)
                open_indent = len(indent_str)
                open_line = idx
        else:
            if not match:
                continue
            indent_str, fence, trailing = match.groups()
            if fence[0] != open_char or len(fence) < open_len or trailing.strip():
                continue
            close_indent = len(indent_str)
            if close_indent >= 4:
                notes.append(
                    f"line {idx}: closing fence indentation ({close_indent} spaces) "
                    f"is >= 4 spaces and does not close the {open_char * open_len} "
                    f"fence opened at line {open_line}"
                )
                continue
            if close_indent != open_indent:
                notes.append(
                    f"line {idx}: closing fence indentation ({close_indent} spaces) "
                    f"mismatches opening fence at line {open_line} ({open_indent} spaces)"
                )
            open_char = None
            open_len = 0
            open_indent = 0
            open_line = 0

    if open_char is not None:
        errors.append(
            f"unbalanced code fence — a {open_char * open_len} block opened at "
            f"line {open_line} is never closed (content after it is swallowed)"
        )
    return errors, notes


def _first_h1(body: str) -> str | None:
    """Return the first ATX H1 title outside fenced code blocks, if any."""
    open_char: str | None = None
    open_len = 0
    for line in body.splitlines():
        match = _FENCE_CANDIDATE.match(line)
        if open_char is None:
            if match:
                indent_str, fence, info = match.groups()
                if len(indent_str) < 4 and not (fence[0] == "`" and "`" in info):
                    open_char = fence[0]
                    open_len = len(fence)
                    continue
            h1 = _H1_LINE.match(line.rstrip(" \t"))
            if h1:
                return _TRAILING_HASHES.sub("", h1.group(1)).strip()
        else:
            if match:
                indent_str, fence, trailing = match.groups()
                if (
                    len(indent_str) < 4
                    and fence[0] == open_char
                    and len(fence) >= open_len
                    and not trailing.strip()
                ):
                    open_char = None
                    open_len = 0
    return None


def validate(root: Path) -> list[str]:
    """Return blocking quality errors; empty means clean."""
    errors: list[str] = []
    for source in discover_skills(root):
        rel = source.relative_to(root).as_posix()
        try:
            doc = parse(source.read_text(encoding="utf-8"))
        except FrontmatterError:
            continue
        name = str(doc.meta.get("name", ""))
        if len(name) > NAME_MAX:
            errors.append(
                f"{rel}: 'name' is {len(name)} chars (max {NAME_MAX}, Agent Skills spec)"
            )
        description = str(doc.meta.get("description", "")).strip()
        if len(description) > DESCRIPTION_MAX:
            errors.append(
                f"{rel}: 'description' is {len(description)} chars "
                f"(max {DESCRIPTION_MAX}, skill-authoring)"
            )
        fence_errors, _ = _inspect_fences(doc.body)
        for issue in fence_errors:
            errors.append(f"{rel}: {issue}")
    return errors


def warnings(root: Path) -> list[str]:
    """Return non-blocking quality findings; empty means clean."""
    notes: list[str] = []
    for source in discover_skills(root):
        rel = source.relative_to(root).as_posix()
        try:
            doc = parse(source.read_text(encoding="utf-8"))
        except FrontmatterError:
            continue
        words = len(doc.body.split())
        if words > BODY_WORD_WARN:
            notes.append(
                f"{rel}: body is {words} words (> {BODY_WORD_WARN}); move depth into "
                "references/ (skill-authoring)"
            )
        description = str(doc.meta.get("description", "")).strip()
        if BAD_DESCRIPTION_OPENER.match(description):
            notes.append(
                f"{rel}: description opens with an instruction-to-reader; write a "
                "third-person, trigger-oriented description (skill-authoring)"
            )
        _, fence_warnings = _inspect_fences(doc.body)
        for note in fence_warnings:
            notes.append(f"{rel}: {note}")
        h1 = _first_h1(doc.body)
        if h1 and h1.lower() in VAGUE_H1_TITLES:
            notes.append(
                f"{rel}: vague H1 title {h1!r}; use a specific capability title "
                "(skill-authoring)"
            )
    return notes
