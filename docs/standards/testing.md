# Testing

**Status:** normative
**Scope:** `tests/` and `evals/`, and every contribution that changes behavior.

## Rule

Testing has TWO layers. Deterministic infrastructure and LLM behavior are different
problems; mixing them produces flaky CI or untested behavior. They MUST NOT be
merged.

### Layer 1 — deterministic infrastructure (`tests/`)

- Linux is the tested platform for Coacus. CI and release verification run on
  Linux. Installer and evaluator tests exercise common Python contracts.
  Host adapters cover vendor locations, command-string quoting, process-tree
  containment and file locking. Native behavior is evidence from the host
  where that adapter ran.
- Stdlib `unittest`; the repository-wide language integration tests require the
  pinned `lingua-language-detector==2.2.0` and `wordfreq==3.1.1` packages on
  Python 3.12+.
- Runs on every commit as a BLOCKING gate.
- Covers schemas, generators, idempotency, deduplication, the governor, the TOON
  validator, the installer and the vertical dispatcher.
- CI verifies a focused hook and parser subset on Python 3.10 and the full
  suite with the language gate on Python 3.14.

```bash
python3 -m unittest discover -s tests
node --test tests/test_brainstorm_helper.js
```

### Test quality evidence

The [test contract matrix](../reference/test-contracts.md) maps critical behavior
to observable assertions. The scheduled and manual `Test quality` workflow
reports Python statement and branch coverage, JavaScript helper coverage,
controlled fault detection, filtered catalog and TOON mutations, and generated inputs.
These reports support review of the deterministic gate. The required JavaScript
test checks full line, branch and function coverage for the brainstorming helper.

Run the local pilots on Linux:

```bash
timeout 60 python3 -m tests.quality_probes
timeout 60 python3 -m unittest -v tests.test_input_properties
timeout 60 python3 -m tests.quality_replay 7 42 20261211
```

The fault probes run a passing control, a changed fixture and a restored
control. A surviving fault, skipped case or execution error is reported
separately from a failed assertion. Generated cases include the seed and
synthetic input in their subtest failure output. Save a minimal failing input
as a regression when correcting the behavior.

The advisory pilots also run on Python 3.12 with
[Cosmic Ray](https://pypi.org/project/cosmic-ray/8.9.0/) and
[Atheris](https://pypi.org/project/atheris/3.1.0/). Install the versions
in the workflow in an isolated environment. Each mutation campaign stages a
disposable copy and reports survivors and tool errors separately.

```bash
python -m tests.quality_mutation catalog /tmp/coacus-catalog-mutations.json
python -m tests.quality_mutation toon /tmp/coacus-toon-mutations.json
```
For the isolated frontmatter pilot, run
`python -m tests.quality_fuzz -runs=2000 -seed=20261211 -max_len=64`
from the repository root. Pass an artifact prefix in a temporary directory
to preserve a minimized synthetic input without adding files to the checkout.

For Python coverage, install the development dependencies from the
`Test quality` workflow in an isolated environment. Run the full suite
with `tests/coverage.ini` and collect the report from a fresh directory:

```bash
evidence_dir=$(mktemp -d)
export COVERAGE_RCFILE="$PWD/tests/coverage.ini"
export COVERAGE_FILE="$evidence_dir/.coverage"
suite_status=0
python -m coverage run -m unittest discover -s tests || suite_status=$?
python -m tests.coverage_evidence "$evidence_dir" --suite-status "$suite_status"
```

The report records separate totals for `engine/`, `scripts/`, `verticals/`,
`methodology/`, and `knowledge/`, including Python scripts in directories
without package initializers. It marks evidence partial when the suite fails or data files are
unusable, lists those files and checks that the
SessionStart script entry point was measured. Check staged copies separately
when a harness runs files outside those source roots. The JavaScript report
measures the helper as a separate source file.

The `Test quality` workflow runs `python -m unittest tests.vertical_native_checks`
after installing its pinned document dependencies. It adds those results to the
Python coverage report. The routine discovery suite exercises the conversion
contracts without those optional libraries.

On a Linux host with Antigravity, run `python -m tests.host_checks` to validate
a temporary plugin with the native CLI. The deterministic suite covers staged
catalog retrieval with the Python process.

### Layer 2 — behavior evaluation (`evals/`)

Behaviour evaluation has two tiers:

- **static** — the scenario-schema validator (`engine/validators/evals.py`).
  Deterministic, no LLM, part of `validate`, BLOCKING.
- **live** — real agent sessions driven by `scripts/coacus_eval.py`, with a fixed
  rubric and a pluggable or agent judge. ADVISORY: local/manual only, NEVER blocks
  CI, because it needs an installed harness CLI and credentials.

Scenarios live at `evals/scenarios/<id>/scenario.json`. The static schema checks
`id`, `title`, `harness`, `prompt`, `checks`, `rubric` and `acceptance`, requires
a known target harness, checks that every check is well-formed, and rejects any
scenario string carrying a secret or an absolute path.

### Behavioral depth

How deeply a test exercises a behavior is a property of the test, not of its
location: a test's path or suite name does not establish its behavioral depth. The
vocabulary — module, composition, boundary, connector-boundary, acceptance,
conformance, evaluation — names the depth a test aims at, so a shallow test is
never mistaken for an end-to-end one.

## Rationale

Structural regressions — schemas, generators, idempotency, dedup — are caught
deterministically. Behavioral quality is tracked without destabilizing the gate.
A live eval that needs credentials must never be able to fail a pull request for
infrastructure reasons.

## Enforcement

- `.github/workflows/ci.yml` runs `python3 -m unittest discover -s tests` as a
  blocking step after installing the required language detector.
- `engine/validators/evals.py` runs inside `python3 scripts/coacus.py validate`
  and rejects malformed scenarios; the D12 scan reuses
  `engine/validators/hygiene.py` patterns.
- `.github/workflows/evals.yml` runs `python3 scripts/coacus_eval.py validate` on
  a schedule and on manual dispatch, so scenario drift is caught outside PRs.
- `tests/test_evals.py` covers the scenario schema contract.
