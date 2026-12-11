"""Tests for CLI UX Ergonomics in coacus_route.py (Fitts, Hick, Miller, Von Restorff, Jakob)."""

from __future__ import annotations

import io
import os
import shlex
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from engine.router import Candidate
from scripts.coacus_route import DEFAULT_INTERACTIVE_TOP, detect_harness, format_candidates, main
from tests.test_router import _repo_with_index

ROOT = Path(__file__).resolve().parents[1]


class TestCoacusRouteUX(unittest.TestCase):
    def setUp(self) -> None:
        self.candidates = [
            Candidate(
                name="software-architect",
                category="software-engineering",
                score=10.0,
                matched=["architecture", "design"],
                description="Software Architecture Agent that applies DDD and SOLID.",
            ),
            Candidate(
                name="ui-ux-designer",
                category="software-engineering",
                score=8.5,
                matched=["ux", "design"],
                description="Senior specialist agent in Interface Design and UX.",
            ),
            Candidate(
                name="frontend-developer",
                category="software-engineering",
                score=6.0,
                matched=["frontend"],
                description="Frontend developer specialist.",
            ),
            Candidate(
                name="qa-engineer",
                category="software-engineering",
                score=5.0,
                matched=["qa"],
                description="Quality assurance engineer.",
            ),
            Candidate(
                name="backend-developer",
                category="software-engineering",
                score=4.0,
                matched=["backend"],
                description="Backend developer specialist.",
            ),
        ]

    def test_raw_format_produces_exact_tsv(self) -> None:
        """Raw format must strictly produce score\\tname\\tcategory\\tmatched (Jakob/Unix)."""
        output = format_candidates(self.candidates[:2], raw=True)
        lines = output.splitlines()
        self.assertEqual(len(lines), 2)
        self.assertEqual(
            lines[0],
            "10.0\tsoftware-architect\tsoftware-engineering\tarchitecture,design",
        )
        self.assertEqual(
            lines[1],
            "8.5\tui-ux-designer\tsoftware-engineering\tux,design",
        )

    def test_interactive_format_no_color(self) -> None:
        """When use_color=False (NO_COLOR), must format clean layout with zero ANSI escape codes."""
        output = format_candidates(self.candidates[:3], raw=False, use_color=False)
        self.assertNotIn("\033[", output)
        self.assertIn("PRIMARY RECOMMENDATION: software-architect", output)
        self.assertIn("Specialist Alternatives:", output)
        self.assertIn("ui-ux-designer", output)
        self.assertIn("frontend-developer", output)
        # Fitts's Law: quick action must be on the very last line
        lines = output.strip().splitlines()
        self.assertTrue(lines[-1].startswith("Quick action: python3 scripts/coacus_install.py"))
        self.assertIn("software-architect", lines[-1])

    def test_interactive_format_with_color(self) -> None:
        """When use_color=True, ANSI styles isolate primary candidate (Von Restorff)."""
        output = format_candidates(self.candidates[:3], raw=False, use_color=True)
        self.assertIn("\033[1m", output)  # Verify ANSI bold escape sequence is present.
        self.assertIn("★ PRIMARY RECOMMENDATION:", output)
        self.assertIn("software-architect", output)
        lines = output.strip().splitlines()
        self.assertTrue(lines[-1].startswith("Quick action:"))

    def test_progressive_disclosure_hint(self) -> None:
        """When total matches exceed displayed candidates, progressive disclosure hint is shown (Hick)."""
        output = format_candidates(
            self.candidates[:DEFAULT_INTERACTIVE_TOP],
            raw=False,
            use_color=False,
            total_matches=len(self.candidates),
        )
        self.assertIn("and 1 more candidates (use --all or --top <N> to view all)", output)

    def test_candidate_without_summary_still_displays_recommendation(self) -> None:
        candidate = Candidate("sample-agent", "roles", 1.0, [], "")
        output = format_candidates([candidate])
        self.assertIn("PRIMARY RECOMMENDATION: sample-agent", output)
        self.assertIn("Matched triggers: general", output)

    def test_cli_main_raw_flag(self) -> None:
        """Passing --raw outputs TSV to stdout."""
        stdout = io.StringIO()
        with patch("sys.stdout", stdout):
            ret = main(["software architecture", "--raw"])
        self.assertEqual(ret, 0)
        output = stdout.getvalue()
        first_line = output.splitlines()[0]
        parts = first_line.split("\t")
        self.assertGreaterEqual(len(parts), 3)

    def test_cli_piped_defaults_to_raw(self) -> None:
        """When sys.stdout.isatty() is False, automatically defaults to TSV without flags."""
        stdout = io.StringIO()
        with patch("sys.stdout", stdout), patch("sys.stdout.isatty", return_value=False):
            ret = main(["software architecture"])
        self.assertEqual(ret, 0)
        output = stdout.getvalue()
        first_line = output.splitlines()[0]
        parts = first_line.split("\t")
        self.assertGreaterEqual(len(parts), 3)


class TestQuickActionHarness(unittest.TestCase):
    """The Quick action names the detected harness, never a fixed one."""

    def _candidates(self):
        return [Candidate(name="software-architect", category="x", score=9.0, matched=["a"], description="Designs software architecture.")]

    def test_unknown_harness_uses_a_placeholder(self) -> None:
        out = format_candidates(self._candidates(), raw=False, use_color=False)
        self.assertEqual(out.splitlines()[-1],
                         "Quick action: python3 scripts/coacus_install.py HARNESS --agents software-architect")

    def test_detected_harness_is_used(self) -> None:
        out = format_candidates(self._candidates(), raw=False, use_color=False, harness="codex")
        self.assertIn("coacus_install.py codex --agents", out.splitlines()[-1])
        self.assertNotIn("antigravity", out)

    def _root(self, markers: dict[str, list[str]], extra: dict[str, dict] | None = None) -> Path:
        import json
        import tempfile
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        for name, values in markers.items():
            (base / "harnesses" / name).mkdir(parents=True)
            (base / "harnesses" / name / "harness.json").write_text(
                json.dumps({"name": name, "session_markers": values, "detection": ["SHELL_WIDE"]}),
                encoding="utf-8")
        return base

    def test_detect_harness_needs_exactly_one_match(self) -> None:
        root = self._root({"one": ["MARK_ONE"], "two": ["MARK_TWO"]})
        self.assertEqual(detect_harness(root, {"MARK_ONE": "1"}), "one")
        self.assertIsNone(detect_harness(root, {}))
        self.assertIsNone(detect_harness(root, {"MARK_ONE": "1", "MARK_TWO": "1"}))

    def test_empty_value_and_shell_wide_variables_do_not_count(self) -> None:
        root = self._root({"one": ["MARK_ONE"]})
        self.assertIsNone(detect_harness(root, {"MARK_ONE": ""}))
        self.assertIsNone(detect_harness(root, {"SHELL_WIDE": "1"}))

    def test_template_and_unreadable_data_are_skipped(self) -> None:
        root = self._root({"_template": ["MARK_T"], "one": ["MARK_ONE"]})
        (root / "harnesses" / "broken").mkdir()
        (root / "harnesses" / "broken" / "harness.json").write_text("{not json", encoding="utf-8")
        self.assertIsNone(detect_harness(root, {"MARK_T": "1"}))
        self.assertEqual(detect_harness(root, {"MARK_ONE": "1"}), "one")

    def test_claude_code_is_detected_from_its_session_marker(self) -> None:
        self.assertEqual(detect_harness(ROOT, {"CLAUDECODE": "1"}), "claude-code")
        self.assertIsNone(detect_harness(ROOT, {"CODEX_HOME": "/x"}))


class TestRoutingCommands(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = _repo_with_index(Path(directory.name))

    def run_command(self, *arguments: str, tty: bool = False) -> tuple[int, str, str]:
        output, errors = io.StringIO(), io.StringIO()
        with patch("scripts.coacus_route.ROOT", self.root), redirect_stdout(output), redirect_stderr(errors):
            with patch.object(output, "isatty", return_value=tty):
                status = main(list(arguments))
        return status, output.getvalue(), errors.getvalue()

    def test_list_and_explicit_selection_report_independent_results(self) -> None:
        self.assertEqual(
            self.run_command("--list", "--category", "data", "--grep", "databases"),
            (0, "database-agent\tdata\tHandles databases.\n", ""),
        )
        status, stdout, stderr = self.run_command("--agents", "banco,unknown-name")
        self.assertEqual(status, 1)
        self.assertEqual(stdout, "database-agent\tdata\n")
        self.assertIn("unknown agent 'unknown-name'", stderr)

    def test_interactive_no_match_is_reported_on_stderr_even_if_miss_log_fails(self) -> None:
        with patch("engine.improve.sources.route_miss.record_miss", side_effect=OSError("Cannot write route log")):
            self.assertEqual(
                self.run_command("xylophonic", tty=True),
                (1, "", "no agent above the score threshold\n"),
            )

    def test_rerank_is_applied_before_governor_limit(self) -> None:
        command = shlex.join([sys.executable, "-c", "print('sample-agent')"])
        with patch("scripts.coacus_route._free_slots", return_value=1):
            status, stdout, stderr = self.run_command(
                "sample database", "--raw", "--top", "2", "--max-slots", "--rerank", command
            )
        self.assertEqual((status, stderr), (0, ""))
        self.assertEqual(len(stdout.splitlines()), 1)
        self.assertEqual(stdout.split("\t")[1], "sample-agent")

    def test_governor_capacity_limits_results_and_unavailable_ledger_allows_none(self) -> None:
        ledger = self.root / "ledger"
        with patch.dict(os.environ, {"GOVERNOR_STATE_DIR": str(ledger), "COACUS_MAX_GLOBAL": "1"}):
            status, stdout, errors = self.run_command("sample database", "--raw", "--max-slots")
        self.assertEqual((status, errors), (0, ""))
        self.assertEqual([line.split("\t")[1] for line in stdout.splitlines()], ["database-agent"])

        blocked = self.root / "unwritable-ledger"
        blocked.touch()
        with patch.dict(os.environ, {"GOVERNOR_STATE_DIR": str(blocked)}):
            status, stdout, errors = self.run_command("sample database", "--raw", "--max-slots")
        self.assertEqual((status, stdout.strip(), errors), (0, "", ""))

    def test_entrypoint_requires_a_selection_mode(self) -> None:
        script = ROOT / "scripts/coacus_route.py"
        result = subprocess.run(
            [sys.executable, str(script)], cwd=self.root, text=True, capture_output=True, timeout=10
        )
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
        self.assertIn("provide a prompt, --list, or --agents", result.stderr)


if __name__ == "__main__":
    unittest.main()
