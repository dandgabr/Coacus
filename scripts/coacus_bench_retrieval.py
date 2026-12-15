#!/usr/bin/env python3
"""Offline retrieval benchmark for Coacus router and catalog search.

Evaluates bilingual (EN + PT-BR) agent routing and skill catalog retrieval
against ``evals/retrieval/{queries,qrels,oos}.jsonl`` using pure Python stdlib.

Metrics:
  - Hit@1: fraction of queries with a relevant (rel >= 1) top-1 result
  - Leaf nDCG@5: normalized discounted cumulative gain over graded qrels (0..2)
  - MRR@5: mean reciprocal rank of first relevant result in top 5
  - OOS Admit Rate: fraction of out-of-scope queries that return >= 1 candidate
  - TokenTax: mean estimated snippet tokens returned in top-5 / 500-token budget
  - SNR: Leaf nDCG@5 / max(1e-6, OOS Admit Rate + 0.1 * TokenTax)

Modes:
  python3 scripts/coacus_bench_retrieval.py
  python3 scripts/coacus_bench_retrieval.py --check
  python3 scripts/coacus_bench_retrieval.py --base HEAD~1 --head HEAD
"""

from __future__ import annotations

import argparse
import json
import math
import random
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine import router  # noqa: E402
from engine.search import tokenize  # noqa: E402
from scripts.coacus_catalog_mcp import Catalog  # noqa: E402

DATASET_DIR = Path("evals/retrieval")
TOKEN_TAX_BUDGET = 500.0
BOOTSTRAP_ITERATIONS = 2000

DEFAULT_FLOORS = {
    "hit_at_1": 0.80,
    "leaf_ndcg_at_5": 0.80,
    "mrr_at_5": 0.85,
    "max_oos_admit_rate": 0.15,
    "min_snr": 1.5,
}


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    """Load newline-delimited JSON objects from ``path``."""
    rows: list[dict[str, Any]] = []
    for lineno, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"{path}:{lineno}: invalid JSON ({exc})") from exc
        if not isinstance(obj, dict):
            raise ValueError(f"{path}:{lineno}: expected JSON object")
        rows.append(obj)
    return rows


def check_split_overlap(queries: list[dict[str, Any]]) -> list[str]:
    """Return any stemmed token-bag overlaps between ``dev`` and ``test`` splits."""
    dev_bags: dict[frozenset[str], str] = {}
    overlaps: list[str] = []
    for row in queries:
        if row.get("split") == "dev":
            bag = frozenset(tokenize(str(row.get("query", "")), stem=True, drop_stopwords=True))
            if bag:
                dev_bags[bag] = str(row.get("id", ""))
    for row in queries:
        if row.get("split") == "test":
            bag = frozenset(tokenize(str(row.get("query", "")), stem=True, drop_stopwords=True))
            if bag in dev_bags:
                overlaps.append(f"{dev_bags[bag]} <-> {row.get('id', '')}")
    return overlaps


def dcg_at_k(relevances: list[int], k: int = 5) -> float:
    """Compute Discounted Cumulative Gain at ``k``."""
    total = 0.0
    for idx, rel in enumerate(relevances[:k], start=1):
        if rel > 0:
            total += (2**rel - 1) / math.log2(idx + 1)
    return total


def ndcg_at_k(ranked_doc_ids: list[str], qrels: dict[str, int], k: int = 5) -> float:
    """Compute Leaf nDCG@k for one query against graded qrels."""
    ideal_rels = sorted((r for r in qrels.values() if r > 0), reverse=True)
    idcg = dcg_at_k(ideal_rels, k=k)
    if idcg <= 0.0:
        return 0.0
    seen: set[str] = set()
    rels: list[int] = []
    for doc_id in ranked_doc_ids[:k]:
        if doc_id in seen:
            rels.append(0)
            continue
        seen.add(doc_id)
        rels.append(max(0, int(qrels.get(doc_id, 0))))
    return dcg_at_k(rels, k=k) / idcg


def mrr_at_k(ranked_doc_ids: list[str], qrels: dict[str, int], k: int = 5) -> float:
    """Compute Reciprocal Rank at ``k`` (first doc with relevance >= 1)."""
    for idx, doc_id in enumerate(ranked_doc_ids[:k], start=1):
        if qrels.get(doc_id, 0) >= 1:
            return 1.0 / idx
    return 0.0


def hit_at_1(ranked_doc_ids: list[str], qrels: dict[str, int]) -> float:
    """Return 1.0 if top-1 result has relevance >= 1, else 0.0."""
    if not ranked_doc_ids:
        return 0.0
    return 1.0 if qrels.get(ranked_doc_ids[0], 0) >= 1 else 0.0


def estimate_tokens(texts: list[str]) -> float:
    """Estimate token footprint of returned candidate snippets (~4 chars/token)."""
    return sum(len(t) for t in texts) / 4.0


def compute_snr(leaf_ndcg5: float, oos_admit_rate: float, token_tax: float) -> float:
    """Compute Signal-to-Noise Ratio combining Leaf nDCG@5, OOS admit, and TokenTax."""
    noise = max(1e-6, oos_admit_rate + 0.1 * token_tax)
    return leaf_ndcg5 / noise


def paired_bootstrap(
    base_scores: list[float],
    head_scores: list[float],
    *,
    iterations: int = BOOTSTRAP_ITERATIONS,
    seed: int = 42,
) -> dict[str, float]:
    """Paired bootstrap mean delta and 95% confidence interval."""
    if len(base_scores) != len(head_scores):
        raise ValueError("base_scores and head_scores must have identical lengths")
    n = len(base_scores)
    if n == 0:
        return {"delta": 0.0, "ci_low": 0.0, "ci_high": 0.0}
    deltas = [h - b for b, h in zip(base_scores, head_scores)]
    observed = sum(deltas) / n
    rng = random.Random(seed)
    samples: list[float] = []
    for _ in range(iterations):
        total = 0.0
        for _ in range(n):
            total += deltas[rng.randrange(n)]
        samples.append(total / n)
    samples.sort()
    low_idx = max(0, int(0.025 * iterations))
    high_idx = min(iterations - 1, int(0.975 * iterations))
    return {
        "delta": round(observed, 6),
        "ci_low": round(samples[low_idx], 6),
        "ci_high": round(samples[high_idx], 6),
    }


def evaluate_corpus(
    root: Path,
    dataset_root: Path | None = None,
    *,
    split: str | None = None,
) -> dict[str, Any]:
    """Run the offline retrieval benchmark against ``root``."""
    data_dir = (dataset_root or root) / DATASET_DIR
    queries = load_jsonl(data_dir / "queries.jsonl")
    qrel_rows = load_jsonl(data_dir / "qrels.jsonl")
    oos_rows = load_jsonl(data_dir / "oos.jsonl")

    overlaps = check_split_overlap(queries)
    if split:
        queries = [q for q in queries if q.get("split") == split]

    qrels_by_q: dict[str, dict[str, int]] = {}
    for row in qrel_rows:
        qid = str(row["query_id"])
        qrels_by_q.setdefault(qid, {})[str(row["doc_id"])] = int(row["relevance"])

    catalog = Catalog(root)
    per_query: list[dict[str, Any]] = []
    for row in queries:
        qid = str(row["id"])
        target = str(row.get("target", "agent"))
        query = str(row["query"])
        qrels = qrels_by_q.get(qid, {})
        if target == "skill":
            results = catalog.search(query, kind="skill", limit=5)
            ranked_ids = [str(item["name"]) for item in results]
            snippets = [f"{item['name']} {item['category']} {item['description']}" for item in results]
        else:
            candidates = router.rank(root, query, limit=5)
            ranked_ids = [c.name for c in candidates]
            snippets = [f"{c.name} {c.category} {c.description}" for c in candidates]

        h1 = hit_at_1(ranked_ids, qrels)
        ndcg = ndcg_at_k(ranked_ids, qrels, k=5)
        mrr = mrr_at_k(ranked_ids, qrels, k=5)
        est_tokens = estimate_tokens(snippets)
        per_query.append(
            {
                "id": qid,
                "split": row.get("split", ""),
                "lang": row.get("lang", ""),
                "target": target,
                "hit_at_1": h1,
                "leaf_ndcg_at_5": ndcg,
                "mrr_at_5": mrr,
                "tokens": est_tokens,
                "top5": ranked_ids,
            }
        )

    oos_admitted = 0
    oos_details: list[dict[str, Any]] = []
    for row in oos_rows:
        candidates = router.rank(root, str(row["query"]), limit=5)
        admitted = len(candidates) > 0
        if admitted:
            oos_admitted += 1
        oos_details.append(
            {
                "id": str(row["id"]),
                "scope": str(row.get("scope", "")),
                "admitted": admitted,
                "top1": candidates[0].name if candidates else None,
            }
        )

    count = len(per_query) or 1
    mean_h1 = sum(r["hit_at_1"] for r in per_query) / count
    mean_ndcg = sum(r["leaf_ndcg_at_5"] for r in per_query) / count
    mean_mrr = sum(r["mrr_at_5"] for r in per_query) / count
    mean_tokens = sum(r["tokens"] for r in per_query) / count
    token_tax = mean_tokens / TOKEN_TAX_BUDGET
    oos_rate = oos_admitted / (len(oos_rows) or 1)
    snr = compute_snr(mean_ndcg, oos_rate, token_tax)

    return {
        "queries": len(per_query),
        "oos_queries": len(oos_rows),
        "split_overlaps": overlaps,
        "metrics": {
            "hit_at_1": round(mean_h1, 4),
            "leaf_ndcg_at_5": round(mean_ndcg, 4),
            "mrr_at_5": round(mean_mrr, 4),
            "oos_admit_rate": round(oos_rate, 4),
            "avg_tokens": round(mean_tokens, 2),
            "token_tax": round(token_tax, 4),
            "snr": round(snr, 4),
        },
        "per_query": per_query,
        "oos": oos_details,
    }


def _eval_in_worktree(repo_root: Path, ref: str, dataset_root: Path) -> dict[str, Any]:
    """Checkout ``ref`` into a temporary git worktree and evaluate it in a subprocess."""
    if not isinstance(ref, str) or not ref or ref.startswith("-") or any(ord(c) < 32 for c in ref):
        raise ValueError(f"invalid git ref: {ref!r}")
    rev = subprocess.run(
        [
            "git",
            "-C",
            str(repo_root),
            "rev-parse",
            "--verify",
            "--end-of-options",
            f"{ref}^{{commit}}",
        ],
        check=True,
        capture_output=True,
        text=True,
        timeout=30,
    )
    commit_sha = rev.stdout.strip()
    if not re.fullmatch(r"[0-9a-f]{40,64}", commit_sha):
        raise ValueError(f"unexpected commit hash for ref {ref!r}: {commit_sha!r}")

    with tempfile.TemporaryDirectory(prefix="coacus-bench-") as tmp:
        wt_dir = Path(tmp) / "wt"
        subprocess.run(
            ["git", "-C", str(repo_root), "worktree", "add", "--detach", str(wt_dir), commit_sha],
            check=True,
            capture_output=True,
            text=True,
            timeout=30,
        )
        try:
            runner = (
                "import json, sys; from pathlib import Path; "
                f"sys.path.insert(0, {str(wt_dir)!r}); "
                f"sys.path.append({str(repo_root)!r}); "
                "from scripts.coacus_bench_retrieval import evaluate_corpus; "
                f"print(json.dumps(evaluate_corpus(Path({str(wt_dir)!r}), Path({str(dataset_root)!r}))))"
            )
            proc = subprocess.run(
                [sys.executable, "-c", runner],
                check=True,
                capture_output=True,
                text=True,
                timeout=120,
            )
            return json.loads(proc.stdout)
        finally:
            subprocess.run(
                ["git", "-C", str(repo_root), "worktree", "remove", "--force", str(wt_dir)],
                check=False,
                capture_output=True,
                text=True,
                timeout=30,
            )


def _check_floors(report: dict[str, Any]) -> list[str]:
    failures: list[str] = []
    if report["split_overlaps"]:
        failures.append(f"dev/test stemmed token-bag overlap: {', '.join(report['split_overlaps'])}")
    m = report["metrics"]
    if m["hit_at_1"] < DEFAULT_FLOORS["hit_at_1"]:
        failures.append(f"Hit@1 {m['hit_at_1']:.4f} < {DEFAULT_FLOORS['hit_at_1']:.2f}")
    if m["leaf_ndcg_at_5"] < DEFAULT_FLOORS["leaf_ndcg_at_5"]:
        failures.append(
            f"Leaf nDCG@5 {m['leaf_ndcg_at_5']:.4f} < {DEFAULT_FLOORS['leaf_ndcg_at_5']:.2f}"
        )
    if m["mrr_at_5"] < DEFAULT_FLOORS["mrr_at_5"]:
        failures.append(f"MRR@5 {m['mrr_at_5']:.4f} < {DEFAULT_FLOORS['mrr_at_5']:.2f}")
    if m["oos_admit_rate"] > DEFAULT_FLOORS["max_oos_admit_rate"]:
        failures.append(
            f"OOS Admit Rate {m['oos_admit_rate']:.4f} > {DEFAULT_FLOORS['max_oos_admit_rate']:.2f}"
        )
    if m["snr"] < DEFAULT_FLOORS["min_snr"]:
        failures.append(f"SNR {m['snr']:.4f} < {DEFAULT_FLOORS['min_snr']:.2f}")
    return failures


def main(argv: list[str] | None = None) -> int:
    """Parse CLI arguments and run the offline retrieval benchmark."""
    parser = argparse.ArgumentParser(description="Coacus offline retrieval benchmark")
    parser.add_argument("--split", choices=["dev", "test"], default=None)
    parser.add_argument("--check", action="store_true", help="Enforce CI metric floors")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output")
    parser.add_argument("--base", default=None, help="Base git ref for paired bootstrap")
    parser.add_argument("--head", default=None, help="Head git ref for paired bootstrap")
    parser.add_argument(
        "--iterations",
        type=int,
        default=BOOTSTRAP_ITERATIONS,
        help="Bootstrap iterations (default: 2000)",
    )
    args = parser.parse_args(argv)

    if bool(args.base) != bool(args.head):
        parser.error("--base and --head must be provided together")

    if args.base and args.head:
        base_rep = _eval_in_worktree(ROOT, args.base, ROOT)
        head_rep = _eval_in_worktree(ROOT, args.head, ROOT)
        comparison = {}
        for metric in ("hit_at_1", "leaf_ndcg_at_5", "mrr_at_5"):
            base_vals = [q[metric] for q in base_rep["per_query"]]
            head_vals = [q[metric] for q in head_rep["per_query"]]
            comparison[metric] = paired_bootstrap(
                base_vals, head_vals, iterations=args.iterations
            )
        payload = {
            "base": args.base,
            "head": args.head,
            "base_metrics": base_rep["metrics"],
            "head_metrics": head_rep["metrics"],
            "paired_bootstrap_95ci": comparison,
        }
        print(json.dumps(payload, indent=2))
        return 0

    report = evaluate_corpus(ROOT, split=args.split)
    failures = _check_floors(report) if args.check else []

    if args.as_json:
        out = {
            "queries": report["queries"],
            "oos_queries": report["oos_queries"],
            "split_overlaps": report["split_overlaps"],
            "metrics": report["metrics"],
            "check_failures": failures,
        }
        print(json.dumps(out, indent=2))
    else:
        m = report["metrics"]
        print(
            f"Coacus Retrieval Benchmark ({report['queries']} queries, {report['oos_queries']} OOS)\n"
            f"  Hit@1:          {m['hit_at_1']:.4f}\n"
            f"  Leaf nDCG@5:    {m['leaf_ndcg_at_5']:.4f}\n"
            f"  MRR@5:          {m['mrr_at_5']:.4f}\n"
            f"  OOS Admit Rate: {m['oos_admit_rate']:.4f}\n"
            f"  TokenTax:       {m['token_tax']:.4f} (avg {m['avg_tokens']:.1f} tokens/query)\n"
            f"  SNR:            {m['snr']:.4f}"
        )
        if failures:
            print("CI floor failures:")
            for item in failures:
                print(f"  [failed] {item}")

    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
