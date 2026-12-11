"""Search the canonical Coacus skill catalog from any working directory."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from scripts import coacus_skill_search


class SkillSearchTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / "catalog").mkdir()
        entries = []
        for name, description in (
            ("db-migration", "Create and verify database migrations."),
            ("web-review", "Review web accessibility."),
        ):
            path = self.root / "knowledge" / name / "SKILL.md"
            path.parent.mkdir(parents=True)
            path.write_text(
                f"---\nname: {name}\ndescription: {description}\n---\n# {name}\n",
                encoding="utf-8",
            )
            entries.append({"name": name, "path": path.relative_to(self.root).as_posix()})
        self.write_index(entries)

    @property
    def catalog(self) -> Path:
        return self.root / "catalog/catalog.json"

    def write_index(self, entries: object) -> None:
        self.catalog.write_text(
            json.dumps({"skills": entries}), encoding="utf-8"
        )

    def test_search_returns_absolute_path_for_matching_skill(self) -> None:
        results = coacus_skill_search.search(self.root, "database migration")
        self.assertEqual([item.name for item in results], ["db-migration"])
        self.assertEqual(results[0].path, self.root / "knowledge/db-migration/SKILL.md")
        self.assertTrue(results[0].path.is_absolute())

    def test_search_keeps_partial_matches_when_query_is_more_specific(self) -> None:
        results = coacus_skill_search.search(self.root, "database index")
        self.assertEqual([item.name for item in results], ["db-migration"])

    def test_show_rejects_unknown_and_duplicate_names(self) -> None:
        with self.assertRaisesRegex(ValueError, "unknown skill"):
            coacus_skill_search.show(self.root, "missing")
        entries = json.loads(self.catalog.read_text())["skills"]
        self.write_index([*entries, entries[0]])
        with self.assertRaisesRegex(ValueError, "ambiguous skill"):
            coacus_skill_search.show(self.root, "db-migration")

    def test_rejects_catalog_path_escape_and_malformed_catalog(self) -> None:
        self.write_index([{"name": "escape", "path": "../other/SKILL.md"}])
        with self.assertRaisesRegex(ValueError, "outside repository"):
            coacus_skill_search.search(self.root, "escape")
        self.catalog.write_text("not-json", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "catalog"):
            coacus_skill_search.search(self.root, "escape")

    def test_catalog_diagnostics_distinguish_invalid_entries(self) -> None:
        for entries, message in (
            ({}, "skills must be an array"),
            ([{"name": None, "path": "knowledge/db-migration/SKILL.md"}], "invalid skill name or path"),
            ([{"name": "missing", "path": "knowledge/missing/SKILL.md"}], "missing SKILL.md"),
            ([{"name": "different", "path": "knowledge/db-migration/SKILL.md"}], "name differs from catalog"),
            ([{"name": "missing"}], "invalid skill catalog entry"),
        ):
            with self.subTest(entries=entries):
                self.write_index(entries)
                with self.assertRaisesRegex(ValueError, message):
                    coacus_skill_search.load_skills(self.root)

    def test_cli_search_orders_limits_and_truncates_results(self) -> None:
        description = "Review " + "readable text " * 16
        skill_path = self.root / "knowledge/web-review/SKILL.md"
        skill_path.write_text(
            f"---\nname: web-review\ndescription: {description}\n---\n", encoding="utf-8"
        )
        stdout = StringIO()
        with patch.object(coacus_skill_search, "ROOT", self.root), redirect_stdout(stdout):
            self.assertEqual(coacus_skill_search.main(["search", "review", "--top", "1"]), 0)
        name, path, summary = stdout.getvalue().strip().split("\t")
        self.assertEqual((name, path), ("web-review", str(skill_path)))
        self.assertEqual(summary, description[:197] + "...")

    def test_cli_invalid_limit_has_diagnostic_and_no_results(self) -> None:
        with redirect_stdout(StringIO()) as stdout, redirect_stderr(StringIO()) as stderr:
            self.assertEqual(coacus_skill_search.main(["search", "database", "--top", "0"]), 1)
        self.assertEqual(stdout.getvalue(), "")
        self.assertEqual(stderr.getvalue(), "coacus-skill-search: search needs words and a positive --top\n")

    def test_entrypoint_resolves_a_skill_outside_the_repository(self) -> None:
        source = Path(coacus_skill_search.__file__).resolve()
        result = subprocess.run(
            [sys.executable, str(source), "show", "using-coacus"],
            cwd=self.root, text=True, capture_output=True, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        expected = source.parents[1] / "methodology/workflows/using-coacus/SKILL.md"
        self.assertEqual(result.stdout.strip(), str(expected))


if __name__ == "__main__":
    unittest.main()
