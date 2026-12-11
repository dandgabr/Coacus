"""Execute portable Python hook behavior through both command codecs."""

from __future__ import annotations

import json
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from engine.hook_commands import hook_arguments, render_hook_command


class TestHookCommandContract(unittest.TestCase):
    def test_both_codecs_preserve_python_arguments_and_isolation(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            script = Path(directory) / "example hook.py"
            script.write_text(
                "import json, sys\nprint(json.dumps([sys.flags.isolated, sys.argv[1:]]))\n",
                encoding="utf-8",
            )
            arguments = ["spaces and punctuation", "%literal% '&$!", r"folder\name", ""]
            for dialect in ("posix", "cmd"):
                with self.subTest(dialect=dialect):
                    command = render_hook_command([sys.executable, "-I", str(script), *arguments], dialect=dialect)
                    self.assertEqual(hook_arguments(command), [sys.executable, str(script), *arguments])
                    result = subprocess.run(shlex.split(command), capture_output=True, text=True, timeout=10)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(json.loads(result.stdout), [1, arguments])

    def test_missing_optional_script_and_required_script_have_different_status(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            script = Path(directory) / "missing hook.py"
            for dialect in ("posix", "cmd"):
                with self.subTest(dialect=dialect):
                    optional = render_hook_command([sys.executable, "@optional", str(script)], dialect=dialect)
                    required = render_hook_command([sys.executable, str(script)], dialect=dialect)
                    for command, allows_missing in ((optional, True), (required, False)):
                        result = subprocess.run(shlex.split(command), capture_output=True, text=True, timeout=10)
                        self.assertEqual(result.returncode == 0, allows_missing, result.stderr)
                        self.assertEqual(result.stdout, "")
                        self.assertIn("hook skipped" if allows_missing else script.name, result.stderr)


if __name__ == "__main__":
    unittest.main()
