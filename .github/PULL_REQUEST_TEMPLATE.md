<!-- Review CONTRIBUTING.md before opening this pull request. -->

## Summary

<!-- State what changed and why in 1–3 sentences. Link related issues (e.g. Closes #123). -->

## Change type

- [ ] Canonical artifact (`knowledge/` or `methodology/`)
- [ ] Harness adapter (`harnesses/`)
- [ ] Engine, validator or script (`engine/` or `scripts/`)
- [ ] Vertical pipeline (`verticals/`)
- [ ] Documentation or standards (`docs/`, `README.md`, `CONTRIBUTING.md`)

## Local validation gate

Run the full gate on Linux before requesting review:

- [ ] `python3 scripts/coacus.py generate`
- [ ] `python3 scripts/coacus.py validate`
- [ ] `python3 scripts/coacus.py check` (zero drift)
- [ ] `python3 scripts/coacus.py completeness`
- [ ] `python3 -m unittest discover -s tests`
- [ ] `python3 scripts/coacus_design_lint.py --strict` *(if touching frontend or design skills)*

## Repository and security contract

- [ ] Canonical sources edited only; generated files (`catalog/`, `.agents/`, `harnesses/*/bootstrap/`, `dist/`) regenerated and committed alongside their sources.
- [ ] English only across prose, comments, frontmatter and commit messages.
- [ ] No secrets, credentials or personal data in code, configs, fixtures, logs or PR text (`{env:VAR}` references only; passes CI `secrets` scan).
- [ ] No machine-specific absolute paths (repository-relative paths only).
- [ ] No public disclosure of an unpatched vulnerability or live exploit PoC (report privately via `SECURITY.md` first).
- [ ] Public Python modules, classes, functions and methods carry PEP 257 docstrings (and JSDoc for generated JS); `model` is omitted in canonical agent sources.
- [ ] Commits follow Conventional Commits (`feat:`, `fix:`, `ci:`, `docs:`, etc.) with one logical change per commit, and branch history is not rewritten or force-pushed during review.

## Breaking changes or reviewer notes

<!-- Optional: describe breaking changes (`!` / `BREAKING CHANGE:`), generated-diff highlights, or follow-up work. -->
