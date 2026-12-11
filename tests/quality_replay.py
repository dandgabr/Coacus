"""Replay the stateful test sample in a chosen order."""

from __future__ import annotations

import argparse
import json
import random
import unittest


MODULES = (
    "tests.test_bootstrap_entrypoints",
    "tests.test_idempotency",
    "tests.test_toon",
    "tests.test_install_retire_remove",
    "tests.test_governor",
    "tests.test_input_properties",
    "tests.test_pencil_sync",
    "tests.test_vertical",
)


def cases(suite: unittest.TestSuite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from cases(item)
        else:
            yield item


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("seeds", nargs="+", type=int)
    args = parser.parse_args()
    successful = True
    for seed in args.seeds:
        order = list(cases(unittest.defaultTestLoader.loadTestsFromNames(MODULES)))
        random.Random(seed).shuffle(order)
        print(json.dumps({"seed": seed, "order": [test.id() for test in order]}), flush=True)
        result = unittest.TextTestRunner(verbosity=1).run(unittest.TestSuite(order))
        successful = result.wasSuccessful() and not result.skipped and successful
    return 0 if successful else 1


if __name__ == "__main__":
    raise SystemExit(main())
