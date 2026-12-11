"""Tests for the architecture_si vertical: dispatcher OCP + analyzer (F6c)."""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from engine import dispatcher
from scripts import coacus_vertical
from verticals.architecture_si.pipelines.analyze import analyzer
from tests.support import ROOT


class TestDispatcher(unittest.TestCase):
    def setUp(self) -> None:
        dispatcher.load_handlers()
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)

    def test_txt_conversion(self) -> None:
        src = self.dir / "note.txt"
        src.write_text("hello world", encoding="utf-8")
        out = dispatcher.convert(str(src))
        self.assertTrue(Path(out).is_file())
        self.assertIn("hello world", Path(out).read_text(encoding="utf-8"))

    def test_csv_conversion_builds_table(self) -> None:
        src = self.dir / "data.csv"
        src.write_text("a,b\n1,2\n", encoding="utf-8")
        out = Path(dispatcher.convert(str(src))).read_text(encoding="utf-8")
        self.assertIn("| a | b |", out)
        self.assertIn("| 1 | 2 |", out)

    def test_json_conversion_fences(self) -> None:
        src = self.dir / "cfg.json"
        src.write_text('{"k": "v"}', encoding="utf-8")
        out = Path(dispatcher.convert(str(src))).read_text(encoding="utf-8")
        self.assertIn("```json", out)

    def test_unsupported_format_raises(self) -> None:
        src = self.dir / "weird.xyz"
        src.write_text("x", encoding="utf-8")
        with self.assertRaises(ValueError):
            dispatcher.convert(str(src))

    def test_missing_file_raises(self) -> None:
        with self.assertRaises(FileNotFoundError):
            dispatcher.convert(str(self.dir / "absent.txt"))

    def test_extension_registration_is_open_closed(self) -> None:
        with patch.dict(dispatcher._REGISTRY):
            @dispatcher.register_converter(".custom-ext")
            def handler(input_path: str, output_path: str | None = None) -> str:
                return input_path

            source = self.dir / "example.custom-ext"
            source.touch()
            self.assertIn(".custom-ext", dispatcher.supported_extensions())
            self.assertEqual(dispatcher.convert(str(source)), str(source))

    def test_default_output_avoids_stem_collision(self) -> None:
        # a.txt and a.csv must not both write a.md
        txt = self.dir / "a.txt"
        csv = self.dir / "a.csv"
        txt.write_text("text", encoding="utf-8")
        csv.write_text("x,y\n1,2\n", encoding="utf-8")
        out_txt = dispatcher.convert(str(txt))
        out_csv = dispatcher.convert(str(csv))
        self.assertNotEqual(out_txt, out_csv)
        self.assertTrue(Path(out_txt).is_file() and Path(out_csv).is_file())

    def test_options_are_ignored_for_handlers_without_option_parameters(self) -> None:
        src = self.dir / "b.txt"
        src.write_text("body", encoding="utf-8")
        out = dispatcher.convert(str(src), toc_only=True)
        self.assertEqual(Path(out).read_text(encoding="utf-8"), "# b\n\nbody\n")

    def test_options_are_forwarded_to_handlers_that_accept_them(self) -> None:
        with patch.dict(dispatcher._REGISTRY):
            @dispatcher.register_converter(".sample")
            def handler(input_path: str, output_path: str, *, toc_only: bool = False) -> str:
                source = Path(input_path)
                destination = Path(output_path)
                rendered = source.stem if toc_only else source.read_text(encoding="utf-8")
                destination.write_text(rendered, encoding="utf-8")
                return output_path

            source = self.dir / "outline.sample"
            source.write_text("Full document body", encoding="utf-8")
            output = self.dir / "outline.md"
            self.assertEqual(dispatcher.convert(str(source), str(output), toc_only=True), str(output))
            self.assertEqual(output.read_text(encoding="utf-8"), "outline")

    def test_load_handlers_keeps_registry_when_vertical_is_absent(self) -> None:
        prior = dict(dispatcher._REGISTRY)
        missing_location = self.dir / "engine" / "dispatcher" / "__init__.py"
        with patch.object(dispatcher, "__file__", str(missing_location)):
            dispatcher.load_handlers()
        self.assertEqual(dispatcher._REGISTRY, prior)


class TestAnalyzer(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)

    def test_analyze_markdown(self) -> None:
        doc = self.dir / "doc.md"
        doc.write_text(
            "# Title\n\n## Section\n\nWe use mTLS and OWASP ASVS.\n\n"
            "```mermaid\ngraph TD\n```\n\n| a | b |\n|---|---|\n| 1 | 2 |\n",
            encoding="utf-8",
        )
        result = analyzer.analyze_markdown(str(doc))
        self.assertEqual(result.file_name, "doc.md")
        self.assertEqual(result.headings, [
            {"level": 1, "title": "Title"},
            {"level": 2, "title": "Section"},
        ])
        self.assertEqual(result.code_blocks_count, 1)
        self.assertEqual(result.mermaid_diagrams_count, 1)
        self.assertEqual(result.tables_count, 1)
        self.assertEqual(result.security_keywords_detected, {
            "Standards": ["asvs", "owasp"],
            "Protocols & Controls": ["mtls"],
        })

    def test_human_report_contains_stats(self) -> None:
        doc = self.dir / "d.md"
        headings = "\n".join(f"## Section {i}" for i in range(1, 17))
        doc.write_text(headings + "\n\nHighlight P0 and OAuth2.", encoding="utf-8")
        analysis = analyzer.analyze_markdown(str(doc))
        report = analyzer.human_report(analysis)
        self.assertEqual(analysis.security_keywords_detected, {
            "Protocols & Controls": ["oauth2"],
            "Severity Levels": ["p0"],
        })
        self.assertIn("Analysis report: d.md", report)
        self.assertIn("Headings: 16 | Tables: 0 | Mermaid diagrams: 0", report)
        self.assertIn("  - Section 15\n  ... and 1 more.", report)
        self.assertNotIn("- Section 16", report)

    def test_analyze_missing_file_names_the_input(self) -> None:
        missing = self.dir / "missing.md"
        with self.assertRaises(FileNotFoundError) as failure:
            analyzer.analyze_markdown(str(missing))
        self.assertEqual(str(failure.exception), f"file not found: {missing}")

    def test_analyze_dir_orders_paths_and_excludes_other_files(self) -> None:
        (self.dir / "z.md").write_text("Words only.", encoding="utf-8")
        (self.dir / "a.md").write_text("# A\n", encoding="utf-8")
        (self.dir / "ignored.txt").write_text("# Outside the directory contract", encoding="utf-8")
        (self.dir / "nested").mkdir()
        (self.dir / "nested" / "nested.md").write_text("# Nested", encoding="utf-8")

        decoder = json.JSONDecoder()
        results = []
        content = analyzer.analyze_dir(str(self.dir), as_json=True)
        while content.strip():
            item, boundary = decoder.raw_decode(content.lstrip())
            results.append(item)
            content = content.lstrip()[boundary:]
        self.assertEqual([item["file_name"] for item in results], ["a.md", "z.md"])
        self.assertEqual(results[0]["headings"], [{"level": 1, "title": "A"}])
        self.assertEqual(results[1]["headings"], [])

        report = analyzer.analyze_dir(str(self.dir), as_json=False)
        self.assertEqual([
            line.removeprefix("Analysis report: ")
            for line in report.splitlines() if line.startswith("Analysis report: ")
        ], ["a.md", "z.md"])


class TestVerticalCli(unittest.TestCase):
    def run_cli(self, *args: str, cwd: Path | None = None) -> subprocess.CompletedProcess:
        script = ROOT / "scripts/coacus_vertical.py"
        environment = dict(os.environ)
        environment.pop("PYTHONPATH", None)
        return subprocess.run(
            [sys.executable, str(script), *args],
            capture_output=True, text=True, timeout=10, cwd=cwd, env=environment,
        )

    def test_formats_lists_registered_document_types(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            result = self.run_cli("formats", cwd=Path(tmp))
        self.assertEqual(result.returncode, 0, result.stderr)
        label, formats = result.stdout.strip().split(": ", 1)
        self.assertEqual(label, "Supported formats")
        actual = formats.split(", ")
        self.assertEqual(actual, sorted(set(actual)))
        self.assertLessEqual(
            {".pdf", ".docx", ".pptx", ".html", ".csv", ".json", ".txt"}, set(actual),
        )

    def test_ingest_then_analyze_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "report.txt"
            dest = Path(tmp) / "result.md"
            source.write_text("Example content", encoding="utf-8")
            ingest = self.run_cli("ingest", str(source), str(dest))
            self.assertEqual(ingest.returncode, 0, ingest.stdout + ingest.stderr)
            self.assertEqual(dest.read_bytes(), b"# report\n\nExample content\n")
            analyze = self.run_cli("analyze", str(dest), "--json")
            self.assertEqual(analyze.returncode, 0, analyze.stderr)
            report = json.loads(analyze.stdout)
            self.assertEqual(report["file_name"], "result.md")
            self.assertEqual(report["headings"], [{"level": 1, "title": "report"}])
            self.assertEqual(report["word_count"], 4)

    def test_ingest_missing_input_fails_without_creating_output(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "missing.txt"
            dest = Path(tmp) / "result.md"
            result = self.run_cli("ingest", str(missing), str(dest))
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertIn(str(missing), result.stdout)
            self.assertTrue(result.stdout.startswith("error: "))
            self.assertFalse(dest.exists())

    def test_directory_ingest_reports_success_and_rejected_format(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.txt").write_text("Example", encoding="utf-8")
            (root / "z.unknown").write_text("Unrecognized", encoding="utf-8")
            (root / "nested").mkdir()
            result = self.run_cli("ingest", "--dir", tmp)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("ingesting 2 file(s)", result.stdout)
            self.assertIn(f"a.txt -> {root / 'a.txt.md'}", result.stdout)
            self.assertIn("z.unknown: skipped (unsupported format '.unknown'", result.stdout)
            self.assertEqual((root / "a.txt.md").read_text(encoding="utf-8"), "# a\n\nExample\n")
            self.assertFalse((root / "z.unknown.md").exists())

    def test_directory_ingest_rejects_nonexistent_directory(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "missing"
            result = self.run_cli("ingest", "--dir", str(path))
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertEqual(result.stdout.strip(), f"not found: {path}")
            self.assertFalse(path.exists())

    def test_directory_analysis_and_single_human_report(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sample.md"
            path.write_text("# Sample\n\nRead this.", encoding="utf-8")
            result = self.run_cli("analyze", "--dir", tmp, "--json")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)["headings"], [{"level": 1, "title": "Sample"}])

            output = io.StringIO()
            with redirect_stdout(output):
                self.assertEqual(coacus_vertical.main(["analyze", str(path)]), 0)
            self.assertIn("Analysis report: sample.md", output.getvalue())
            self.assertIn("Words: 4", output.getvalue())


if __name__ == "__main__":
    unittest.main()
