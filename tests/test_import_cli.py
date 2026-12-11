"""Test the importer commands with isolated source and destination repositories."""

from __future__ import annotations

import hashlib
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

from engine import provenance
from engine.frontmatter import parse
from scripts import coacus_import


class TestImportCommands(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.workspace = Path(temporary.name)
        self.target = self.workspace / "coacus"
        self.source = self.workspace / "skills"
        self.manifest = self.target / "import.json"
        original_manifest = coacus_import.MANIFEST.read_text(encoding="utf-8")
        self.write(self.manifest, original_manifest)

    @staticmethod
    def write(path: Path, content: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def git(self, *arguments: str) -> str:
        result = subprocess.run(
            [
                "git", "-C", str(self.source),
                "-c", "user.name=Fixture Author", "-c", "user.email=fixture@example.test",
                "-c", "commit.gpgsign=false", *arguments,
            ],
            capture_output=True,
            check=True,
            text=True,
            timeout=10,
        )
        return result.stdout.strip()

    def run_import(self, *arguments: str, workspace_override: bool = True) -> dict:
        with (
            patch.object(coacus_import, "MANIFEST", self.manifest),
            patch.object(coacus_import, "ROOT", self.target),
            patch.dict(os.environ, {"COACUS_WORKSPACE": str(self.workspace) if workspace_override else ""}),
            redirect_stdout(io.StringIO()) as output,
        ):
            self.assertEqual(coacus_import.main(list(arguments)), 0)
        return json.loads(output.getvalue())

    def test_plan_apply_and_reapply_preserve_imported_content_and_provenance(self) -> None:
        source_skill = self.source / "skills/programs/moodle/SKILL.md"
        self.write(source_skill, "---\nname: program-moodle\n---\n# Course toolkit\n")
        companion = self.source / "skills/languages/sample/SKILL.md"
        self.write(
            companion,
            "---\nname: sample\n---\nSee the [toolkit](../moodle/SKILL.md).\n"
            "Read [workflow](../reference/SKILL.md), [unknown](../unknown/SKILL.md) and [rules](../AGENTS.md).\n",
        )
        self.write(self.source / "skills/languages/template-skill/SKILL.md", "# Template\n")
        root_reference = "../../../skills/programs/moodle/SKILL.md"
        for name, skills, body in (
            ("explore", f"[{root_reference}]", "Inspect repository files."),
            ("code-researcher", f"[{root_reference}]", "Summarize findings."),
            ("repository-reviewer", "unspecified", "Review the proposed changes."),
        ):
            self.write(
                self.source / "agents/roles" / name / "AGENT.md",
                f"---\nname: {name}\ndescription: Review files\nskills: {skills}\n---\n# Role\n\n{body}\n",
            )
        manifest = json.loads(self.manifest.read_text(encoding="utf-8"))
        manifest["agent_merges"]["code-explorer"].append("repository-reviewer")
        self.write(self.manifest, json.dumps(manifest))
        self.write(self.source / "agents/roles/self/AGENT.md", "# Excluded agent\n")
        self.git("init", "-q")
        self.git("add", ".")
        self.git("commit", "-qm", "Initial fixture")
        commit = self.git("rev-parse", "HEAD")

        curated = self.target / "methodology/workflows/reference/SKILL.md"
        self.write(curated, "# Curated workflow\n")
        stale_entry = self.target / ".agents/entries/obsolete.json"
        self.write(stale_entry, '{"source":"knowledge/agents/roles/obsolete/agent.source.md"}')
        current_entry = self.target / ".agents/entries/current.json"
        self.write(current_entry, '{"source":"knowledge/agents/roles/current/agent.source.md"}')
        malformed = self.target / ".agents/entries/malformed.json"
        self.write(malformed, "{\n")
        stale_dist = self.target / "knowledge/agents/roles/obsolete/dist"
        current_dist = self.target / "knowledge/agents/roles/current/dist"
        existing_path = "knowledge/skills/languages/existing/SKILL.md"

        plan = self.run_import("plan")
        self.assertEqual(plan["counts"], {"exclude": 2, "import-agent": 1, "import-skill": 2})
        self.assertEqual(set(plan["excluded"]), {"template-skill", "self"})
        self.assertEqual(plan["renamed"], ["program-moodle"])
        self.assertFalse((self.target / "knowledge").exists())
        self.assertTrue(stale_entry.exists())

        existing = self.target / existing_path
        existing_text = "---\nname: existing\n---\nSee [the course toolkit](../moodle/SKILL.md).\n"
        self.write(existing, existing_text)
        self.write(stale_dist / "agent.json", "{}")
        self.write(current_dist / "agent.json", "{}")
        self.write(current_dist.parent / "agent.source.md", "# Existing agent\n")
        self.write(self.target / "sources.lock.json", json.dumps({"schema": 1, "entries": [{
            "target_path": existing_path,
            "target_sha256": hashlib.sha256(existing_text.encode()).hexdigest(),
            "source_repo": "local",
            "source_path": existing_path,
            "source_sha256": hashlib.sha256(existing_text.encode()).hexdigest(),
            "source_commit": commit,
            "origin_license": "MIT",
            "transform": ["authored"],
            "import_run_id": "20260101T000000Z",
            "imported_at": "2026-01-01T00:00:00Z",
        }]}))

        agent_path = "knowledge/agents/roles/code-explorer/agent.source.md"
        renamed_path = "knowledge/skills/platforms/program-moodle/SKILL.md"
        companion_path = "knowledge/skills/languages/sample/SKILL.md"
        for _ in range(2):
            result = self.run_import("apply")
            self.assertEqual(result["imported_files"], 3)
            self.assertEqual(result["lock_entries"], 4)
            self.assertFalse(stale_entry.exists())
            self.assertFalse(stale_dist.exists())
            self.assertTrue(current_dist.is_dir())
            self.assertTrue(current_entry.is_file())
            self.assertEqual(malformed.read_text(encoding="utf-8"), "{\n")
            self.assertEqual(curated.read_text(encoding="utf-8"), "# Curated workflow\n")
            companion_text = (self.target / companion_path).read_text(encoding="utf-8")
            self.assertIn("../../platforms/program-moodle/SKILL.md", companion_text)
            self.assertIn("../../../../methodology/workflows/reference/SKILL.md", companion_text)
            self.assertIn("[unknown](../unknown/SKILL.md)", companion_text)
            self.assertIn("[rules](../../../../AGENTS.md)", companion_text)
            self.assertIn("../../platforms/program-moodle/SKILL.md", existing.read_text(encoding="utf-8"))
            agent = parse((self.target / agent_path).read_text(encoding="utf-8"))
            self.assertEqual(agent.meta["skills"], [renamed_path])
            self.assertIn("Inspect repository files.", agent.body)
            self.assertIn("Summarize findings.", agent.body)
            self.assertIn("Review the proposed changes.", agent.body)

            self.assertEqual(provenance.validate(self.target), [])
            lock = provenance.load(self.target)
            entries = {entry["target_path"]: entry for entry in lock["entries"]}
            self.assertEqual(set(entries), {agent_path, renamed_path, companion_path, existing_path})
            self.assertEqual(entries[agent_path]["aliases"], ["code-researcher", "repository-reviewer"])
            self.assertIn("renamed:dir", entries[renamed_path]["transform"])
            for path, entry in entries.items():
                if path != existing_path:
                    self.assertEqual(entry["source_commit"], commit)
                    self.assertEqual(entry["origin_license"], "GPL-3.0")
                digest = hashlib.sha256((self.target / path).read_bytes()).hexdigest()
                self.assertEqual(entry["target_sha256"], digest, path)

    def test_plan_resolves_skills_into_their_manifest_categories(self) -> None:
        paths = {
            "security/ai-security/models": "security/ai/models",
            "security/appsec/review": "security/appsec/review",
            "domains/academic-history": "domains/academic/academic-history",
            "domains/webassembly": "languages/webassembly",
            "domains/example": "domains/industry/example",
        }
        for source_path in paths:
            self.write(self.source / "skills" / source_path / "SKILL.md", "# Sample skill\n")
        report = self.run_import("plan", "--source", "skills", workspace_override=False)
        self.assertEqual(report["counts"], {"import-skill": len(paths)})
        self.assertEqual(
            {Path(path).relative_to(self.target / "knowledge/skills").as_posix() for path in report["sample"]},
            set(paths.values()),
        )
        self.assertFalse((self.target / "knowledge").exists())

    def test_imports_a_standalone_agent_without_optional_description_or_skills(self) -> None:
        self.write(
            self.source / "agents/roles/reviewer/AGENT.md",
            "---\nname: reviewer\n---\nReview a change and record findings.\n",
        )
        result = self.run_import("apply", "--source", "agents")
        target = self.target / "knowledge/agents/roles/reviewer/agent.source.md"
        self.assertEqual(result["imported_files"], 1)
        doc = parse(target.read_text(encoding="utf-8"))
        self.assertEqual(doc.meta["description"], "")
        self.assertEqual(doc.meta["skills"], "")
        self.assertEqual(doc.body, "Review a change and record findings.\n")
        self.assertEqual(provenance.load(self.target)["entries"][0]["aliases"], [])

    def test_import_survives_git_unavailable_and_marks_translation(self) -> None:
        self.write(
            self.source / "skills/languages/sample/SKILL.md",
            "---\nname: sample\n---\nEspecialista em documentação.\n",
        )
        with patch.dict(os.environ, {"PATH": str(self.workspace / "empty-bin")}):
            result = self.run_import("apply", "--source", "skills")
        self.assertEqual(result["imported_files"], 1)
        [entry] = provenance.load(self.target)["entries"]
        self.assertEqual(entry["source_commit"], "unknown")
        self.assertEqual(entry["transform"], ["imported", "pending-translation"])
        self.assertEqual(provenance.validate(self.target), [])

    def test_explicit_excluded_source_does_not_modify_the_destination(self) -> None:
        self.write(self.source / "skills/languages/example/SKILL.md", "# Example\n")
        data = json.loads(self.manifest.read_text(encoding="utf-8"))
        data["exclude_import_from"] = ["{workspace}/skills"]
        self.write(self.manifest, json.dumps(data))
        with self.assertRaisesRegex(SystemExit, "refusing to import from excluded repo"):
            self.run_import("apply")
        self.assertEqual(list(self.target.iterdir()), [self.manifest])

    def test_legacy_normalize_is_rejected_when_invoked_as_a_script(self) -> None:
        process = subprocess.run(
            [sys.executable, coacus_import.__file__, "normalize"],
            cwd=self.workspace,
            env={**os.environ, "PYTHONPATH": ""},
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(process.returncode, 2)
        self.assertEqual(process.stdout, "")
        self.assertIn("automatic normalization is disabled", process.stderr)
