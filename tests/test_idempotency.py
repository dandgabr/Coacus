"""Verify deterministic output from the generation command."""

from __future__ import annotations

import io
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from scripts import coacus
from tests.support import ROOT, make_repo
from tests.test_bootstrap import ENTRY, WRAPPER, write_harness


MCP_SOURCE = "knowledge/mcps/coacus-catalog/MCP.md"
AGENT_DIST = "knowledge/agents/roles/sample-agent/dist"
REQUIRED_OUTPUTS = {
    ".agents/agents.json",
    ".agents/entries/sample-agent.json",
    ".agents/mcps.json",
    ".agents/routing.json",
    ".agents/skills.json",
    ".well-known/agent-skills/index.json",
    "catalog/INDEX.md",
    "catalog/catalog.json",
    "catalog/groups.json",
    "docs/reference/lifecycle-matrix.md",
    "docs/reference/python-api.md",
    "harnesses/opencode/bootstrap/coacus.js",
    "knowledge/mcps/coacus-catalog/dist/mcp.json",
    "knowledge/mcps/coacus-catalog/dist/mcp_config.json",
    *(f"{AGENT_DIST}/{name}" for name in ("AGENT.md", "agent.json", "agent.yaml", "plugin.json")),
}


def fixture(tmp: Path) -> Path:
    root = make_repo(tmp)
    for path, content in (
        ("methodology/bootstrap/session-start.canonical.md", WRAPPER),
        ("methodology/workflows/using-coacus/SKILL.md", ENTRY + "\nThe document describes a dated example from 2026-01-01.\n"),
    ):
        target = root / path
        target.parent.mkdir(parents=True)
        target.write_text(content, encoding="utf-8")
    (root / MCP_SOURCE).parent.mkdir(parents=True)
    shutil.copyfile(ROOT / MCP_SOURCE, root / MCP_SOURCE)
    write_harness(root, "opencode", {
        "name": "opencode",
        "bootstrap": {
            "supported": True,
            "shape": "B",
            "outputs": [{"path": "harnesses/opencode/bootstrap/coacus.js", "format": "js"}],
        },
        "tool_mapping": {"run shell commands": "bash"},
    })
    return root


def files(root: Path) -> dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}


class TestIdempotency(unittest.TestCase):
    def generate(self, root: Path, sources: dict[str, bytes]) -> dict[str, bytes]:
        # Repository-wide language validation has a separate integration suite.
        with patch.object(coacus.language_validator, "validate", return_value=[]), redirect_stdout(io.StringIO()) as out:
            result = coacus.cmd_generate(root=root)
        self.assertEqual(result, 0, out.getvalue())
        current = files(root)
        for path, original in sources.items():
            self.assertEqual(current.get(path), original, path)
        # The provenance lock intentionally records authoring time.
        generated = {path: data for path, data in current.items()
                     if path not in sources and path != "sources.lock.json"}
        self.assertEqual(REQUIRED_OUTPUTS - generated.keys(), set(), "missing build outputs")
        return generated

    def test_generate_twice_and_in_two_clean_roots_produces_identical_output(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            first_root = fixture(Path(tmp) / "first")
            second_root = fixture(Path(tmp) / "second")
            first_sources = files(first_root)
            second_sources = files(second_root)
            self.assertEqual(first_sources, second_sources)
            first = self.generate(first_root, first_sources)
            self.assertEqual(first, self.generate(first_root, first_sources))
            second = self.generate(second_root, second_sources)
            self.assertEqual(first.keys(), second.keys())
            for path in sorted(first):
                with self.subTest(path=path):
                    self.assertEqual(first[path], second[path], f"{path} differs between clean roots")

    def test_generated_outputs_contain_no_build_timestamp(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = fixture(Path(tmp))
            generated = self.generate(root, files(root))
            self.assertIn(b"2026-01-01", generated["harnesses/opencode/bootstrap/coacus.js"])
            for path, data in generated.items():
                with self.subTest(path=path):
                    self.assertNotIn(b"generated_at", data)
                    self.assertNotIn(b"build_timestamp", data)


if __name__ == "__main__":
    unittest.main()
