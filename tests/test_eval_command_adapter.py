"""Verify command serialization and overrides without starting a host shell."""

from __future__ import annotations

import unittest

from engine.eval_process import _batch_command, _replace_opencode_executable


class TestEvaluationCommandAdapter(unittest.TestCase):
    def test_batch_wrapper_retains_the_declared_executable(self) -> None:
        result = _batch_command(
            "C:/Tool Directory/opencode.cmd", ["run", "plain prompt"], "C:/System/cmd.exe"
        )
        self.assertEqual(
            result,
            'C:/System/cmd.exe /d /v:off /s /c ""C:/Tool Directory/opencode.cmd" "run" "plain prompt""',
        )

    def test_batch_wrapper_rejects_shell_expansion(self) -> None:
        for example in ("literal %NAME%", "first&second", "line\nbreak", "ending\\"):
            with self.subTest(example=example):
                self.assertIsNone(_batch_command("C:/Tools/opencode.cmd", [example], "C:/System/cmd.exe"))

    def test_override_changes_only_executable_and_requires_an_absolute_path(self) -> None:
        commands = {"opencode": ["opencode", "run", "fixture"], "codex": ["codex", "exec"]}
        with self.assertRaisesRegex(ValueError, "absolute .exe path"):
            _replace_opencode_executable(commands, "relative.exe")
        self.assertEqual(commands["opencode"], ["opencode", "run", "fixture"])
        _replace_opencode_executable(commands, "C:/Tool Directory/opencode.exe")
        self.assertEqual(commands["opencode"], ["C:/Tool Directory/opencode.exe", "run", "fixture"])
        self.assertEqual(commands["codex"], ["codex", "exec"])


if __name__ == "__main__":
    unittest.main()
