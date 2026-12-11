"""Run a bounded mutation pilot in a disposable checkout."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from time import monotonic

from tests.support import ROOT


SOURCES = {"catalog": "engine/generators/catalog.py", "toon": "engine/toon.py"}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pilot", choices=SOURCES)
    parser.add_argument("report", type=Path, help="JSON report path")
    args = parser.parse_args()
    target = args.report.resolve()
    paths = ("engine", "scripts", "tests", "verticals", "knowledge/mcps")
    source = Path(SOURCES[args.pilot])
    original = (ROOT / source).read_bytes()
    environment = dict(os.environ, PATH=os.pathsep.join((str(Path(sys.executable).parent), os.defpath)))
    started_at = monotonic()
    with tempfile.TemporaryDirectory(prefix=f"coacus-{args.pilot}-mutation-") as tmp:
        scratch = Path(tmp)
        for directory in paths:
            shutil.copytree(ROOT / directory, scratch / directory, ignore=shutil.ignore_patterns("__pycache__"))

        def run(*args: str, capture: bool = False) -> str:
            result = subprocess.run(
                args, cwd=scratch, env=environment, check=True,
                text=True, capture_output=capture, timeout=150,
            )
            return result.stdout

        config = f"tests/{args.pilot}-mutation.toml"
        session = "session.sqlite"
        run("cosmic-ray", "init", config, session)
        run("cr-filter-operators", session, config)
        pending = [json.loads(line) for line in run("cosmic-ray", "dump", session, capture=True).splitlines()]
        selected = sum(outcome is None for _, outcome in pending)
        if not 1 <= selected <= 50:
            raise RuntimeError(f"Expected 1 to 50 selected mutants, got {selected}")
        run("cosmic-ray", "baseline", config)
        run("cosmic-ray", "exec", config, session)
        results = [json.loads(line) for line in run("cosmic-ray", "dump", session, capture=True).splitlines()]
        if (scratch / source).read_bytes() != original or (ROOT / source).read_bytes() != original:
            raise RuntimeError(f"{source} differs from its baseline")

    counts = Counter(
        "pending" if outcome is None else outcome["test_outcome"] or outcome["worker_outcome"]
        for _, outcome in results
    )
    report = {
        "source": source.as_posix(), "elapsed_seconds": round(monotonic() - started_at, 3),
        "selected": selected, "outcomes": dict(counts),
        "survivors": [job["mutations"] for job, outcome in results
                      if outcome and outcome["test_outcome"] == "survived"],
    }
    target.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in report.items() if key != "survivors"}))
    return 0 if counts["killed"] + counts["survived"] == selected else 1


if __name__ == "__main__":
    raise SystemExit(main())
