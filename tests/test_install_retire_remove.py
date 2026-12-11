"""Installer: retire what left the corpus, and partial or total removal."""

from __future__ import annotations

import json
import os
import shutil
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from scripts import coacus_install

from tests.test_install import add_agent, add_skill, make_repo


class InstallerCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        env = patch.dict(
            os.environ,
            {"APPDATA": str(self.tmp / "appdata"), "LOCALAPPDATA": str(self.tmp / "localappdata")},
        )
        env.start()
        self.addCleanup(env.stop)
        self.root = make_repo(self.tmp)
        self.config = self.tmp / "config"
        self.alpha = add_agent(self.root, "knowledge/agents/roles/alpha-agent")
        self.beta = add_agent(self.root, "knowledge/agents/roles/beta-agent")
        add_skill(self.root, "knowledge/skills/languages/lang-python")
        add_skill(self.root, "knowledge/skills/languages/lang-rust")

    def install(self, **kwargs) -> dict:
        return coacus_install.install(
            "opencode", self.root, self.config, dry_run=False, lock_skills=False, **kwargs
        )

    def agent_file(self, name: str) -> Path:
        return self.config / "agent" / f"{name}.md"

    def manifest(self) -> dict:
        return json.loads((self.config / coacus_install.MANIFEST_NAME).read_text(encoding="utf-8"))


class TestRetiredHarnesses(InstallerCase):
    targets = {"cursor": ("sessionStart", "hooks.json"),
               "command-code": ("SessionStart", "settings.json")}

    def test_rejects_install_and_verify_and_omits_retired_targets_from_all(self) -> None:
        for harness in self.targets:
            for flags in (["--force"], ["--verify"]):
                with self.subTest(harness=harness, flags=flags):
                    with redirect_stderr(StringIO()) as stderr, self.assertRaises(SystemExit) as exc:
                        coacus_install.main([harness, *flags, "--config-dir", str(self.config)], root=self.root)
                    self.assertEqual(exc.exception.code, 2)
                    self.assertIn("retired", stderr.getvalue())
                    self.assertIn("--uninstall", stderr.getvalue())
                    self.assertFalse(self.config.exists())
        with patch.object(coacus_install, "install", return_value={}) as install, redirect_stdout(StringIO()):
            coacus_install.main(["all", "--dry-run"], root=self.root)
        self.assertEqual([call.args[0] for call in install.call_args_list],
                         ["opencode", "claude-code", "antigravity", "codex"])

    def test_removes_legacy_entries_and_preserves_shared_and_edited_files(self) -> None:
        codex = self.tmp / ".codex"
        coacus_install.install("codex", self.root, codex, dry_run=False, lock_skills=False)
        shared = self.tmp / ".agents/skills/lang-python/SKILL.md"
        self.assertTrue(shared.is_file())
        for harness, (event, settings) in self.targets.items():
            with self.subTest(harness=harness):
                config = self.tmp / harness
                config.mkdir()
                shutil.rmtree(self.root / "harnesses" / harness, ignore_errors=True)
                hooks = config / settings
                command = f'python "{self.root.as_posix()}/scripts/coacus_session_start.py"'
                owned = {"command": command}
                if harness == "command-code":
                    owned = {"hooks": [{"type": "command", "command": command}]}
                user = {"command": "my-own-hook"}
                hooks.write_text(json.dumps({"hooks": {event: [owned, user]}, "user": True}))
                mcp = config / "mcp.json"
                mcp.write_text(json.dumps({"mcpServers": {**coacus_install._mcp_servers(self.root),
                                                          "user-server": {"command": "mine"}}}))
                edited = config / "edited.md"
                edited.write_text("my changes")
                rules = config / "AGENTS.md"
                rules.write_text("my rules")
                files = [hooks, mcp, shared, edited]
                fingerprints = {p.as_posix(): sha256(p.read_bytes()).hexdigest() for p in files}
                fingerprints[edited.as_posix()] = sha256(b"old content").hexdigest()
                manifest = config / coacus_install.MANIFEST_NAME
                manifest.write_text(json.dumps({"harness": harness,
                                                "files": [p.as_posix() for p in files],
                                                "file_fingerprints": fingerprints}))
                before = {p: p.read_bytes() for p in [*files, rules, manifest]}
                args = [harness, "--remove", "--config-dir", str(config)]
                with redirect_stdout(StringIO()):
                    self.assertEqual(coacus_install.main([*args, "--dry-run"], root=self.root), 0)
                self.assertEqual(before, {p: p.read_bytes() for p in before})
                with redirect_stdout(StringIO()) as stdout:
                    self.assertEqual(coacus_install.main(args, root=self.root), 0)
                self.assertIn(edited.as_posix(), json.loads(stdout.getvalue())[0]["skipped"])
                self.assertEqual(json.loads(hooks.read_text()), {"hooks": {event: [user]}, "user": True})
                self.assertEqual(json.loads(mcp.read_text()), {"mcpServers": {"user-server": {"command": "mine"}}})
                for path in (edited, rules, shared):
                    self.assertEqual(path.read_bytes(), before[path])
                self.assertEqual(json.loads(manifest.read_text())["files"], [edited.as_posix()])
                edited.unlink()
                with redirect_stdout(StringIO()):
                    self.assertEqual(coacus_install.main(args, root=self.root), 0)
                self.assertFalse(manifest.exists())
                self.assertTrue(coacus_install.verify("codex", self.root, codex)["ok"])

    def test_releasing_both_retired_manifests_cleans_the_last_shared_copy(self) -> None:
        shared = self.tmp / ".agents/skills/lang-python/SKILL.md"
        shared.parent.mkdir(parents=True)
        shared.write_text("managed skill")
        for harness in self.targets:
            config = self.tmp / harness
            config.mkdir()
            manifest = config / coacus_install.MANIFEST_NAME
            manifest.write_text(json.dumps({
                "harness": harness,
                "files": [shared.as_posix()],
                "file_fingerprints": {shared.as_posix(): sha256(shared.read_bytes()).hexdigest()},
            }))
        coacus_install.uninstall("cursor", self.root, self.tmp / "cursor")
        self.assertTrue(shared.is_file())
        self.assertFalse((self.tmp / "cursor" / coacus_install.MANIFEST_NAME).exists())
        coacus_install.uninstall("command-code", self.root, self.tmp / "command-code")
        self.assertFalse(shared.exists())

    def test_cleanup_from_a_different_checkout_reports_the_old_hook(self) -> None:
        self.config.mkdir()
        hooks = self.config / "hooks.json"
        old_root = self.tmp / "original checkout"
        manifest = self.config / coacus_install.MANIFEST_NAME
        for roots in ([old_root], [old_root, self.root]):
            with self.subTest(roots=roots):
                entries = [{"command": f'python "{root.as_posix()}/scripts/coacus_session_start.py"'}
                           for root in roots]
                hooks.write_text(json.dumps({"hooks": {"sessionStart": entries}}))
                original = hooks.read_bytes()
                manifest.write_text(json.dumps({
                    "harness": "cursor",
                    "files": [hooks.as_posix()],
                    "file_fingerprints": {hooks.as_posix(): sha256(original).hexdigest()},
                }))
                for dry_run in (True, False):
                    result = coacus_install.uninstall("cursor", self.root, self.config, dry_run=dry_run)
                    self.assertEqual(result["removed"], [])
                    self.assertEqual(result["skipped"], [hooks.as_posix()])
                    self.assertEqual(hooks.read_bytes(), original)
                    self.assertTrue(manifest.exists())


class TestRetireRemovedFromCorpus(InstallerCase):
    def test_full_install_retires_an_agent_that_left_the_corpus(self) -> None:
        self.install()
        self.assertTrue(self.agent_file("beta-agent").is_file())
        shutil.rmtree(self.beta)
        self.install()
        self.assertFalse(self.agent_file("beta-agent").exists())
        self.assertTrue(self.agent_file("alpha-agent").is_file())
        self.assertNotIn(self.agent_file("beta-agent").as_posix(), self.manifest()["files"])
        self.assertTrue(coacus_install.verify("opencode", self.root, self.config)["ok"])

    def test_full_install_retires_a_skill_that_left_the_corpus(self) -> None:
        self.install()
        gone = self.config / "skills/lang-rust/SKILL.md"
        self.assertTrue(gone.is_file())
        shutil.rmtree(self.root / "knowledge/skills/languages/lang-rust")
        self.install()
        self.assertFalse(gone.exists())
        self.assertFalse((self.config / "skills/lang-rust").exists())

    def test_an_edited_installed_agent_is_kept_and_reported(self) -> None:
        self.install()
        edited = self.agent_file("beta-agent")
        edited.write_text("my own notes", encoding="utf-8")
        shutil.rmtree(self.beta)
        result = self.install()
        self.assertEqual(edited.read_text(encoding="utf-8"), "my own notes")
        self.assertIn(edited.as_posix(), result["retained"])

    def test_a_filtered_install_does_not_retire_the_files_it_left_out(self) -> None:
        self.install()
        self.install(agents=["alpha-*"])
        self.assertTrue(self.agent_file("beta-agent").is_file())

    def test_a_file_outside_the_artifact_trees_is_not_retired_by_absence(self) -> None:
        self.install()
        self.assertFalse(coacus_install._is_artifact_path(
            self.config / "hooks.json", [self.config]))
        self.assertTrue(coacus_install._is_artifact_path(
            self.config / "agents/x.md", [self.config]))
        self.assertTrue(coacus_install._is_artifact_path(
            self.config / "config/plugins/coacus/catalog/corpus/a.md", [self.config]))


class TestRemoval(InstallerCase):
    def remove(self, **kwargs) -> dict:
        return coacus_install.uninstall("opencode", self.root, self.config, **kwargs)

    def test_partial_removal_by_agent_keeps_everything_else(self) -> None:
        self.install()
        result = self.remove(agents=["beta-*"])
        self.assertTrue(result["partial"])
        self.assertFalse(self.agent_file("beta-agent").exists())
        self.assertTrue(self.agent_file("alpha-agent").is_file())
        self.assertTrue((self.config / "skills/lang-python/SKILL.md").is_file())
        self.assertTrue(coacus_install.verify("opencode", self.root, self.config)["ok"])
        self.assertIn(self.agent_file("beta-agent").as_posix(), self.manifest()["removed"])

    def test_partial_removal_by_skill(self) -> None:
        self.install()
        self.remove(skills=["lang-rust"])
        self.assertFalse((self.config / "skills/lang-rust").exists())
        self.assertTrue((self.config / "skills/lang-python/SKILL.md").is_file())
        self.assertTrue(self.agent_file("alpha-agent").is_file())

    def test_partial_removal_of_a_name_that_left_the_corpus(self) -> None:
        self.install()
        shutil.rmtree(self.beta)
        self.remove(agents=["beta-agent"])
        self.assertFalse(self.agent_file("beta-agent").exists())

    def test_partial_removal_dry_run_changes_nothing(self) -> None:
        self.install()
        before = self.manifest()
        result = self.remove(agents=["beta-*"], dry_run=True)
        self.assertEqual(result["removed"], [self.agent_file("beta-agent").as_posix()])
        self.assertTrue(self.agent_file("beta-agent").is_file())
        self.assertEqual(self.manifest(), before)

    def test_partial_removal_with_no_match_says_so(self) -> None:
        self.install()
        result = self.remove(agents=["nothing-*"])
        self.assertEqual(result["removed"], [])
        self.assertIn("nothing recorded", result["note"])

    def test_partial_removal_keeps_a_locally_edited_file(self) -> None:
        self.install()
        edited = self.agent_file("beta-agent")
        edited.write_text("my own notes", encoding="utf-8")
        result = self.remove(agents=["beta-*"])
        self.assertEqual(edited.read_text(encoding="utf-8"), "my own notes")
        self.assertIn(edited.as_posix(), result["skipped"])
        self.assertIn(edited.as_posix(), self.manifest()["files"])

    def test_a_reinstall_restores_what_a_partial_removal_took(self) -> None:
        self.install()
        self.remove(agents=["beta-*"])
        self.install()
        self.assertTrue(self.agent_file("beta-agent").is_file())
        self.assertNotIn("removed", self.manifest())
        self.assertTrue(coacus_install.verify("opencode", self.root, self.config)["ok"])

    def test_total_removal_deletes_the_manifest(self) -> None:
        self.install()
        result = self.remove()
        self.assertFalse(result["partial"])
        self.assertFalse((self.config / coacus_install.MANIFEST_NAME).exists())
        self.assertFalse(self.agent_file("alpha-agent").exists())

    def test_remove_flag_is_an_alias_of_uninstall_and_takes_filters(self) -> None:
        self.install()
        with redirect_stdout(StringIO()):
            code = coacus_install.main(
                ["opencode", "--remove", "--agents", "beta-*", "--config-dir", str(self.config)],
                root=self.root,
            )
        self.assertEqual(code, 0)
        self.assertFalse(self.agent_file("beta-agent").exists())
        self.assertTrue(self.agent_file("alpha-agent").is_file())


if __name__ == "__main__":
    unittest.main()
