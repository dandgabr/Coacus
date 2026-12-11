"""Opt-in checks that need a native harness executable."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.test_antigravity_ondemand import stage_complete_catalog


class TestAntigravityHost(unittest.TestCase):
    def test_native_validator_accepts_the_staged_plugin(self) -> None:
        executable = shutil.which("agy")
        self.assertIsNotNone(executable, "This check requires Antigravity on PATH")
        with tempfile.TemporaryDirectory() as tmp:
            plugin = stage_complete_catalog(self, Path(tmp))
            result = subprocess.run(
                [executable, "plugin", "validate", str(plugin)],
                text=True, capture_output=True, timeout=30,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
