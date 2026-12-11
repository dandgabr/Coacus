"""Installer desktop discovery using a temporary host layout."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from engine.desktop_paths import DesktopLayout
from scripts import coacus_install


class TestDesktopLayout(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.home = Path(directory.name)
        self.executable = self.home / "applications" / "desktop"
        self.executable.parent.mkdir()
        self.packages = self.home / "packages"
        self.packages.mkdir()
        self.primary = self.home / "config" / "claude_desktop_config.json"
        self.layout = DesktopLayout(
            applications={"claude-code": (self.executable,)},
            packages={"claude-code": (self.packages, "desktop-*")},
            claude_config=self.primary,
            claude_package_config=Path("profile/claude_desktop_config.json"),
        )

    def test_app_discovery_handles_both_installation_forms(self) -> None:
        with (
            patch.object(coacus_install, "desktop_layout", return_value=self.layout),
            patch.object(coacus_install.shutil, "which", return_value=None),
        ):
            self.assertFalse(coacus_install.harness_present("claude-desktop", self.home))
            self.executable.touch()
            self.assertTrue(coacus_install.harness_present("claude-desktop", self.home))
            self.executable.unlink()
            (self.packages / "desktop-local").mkdir()
            self.assertTrue(coacus_install.harness_present("claude-code", self.home))
            self.assertFalse(coacus_install.harness_present("opencode", self.home))

    def test_desktop_configuration_keeps_primary_path_and_package_precedence(self) -> None:
        last = self.packages / "desktop-z"
        first = self.packages / "desktop-a"
        last.mkdir()
        first.mkdir()
        (self.packages / "unrelated").mkdir()
        self.assertFalse(self.primary.parent.exists())
        with patch.object(coacus_install, "desktop_layout", return_value=self.layout):
            self.assertEqual(coacus_install._primary_claude_desktop_config_path(self.home), self.primary)
            self.assertEqual(
                coacus_install._claude_desktop_config_paths(self.home),
                [self.primary, first / self.layout.claude_package_config, last / self.layout.claude_package_config],
            )
        self.assertFalse(self.primary.parent.exists())

    def test_package_discovery_does_not_require_a_bundle_root(self) -> None:
        self.packages.rmdir()
        self.assertFalse(self.layout.contains("claude-code"))
        self.assertEqual(self.layout.claude_configs(), [self.primary])


if __name__ == "__main__":
    unittest.main()
