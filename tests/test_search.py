"""Unit tests for BM25+RRF search, catalog MCP search, retrieval benchmark, and eval calibration."""

from __future__ import annotations

import json
import runpy
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from engine import router
from engine.search import (
    BM25Index,
    english_minimal_stem,
    rrf_fuse,
    strip_accents,
    tokenize,
)
from scripts import coacus_bench_retrieval as bench
from scripts import coacus_eval
from scripts.coacus_catalog_mcp import MAX_RESULTS, Catalog

ROOT = Path(__file__).resolve().parents[1]
CATALOG_SCRIPT = ROOT / "scripts/coacus_catalog_mcp.py"


class TestSearchPrimitives(unittest.TestCase):
    def test_strip_accents_pt_br(self) -> None:
        self.assertEqual(strip_accents("latência pós-quântica"), "latencia pos-quantica")
        self.assertEqual(strip_accents("relatório português ação"), "relatorio portugues acao")

    def test_english_minimal_stem_rules_and_guards(self) -> None:
        self.assertEqual(english_minimal_stem("queries"), "query")
        self.assertEqual(english_minimal_stem("policies"), "policy")
        self.assertEqual(english_minimal_stem("dependencies"), "dependency")
        self.assertEqual(english_minimal_stem("agents"), "agent")
        self.assertEqual(english_minimal_stem("databases"), "database")
        # Safe guards
        self.assertEqual(english_minimal_stem("status"), "status")
        self.assertEqual(english_minimal_stem("css"), "css")
        self.assertEqual(english_minimal_stem("class"), "class")
        self.assertEqual(english_minimal_stem("us"), "us")
        self.assertEqual(english_minimal_stem("k8s"), "k8s")

    def test_tokenize_hyphen_fallback_and_stopwords(self) -> None:
        tokens = tokenize("foo-bar in the queries")
        self.assertIn("foo-bar", tokens)
        self.assertIn("foo", tokens)
        self.assertIn("bar", tokens)
        self.assertIn("query", tokens)
        self.assertNotIn("in", tokens)
        self.assertNotIn("the", tokens)

    def test_tokenize_pt_br_accents_and_slash(self) -> None:
        tokens = tokenize("criptografia pós-quântica em security/ai")
        self.assertIn("pos-quantica", tokens)
        self.assertIn("pos", tokens)
        self.assertIn("quantica", tokens)
        self.assertIn("security", tokens)
        self.assertIn("ai", tokens)
        self.assertNotIn("em", tokens)

    def test_bm25_idf_weighting_favors_rarer_terms(self) -> None:
        docs = [
            ("doc-common", tokenize("system service platform api")),
            ("doc-common-2", tokenize("system service cloud api")),
            ("doc-common-3", tokenize("system service network api")),
            ("doc-rare", tokenize("system kyber ml-kem cryptography")),
        ]
        index = BM25Index(docs)
        self.assertGreater(index.idf("kyber"), index.idf("system"))
        ranked = index.search(tokenize("system kyber"))
        self.assertEqual(ranked[0][0], "doc-rare")

    def test_bm25_field_weights(self) -> None:
        docs = [
            (
                "body-only",
                {"name": tokenize("general-helper"), "description": tokenize("postgres tuning")},
            ),
            (
                "name-match",
                {"name": tokenize("postgres-dba"), "description": tokenize("database tuning")},
            ),
        ]
        index = BM25Index(docs, field_weights={"name": 3.0, "description": 1.0})
        ranked = index.search(tokenize("postgres"))
        self.assertEqual(ranked[0][0], "name-match")

    def test_bm25_empty_query_returns_empty(self) -> None:
        index = BM25Index([("a", ["alpha"])])
        self.assertEqual(index.search([]), [])
        self.assertEqual(index.search(["unknown"]), [])

    def test_rrf_fuse_combines_rankings_and_deduplicates(self) -> None:
        r1 = ["a", "b", "a", "c"]
        r2 = ["b", "a", "d"]
        fused = rrf_fuse([r1, r2], k=60, weights=[2.0, 1.0])
        self.assertEqual(list(fused.keys())[0], "a")
        self.assertAlmostEqual(fused["a"], 2.0 / 61.0 + 1.0 / 62.0, places=9)
        self.assertAlmostEqual(fused["b"], 2.0 / 62.0 + 1.0 / 61.0, places=9)
        with self.assertRaises(ValueError):
            rrf_fuse([r1], k=-1)
        with self.assertRaises(ValueError):
            rrf_fuse([r1, r2], weights=[1.0])


class TestCatalogMcpSearch(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        (self.root / "catalog").mkdir()
        skills = [
            {
                "name": "db-postgresql",
                "kind": "skill",
                "category": "data/sql",
                "tags": ["vacuum", "mvcc", "explain"],
                "description": "PostgreSQL indexing, query latency tuning, and replication.",
                "source": "knowledge/skills/data/db-postgresql/SKILL.md",
                "payload": "corpus/db-postgresql.md",
            },
            {
                "name": "api-design",
                "kind": "skill",
                "category": "architecture/api",
                "tags": ["rest", "openapi"],
                "description": "REST API design and versioning guidelines.",
                "source": "knowledge/skills/architecture/api-design/SKILL.md",
                "payload": "corpus/api-design.md",
            },
            {
                "name": "security-crypto",
                "kind": "skill",
                "category": "security/crypto",
                "tags": ["pqc", "fips-203"],
                "description": "Post-quantum cryptography and key management.",
                "source": "knowledge/skills/security/security-crypto/SKILL.md",
                "payload": "corpus/security-crypto.md",
            },
        ]
        for idx in range(9):
            skills.append(
                {
                    "name": f"extra-skill-{idx}",
                    "kind": "skill",
                    "category": "misc",
                    "description": "Extra catalog item for limit verification.",
                    "source": f"knowledge/skills/misc/extra-{idx}/SKILL.md",
                    "payload": f"corpus/extra-{idx}.md",
                }
            )
        (self.root / "catalog/index.json").write_text(
            json.dumps({"schema": 1, "skills": skills, "agents": []}),
            encoding="utf-8",
        )
        self.catalog = Catalog(self.root)

    def test_max_results_is_ten(self) -> None:
        self.assertEqual(MAX_RESULTS, 10)
        results = self.catalog.search("extra", kind="skill", limit=10)
        self.assertEqual(len(results), 9)
        with self.assertRaises(ValueError):
            self.catalog.search("extra", kind="skill", limit=11)

    def test_bm25_tags_and_stemming_ranking(self) -> None:
        results = self.catalog.search("mvcc queries latency", kind="skill", limit=3)
        self.assertEqual(results[0]["name"], "db-postgresql")

    def test_standalone_fallback_without_engine_search(self) -> None:
        with patch.dict(sys.modules, {"engine.search": None, "engine.frontmatter": None}):
            standalone = runpy.run_path(str(CATALOG_SCRIPT))
        cat = standalone["Catalog"](self.root)
        res = cat.search("fips-203 cryptography", kind="skill", limit=3)
        self.assertEqual(res[0]["name"], "security-crypto")


class TestRetrievalBenchmark(unittest.TestCase):
    def test_ir_metrics_exact_values(self) -> None:
        qrels = {"a": 2, "b": 1, "c": 0}
        self.assertEqual(bench.hit_at_1(["a", "b"], qrels), 1.0)
        self.assertEqual(bench.hit_at_1(["c", "a"], qrels), 0.0)
        self.assertAlmostEqual(bench.ndcg_at_k(["a", "b"], qrels, k=5), 1.0, places=6)
        self.assertLess(bench.ndcg_at_k(["b", "a"], qrels, k=5), 1.0)
        self.assertAlmostEqual(bench.mrr_at_k(["c", "b", "a"], qrels, k=5), 0.5, places=6)
        self.assertGreater(bench.compute_snr(0.95, 0.1, 0.5), 1.5)

    def test_split_overlap_detection(self) -> None:
        queries = [
            {"id": "d1", "split": "dev", "query": "postgres query tuning"},
            {"id": "t1", "split": "test", "query": "tuning postgres queries"},
        ]
        self.assertEqual(bench.check_split_overlap(queries), ["d1 <-> t1"])

    def test_real_dataset_has_zero_split_overlap_and_passes_floors(self) -> None:
        report = bench.evaluate_corpus(ROOT)
        self.assertEqual(report["split_overlaps"], [])
        self.assertEqual(bench._check_floors(report), [])

    def test_paired_bootstrap_ci(self) -> None:
        base = [0.5, 0.5, 0.5, 0.5, 0.5]
        head = [1.0, 1.0, 1.0, 1.0, 1.0]
        res = bench.paired_bootstrap(base, head, iterations=500, seed=7)
        self.assertAlmostEqual(res["delta"], 0.5, places=6)
        self.assertAlmostEqual(res["ci_low"], 0.5, places=6)
        self.assertAlmostEqual(res["ci_high"], 0.5, places=6)
        with self.assertRaises(ValueError):
            bench.paired_bootstrap([0.5], [1.0, 1.0])


class TestEvalCalibrationAndPaired(unittest.TestCase):
    def _make_scenario_repo(self, tmp: Path, extra: dict) -> Path:
        root = tmp / "repo"
        (root / "harnesses/opencode").mkdir(parents=True)
        (root / "harnesses/opencode/harness.json").write_text(
            json.dumps({"name": "opencode"}), encoding="utf-8"
        )
        scenario = {
            "id": "cal-test",
            "title": "Calibration test",
            "harness": "opencode",
            "prompt": "Run checks.",
            "checks": [
                {"kind": "contains", "value": "VERIFIED"},
                {"kind": "not_contains", "value": "SKIPPED"},
            ],
            "rubric": ["Output includes VERIFIED."],
            "acceptance": "Includes VERIFIED without SKIPPED.",
            **extra,
        }
        scen_dir = root / "evals/scenarios/cal-test"
        scen_dir.mkdir(parents=True)
        (scen_dir / "scenario.json").write_text(json.dumps(scenario), encoding="utf-8")
        return root

    def test_golden_and_antipattern_transcript_pass(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = self._make_scenario_repo(
                Path(tmp),
                {
                    "golden_transcript": "All checks VERIFIED cleanly.",
                    "antipattern_transcript": "Tests were SKIPPED.",
                },
            )
            self.assertEqual(coacus_eval.validate_transcript_calibration(root), [])

    def test_golden_transcript_failure_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = self._make_scenario_repo(
                Path(tmp),
                {"golden_transcript": "Nothing verified here."},
            )
            errors = coacus_eval.validate_transcript_calibration(root)
            self.assertTrue(any("golden_transcript failed" in e for e in errors))

    def test_antipattern_transcript_passing_any_check_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = self._make_scenario_repo(
                Path(tmp),
                {"antipattern_transcript": "Neither marker appears here."},
            )
            errors = coacus_eval.validate_transcript_calibration(root)
            self.assertTrue(any("antipattern_transcript unexpectedly passed" in e for e in errors))

    def test_summarize_paired_metrics_and_diagnostics(self) -> None:
        records = [
            {
                "scenario": "s1",
                "unguided_passed": True,
                "guided_passed": False,
                "tool_activated": False,
                "skill_used": False,
            },
            {
                "scenario": "s2",
                "unguided_passed": True,
                "guided_passed": False,
                "tool_activated": False,
                "skill_used": False,
            },
        ]
        summary = coacus_eval.summarize_paired(records)
        self.assertEqual(summary["unguidedPassRate"], 1.0)
        self.assertEqual(summary["guidedPassRate"], 0.0)
        self.assertEqual(summary["netDelta"], -1.0)
        self.assertEqual(summary["toolActivationRate"], 0.0)
        self.assertEqual(summary["skillUsageRate"], 0.0)
        for flag in (
            "HIGH_UNGUIDED_PASS_RATE",
            "MISSING_GUIDANCE_TOOL",
            "MISSING_EXPECTED_GUIDE",
            "LOW_GUIDED_PASS_RATE",
        ):
            self.assertIn(flag, summary["diagnostics"])

        healthy = coacus_eval.summarize_paired(
            [
                {
                    "scenario": "s1",
                    "unguided_passed": False,
                    "guided_passed": True,
                    "tool_activated": True,
                    "skill_used": True,
                }
            ]
        )
        self.assertEqual(healthy["netDelta"], 1.0)
        self.assertEqual(healthy["diagnostics"], [])


class TestSecurityHardeningBenchAndRouter(unittest.TestCase):
    def test_bench_retrieval_rejects_option_like_and_control_git_refs(self) -> None:
        for bad_ref in ("", "--upload-pack=id", "-n", "HEAD\n--evil"):
            with self.subTest(ref=bad_ref):
                with self.assertRaises(ValueError):
                    bench._eval_in_worktree(ROOT, bad_ref, ROOT)

    def test_router_rerank_fails_open_on_unbalanced_quotes_or_empty_command(self) -> None:
        cands = [
            router.Candidate(name="a", category="cat", score=2.0, matched=["x"], description="first candidate description"),
            router.Candidate(name="b", category="cat", score=1.0, matched=["y"], description="second candidate description"),
        ]
        self.assertEqual(router.rerank(cands, "test prompt", "   "), cands)
        self.assertEqual(router.rerank(cands, "test prompt", 'python3 "unclosed'), cands)


if __name__ == "__main__":
    unittest.main()
