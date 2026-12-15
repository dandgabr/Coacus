"""Tests for Workstream 2 validator upgrades (skills, skill_quality, freshness)."""

from __future__ import annotations

import tempfile
import time
import unittest
from pathlib import Path

from engine.validators import freshness, skill_quality, skills


def _write_skill(
    root: Path,
    name: str,
    body: str,
    *,
    title: str | None = None,
    description: str | None = None,
) -> Path:
    directory = root / "knowledge" / "skills" / "roles" / name
    directory.mkdir(parents=True, exist_ok=True)
    desc = description or f"Handles {name} tasks when requested."
    heading = f"# {title}\n\n" if title is not None else f"# {name}\n\n"
    skill = directory / "SKILL.md"
    skill.write_text(
        f"---\nname: {name}\ndescription: >-\n  {desc}\n---\n\n{heading}{body}\n",
        encoding="utf-8",
    )
    return skill


class TestInternalAnchorValidation(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name) / "repo"

    def test_valid_internal_anchors_pass(self) -> None:
        body = (
            "See [Setup](#setup-and-config), [Code](#using-code-and-bold), "
            "[Sources](#-sources--reading), and [Second](#notes-1) / [Third](#notes-2).\n\n"
            "## Setup and Config!\n\n"
            "## Using `code` and **bold**\n\n"
            "## 📚 Sources & Reading\n\n"
            "## Notes\n\n"
            "## Notes\n\n"
            "## Notes\n"
        )
        _write_skill(self.root, "anchor-ok", body)
        self.assertEqual(skills.validate(self.root), [])

    def test_broken_internal_anchor_fails(self) -> None:
        body = "Jump to [Missing](#does-not-exist).\n\n## Existing Section\n"
        _write_skill(self.root, "anchor-broken", body)
        errors = skills.validate(self.root)
        self.assertTrue(
            any("broken internal anchor link: #does-not-exist" in e for e in errors),
            errors,
        )

    def test_headings_inside_fenced_blocks_are_ignored(self) -> None:
        body = (
            "Jump to [Fake](#fake-heading).\n\n"
            "```markdown\n"
            "## Fake Heading\n"
            "```\n\n"
            "~~~markdown\n"
            "## Also Fake\n"
            "~~~\n"
        )
        _write_skill(self.root, "anchor-fenced", body)
        errors = skills.validate(self.root)
        self.assertTrue(
            any("broken internal anchor link: #fake-heading" in e for e in errors),
            errors,
        )

    def test_links_inside_fenced_blocks_and_inline_code_are_ignored(self) -> None:
        body = (
            "Inline `[nope](#missing-inline)` is ignored.\n\n"
            "```markdown\n"
            "[nope](#missing-fence)\n"
            "```\n"
        )
        _write_skill(self.root, "anchor-code-ignored", body)
        self.assertEqual(skills.validate(self.root), [])


class TestSkillQualityFenceAndH1Upgrades(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name) / "repo"

    def test_balanced_tilde_fence_passes(self) -> None:
        _write_skill(self.root, "tilde-ok", "~~~python\nprint(1)\n~~~\n")
        self.assertEqual(skill_quality.validate(self.root), [])
        self.assertEqual(skill_quality.warnings(self.root), [])

    def test_unclosed_tilde_fence_fails(self) -> None:
        _write_skill(self.root, "tilde-open", "~~~python\nprint(1)\n")
        errors = skill_quality.validate(self.root)
        self.assertTrue(any("unbalanced code fence" in e for e in errors), errors)

    def test_mismatched_fence_char_fails(self) -> None:
        _write_skill(self.root, "char-mismatch", "```python\nprint(1)\n~~~\n")
        errors = skill_quality.validate(self.root)
        self.assertTrue(any("unbalanced code fence" in e for e in errors), errors)

    def test_shorter_closing_fence_does_not_close(self) -> None:
        _write_skill(self.root, "len-mismatch", "````markdown\n```\ninner\n```\n")
        errors = skill_quality.validate(self.root)
        self.assertTrue(any("unbalanced code fence" in e for e in errors), errors)

    def test_longer_outer_fence_nesting_passes(self) -> None:
        body = "````markdown\n```json\n{\"ok\": true}\n```\n````\n"
        _write_skill(self.root, "nested-ok", body)
        self.assertEqual(skill_quality.validate(self.root), [])

    def test_mismatched_closing_indentation_warns(self) -> None:
        body = "```python\nprint(1)\n  ```\n"
        _write_skill(self.root, "indent-warn", body)
        self.assertEqual(skill_quality.validate(self.root), [])
        notes = skill_quality.warnings(self.root)
        self.assertTrue(any("closing fence indentation" in n for n in notes), notes)

    def test_four_space_indented_closing_fence_fails_and_warns(self) -> None:
        body = "```python\nprint(1)\n    ```\n"
        _write_skill(self.root, "indent-four", body)
        errors = skill_quality.validate(self.root)
        notes = skill_quality.warnings(self.root)
        self.assertTrue(any("unbalanced code fence" in e for e in errors), errors)
        self.assertTrue(any("closing fence indentation" in n for n in notes), notes)

    def test_vague_h1_titles_warn(self) -> None:
        for title in ("Overview", "Guide", "Introduction", "Documentation"):
            with self.subTest(title=title):
                tmp = tempfile.TemporaryDirectory()
                self.addCleanup(tmp.cleanup)
                repo = Path(tmp.name) / "repo"
                _write_skill(repo, "vague-h1", "Body text.", title=title)
                notes = skill_quality.warnings(repo)
                self.assertTrue(any("vague H1 title" in n for n in notes), notes)

    def test_specific_h1_does_not_warn(self) -> None:
        _write_skill(self.root, "specific-h1", "Body text.", title="Postgres Indexing Guide")
        self.assertEqual(skill_quality.warnings(self.root), [])


class TestFreshnessBrowserSupport(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name) / "repo"

    def test_unanchored_browser_support_claims_warn(self) -> None:
        claims = [
            "CSS anchor positioning is Baseline newly available.",
            "Popover API is Baseline widely available.",
            "This API is only supported in Chrome right now.",
            "View transitions are not supported in Safari.",
            "Scroll-driven animations are not yet supported in Firefox.",
        ]
        for idx, claim in enumerate(claims):
            with self.subTest(claim=claim):
                tmp = tempfile.TemporaryDirectory()
                self.addCleanup(tmp.cleanup)
                repo = Path(tmp.name) / "repo"
                _write_skill(repo, f"browser-claim-{idx}", claim)
                notes = freshness.warnings(repo)
                self.assertTrue(
                    any("browser-support" in n for n in notes),
                    f"expected browser-support warning for {claim!r}, got {notes}",
                )

    def test_anchored_browser_support_claim_passes(self) -> None:
        body = (
            "Popover API is Baseline widely available "
            "(resolved 2026-09-20 from https://web.dev/baseline)."
        )
        _write_skill(self.root, "browser-anchored", body)
        self.assertEqual(freshness.warnings(self.root), [])

    def test_legitimate_baseline_phrases_are_excluded(self) -> None:
        body = (
            "Measure baseline metrics and baseline performance before tuning.\n"
            "Set vertical-align: baseline for inline icons.\n"
            "Enforce the security baseline, control baseline, and hardening baseline.\n"
        )
        _write_skill(self.root, "baseline-legit", body)
        self.assertEqual(freshness.warnings(self.root), [])


class TestValidatorSecurityHardening(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name) / "repo"

    def test_local_link_escaping_repo_root_fails(self) -> None:
        _write_skill(
            self.root,
            "escape-link",
            "Read [secret](../../../../../../../etc/passwd) for details.",
        )
        errors = skills.validate(self.root)
        self.assertTrue(
            any("escapes repository root" in e for e in errors),
            errors,
        )

    def test_linear_heading_parsing_handles_adversarial_input_fast(self) -> None:
        adversarial = "# " + ("a " * 2500) + ("#" * 100) + (" " * 500) + "x"
        start = time.monotonic()
        slugs = skills._heading_slugs(adversarial + "\n## Normal Heading ###  \n")
        h1 = skill_quality._first_h1(adversarial + "\n")
        elapsed = time.monotonic() - start
        self.assertLess(elapsed, 0.5)
        self.assertIn("normal-heading", slugs)
        self.assertIsNotNone(h1)

    def test_owasp_pin_regex_matches_valid_and_avoids_backtracking(self) -> None:
        owasp_re = dict(freshness.PIN_PATTERNS)["owasp"]
        self.assertIsNotNone(owasp_re.search("Follow OWASP Top 10 2025 guidelines."))
        self.assertIsNotNone(owasp_re.search("Audit against OWASP API Security Top 10 2023."))
        adversarial = "OWASP " + ("a " * 5000) + "notayear"
        start = time.monotonic()
        match = owasp_re.search(adversarial)
        elapsed = time.monotonic() - start
        self.assertIsNone(match)
        self.assertLess(elapsed, 0.5)


if __name__ == "__main__":
    unittest.main()
