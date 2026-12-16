"""Tests for opt-in search MCP registration."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from scripts import coacus_install, coacus_mcp_install


class TestSearchMCPInstall(unittest.TestCase):
    def test_cli_commands_use_user_scope_and_absolute_server_paths(self) -> None:
        root = coacus_mcp_install.ROOT
        launch = coacus_mcp_install.search_servers(root, ("web",))["coacus-web-search"]
        self.assertTrue(Path(launch[0]).is_absolute())
        self.assertEqual(Path(launch[1]), root / "scripts/coacus_web_search_mcp.py")
        for harness, expected_prefix in {
            "codex": ["codex", "mcp", "add", "coacus-web-search", "--"],
            "claude-code": ["claude", "mcp", "add", "--scope", "user", "coacus-web-search", "--"],
            "opencode": ["opencode", "mcp", "add", "coacus-web-search", "--global", "--"],
            "antigravity": ["agy", "mcp", "add", "coacus-web-search", "--"],
        }.items():
            with self.subTest(harness=harness):
                self.assertEqual(
                    coacus_mcp_install.registration_command(harness, "coacus-web-search", launch),
                    expected_prefix + launch,
                )

    def test_core_installer_excludes_the_two_opt_in_search_servers(self) -> None:
        servers = coacus_install._mcp_servers(coacus_mcp_install.ROOT)
        self.assertIn("coacus-catalog", servers)
        self.assertNotIn("coacus-web-search", servers)
        self.assertNotIn("coacus-scientific-search", servers)

    def test_desktop_registration_preserves_other_entries_and_rejects_conflicts(self) -> None:
        launch = {"coacus-web-search": ["/env/python", "/repo/server.py"]}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "claude_desktop_config.json"
            initial = {"mcpServers": {"user-tool": {"command": "echo"}}, "custom": True}
            path.write_text(json.dumps(initial), encoding="utf-8")
            coacus_mcp_install.register_desktop(path, launch)
            result = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(result["mcpServers"]["user-tool"], initial["mcpServers"]["user-tool"])
            self.assertTrue(result["custom"])
            self.assertEqual(result["mcpServers"]["coacus-web-search"]["args"], ["/repo/server.py"])
            before = path.read_bytes()
            coacus_mcp_install.register_desktop(path, launch)
            self.assertEqual(path.read_bytes(), before)
            with self.assertRaises(ValueError):
                coacus_mcp_install.register_desktop(path, {"coacus-web-search": ["/different/server"]})
            self.assertEqual(path.read_bytes(), before)
            path.write_text("{malformed", encoding="utf-8")
            with self.assertRaises(ValueError):
                coacus_mcp_install.register_desktop(path, launch)
            self.assertEqual(path.read_text(encoding="utf-8"), "{malformed")

    def test_dry_run_never_runs_the_native_command(self) -> None:
        with patch.object(coacus_mcp_install.subprocess, "run") as run, patch("builtins.print"):
            self.assertEqual(coacus_mcp_install.main(["codex", "--dry-run"]), 0)
        run.assert_not_called()

    def test_desktop_creates_config_and_migrates_the_old_relative_launcher(self) -> None:
        launch = {"coacus-web-search": ["/env/python", "/repo/coacus_web_search_mcp.py"]}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "app" / "claude_desktop_config.json"
            coacus_mcp_install.register_desktop(path, launch)
            expected = path.read_bytes()
            path.write_text(json.dumps({"mcpServers": {"coacus-web-search": {
                "transport": "stdio", "enabled": True, "command": "python3",
                "args": ["scripts/coacus_web_search_mcp.py"],
            }}}), encoding="utf-8")
            coacus_mcp_install.register_desktop(path, launch)
            self.assertEqual(path.read_bytes(), expected)

    def test_desktop_prefers_detected_package_directory_on_first_install(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            canonical = home / "default" / "claude_desktop_config.json"
            packaged = home / "package" / "claude_desktop_config.json"
            packaged.parent.mkdir()
            layout = SimpleNamespace(claude_config=canonical, claude_configs=lambda: [canonical, packaged])
            with patch.object(coacus_mcp_install, "desktop_layout", return_value=layout):
                self.assertEqual(coacus_mcp_install.desktop_config_path(home), packaged)

    def test_antigravity_rerun_preserves_existing_server_options(self) -> None:
        launch = coacus_mcp_install.search_servers(coacus_mcp_install.ROOT, ("web",))["coacus-web-search"]
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            path = home / ".gemini/config/mcp_config.json"
            path.parent.mkdir(parents=True)
            before = json.dumps({"mcpServers": {"coacus-web-search": {
                "command": launch[0], "args": launch[1:], "timeoutSeconds": 23,
            }}})
            path.write_text(before, encoding="utf-8")
            with (
                patch.object(coacus_mcp_install.Path, "home", return_value=home),
                patch.object(coacus_mcp_install.shutil, "which", return_value="/installed/agy"),
                patch.object(coacus_mcp_install.subprocess, "run") as run,
                patch("builtins.print"),
            ):
                self.assertEqual(coacus_mcp_install.main(["antigravity", "--server", "web"]), 0)
            run.assert_not_called()
            self.assertEqual(path.read_text(encoding="utf-8"), before)

    def test_antigravity_ide_migrates_only_selected_legacy_entry(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            path = home / ".gemini/antigravity/mcp_config.json"
            path.parent.mkdir(parents=True)
            old_entries = {
                name: {"transport": "stdio", "enabled": True, "command": "python3", "args": [script]}
                for name, script in (
                    ("coacus-web-search", "scripts/coacus_web_search_mcp.py"),
                    ("coacus-scientific-search", "scripts/coacus_scientific_search_mcp.py"),
                )
            }
            old_entries["other"] = {"url": "https://example.test/mcp"}
            initial = json.dumps({"mcpServers": old_entries})
            path.write_text(initial, encoding="utf-8")
            args = ["antigravity-ide", "--server", "scientific"]
            with (
                patch.object(coacus_mcp_install.Path, "home", return_value=home),
                patch.object(coacus_mcp_install.subprocess, "run") as run,
                patch("builtins.print"),
            ):
                self.assertEqual(coacus_mcp_install.main([*args, "--dry-run"]), 0)
                self.assertEqual(path.read_text(encoding="utf-8"), initial)
                self.assertEqual(coacus_mcp_install.main(args), 0)
            run.assert_not_called()
            entries = json.loads(path.read_text(encoding="utf-8"))["mcpServers"]
            self.assertEqual(entries["other"], old_entries["other"])
            self.assertEqual(entries["coacus-web-search"], old_entries["coacus-web-search"])
            self.assertTrue(Path(entries["coacus-scientific-search"]["args"][0]).is_absolute())

    def test_native_partial_failure_can_be_retried_for_only_one_server(self) -> None:
        with (
            patch.object(coacus_mcp_install.shutil, "which", return_value="/installed/codex"),
            patch.object(coacus_mcp_install.subprocess, "run", side_effect=[
                SimpleNamespace(returncode=0), SimpleNamespace(returncode=7), SimpleNamespace(returncode=0),
            ]) as run,
            patch("builtins.print"),
        ):
            self.assertEqual(coacus_mcp_install.main(["codex"]), 7)
            self.assertEqual(coacus_mcp_install.main(["codex", "--server", "scientific"]), 0)
        self.assertEqual(run.call_count, 3)
        first, second, retry = (call.args[0] for call in run.call_args_list)
        self.assertIn("coacus-web-search", first)
        self.assertIn("coacus-scientific-search", second)
        self.assertEqual(second, retry)
