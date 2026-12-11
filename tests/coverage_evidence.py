"""Build a coverage report and record which subprocess data could be read."""

from __future__ import annotations

import argparse
import ast
import json
import sqlite3
import sys
import tempfile
from pathlib import Path

from coverage import Coverage, CoverageData
from coverage.exceptions import CoverageException

from tests.support import ROOT


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Directory containing the coverage data and reports")
    parser.add_argument("--suite-status", type=int, help="Exit status from the instrumented test suite")
    args = parser.parse_args()
    directory = args.directory.resolve()
    inputs = sorted(directory.glob(".coverage.*"))
    if (base := directory / ".coverage").is_file():
        inputs.insert(0, base)
    excluded = []
    accepted = 0
    entry_path = ROOT / "scripts/coacus_session_start.py"
    entry_line = next(
        statement.body[0].lineno
        for statement in ast.parse(entry_path.read_text(encoding="utf-8")).body
        if isinstance(statement, ast.If) and ast.unparse(statement.test) == "__name__ == '__main__'"
    )

    with tempfile.TemporaryDirectory(prefix="coverage-report-") as scratch:
        merged = CoverageData(basename=str(Path(scratch) / "combined"))
        for path in inputs:
            try:
                shard = CoverageData(basename=str(path), read_only=True)
                shard.read()
                if not shard.measured_files():
                    reason = "empty data"
                elif not shard.has_arcs():
                    reason = "branch data unavailable"
                else:
                    merged.update(shard)
                    accepted += 1
                    continue
            except (CoverageException, OSError, sqlite3.Error):
                reason = "unreadable data"
            excluded.append({"file": path.name, "reason": reason})

        entry_measured = entry_line in (merged.lines(str(entry_path)) or [])
        status = "usable"
        if not entry_measured:
            status = "unavailable"
        elif excluded or args.suite_status:
            status = "partial"
        summary: dict[str, object] = {
            "status": status,
            "suite_exit_code": args.suite_status,
            "accepted_files": accepted,
            "excluded_files": excluded,
            "session_start_entry_measured": entry_measured,
        }
        if accepted:
            merged.write()
            report = Coverage(data_file=merged.data_filename())
            report.load()
            outfile = directory / "python.json"
            report.json_report(outfile=str(outfile))
            data = json.loads(outfile.read_text(encoding="utf-8"))
            fields = ("covered_lines", "num_statements", "covered_branches", "num_branches")
            summary["scope"] = {
                scope: {
                    field: sum(file["summary"][field] for path, file in data["files"].items()
                               if path.startswith(f"{scope}/"))
                    for field in fields
                }
                for scope in ("engine", "scripts", "verticals", "methodology", "knowledge")
            }
        rendered = json.dumps(summary, indent=2) + "\n"
        (directory / "coverage-evidence.json").write_text(rendered, encoding="utf-8")
        print(rendered, end="")
        if not entry_measured:
            print("The SessionStart script entry point was not measured.", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
