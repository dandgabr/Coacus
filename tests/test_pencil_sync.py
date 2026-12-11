"""Exercise Pencil synchronization against disposable directories."""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from scripts.sync_pencil_skills import parse_coacus_skill
from tests.support import ROOT


class TestPencilSync(unittest.TestCase):
    def run_sync(self, root: Path, *flags: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [
                sys.executable, str(ROOT / "scripts/sync_pencil_skills.py"),
                "--coacus-dir", str(root / "source"),
                "--pencil-dir", str(root / "skills"),
                "--backup-dir", str(root / "backup"),
                *flags,
            ],
            capture_output=True, text=True, timeout=10,
        )

    def write_style(self, directory: Path, slug: str, text: str) -> Path:
        path = directory / slug / "SKILL.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def test_dry_run_sync_verify_and_resync(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source" / "ui-style-example" / "SKILL.md"
            source.parent.mkdir(parents=True)
            source.write_text(
                "---\nname: ui-style-example\ndescription: An example style.\n"
                "---\n\n# UI Style: Example\n\nUse clear typography.\n",
                encoding="utf-8",
            )
            target = root / "skills"
            obsolete = target / "ui-style-retro-computing-pixel"
            obsolete.mkdir(parents=True)
            (obsolete / "SKILL.md").write_bytes(b"legacy skill")
            (target / "notes.txt").write_bytes(b"personal notes")
            backup = root / "backup"
            def run(*flags: str) -> None:
                result = self.run_sync(root, *flags)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

            def snapshot(directory: Path) -> dict[str, bytes]:
                return {p.relative_to(directory).as_posix(): p.read_bytes()
                        for p in directory.rglob("*") if p.is_file()}

            original = snapshot(target)
            run("--dry-run")
            self.assertEqual(snapshot(target), original)
            self.assertFalse(backup.exists())
            run()
            self.assertEqual(snapshot(backup), original)
            self.assertFalse(obsolete.exists())
            synced = snapshot(target)
            self.assertEqual(synced["notes.txt"], b"personal notes")
            self.assertIn(b"Use clear typography.", synced["ui-style-example/SKILL.md"])
            self.assertIn(b"`ui-style-example`", synced["pencil-style-catalog/SKILL.md"])
            run("--verify-only")
            run()
            self.assertEqual(snapshot(target), synced)
            self.assertEqual(snapshot(backup), original)

    def test_adaptation_preserves_guidance_and_replaces_cross_skill_notes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source"
            pencil = root / "skills"
            pencil.mkdir()
            self.write_style(source, "ui-style-zebra", (
                '---\ndescription: "Provides the style: Clear rows and legible labels"\n---\n'
                "# UI Style: Zebra\n\n## Cross-Skill Integration\n\nDo not copy this note.\n"
                "## Motion\n\nKeep focus stable.\n## Animation\n"
                "## Accessibility\n\nMaintain contrast.\n## WCAG\n"
            ))
            word = "contrast "
            long_summary = word * 14 + "Remove this catalog tail."
            self.write_style(source, "ui-style-amber", (
                f'---\ndescription: "Applies the {long_summary}"\n---\n'
                "# UI Style: Amber\n\n## Dialect Relations\n\nDo not copy the final note.\n"
            ))
            (source / "ui-style-incomplete").mkdir()
            (source / "ui-style-not-a-directory").touch()
            (pencil / "ui-style-incomplete").mkdir()
            (pencil / "ui-style-not-a-directory").touch()

            result = self.run_sync(root)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            zebra = (pencil / "ui-style-zebra" / "SKILL.md").read_text(encoding="utf-8")
            amber = (pencil / "ui-style-amber" / "SKILL.md").read_text(encoding="utf-8")
            for adapted in (zebra, amber):
                self.assertEqual(adapted.count("## Apply it on the Pencil canvas"), 1)
                self.assertEqual(adapted.count("## Related Pencil skills"), 1)
                self.assertNotIn("Do not copy", adapted)
            self.assertIn("## Motion\nKeep focus stable.", zebra)
            self.assertIn("## Accessibility\nMaintain contrast.", zebra)
            self.assertIn("## Animation\n- Treat hover", zebra)
            self.assertIn("## WCAG\n- Keep essential information readable", zebra)
            self.assertEqual(zebra.count("Include a reduced-motion alternative"), 2)
            self.assertEqual(zebra.count("Keep essential information readable"), 2)
            catalog = (pencil / "pencil-style-catalog" / "SKILL.md").read_text(encoding="utf-8")
            entries = [line for line in catalog.splitlines() if line.startswith("- `ui-style-")]
            self.assertEqual(entries, [
                "- `ui-style-amber` — **Amber.** " + word.strip() + (" " + word.strip()) * 13 + "...",
                "- `ui-style-zebra` — **Zebra.** Clear rows and legible labels.",
            ])

    def test_parse_style_without_metadata_falls_back_to_directory_name(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source = self.write_style(Path(tmp), "ui-style-sample", "A style without a heading.\n")
            self.assertEqual(
                parse_coacus_skill(source),
                ("ui-style-sample", "ui-style-sample", "", "A style without a heading.\n"),
            )

    def test_verify_only_reports_invalid_styles_and_missing_catalog(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source"
            pencil = root / "skills"
            self.write_style(source, "ui-style-broken", "# Broken\n")
            self.write_style(source, "ui-style-missing", "# Missing\n")
            invalid = self.write_style(pencil, "ui-style-broken", "Unchanged Pencil content.\n")

            result = self.run_sync(root, "--verify-only")
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            for diagnostic in (
                "Style count mismatch: expected 2 styles, found 1 in Pencil.",
                "Style ui-style-broken missing YAML frontmatter",
                "Style ui-style-broken frontmatter name mismatch",
                "Style ui-style-broken frontmatter description missing",
                "Style ui-style-broken missing 'Apply it on the Pencil canvas' section",
                "Style ui-style-broken missing 'Related Pencil skills' section",
                "Missing canonical style in Pencil: ui-style-missing",
                "pencil-style-catalog/SKILL.md does not exist",
            ):
                self.assertIn(diagnostic, result.stdout)
            self.assertEqual(invalid.read_text(encoding="utf-8"), "Unchanged Pencil content.\n")
            self.assertFalse((root / "backup").exists())

    def test_verify_only_reports_omitted_catalog_entries_and_caps_diagnostics(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for number in range(11):
                self.write_style(root / "source", f"ui-style-sample-{number:02}", "# Sample\n")
            self.write_style(root / "skills", "pencil-style-catalog", "# Stale catalog\n")

            result = self.run_sync(root, "--verify-only")
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertIn("Verification FAILED with 23 errors", result.stdout)
            self.assertIn("Catalog missing entry for `ui-style-sample-00`", result.stdout)
            self.assertEqual(len([line for line in result.stdout.splitlines() if line.startswith("   - ")]), 20)
            self.assertIn("... and 3 more errors.", result.stdout)

    def test_sync_propagates_verification_failure_and_preserves_backup(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.write_style(root / "source", "ui-style-sample", "# Sample\n")
            pencil = root / "skills"
            pencil.mkdir()
            obsolete = pencil / "ui-style-retro-computing-pixel"
            obsolete.write_bytes(b"Preserve this file.\n")

            result = self.run_sync(root)
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertIn(f"Deprecated hybrid style still present: {obsolete.name}", result.stdout)
            self.assertNotIn("Synchronization process completed successfully.", result.stdout)
            self.assertEqual(obsolete.read_bytes(), b"Preserve this file.\n")
            self.assertEqual((root / "backup" / obsolete.name).read_bytes(), obsolete.read_bytes())
