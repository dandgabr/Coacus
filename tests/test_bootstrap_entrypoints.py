"""Exercise the shared Python bootstrap without installing packages or harnesses."""

from __future__ import annotations

import io
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from scripts import coacus_bootstrap

ROOT = Path(__file__).resolve().parents[1]


class BootstrapTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.venv = self.root / ".venv"
        self.scripts = self.venv / "native-scripts"
        self.python = self.scripts / ("python.exe" if sys.executable.lower().endswith(".exe") else "python")

    def create_environment(self):
        self.scripts.mkdir(parents=True, exist_ok=True)
        self.python.touch()

    def run_bootstrap(self, target="codex", *, fail_at="", host_version=(3, 12)):
        events = []

        def run(argv, *, cwd, check):
            self.assertEqual(cwd, self.root)
            self.assertFalse(check)
            executable, *args = argv
            events.append((executable, args))
            if args[:2] == ["-m", "venv"]:
                if fail_at == "venv":
                    self.scripts.mkdir(parents=True, exist_ok=True)
                    (self.venv / "pyvenv.cfg").write_text("include-system-site-packages = false\n", encoding="utf-8")
                    return subprocess.CompletedProcess(argv, 8)
                self.assertEqual(executable, sys.executable)
                self.assertEqual(args[2:], [str(self.venv)])
                self.create_environment()
                code = 0
            elif args[:1] == ["-c"]:
                code = 1 if fail_at == "python" else 0
            elif args[:3] == ["-m", "pip", "install"]:
                code = 6 if fail_at == "pip" else 0
            elif args == ["scripts/coacus.py", "generate"]:
                code = 7 if fail_at == "generate" else 0
            elif args[:1] == ["scripts/coacus_install.py"]:
                code = 9 if fail_at == "install" else 0
            else:
                self.fail(f"Unexpected command {args!r}")
            return subprocess.CompletedProcess(argv, code)

        stdout, stderr = io.StringIO(), io.StringIO()
        with (
            patch.object(coacus_bootstrap.sys, "version_info", host_version),
            patch.object(coacus_bootstrap.sysconfig, "get_path", return_value=str(self.scripts)),
            patch.object(coacus_bootstrap.subprocess, "run", side_effect=run),
            redirect_stdout(stdout),
            redirect_stderr(stderr),
        ):
            status = coacus_bootstrap.main([target], root=self.root)
        return status, [args for _, args in events], stdout.getvalue(), stderr.getvalue()

    def test_fresh_environment_generates_then_installs_and_verifies_the_requested_harness(self):
        status, events, stdout, stderr = self.run_bootstrap()
        self.assertEqual(status, 0, stdout + stderr)
        self.assertEqual(events[0], ["-m", "venv", str(self.venv)])
        self.assertEqual(events[1][0], "-c")
        self.assertEqual(events[2:], [
            ["-m", "pip", "install", "--disable-pip-version-check",
             "lingua-language-detector==2.2.0", "wordfreq==3.1.1"],
            ["scripts/coacus.py", "generate"],
            ["scripts/coacus_install.py", "codex", "--verify-after-install"],
        ])
        self.assertIn("installation and verification completed successfully", stdout)

    def test_existing_compatible_environment_is_reused(self):
        self.create_environment()
        marker = self.venv / "keep.txt"
        marker.write_text("Keep this file", encoding="utf-8")
        status, events, stdout, stderr = self.run_bootstrap("all")
        self.assertEqual(status, 0, stdout + stderr)
        self.assertEqual(events[0][0], "-c")
        self.assertEqual(events[-1], ["scripts/coacus_install.py", "all", "--verify-after-install"])
        self.assertEqual(marker.read_text(encoding="utf-8"), "Keep this file")

    def test_incompatible_existing_environment_stops_before_install(self):
        self.create_environment()
        status, events, stdout, stderr = self.run_bootstrap(fail_at="python")
        self.assertEqual(status, 1)
        self.assertIn("Existing .venv requires Python 3.12+", stderr)
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0][0], "-c")
        self.assertNotIn("Installing language-gate dependencies", stdout)

    def test_missing_interpreter_in_existing_environment_preserves_files(self):
        self.venv.mkdir()
        marker = self.venv / "keep.txt"
        marker.write_text("Keep this file", encoding="utf-8")
        status, events, _, stderr = self.run_bootstrap()
        self.assertEqual(status, 1)
        self.assertEqual(events, [])
        self.assertIn("Existing .venv requires Python 3.12+", stderr)
        self.assertEqual(marker.read_text(encoding="utf-8"), "Keep this file")

    def test_interrupted_virtual_environment_creation_can_be_retried(self):
        status, _, _, _ = self.run_bootstrap(fail_at="venv")
        self.assertEqual(status, 8)
        self.assertFalse(self.python.exists())
        marker = self.venv / "keep.txt"
        marker.write_text("Keep this file", encoding="utf-8")

        status, events, stdout, stderr = self.run_bootstrap()
        self.assertEqual(status, 0, stdout + stderr)
        self.assertEqual(events[0], ["-m", "venv", str(self.venv)])
        self.assertEqual(events[-1], ["scripts/coacus_install.py", "codex", "--verify-after-install"])
        self.assertEqual(marker.read_text(encoding="utf-8"), "Keep this file")

    def test_generation_failure_stops_before_install(self):
        status, events, stdout, _ = self.run_bootstrap(fail_at="generate")
        self.assertEqual(status, 7)
        self.assertEqual(events[-1], ["scripts/coacus.py", "generate"])
        self.assertFalse(any(event[0] == "scripts/coacus_install.py" for event in events))
        self.assertNotIn("installation and verification completed successfully", stdout)

    def test_install_failure_is_propagated(self):
        status, events, stdout, _ = self.run_bootstrap(fail_at="install")
        self.assertEqual(status, 9)
        self.assertEqual(events[-1], ["scripts/coacus_install.py", "codex", "--verify-after-install"])
        self.assertNotIn("installation and verification completed successfully", stdout)

    def test_venv_and_dependency_failures_stop_bootstrap(self):
        for phase, expected, final_prefix in (
            ("venv", 8, ["-m", "venv"]),
            ("pip", 6, ["-m", "pip", "install"]),
        ):
            with self.subTest(phase=phase):
                status, events, stdout, _ = self.run_bootstrap(fail_at=phase)
                self.assertEqual(status, expected)
                self.assertEqual(events[-1][:len(final_prefix)], final_prefix)
                self.assertNotIn("installation and verification completed successfully", stdout)

    def test_retired_unknown_and_incompatible_python_do_not_start_install(self):
        for target, version, expected, message in (
            ("cursor", (3, 12), 2, "cursor is retired"),
            ("missing", (3, 12), 2, "Unknown harness"),
            ("codex", (3, 11), 1, "Python 3.12+ is required"),
        ):
            with self.subTest(target=target):
                status, events, _, stderr = self.run_bootstrap(target, host_version=version)
                self.assertEqual(status, expected)
                self.assertEqual(events, [])
                self.assertIn(message, stderr)

    def test_host_wrappers_delegate_the_installation_lifecycle(self):
        for filename, command in (
            ("install.sh", 'exec "$PYTHON_BIN" scripts/coacus_bootstrap.py -- "$TARGET_HARNESS"'),
            ("install.ps1", '& $PythonBin @PythonArgs "scripts/coacus_bootstrap.py" -- $TargetHarness'),
        ):
            with self.subTest(filename=filename):
                content = (ROOT / filename).read_text(encoding="utf-8")
                self.assertEqual(content.count(command), 1)
                self.assertNotIn("--verify-after-install", content)
                self.assertNotIn("lingua-language-detector==", content)


if __name__ == "__main__":
    unittest.main()
