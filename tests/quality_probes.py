"""Run a small fault-seeding campaign against the test suite."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from typing import ContextManager
from unittest.mock import patch

from engine import frontmatter, toon
from engine.generators import catalog
from scripts import coacus_bootstrap
from tests import test_bootstrap_entrypoints, test_idempotency, test_input_properties, test_toon


run_bootstrap_command = coacus_bootstrap._run


def without_bootstrap_dispatch(root: Path, argv: list[str]) -> int:
    if argv[1:2] == ["scripts/coacus_install.py"]:
        return 0
    return run_bootstrap_command(root, argv)


def write_unstable_catalog(root: Path) -> list[Path]:
    outputs = write_catalog(root)
    index = root / "catalog/INDEX.md"
    content = index.read_text(encoding="utf-8")
    index.write_text(content + f"\ngenerated_at: {root.parent.name}\n", encoding="utf-8")
    return outputs


def write_catalog_without_index(root: Path) -> list[Path]:
    outputs = write_catalog(root)
    index = root / "catalog/INDEX.md"
    index.unlink()
    return [path for path in outputs if path != index]


write_catalog = catalog.write


def check_mutation(
    name: str, mutation: ContextManager[object], case: type[unittest.TestCase],
    method: str, expected: str,
) -> bool:
    def run() -> unittest.TestResult:
        result = unittest.TestResult()
        case(method).run(result)
        return result

    def passed(result: unittest.TestResult) -> bool:
        return result.testsRun == 1 and result.wasSuccessful() and not result.skipped

    baseline = run()
    if not passed(baseline):
        print(f"{name}: INVALID BASELINE", file=sys.stderr)
        return False
    with mutation:
        mutated = run()
    restored = run()
    if not passed(restored):
        print(f"{name}: INVALID RESTORED CONTROL", file=sys.stderr)
        return False
    if mutated.errors or mutated.skipped:
        print(f"{name}: EXECUTION ERROR OR SKIP", file=sys.stderr)
        return False
    if not mutated.failures:
        print(f"{name}: SURVIVED")
        return False
    if not any(expected in traceback for _, traceback in mutated.failures):
        print(f"{name}: UNEXPECTED ASSERTION", file=sys.stderr)
        return False
    print(f"{name}: KILLED BY ASSERTION")
    return True


def main() -> int:
    cases = (
        ("bootstrap skips dispatch",
         patch.object(coacus_bootstrap, "_run", side_effect=without_bootstrap_dispatch),
         test_bootstrap_entrypoints.BootstrapTests,
         "test_fresh_environment_generates_then_installs_and_verifies_the_requested_harness",
         "scripts/coacus_install.py"),
        ("catalog Markdown varies by checkout",
         patch.object(catalog, "write", side_effect=write_unstable_catalog),
         test_idempotency.TestIdempotency,
         "test_generate_twice_and_in_two_clean_roots_produces_identical_output",
         "catalog/INDEX.md differs between clean roots"),
        ("catalog omits its Markdown index",
         patch.object(catalog, "write", side_effect=write_catalog_without_index),
         test_idempotency.TestIdempotency,
         "test_generate_twice_and_in_two_clean_roots_produces_identical_output",
         "missing build outputs"),
        ("TOON ignores duplicate fields",
         patch.object(toon, "_duplicates", return_value=[]),
         test_toon.TestToon, "test_repeated_required_or_optional_field_is_rejected", "duplicate field"),
        ("generated TOON cases ignore duplicate fields",
         patch.object(toon, "_duplicates", return_value=[]),
         test_input_properties.TestInputProperties,
         "test_toon_accepts_reordered_fields_and_rejects_duplicates", "duplicate field"),
        ("frontmatter drops inline metadata values",
         patch.object(frontmatter, "_inline_items", return_value=[]),
         test_input_properties.TestInputProperties,
         "test_frontmatter_preserves_metadata_across_ordering_and_line_endings", "'tags': []"),
    )
    outcomes = [check_mutation(*case) for case in cases]
    print(f"{sum(outcomes)}/{len(outcomes)} controlled faults detected")
    return 0 if all(outcomes) else 1


if __name__ == "__main__":
    raise SystemExit(main())
