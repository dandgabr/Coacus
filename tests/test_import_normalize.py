"""Exercise import boundaries and check the curated Superpowers corpus."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import patch

from scripts import coacus_import


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


class TestCuratedWorkflowImport(unittest.TestCase):
    def test_normalize_command_rejects_without_writing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "methodology/workflows/brainstorming/SKILL.md"
            original = b"# Curated workflow\n"
            _write(target, original.decode())
            for arguments, expected in (
                (["normalize"], "automatic normalization is disabled"),
                (["normalize", "--source", "superpowers"], "automatic normalization is disabled"),
                (["normalize", "--source", "skills"], "normalize applies only to the superpowers workflows"),
            ):
                with self.subTest(arguments=arguments), redirect_stderr(io.StringIO()) as output:
                    with patch.object(coacus_import, "ROOT", root), self.assertRaises(SystemExit) as status:
                        coacus_import.main(arguments)
                    self.assertEqual(status.exception.code, 2)
                    self.assertIn(expected, output.getvalue())
                    self.assertEqual(target.read_bytes(), original)
                    self.assertFalse((root / "sources.lock.json").exists())

    def test_superpowers_apply_refuses_without_touching_curated_workflow(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "upstream/brainstorming"
            target = root / "workflows/brainstorming"
            _write(source / "SKILL.md", "unreviewed")
            _write(target / "SKILL.md", "curated")
            action = {"action": "import-workflow", "source": source, "target": target}
            with patch.object(coacus_import, "ROOT", root):
                with self.assertRaisesRegex(ValueError, "consultative"):
                    coacus_import.apply_actions({}, [action])
            self.assertEqual((target / "SKILL.md").read_text(), "curated")

    def test_plan_excludes_renamed_and_consolidated_upstream_workflows(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            names = ("brainstorming", "diagnosing-superpowers", "systematic-debugging")
            for name in names:
                _write(root / "skills" / name / "SKILL.md", "# Upstream workflow\n")
            manifest = {
                "source_repos": {"superpowers": str(root)},
                "superpowers": {
                    "name_fixes": {"diagnosing-superpowers": "diagnosing-agent-sessions"},
                    "consolidated": {"systematic-debugging": "diagnosing-bugs"},
                },
            }
            self.assertEqual(coacus_import.plan_superpowers(manifest), [
                {"action": "exclude", "name": name, "reason": "consultative source; no automatic import"}
                for name in names
            ])


class TestCorpusIsAdapted(unittest.TestCase):
    """The curated corpus carries local workflow references and attribution."""

    ROOT = Path(__file__).resolve().parents[1]
    TEXT_SUFFIXES = {".md", ".py", ".sh", ".js", ".cjs", ".mjs", ".ts", ".tsx", ".jsx", ".txt", ".dot", ".html", ""}

    def _superpowers_files(self) -> list[Path]:
        lock = json.loads((self.ROOT / "sources.lock.json").read_text(encoding="utf-8"))
        files = sorted({
            self.ROOT / entry["target_path"]
            for entry in lock["entries"]
            if entry.get("source_repo") == "superpowers"
            and entry["target_path"].startswith("methodology/workflows/")
            and Path(entry["target_path"]).suffix in self.TEXT_SUFFIXES
        })
        self.assertTrue(files, "the provenance must identify the imported corpus")
        return files

    def test_curated_workflows_use_local_paths_and_skill_names(self) -> None:
        legacy_refs = (
            "superpowers:", "docs/superpowers", "using-superpowers", "../superpowers-",
            "elements-of-style", "frontend-design", "mcp-builder",
        )
        for path in self._superpowers_files():
            with self.subTest(path=path.relative_to(self.ROOT)):
                content = path.read_text(encoding="utf-8")
                for legacy in legacy_refs:
                    self.assertNotIn(legacy, content)


    def test_every_workflow_carries_the_attribution_footer(self) -> None:
        skills = [p for p in self._superpowers_files() if p.name == "SKILL.md"]
        self.assertTrue(skills)
        for path in skills:
            self.assertIn(
                "Coacus adaptation of a Superpowers workflow",
                path.read_text(encoding="utf-8"),
                msg=str(path),
            )


if __name__ == "__main__":
    unittest.main()
