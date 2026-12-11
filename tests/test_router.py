"""Tests for the deterministic agent router (routing)."""

from __future__ import annotations

import json
import shlex
import sys
import tempfile
import unittest
from pathlib import Path

from engine import router

from tests.support import make_repo


def _repo_with_index(tmp: Path) -> Path:
    """A tiny repo whose routing index has two distinguishable agents."""
    root = make_repo(tmp)
    entries = [
        {
            "name": "sample-agent",
            "category": "roles",
            "description": "Samples things.",
            "skills": [],
            "triggers": ["sample", "amostra", "exemplo"],
        },
        {
            "name": "database-agent",
            "category": "data",
            "description": "Handles databases.",
            "skills": [],
            "triggers": ["banco", "database", "sql"],
        },
    ]
    (root / ".agents").mkdir(exist_ok=True)
    (root / ".agents/routing.json").write_text(
        json.dumps({"schema": 1, "entries": entries}), encoding="utf-8"
    )
    return root


class TestRouterRank(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = _repo_with_index(Path(self._tmp.name))

    def test_trigger_match_wins(self) -> None:
        ranked = router.rank(self.root, "preciso de um exemplo")
        self.assertTrue(ranked)
        self.assertEqual(ranked[0].name, "sample-agent")
        self.assertIn("exemplo", ranked[0].matched)

    def test_prompt_with_only_stopwords_returns_nothing(self) -> None:
        self.assertEqual(router.rank(self.root, "the a of to de da"), [])

    def test_below_threshold_is_dropped(self) -> None:
        self.assertEqual(router.rank(self.root, "banco", min_score=99.0), [])

    def test_limit_truncates(self) -> None:
        ranked = router.rank(self.root, "sample database", limit=1)
        self.assertEqual([candidate.name for candidate in ranked], ["database-agent"])

    def test_ranking_is_deterministic(self) -> None:
        ranked = router.rank(self.root, "amostra banco", limit=-1)
        self.assertEqual(
            [(candidate.name, candidate.score) for candidate in ranked],
            [("database-agent", 5.0), ("sample-agent", 5.0)],
        )

    def test_missing_and_malformed_index_return_no_candidates(self) -> None:
        path = self.root / router.ROUTING_PATH
        path.unlink()
        self.assertEqual(router.rank(self.root, "database"), [])
        for text in ("{", "[]", '{"entries": [null]}'):
            with self.subTest(text=text):
                path.write_text(text, encoding="utf-8")
                self.assertEqual(router.rank(self.root, "database"), [])

    def test_skill_name_can_match_and_blank_trigger_has_no_weight(self) -> None:
        path = self.root / router.ROUTING_PATH
        data = json.loads(path.read_text(encoding="utf-8"))
        data["entries"][0]["skills"] = ["knowledge/skills/report-layout/SKILL.md"]
        data["entries"][0]["triggers"].append(" ")
        path.write_text(json.dumps(data), encoding="utf-8")
        ranked = router.rank(self.root, "layout")
        self.assertEqual(
            [(candidate.name, candidate.score, candidate.matched) for candidate in ranked],
            [("sample-agent", 1.0, ["layout"])],
        )


class TestRouterResolve(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = _repo_with_index(Path(self._tmp.name))

    def test_exact_name_resolves(self) -> None:
        matched, errors = router.resolve(self.root, ["sample-agent"])
        self.assertEqual(errors, [])
        self.assertEqual(matched[0]["name"], "sample-agent")

    def test_alias_resolves(self) -> None:
        matched, errors = router.resolve(self.root, ["banco"])
        self.assertEqual(errors, [])
        self.assertEqual(matched[0]["name"], "database-agent")

    def test_unknown_name_suggests(self) -> None:
        matched, errors = router.resolve(self.root, ["sample-agentt"])
        self.assertEqual(matched, [])
        self.assertTrue(errors)
        self.assertIn("did you mean", errors[0])

    def test_blank_selection_is_ignored_and_unrelated_name_has_no_hint(self) -> None:
        matched, errors = router.resolve(self.root, [" ", "xylophonic"])
        self.assertEqual(matched, [])
        self.assertEqual(errors, ["unknown agent 'xylophonic'"])

    def test_list_filters_category_and_description(self) -> None:
        self.assertEqual(
            [entry["name"] for entry in router.list_agents(self.root)],
            ["sample-agent", "database-agent"],
        )
        entries = router.list_agents(self.root, category="data", grep="DATABASES")
        self.assertEqual([entry["name"] for entry in entries], ["database-agent"])
        self.assertEqual(router.list_agents(self.root, category="data", grep="sample"), [])


class TestRouterRerank(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = _repo_with_index(Path(self._tmp.name))

    def test_reranker_reorders(self) -> None:
        candidates = router.rank(self.root, "sample database")
        self.assertGreaterEqual(len(candidates), 2)
        # A command that prints the reverse order.
        reordered = router.rerank(
            candidates,
            "sample database",
            f"{shlex.quote(sys.executable)} -c \"import json,sys; d=json.load(sys.stdin); "
            "[print(c['name']) for c in reversed(d['candidates'])]\"",
        )
        self.assertEqual(reordered[0].name, candidates[-1].name)

    def test_missing_reranker_fails_open(self) -> None:
        candidates = router.rank(self.root, "sample database")
        same = router.rerank(candidates, "sample database", "definitely-not-a-command-xyz")
        self.assertEqual([c.name for c in same], [c.name for c in candidates])

    def test_failed_and_empty_rerankers_keep_scores_and_order(self) -> None:
        candidates = router.rank(self.root, "sample database")
        self.assertEqual([c.name for c in candidates], ["database-agent", "sample-agent"])
        for code in ("raise SystemExit(1)", "print(' ')"):
            with self.subTest(code=code):
                command = shlex.join([sys.executable, "-c", code])
                self.assertEqual(router.rerank(candidates, "sample database", command), candidates)

    def test_partial_reranking_ignores_unknown_names_and_keeps_other_candidates(self) -> None:
        candidates = router.rank(self.root, "sample database")
        command = shlex.join([sys.executable, "-c", "print('unknown\\nsample-agent')"])
        ordered = router.rerank(candidates, "sample database", command)
        self.assertEqual([c.name for c in ordered], ["sample-agent", "database-agent"])


if __name__ == "__main__":
    unittest.main()
