# Python API Reference

> GENERATED from source docstrings by `scripts/coacus.py generate` — do not edit.
> Source of truth: the docstrings themselves.

### `engine/desktop_paths.py`

Resolve desktop application locations for installer discovery.

#### `class DesktopLayout`

Application paths, optional package locations, and configuration paths.

- `def contains(self, harness: str) -> bool` — Check whether an executable, installation marker or package exists.
- `def claude_configs(self) -> list[Path]` — Return the canonical configuration followed by packaged alternatives.

#### `def desktop_layout(home: Path) -> DesktopLayout`

Resolve vendor installation conventions at the host boundary.

### `engine/eval_process.py`

Platform adapters for evaluator process trees and executable conventions.

#### `class ProcessTree`

Run one command and release its process tree even when its leader exits.

- `def start(self, argv: list[str] | str, cwd: Path | None, with_input: bool) -> subprocess.Popen` — Start the command inside the containment boundary.
- `def terminate(self, process: subprocess.Popen) -> list[str]` — Terminate the tree and return any cleanup failures.

#### `def process_tree() -> ProcessTree | None`

Select the host's containment adapter, or report no supported adapter.

#### `def apply_harness_executable_override(clis: dict[str, list[str]]) -> None`

Apply the optional native OpenCode executable to the declared CLI.

#### `def prepare_harness_command(argv: list[str]) -> list[str] | str | None`

Adapt a native wrapper invocation, or refuse unsafe batch arguments.

### `engine/frontmatter.py`

Frontmatter parser for Coacus canonical sources.

Tolerant subset of YAML, sufficient for the reference corpus (testing:
stdlib only):

- single-line scalars, with indented continuation lines (multi-line plain)
- folded/literal block scalars: ``>-`` / ``>`` / ``|`` / ``|-``
- block lists (``- item``) and inline lists (``[a, b]`` / ``[]``)
- nested indented maps to any depth (e.g. the ``metadata:`` blocks found in
  49 of the 200 reference skills)

Unknown/extra keys are preserved as-is; the validators decide the canonical
contract. The closing ``---`` must sit at column 0.

#### `class FrontmatterError`

Raised when frontmatter cannot be parsed.


#### `class Document`

Parsed canonical source: metadata plus markdown body.

- `def title(self) -> str` — First ``# H1`` of the body, or an empty string.

#### `def parse(text: str) -> Document`

Parse ``---``-delimited frontmatter plus a markdown body.

### `engine/generators/agent_manifests.py`

Generate multi-harness agent representations from canonical sources (D1).

One canonical ``agent.source.md`` per agent yields, under a ``dist/`` folder:

- ``AGENT.md``     markdown profile (harness system-prompt consumers)
- ``agent.yaml``   ADK/Antigravity profile (``model: inherit``)
- ``agent.json``   neutral manifest for frameworks and APIs
- ``plugin.json``  plugin shim

plus a ``.agents/entries/<name>.json`` discovery entry (D5).

Generated files contain no timestamps so regeneration is byte-idempotent
(generated-artifacts). ``model`` is never emitted for AGENT.md/agent.json; the yaml
profile uses ``model: inherit``.

#### `def discover_sources(root: Path) -> list[Path]`

All canonical agent sources: knowledge/agents/<category>/<name>/.

#### `def generate(source_path: Path, root: Path) -> dict[str, str]`

Compute generated files for one source.

Returns a mapping of repo-relative path to file content. Nothing is
written here; ``write_all`` materializes the outputs.

#### `def expected_outputs(root: Path) -> dict[str, str]`

Union of generated content for every canonical source.

#### `def write_all(root: Path) -> list[str]`

Materialize all generated files. Returns repo-relative paths written.

#### `def check(root: Path) -> list[str]`

Drift check (generated-artifacts): disk vs a fresh regeneration, plus orphans.

### `engine/generators/bootstrap.py`

Render the SessionStart bootstrap per harness from a single canonical body (D8).

One canonical wrapper (`methodology/bootstrap/session-start.canonical.md`) plus
the entry skill body are rendered into the native artifact(s) each harness
expects, driven by data in `harnesses/<h>/harness.json` (OCP: a new harness is a
new data file; a new shape is an engine change).

Shapes:
- A (hook): a JSON payload emitted by the Python session-start runner, plus the
  harness hook config. Claude Code and Codex read
  ``hookSpecificOutput.additionalContext``. The native key and hook config come from
  ``harness.json``; the forbidden alias is never emitted (session-start-bootstrap).
- B (in-process): a JS module that injects the bootstrap into the first user
  message, with an anti-reinjection guard.
- C (instructions-file / rule): a markdown context file plus the plugin manifest
  that declares it. Antigravity rules are capped at 12,000 characters.
- native-discovery: nothing rendered (the harness surfaces skills natively).

Plugin artifacts (the governor gate, guardrails) are rendered by
``engine/generators/plugins.py`` and are reachable even when a harness does not
support a bootstrap, so a hooks-only harness is representable (D8).

Rendered artifacts are committed and drift-checked (generated-artifacts); no timestamps.

#### `def discover_harnesses(root: Path) -> list[Path]`

All harness manifests except the authoring template.

#### `def load_harness(path: Path, root: Path) -> dict`

Parse a ``harness.json``; a malformed file raises a readable ValueError.

#### `def render(harness: dict, root: Path) -> dict[str, str]`

Compute rendered files for one harness (repo-relative path -> content).

Bootstrap artifacts are rendered only when the harness declares bootstrap
support; plugin artifacts (governor gate, guardrails) are ALWAYS rendered,
so a hooks-only harness is representable (D8).

#### `def expected_outputs(root: Path) -> dict[str, str]`

Union of rendered content for every harness.

#### `def write_all(root: Path) -> list[str]`

Materialize all rendered bootstrap files. Returns repo-relative paths.

#### `def check(root: Path) -> list[str]`

Drift check: expected vs disk, plus orphan detection (generated-artifacts).

### `engine/generators/catalog.py`

Generate the repository catalog from disk (D3: disk is the truth).

Writes ``catalog/catalog.json`` (machine index) and ``catalog/INDEX.md``
(human index) — purely content-derived, no timestamps, so ``check`` can
verify idempotency and CI can fail on drift (generated-artifacts).

#### `def build(root: Path) -> dict`

Build the catalog structure from canonical sources on disk.

#### `def write(root: Path) -> list[Path]`

Materialize the catalog and its human index. Returns written paths.

#### `def check(root: Path) -> list[str]`

Drift check for the catalog and its index (generated-artifacts).

### `engine/generators/discovery.py`

Generate consolidated discovery manifests from disk (discovery).

Writes `.agents/{skills,mcps,agents}.json` — each a list of `entries[].path`
(a directory or source file), derived purely from disk so discovery is
deterministic and drift-checked (generated-artifacts). Single-scan rule: agents read these
indexes once per session (AGENTS.md).

The per-agent `.agents/entries/<name>.json` files are still produced by
`agent_manifests` (fine-grained fingerprints); these consolidated manifests are
the coarse by-kind index.

#### `def build(root: Path) -> dict[str, dict]`

Build the three discovery manifests (skills, mcps, agents) from disk.

#### `def write_all(root: Path) -> list[str]`

Materialize ``.agents/{skills,mcps,agents}.json``; return written paths.

#### `def check(root: Path) -> list[str]`

Drift check for the consolidated discovery manifests (generated-artifacts).

### `engine/generators/discovery_index.py`

Generate the Agent Skills discovery index.

Writes ``.well-known/agent-skills/index.json``: a versioned index of every
published skill, each with a ``type`` and a content ``digest`` a client can verify
before use. A skill whose directory holds only ``SKILL.md`` is ``skill-md``; a
skill with any extra file is ``archive`` (a deterministic tar.gz built in memory,
never written to the tree — the index is committed and drift-checked, the
artifacts are release-only).

Determinism is the contract (generated-artifacts): the archive uses fixed
metadata and no timestamp, so two builds are byte-identical and ``check`` can
prove it. That must hold on every machine, and a compressed stream does not: the
bytes of a deflate stream depend on the zlib implementation (zlib and zlib-ng
produce different output for the same input), so a digest taken over compressed
bytes drifts between a developer machine and CI. The gzip container is therefore
written by hand with *stored* (uncompressed) blocks, which depend on nothing but
the input. A skill marked ``internal: true`` in frontmatter is excluded.

#### `def is_internal(meta: dict) -> bool`

True when frontmatter declares ``metadata.internal: true``.

#### `def deterministic_gzip(data: bytes) -> bytes`

A valid gzip stream that depends only on ``data``.

The deflate blocks are *stored* (not compressed), written by hand, so no zlib
implementation can change the bytes. The header carries no timestamp and an
unknown OS, the trailer is the CRC-32 and the length.

#### `def build(root: Path) -> dict`

Build the discovery index structure from disk.

#### `def write(root: Path) -> list[Path]`

Write the discovery index; return the written path.

#### `def check(root: Path) -> list[str]`

Drift check for the discovery index (generated-artifacts).

### `engine/generators/docstrings.py`

Generate a Python API reference from module/function/class docstrings (F7).

Docstrings are the single source of truth (the "disk is the truth" principle):
this generator walks the framework's Python modules, extracts signatures and
docstrings via the stdlib ``ast`` parser, and writes a Markdown reference. The
output is committed and drift-checked (generated-artifacts) like any other generated
artifact, so documentation cannot fall out of sync with the code.

#### `def build(root: Path) -> str`

Render the Markdown API reference from the sources' docstrings.

#### `def write(root: Path) -> Path`

Write the generated API reference to disk and return its path.

#### `def check(root: Path) -> list[str]`

Drift check for the generated API reference (generated-artifacts).

### `engine/generators/groups.py`

Generate catalog/groups.json — a grouping manifest by top-level category.

Skills share one flat name namespace but live under a category directory.
This manifest groups them for directory-style browsing without changing the flat
catalog. It is derived from disk, byte-idempotent and drift-checked.

#### `def build(root: Path) -> dict`

Build the grouping manifest from disk.

#### `def write(root: Path) -> list[Path]`

Write the grouping manifest; return the written path.

#### `def check(root: Path) -> list[str]`

Drift check for the grouping manifest (generated-artifacts).

### `engine/generators/guardrails.py`

Render the canonical guardrail policy layer into each harness's native hook.

This is the 'Rendering effect' layer of PAER. Policies are authored once
(``methodology/lifecycle/policies/*.policy.json``); the runtime evaluator is
``scripts/coacus_guard.py``; this generator emits, per harness, the native hook
that calls the evaluator at the bound event.

One producer per path (outputs): guardrail artifacts are DISJOINT from the
bootstrap ``hooks.json`` — they live in ``coacus-guard.*`` and
``guardrail-hooks.json`` so no two generators write the same file. The installer
merges the fragment into the user hook config.

Capability gating (D3): where a harness cannot block, deny policies are rendered
as advisory and the capability matrix records it; where an event has no native
home, the binding is simply absent. Enforcement claims are never fabricated here.

#### `def render(harness: dict, root: Path) -> dict[str, str]`

Render guardrail artifacts for a harness declaring a ``guardrail`` plugin.

### `engine/generators/lifecycle.py`

Generate the harness lifecycle/capability matrix (F9.3).

Writes ``docs/reference/lifecycle-matrix.md`` from every ``harness.json``
``lifecycle`` block, joining the canonical event taxonomy
(``methodology/lifecycle/events.json``) with each harness's declared capability.

Every cell carries its EVIDENCE CLASS and resolved anchor — a generated boolean
would launder an unverified vendor claim into apparent authority, which the
version-freshness rule forbids. The output is timestamp-free and drift-checked
like every other generated artifact (generated-artifacts).

#### `def build(root: Path) -> str`

Render the capability matrix as Markdown.

#### `def write(root: Path) -> Path`

Write the matrix to disk and return its path.

#### `def check(root: Path) -> list[str]`

Drift check for the generated matrix (generated-artifacts).

### `engine/generators/mcp_configs.py`

Generate per-MCP harness declarations from a single canonical source (D4).

Supersedes the hand-authored MCP triple of mcp-definition: `knowledge/mcps/<mcp>/MCP.md`
is the single source; the generator derives:

- `dist/mcp.json`         server declaration (name, transport, command/url,
                          args, ``{env:VAR}`` placeholders, capabilities)
- `dist/mcp_config.json`  setup metadata (description, requires, env VAR names,
                          docs, author, license, version)

Generated files are committed and drift-checked (generated-artifacts), contain no
timestamps, and never carry secret values.

#### `def discover_sources(root: Path) -> list[Path]`

Canonical MCP sources: ``knowledge/mcps/<mcp>/MCP.md`` (flat).

#### `def generate(source_path: Path, root: Path) -> dict[str, str]`

Compute ``dist/mcp.json`` and ``dist/mcp_config.json`` for one MCP.

#### `def expected_outputs(root: Path) -> dict[str, str]`

Union of generated content for every canonical MCP source.

#### `def write_all(root: Path) -> list[str]`

Materialize all generated MCP files. Returns repo-relative paths.

#### `def check(root: Path) -> list[str]`

Drift check: expected vs disk, plus orphan detection (generated-artifacts).

### `engine/generators/outputs.py`

Cross-generator output uniqueness (single-source, generated-artifacts).

Every generated repo-relative path has exactly ONE producer. Before this module,
each generator merged its own outputs with ``dict.update`` and the facade
concatenated the generators, so two generators writing the same path silently
clobbered each other (last-wins) and ``check`` compared against the wrong bytes.

``union`` turns that silent overwrite into a build error. It is called by
``scripts/coacus.py`` across ALL generators, because a module cannot see a
sibling module's paths (D3: disk is the truth; generation is the contract).

#### `class OutputCollision`

Two producers emitted the same repo-relative path.


#### `def union(named_outputs: list[tuple[str, dict[str, str]]]) -> dict[str, str]`

Merge ``[(producer, {path: content})]`` rejecting any duplicate path.

Raises ``OutputCollision`` naming both producers so the fix is obvious:
the two generators must agree on one owner, or write disjoint paths.

### `engine/generators/plugins.py`

Per-harness plugin renderers, dispatched by a data-driven kind registry (D8).

Before this module the plugin seam lived inside ``bootstrap.py`` and was keyed by
harness NAME with Python-literal bodies, and it was unreachable whenever
``bootstrap.supported`` was false. That made a peer lifecycle layer (guardrails)
impossible: a harness with hooks but no bootstrap could not be rendered.

This module owns the algorithm; ``harness.json`` owns the facts:

- ``plugins[]`` entries declare ``kind`` and an output ``path``.
- ``_REGISTRY`` maps a ``kind`` to a renderer.
- An unknown kind renders nothing (a deliberate, test-pinned contract: routing is
  user-invoked only, so a declared ``router-hook`` must not silently render).

``guardrails`` registers its kind on import; a new kind is a new registration
(OCP: data changes when new data arrives, the engine changes when a new CONCEPT
arrives).

#### `def register(kind: str, renderer) -> None`

Register a renderer for a plugin kind (idempotent overwrite).

#### `def registered_kinds() -> list[str]`

Known plugin kinds, sorted (for validators and tests).

#### `def native_context_json(native_key: str, event_name: str, text: str) -> str`

Build a single-key native JSON context payload.

Supports a nested key (``hookSpecificOutput.additionalContext``, which needs
``hookEventName``) and a flat key (``additional_context``). The emitted
object carries exactly one native context key (session-start-bootstrap).
``event_name`` is parameterised so a guardrail bound to ``PreToolUse`` does
not inherit the bootstrap's ``SessionStart`` literal.

#### `def render_plugins(harness: dict, root: Path) -> dict[str, str]`

Render every declared plugin for a harness, by kind.

Renders regardless of whether the harness supports a bootstrap, so a
hooks-only harness is representable. Unknown kinds render nothing
(test-pinned: a declared router-hook must stay inert).

### `engine/generators/routing.py`

Generate the routing index from the canonical agents plus the curated lexicon.

Writes ``.agents/routing.json``: for every agent, its canonical facts (name,
category, description, skills) merged with the curated bilingual trigger terms
from ``knowledge/routing/lexicon.json``. The router (``engine/router.py``) reads
this single file, so selection never re-scans directories per turn (discovery,
single-scan).

Deterministic and timestamp-free, like every other generated artifact
(generated-artifacts): ``check`` verifies idempotency.

#### `def build(root: Path) -> dict`

Build the routing index: one entry per agent, sorted by name.

#### `def write_all(root: Path) -> list[str]`

Materialize ``.agents/routing.json``; return the written path.

#### `def check(root: Path) -> list[str]`

Drift check for the routing index (generated-artifacts).

### `engine/governor/ledger.py`

On-disk concurrency governor with exclusive ledger transactions (orchestration-governance).

Bounds how many agents may run at once (scoped, configurable limits; fallback 6),
handles rate-limit (429) by parking a caller as PAUSED for retry, and is the
executable counterpart of the AGENTS.md governance rule. Zero dependencies.

Ledger format (text, one record per line):
    MAX <n>                                  # authoritative cap (first line)
    RUNNING <caller> <yes|no> <token> <pid> <started-unix-ts> <expires-unix-ts> <owner>
    PAUSED  <caller> <unix-ts> <attempts>
    RECLAIMED <caller> <reason> <unix-ts>    # bounded audit trail

Callers are validated tokens (``[A-Za-z0-9._:-]+``); matching is EXACT, never
prefix-based. The cap is persisted and can be changed through the configured
maximum or the explicit setter. PAUSED rows do not occupy slots.

A RUNNING row occupies a slot until it is released, parked or reset, or until
the ledger reclaims it. Reclaiming prevents a lost release from blocking a
scope forever:

- ``expires``: the lease deadline. A holder that is still working renews it.
  ``0`` means the row never expires (lease disabled with
  ``GOVERNOR_LEASE_SECONDS=0``). Rows written before leases existed carry no
  deadline and receive one from the reading instance's lease.
- ``owner``: ``<pid>:<start-ticks>`` of a long-lived process that owns the
  worker, such as the harness server. When that process has exited, its
  workers have exited too, and the row is reclaimed. ``-`` means no owner;
  the acquiring CLI PID is never used as an owner because it exits at once.

Each scope (harness or provider) has its own ledger file, so one harness's
work never consumes another harness's slots.

#### `def resolve_concurrency_cap(scope: str='global', model: str | None=None, explicit_max: int | None=None) -> int`

Resolve the concurrency cap dynamically following precedence rules:

1. Explicit max_total parameter if supplied.
2. Model-specific environment variable (COACUS_MAX_<MODEL>).
3. Harness-specific environment variable (COACUS_MAX_<SCOPE>).
4. Harness-native environment variable (e.g. CLAUDE_CODE_MAX_TOOL_USE_CONCURRENCY, OLLAMA_NUM_PARALLEL).
5. Model canonical mapping if model is known.
6. Harness canonical mapping if scope is known in HARNESS_CONCURRENCY_MAP.
7. Global override ORCH_MAX_CONCURRENT if set in environment.
8. Default fallback for other/unlisted harnesses: 6.

#### `def state_dir() -> Path`

The governor's state directory (``GOVERNOR_STATE_DIR`` or a runtime default).

#### `def default_scope() -> str`

The scope used when none is given: ``COACUS_GOVERNOR_SCOPE`` or ``global``.

#### `def owner_identity(pid: int) -> str`

Encode ``pid`` with its start time so a reused PID is not mistaken for it.

#### `def owner_alive(owner: str) -> bool`

Whether the owner process recorded as ``<pid>:<start-ticks>`` still runs.

Unknown or unparsable owners count as alive, so doubt never frees a slot.

#### `class Ledger`

A file-backed slot ledger serialized by an exclusive file lock.

- `def set_max(self, new_max: int) -> int` — Authoritatively set a new maximum concurrency cap in the ledger.
- `def acquire(self, caller: str, orchestrator: bool=False, timeout: float=30.0, owner_pid: int | None=None, lease_seconds: int | None=None) -> str | None` — Reserve a slot. Returns the token, or None if the cap stayed full.
- `def release(self, caller: str, token: str | None=None) -> None` — Release caller's slot; if supplied, the token must match atomically.
- `def renew(self, caller: str, token: str, lease_seconds: int | None=None) -> bool` — Extend the lease of the caller's row held under ``token``.
- `def reclaim(self) -> list[str]` — Reclaim expired and orphaned rows now; return the callers reclaimed.
- `def fail(self, caller: str, attempts: int=1, token: str | None=None) -> None` — Park a caller as PAUSED after a rate-limit (429) for retry.
- `def paused(self) -> list[dict]` — Callers parked for retry, with a backoff hint (2s -> 60s).
- `def clear_paused(self, caller: str | None=None) -> None` — Drop PAUSED rows for ``caller``, or for every caller when ``None``.
- `def status(self) -> dict` — Return the running/paused/slots snapshot after reclaiming dead rows.
- `def scopes(directory: Path | None=None) -> list[str]` — Scopes with a ledger file in ``directory`` (``global`` first).
- `def reset(self) -> None` — Clear every record, returning the ledger to an idle state.

### `engine/governor/locking.py`

Host file-lock operations for transactions on a persistent ledger.

#### `def ensure_state_directory(path: Path) -> None`

Create the state directory and restrict its POSIX permission bits.

#### `def exclusive_lock(path: Path) -> Iterator[None]`

Hold the existing whole-file or first-byte lock for one transaction.

### `engine/guardrail/browsers.py`

Browser detection and selection for the agent browser policy.

At install time Coacus can detect which web browsers exist on the machine, let
the user pick which ones an agent may drive (a primary and an optional
fallback) and render a deny policy for every other known browser. The policy is
machine-local data (``user_policy_dir``), never committed to the repository.

The module is stdlib-only and side-effect free except for the explicit
``write_policy`` / ``remove_policy`` helpers. Detection takes its probes as
parameters so tests never depend on the developer's machine.

#### `def load_catalog(root: Path) -> dict`

Load the browser catalogue (``methodology/lifecycle/browsers.json``).

#### `def flatpak_apps() -> set[str]`

Installed Flatpak application ids (empty when Flatpak is absent or fails).

#### `def detect(catalog: dict, which: Callable[[str], str | None]=shutil.which, exists: Callable[[str], bool]=os.path.exists, flatpak: set[str] | None=None) -> list[dict]`

Return the catalogue browsers present on this machine, in catalogue order.

A browser counts as installed when one of its binary names resolves on
``PATH``, one of its well-known absolute paths exists, or its Flatpak
application id is installed. Each result is ``{"id", "name", "binary"}``
where ``binary`` is the first probe that matched (for display).

#### `def choose(catalog: dict, detected: list[dict], primary: str | None=None, fallback: str | None=None) -> dict`

Pick the primary and optional fallback browser.

Without ``primary`` the first detected browser in the catalogue's
``preference`` order wins and there is no fallback. An explicit choice must be
a detected browser and the fallback must differ from the primary; violations
raise ``ValueError`` so the installer can stop before writing anything.

#### `def build_policy(catalog: dict, selection: dict) -> dict`

Render the machine-local policy document for a selection.

Every catalogue browser that is neither the primary nor the fallback gets
three ``deny`` policies: launching it (``exec`` matched against executable
names, so a mere mention does not fire), and reading or writing its profile
directories. Allowed browsers get no policy: the rule is "agents drive only
the browsers the user selected".

#### `def write_policy(directory: Path, document: dict) -> Path`

Write the generated policy document into ``directory`` and return its path.

#### `def remove_policy(directory: Path) -> bool`

Delete the generated policy; return True when a file was removed.

Only a file this installer generated (``generated.by``) is removed, so a
hand-written ``browser.policy.json`` is never destroyed.

#### `def read_selection(directory: Path) -> dict | None`

Return the recorded selection of a generated policy, or ``None``.

#### `def prompt_selection(catalog: dict, detected: list[dict], ask: Callable[[str], str]=input, say: Callable[[str], None]=print) -> dict | None`

Interactively choose the primary and fallback; ``None`` means "skip".

Lists the detected browsers, proposes the catalogue's preferred one as the
default primary and offers "no fallback" as the default fallback. An empty
answer accepts the default; ``skip`` leaves the policy off.

### `engine/guardrail/evaluate.py`

Evaluate PAER guardrail policies against a canonical action.

PAER = Policy over Action, Event binding, Rendering effect. This module is the
harness-agnostic core: a policy constrains an ACTION (`verb` + `resource`); the
event only decides WHEN the policy runs and whether a decision may bind.

Design notes (D4):
- Failure domains are split. `on_decision_failure` is the result when the
  evaluator ran but could not decide; `on_mechanism_failure` is the result when
  the guardrail process itself failed. A broken hook must not deny every call.
- `ask` on a harness/scope without a human channel degrades via
  `on_ask_unavailable` (never a global default).

The evaluator is deliberately small, deterministic and stdlib-only. It matches
resource patterns with `fnmatch` for read/write, and substring globs for the
other verbs. An `exec` policy may opt into ``"match": "command"`` to compare its
patterns with the executable names a shell string would run, rather than the
whole string (see :func:`command_candidates`).

#### `def load_events(root: Path) -> dict[str, dict]`

Load the canonical event taxonomy as ``{event_id: event}``.

#### `def user_policy_dir(env: dict | None=None, home: Path | None=None) -> Path`

Directory of machine-local policy files generated at install time.

``COACUS_POLICY_DIR`` overrides; otherwise ``$XDG_CONFIG_HOME/coacus/policies``
or ``~/.config/coacus/policies``. These files are per-machine choices (for
example the browsers an agent may drive) and never belong in the repository.

#### `def load_policies(root: Path, include_user: bool=False, user_dir: Path | None=None) -> list[dict]`

Load every ACTIVE policy from ``methodology/lifecycle/policies/*.json``.

A file is active only when it declares ``"enabled": true``. The shipped
default set is empty and the reference file is disabled, so installing
Coacus never changes a session's behaviour without an explicit opt-in (D2).

With ``include_user`` the machine-local policies generated at install time
(see :func:`user_policy_dir`) are appended. The runtime guard sets it; unit
tests leave it off so they never depend on the developer's home directory.

#### `def resolve_command(command: str) -> tuple[list[str], bool]`

Return ``(executable names, unresolved)`` for a shell string (never raises).

#### `def command_candidates(command: str, _depth: int=0) -> list[str]`

Executable names a shell string would run (best-effort, never raises).

Walks every simple command, skips env assignments, looks through known
launch wrappers (``env``, ``nohup``, ``sudo``, ``timeout``...), recurses into
``sh -c`` / ``bash -lc`` strings and ``$(...)`` / backticks, and resolves
symlinks. Arguments are never candidates, so ``grep chrome notes.txt`` or
``git commit -m "mention chrome"`` do not match a policy on ``chrome``.
Use :func:`resolve_command` to also learn whether the walk gave up.

#### `def notes(policies: list[dict], verb: str, resource: str, event: str) -> list[str]`

Messages of the ``note`` policies that match one action, in policy order.

``evaluate`` never reports a note (it ranks below allow), so an event whose only
effect is a note reads them here.

#### `def evaluate(policies: list[dict], verb: str, resource: str, event: str='tool.pre') -> dict`

Evaluate policies against one action; return the most restrictive decision.

Precedence is monotonic (the composition law): ``deny > ask > allow > note``.
An event with no matching policy yields ``allow``. When several ``ask``
policies match, the fallback used where nobody can be asked is the strictest
of their ``on_ask_unavailable`` values (``deny`` beats ``allow``; a missing or
invalid value counts as ``deny``), so the result never depends on file order.
The reported ``policy_id`` and ``message`` are those of the first policy that
holds the winning fallback. A policy binds one event (``"event"``, default
``tool.pre``) and is skipped when ``event`` is a different one, so a rule
written for a tool call never fires on a prompt or a stop.

A ``deny`` or ``ask`` result carries ``"unresolved": True`` when every policy holding
the command does so only because the walk could not read it (an unbalanced quote, a
program name built from a variable, a nesting limit) and no program name matched. The
key is absent otherwise, and the decision is the same either way: it only lets the
caller say why.

### `engine/guardrail/rules.py`

Declarative content rules for the guardrail layer (PAER observe extension).

A rule is ``field x operator x pattern``, with all conditions AND-combined,
evaluated against a payload mapping. A match produces an ADVISORY — this layer
never denies (an observe binding can only surface, never block). Rules are pure
data in ``methodology/lifecycle/patterns/``; this module is the stdlib-only
evaluator and the lint that keeps the data honest.

Registry hygiene: rule ids are FROZEN and append-only. ``FROZEN_RULE_IDS`` records
the ids that must exist; adding a rule means a new id, never a renumber, so an
id that disappears is a build error rather than a silent shift.

Failure is fail-open and visible: a bad regex yields a lint error, and at runtime
a non-compiling pattern simply does not match.

#### `def load_catalogue(root: Path) -> dict | None`

Load the security-pattern catalogue; ``None`` when the file is missing.

#### `def matches(rule: dict, payload: dict) -> bool`

True when every field condition of the rule matches the payload.

#### `def evaluate(payload: dict, catalogue: dict) -> list[dict]`

Return the matching rules as advisory records (id, rule, severity, reminder).

#### `def lint_errors(catalogue: dict) -> list[str]`

Structural errors in the catalogue (blocking).

#### `def lint_warnings(catalogue: dict) -> list[str]`

Non-blocking findings: a pattern too broad to carry signal.

### `engine/guardrail/selfprotect.py`

The opt-in policy that stops the agent's write tools from editing the guardrail itself.

The shipped source is ``methodology/lifecycle/policies/self-protection.policy.json``
(disabled, like every shipped policy). The installer writes an enabled, machine-local
copy into the user policy directory when the person chooses it. It is a speed bump and
a visible tripwire, not a sandbox: a shell redirection is not a write tool (ADR 0015).

#### `def build_policy(root: Path, policy_dir: Path) -> dict`

Return the enabled policy document.

The shipped file is checked first: every rule must be a ``deny`` on ``write``, so an
edited source cannot install a protection that does nothing. Two rules are added for
this machine: the policy directory actually in use (a custom ``COACUS_POLICY_DIR`` or
``--browser-policy-dir`` sits outside the shipped patterns) and the top of the Coacus
tree, where a module named like a standard one would shadow it when the guard starts.

#### `def write_policy(directory: Path, document: dict) -> Path`

Write the document into ``directory`` atomically and return its path.

#### `def remove_policy(directory: Path) -> bool`

Delete the generated policy; a hand-written file of the same name is kept.

#### `def status(directory: Path) -> str`

``active``, ``disabled`` (file present, not enabled) or ``absent``.

### `engine/hook_commands.py`

Render Python invocation arguments for command-string hook APIs.

#### `def render_hook_command(argv: list[str], *, dialect: Literal['posix', 'cmd'] | None=None) -> str`

Quote arguments for the host's command parser, including the interpreter.

``argv[1] == OPTIONAL`` marks a hook that must do nothing when its script is gone.

#### `def hook_arguments(command: object, *, strict: bool=True) -> list[str]`

Decode Python hook arguments for ownership checks and diagnostics.

#### `def paths_match(left: str, right: str) -> bool`

Compare hook markers using the native path separator conventions.

### `engine/provenance.py`

Provenance manifest for imported artifacts (P4 / provenance).

Lives at the repository root as ``sources.lock.json`` — deliberately OUTSIDE
the generated ``catalog/`` surface so that the per-import ``imported_at``
timestamp cannot break the generated-artifacts drift check (the catalog generator must
stay timestamp-free and idempotent).

This module owns the schema and the (empty) seed. The F6 import pipeline
populates entries; nothing here writes timestamps at generation time.

#### `def empty() -> dict`

Seed structure, deterministic (no timestamp).

#### `def load(root: Path) -> dict`

Read the manifest, or return the empty seed if absent.

#### `def validate(root: Path) -> list[str]`

Check the manifest shape; entries may be empty pre-import.

#### `def write(root: Path, data: dict | None=None) -> Path`

Write the manifest (seed by default). Import pipeline supplies entries.

#### `def sync_authoring(root: Path, imported_at: str) -> list[str]`

Ensure every authored source has an ``authoring`` provenance entry.

The import pipeline records imported files; a file authored directly in this
repository (a new skill, workflow or agent) has no importer to record it, so
F8 completeness reported it as an orphan. This adds a missing entry and, when
an authored entry already exists, refreshes its hashes. It never touches an
imported entry and never removes one. Returns the target paths it added.

Idempotent: a second call with the same tree adds nothing, and an unchanged
authored entry keeps its original ``imported_at`` (only a content change
rewrites the hash).

#### `def refresh_targets(root: Path) -> list[str]`

Re-hash every drifted target in the manifest; return the paths refreshed.

The lock's drift key is ``target_sha256`` (provenance.md). When a canonical
source is edited outside the importer — a direct hand-edit of an imported
file — the hash goes stale and ``validate`` now fails. This recomputes
``target_sha256`` from disk for each entry whose recorded hash no longer
matches.

For an in-place entry (``source_sha256 == target_sha256``, the imported or
authored convention where the target IS the content) the source hash is
advanced alongside it, preserving the equality. For a transformed entry
(a ``converted:``/``adapted:`` tag or unequal hashes) only the target hash moves: the source
hash describes the upstream file, which is not verifiable from here and must
not be fabricated.

Idempotent: a clean manifest is left byte-identical and nothing is written.

### `engine/router.py`

Deterministic agent router (routing).

Given a user prompt, rank the agents in the routing index and return the best
candidates. This is the lexical, offline scorer:

- **Mode A (automated curation)**: ``rank(prompt)`` scores each agent against the
  prompt and returns the top-N above a minimum threshold.
- **Mode M (manual selection)**: ``resolve(names)`` validates a user's explicit
  list of agent names, returning the matched entries and an error per unknown
  name with close suggestions.

Scoring is a weighted token/phrase overlap without external dependencies:

- a curated trigger phrase (``knowledge/routing/lexicon.json``) weighs most, so
  the bilingual vocabulary is authoritative;
- a term in the agent's name weighs next;
- a term in the description or a skill slug weighs least.

The router never runs the agents and never spawns anything; it only proposes.
Concurrency is the governor's job (orchestration-governance), and ``rank`` accepts
a ``limit`` so a caller can cap the proposal at the free slots.

#### `class Candidate`

One ranked agent proposal.


#### `def rank(root: Path, prompt: str, limit: int | None=None, min_score: float=DEFAULT_MIN_SCORE) -> list[Candidate]`

Rank agents for ``prompt`` (Mode A); best first, above ``min_score``.

Fuses curated lexicon/trigger matches with Okapi BM25 over agent name,
description, and skill slugs via Reciprocal Rank Fusion (``k=60``), while
keeping a calibrated zero-hit OOS floor so genuinely out-of-scope prompts
return empty.

#### `def resolve(root: Path, names: list[str]) -> tuple[list[dict], list[str]]`

Validate an explicit list of agent names (Mode M).

Returns ``(matched_entries, errors)``. A name that does not exist yields an
error carrying close suggestions; matching is exact on the canonical name or
a case-insensitive trigger alias.

#### `def list_agents(root: Path, category: str | None=None, grep: str | None=None) -> list[dict]`

Enumerate the agents for manual browsing (Mode M).

#### `def rerank(candidates: list[Candidate], prompt: str, command: str) -> list[Candidate]`

Re-rank lexical candidates with an external command (Mode A, opt-in).

The lexical scorer is the offline default; a semantic reranker (embeddings, a
local model, an LLM) plugs in here without becoming a dependency. The command
mirrors the eval judge: it reads JSON on stdin
``{"prompt": ..., "candidates": [{name, score, matched}, ...]}`` and prints an
ordered list of agent names, one per line.

Fails open: an absent or failing command returns the lexical ranking unchanged,
so routing never breaks because the optional reranker is missing.

### `engine/search.py`

Pure-stdlib lexical search primitives for Coacus (BM25 + RRF).

Provides deterministic, zero-dependency text normalization, minimal English
plural stemming, Okapi BM25 scoring with optional field weights, and
Reciprocal Rank Fusion (RRF).

#### `def strip_accents(text: str) -> str`

Fold Unicode diacritics to ASCII via NFKD decomposition.

#### `def english_minimal_stem(token: str) -> str`

Apply Lucene EnglishMinimalStemmer plural rules with safe guards.

Only strips simple English plural suffixes on purely alphabetic ASCII
tokens of length >= 3, preserving words ending in ``-us``, ``-ss``, or
vowel + ``-es`` (except consonant + ``-ies`` -> ``-y``).

#### `def tokenize(text: str, *, stem: bool=True, drop_stopwords: bool=True) -> list[str]`

Tokenize text with accent folding, optional stemming, and hyphen fallback.

Compound tokens containing ``-`` or ``/`` (e.g. ``foo-bar``, ``security/ai``)
emit both the normalized compound token and each normalized component part
that meets the minimum length and stopword filters.

#### `class BM25Index`

Okapi BM25 / BM25F index over tokenized documents.

Documents may be passed as ``(doc_id, tokens)`` or
``(doc_id, {field_name: tokens})`` with optional ``field_weights``.
Uses the strictly non-negative Lucene IDF formula:
``log(1 + (N - df + 0.5) / (df + 0.5))``.

- `def idf(self, term: str) -> float` — Return the IDF weight for ``term`` (0.0 if absent from corpus).
- `def search(self, query_tokens: Sequence[str], *, limit: int | None=None) -> list[tuple[str, float]]` — Score all matching documents for ``query_tokens``, best first.

#### `def rrf_fuse(rankings: Sequence[Sequence[str]], k: int=60, weights: Sequence[float] | None=None) -> dict[str, float]`

Fuse multiple ranked document-id lists via Reciprocal Rank Fusion.

Returns a dictionary mapping ``doc_id -> fused_score`` ordered by
descending score and ascending ``doc_id`` for determinism.

### `engine/toon.py`

TOON (Token-Oriented Object Notation) payload parsing and validation (toon-protocol).

TOON is the compact handoff format between agents:

    @FROM: <emitter>
    @TO: <receiver-or-orchestrator>
    @STATUS: <OK | CONFLICT | BLOCKED | NEED_INFO>
    @CTX: <context id>
    @FILES: <path:lines>;<path:lines>       (optional, relative paths only)
    @SUMMARY: <compact summary>
    @ACTION_NEEDED: <objective next step>    (optional)

JSON is reserved for machine contracts; TOON is for prose handoffs.

#### `def parse(text: str) -> dict[str, str]`

Parse a TOON payload into a field->value mapping (duplicates: last wins).

#### `def validate(text: str) -> list[str]`

Return a list of error strings; empty list means a valid payload.

#### `def is_valid(text: str) -> bool`

Return ``True`` when ``text`` is a valid TOON payload (no errors).

### `engine/validators/agents.py`

Validate canonical agent sources (frontmatter contract, D1/agent-manifests).

Checks: required keys, kebab-case name matching the directory, category
matching the parent directory, existing skill paths, unique slugs, a non-empty
instruction body and the D1 rule that `model` is omitted at source (harnesses
resolve the actual model; the generated `agent.yaml` uses `model: inherit`).

#### `def validate(root: Path) -> list[str]`

Return a list of error strings; empty list means valid.

### `engine/validators/completeness.py`

Completeness verification (F8): nothing from the sources was left behind.

A read-only audit that answers "did the import miss anything?" by reconciling:

- the import manifest's declared expectations against the source repositories
  (when they are available locally), and
- the imported corpus against `sources.lock.json` and the generated catalog.

It is dependency-free and degrades gracefully: on a machine without the source
repos it still verifies the target side (lock + catalog + references).

#### `def validate(root: Path) -> list[str]`

Return a list of completeness gaps (empty = nothing left behind).

### `engine/validators/design_craft.py`

Deterministic Design Craft and Anti-AI-Slop Validator (Python Standard Library only).

Detects visual clichés, low-contrast combinations and structural tells
commonly generated by AI coding assistants.

#### `class DesignFinding`

Represents a single detected design anti-pattern or accessibility issue.

- `def format_line(self) -> str` — Return a human-readable string representation of the finding.

#### `def scan_text(content: str, file_path: str='') -> list[DesignFinding]`

Scan raw text content for design anti-patterns.

#### `def scan_file(path: Path) -> list[DesignFinding]`

Scan a single file if it has a supported frontend extension.

#### `def scan_directory(root: Path) -> list[DesignFinding]`

Recursively scan a directory for design anti-patterns.

### `engine/validators/discovery.py`

Validate generated discovery manifests (discovery).

Two kinds live under ``.agents/``:

- per-agent entries ``entries/<name>.json``: ``{name, description, category,
  source, dist, fingerprint}`` — the fingerprint is RECOMPUTED from the source
  bytes, so a tampered or stale entry fails even before the drift check. The
  ``entries/`` subdirectory keeps agent names from colliding with the
  consolidated stems.
- consolidated by-kind indexes ``skills.json`` / ``mcps.json`` / ``agents.json``:
  ``{entries: [{path}]}`` — the coarse single-scan surface.

#### `def validate(root: Path) -> list[str]`

Return a list of error strings; empty list means valid.

### `engine/validators/docs.py`

Prose-count reconciliation (D5 — counts are measured, never copied).

Prose drifts. The documentation states counts — skills, agents, workflows, MCPs,
catalog entries, provenance entries — that the generator and the lock file already
know, and hand-copied numbers fall behind the disk. This validator reconciles
every declared number (a) in the README corpus table and (b) anywhere in the
LIVING documentation, so a stale count is a build error rather than a silent lie.

Measured sources: the generated ``catalog/catalog.json`` counts, the on-disk
``methodology/workflows`` tree, and the entry count of ``sources.lock.json``.

Historical records are exempt by design: ``CHANGELOG.md`` and ``docs/migration.md``
describe past states, and ``docs/roadmap.md`` marks a past state with an "as of
F<n>" era, so a paragraph that is explicitly historical is not reconciled.

Counts have no generator (the test suite), so they are never stated as a fixed
number in the docs; the docs give the command to measure them instead.

#### `def validate(root: Path) -> list[str]`

Return prose-count mismatches (empty = docs agree with disk).

### `engine/validators/evals.py`

Validate behavior-eval scenarios (testing).

Scenarios live at ``evals/scenarios/<id>/scenario.json``. The static validator
is deterministic (no LLM) and safe for CI; it checks the schema, that the
target harness exists, that every check is well-formed, and that no scenario
string carries a secret or an absolute path (D12).

#### `def discover(root: Path) -> list[Path]`

Return every scenario file (``evals/scenarios/<id>/scenario.json``).

#### `def validate(root: Path) -> list[str]`

Return a list of error strings; empty list means valid.

### `engine/validators/freshness.py`

Version-freshness check (version-freshness).

Canonical artifacts pin versions of standards, frameworks, libraries and
regulations in their instruction bodies. A training-memory pin is a claim about
an unknown instant, so every such pin must sit near evidence that it was
resolved: a source anchor (a URL, an RFC identifier, a publisher or vendor name)
or an explicit resolution marker (``resolved YYYY-MM-DD``).

This validator reports WARNINGS, not errors. It keeps a machine surface on the
pin list so the corpus can be reconciled; the standard promotes it to a hard gate
once the list is clean.

Prose only. The scan excludes the YAML frontmatter, fenced code blocks and inline
code spans: those are samples and identifiers, not behavioural claims, and flagging
them buries the real pins.

Only MOVING targets are flagged: a release line that a publisher supersedes — a
``vX.Y[.Z]`` framework version, an ``OWASP ... YYYY`` release, a ``MASVS``/``CSF``/
``CIS Controls``/``SLSA``/``SBOM``/``PCI DSS`` release, or a ``NIST SP`` WITH a
revision suffix (``800-61r3``, ``Rev. 5``). A bare document identifier — ``RFC 9110``,
``ISO/IEC 9899``, ``FIPS 203``, ``NIST SP 800-53`` without a revision — names a
fixed document, not a current-version claim, and is not flagged.

#### `def discover_sources(root: Path) -> list[Path]`

Every canonical artifact subject to the freshness rule.

#### `def warnings(root: Path) -> list[str]`

Return a list of warning strings (empty = no unanchored pins).

#### `def validate(root: Path) -> list[str]`

Alias of :func:`warnings` for callers that expect ``validate``.

#### `def report(root: Path, include_references: bool=False) -> list[str]`

Read-only pin inventory (offline; no network).

Lists every moving release pin with its artifact and line and one of three
statuses: ``resolved`` (has a resolution declaration), ``unverified`` (the
standard's explicit "could not resolve" state, with a reason) or
``UNRESOLVED`` (a gate error). Never fails: it is the audit surface for "how
old is the corpus", not a gate.

### `engine/validators/guardrails.py`

Validate the advisory security-pattern catalogue (lifecycle-guardrails).

The catalogue is DATA; this validator keeps it well-formed and append-only:
unique positive integer ids, known fields and operators, compiling regexes, a
reminder (the mitigation) on every rule, and every frozen id still present.

#### `def validate(root: Path) -> list[str]`

Return catalogue errors; empty means valid (or absent — see below).

#### `def warnings(root: Path) -> list[str]`

Return non-blocking findings; empty means clean.

### `engine/validators/harnesses.py`

Harness-manifest validator (F9.1).

Before this validator, ``harness.json`` was only checked for a ``name`` key, so a
misspelled lifecycle capability or an event id absent from the canonical
taxonomy degraded the render silently. This validator makes those errors loud:
it validates the ``bootstrap`` block, the ``plugins[].kind`` values against the
engine's registered kinds, and the ``lifecycle`` block against the canonical
event taxonomy (``methodology/lifecycle/events.json``).

It also validates the authoring template (``harnesses/_template``), which
``discover_harnesses`` deliberately skips.

#### `def validate(root: Path) -> list[str]`

Return a list of harness-manifest errors (empty = clean).

### `engine/validators/hygiene.py`

Repository hygiene validators (D2 anti-tools, D12 paths/secrets).

Scans canonical source directories (never ``dist/`` derived content, never
``docs/`` evidence) for:

- absolute paths (``/home/``, ``/Users/``, ``/root/``, ``~``, ``C:\``/``C:/``)
- secret-shaped literals — use ``{env:VAR}``
- harness tool names inside canonical skill bodies (D2). ``references/``
  directories are exempt: they are the sanctioned home for tool mappings.

The tool-name denylist is the union of the built-in seed and every
``harnesses/*/harness.json`` ``tool_denylist`` (D2 derivation, F3).

#### `def validate(root: Path) -> list[str]`

Return a list of error strings; empty list means clean.

### `engine/validators/language.py`

Repository-wide English language gate using Lingua language detection.

Natural-language segments are checked in tracked and non-ignored untracked
text files. Ambiguous or unsupported text blocks validation for human review.

#### `def repository_errors(root: Path) -> list[str]`

Validate natural-language segments throughout the repository.

#### `def validate(root: Path) -> list[str]`

Return blocking repository-wide language errors.

### `engine/validators/mcps.py`

Validate canonical MCP sources (D4/mcp-definition as amended at F3).

Source contract only; the generated dist/ coherence and orphan detection live
in ``engine.generators.mcp_configs.check`` (artifact layer), so an edited source
never deadlocks ``generate``.

#### `def validate(root: Path) -> list[str]`

Return a list of error strings; empty list means valid.

### `engine/validators/routing.py`

Validate the routing index and its curated lexicon (routing).

``.agents/routing.json`` is generated; this validator checks:

- every canonical agent has exactly one entry and vice versa;
- each entry carries the required keys with the right types;
- the curated lexicon (``knowledge/routing/lexicon.json``) covers every agent
  and names none that does not exist, so a rename cannot silently drop a
  vocabulary;
- trigger terms are lowercase and non-empty.

The drift check (``python3 scripts/coacus.py check``) proves the committed index
matches a fresh regeneration; this validator proves the data is coherent.

#### `def validate_sources(root: Path) -> list[str]`

Source contract: the curated lexicon is present and coherent.

Runs in ``source_errors`` (before ``generate``); it never reads the generated
index, so a missing/regenerating ``.agents/routing.json`` cannot deadlock
generation.

#### `def validate_index(root: Path) -> list[str]`

Artifact contract: the generated routing index matches the agents.

Runs in ``artifact_errors`` (after generation / on ``validate``).

#### `def validate(root: Path) -> list[str]`

Full contract: curated lexicon (source) plus the generated index (artifact).

### `engine/validators/skill_quality.py`

Skill-quality lint beyond the structural contract (skill-authoring).

The structural validator (:mod:`engine.validators.skills`) checks placement,
naming and link resolution. This module checks the authoring-quality contract
that has signal on this corpus:

- ERRORS (safe on the current corpus, catch a regression):
  - ``name`` longer than the Agent Skills limit (64 chars);
  - ``description`` longer than the skill-authoring limit (1024 chars);
  - an unbalanced code fence (a ```` ``` ```` or ``~~~`` block that is never closed).
- WARNINGS (non-blocking):
  - a body over the word budget — depth belongs in ``references/``;
  - a ``description`` that opens with an instruction-to-reader instead of a
    third-person trigger description;
  - a closing code fence whose indentation differs from its opening fence;
  - a vague H1 title (e.g. ``# Overview``, ``# Guide``, ``# Introduction``,
    ``# Documentation``).

The resource-pointer and duplication disciplines are GUIDANCE in
``docs/standards/skill-authoring.md``, not checks: the corpus links reference
directories by name rather than every file, so a per-file pointer check would
fire on hundreds of valid skills and carry no signal.

#### `def validate(root: Path) -> list[str]`

Return blocking quality errors; empty means clean.

#### `def warnings(root: Path) -> list[str]`

Return non-blocking quality findings; empty means clean.

### `engine/validators/skills.py`

Validate canonical skill sources (D2/skill-authoring, corpus import contract).

Skills live under two roots sharing one flat name namespace:

- ``knowledge/skills/<category>[/<subcategory>]/<skill>/SKILL.md``
- ``methodology/workflows/<skill>/SKILL.md`` (process skills)

Errors: frontmatter parses; ``name`` is kebab-case and equals the directory;
``description`` present; globally unique slug; correct placement; no nested
SKILL.md; local markdown links resolve.

Description length is enforced by :mod:`engine.validators.skill_quality`.

#### `def discover_skills(root: Path) -> list[Path]`

All ``SKILL.md`` under every skill root.

#### `def validate(root: Path) -> list[str]`

Return a list of error strings; empty list means valid.

#### `def warnings(root: Path) -> list[str]`

No non-blocking findings are currently defined for skill structure.

### `engine/validators/specialty.py`

Validate that every canonical agent has one exclusive specialty (agent-roles).

An agent is one role on one domain. Three machine-checkable consequences:

- the body carries a ``## Responsibility boundaries`` section, so a reader and a
  router can tell what the agent does not own;
- every owner named in backticks in that section is an agent that exists, so a
  retired or renamed agent cannot linger as an owner;
- no agent's skills are (almost) wholly contained in another agent's skills,
  which is how two roles that should be one (or one a subset of the other)
  show up in the data. Baseline practice skills that nearly every agent loads
  do not count towards the overlap.

#### `def validate(root: Path) -> list[str]`

Return a list of error strings; empty list means valid.

### `engine/verify/ledger.py`

Tri-state, fail-closed completion ledger (evidence standard).

A ledger records one status per claim and derives one overall status. The rule is
fail-closed: ``fail``, ``unknown``, ``unsupported``, ``truncated`` and ``skipped``
NEVER aggregate to ``pass``. A ``pass`` claim must cite at least one piece of
evidence — a missing id injects an ``unknown``, it does not round up.

#### `def build(records: list[dict]) -> dict`

Build a ledger from claim records; derive the overall status fail-closed.

#### `def validate(ledger: dict) -> list[str]`

Return ledger errors; empty means well-formed and self-consistent.

### `engine/verify/unknowns.py`

Revisioned residual-unknown registry (evidence standard).

An unknown is not a TODO: it is a record of what is not yet known, which evidence
supports and contradicts it, what class of evidence would settle it, and how many
probes are recommended. Every update is a new revision, and a resolved-verified
unknown must cite evidence — absence is never a pass.

#### `def build(question: str, severity: str='medium', required_authority: str='') -> dict`

Create a new, open unknown at revision 1.

#### `def update(entry: dict, expected_revision: int) -> dict`

Return a new revision, or raise when ``expected_revision`` is stale.

#### `def validate(entry: dict) -> list[str]`

Return registry-entry errors; empty means well-formed.

### `scripts/coacus.py`

Coacus thin CLI: generate | check | validate | refresh.

Deterministic build tooling for the framework (generated-artifacts, secrets-portability, generated-artifacts).

Validation is split in two layers:
- SOURCE errors (agents, skills, hygiene) gate ``generate`` — invalid canonical
  sources never produce committed artifacts.
- ARTIFACT errors (discovery manifests, provenance) validate the GENERATED
  outputs. They run AFTER writing in ``generate`` (a stale discovery
  fingerprint is exactly what regeneration fixes), and alongside sources in
  ``validate``.

#### `def source_errors(root: Path) -> list[str]`

Canonical-source contract violations (block generation).

#### `def artifact_errors(root: Path) -> list[str]`

Generated-artifact violations (checked after writing / on validate).

#### `def cmd_generate(_args: argparse.Namespace | None=None, root: Path | None=None) -> int`

Regenerate every derived artifact; return a non-zero exit on failure.

#### `def cmd_check(_args: argparse.Namespace | None=None, root: Path | None=None) -> int`

Fail if any generated artifact has drifted from its source.

#### `def cmd_toon(args: argparse.Namespace) -> int`

Validate a TOON handoff payload file; print errors and return the exit code.

#### `def cmd_completeness(_args: argparse.Namespace | None=None, root: Path | None=None) -> int`

Reconcile the corpus against its sources; fail if anything is unreconciled.

#### `def cmd_refresh(_args: argparse.Namespace | None=None, root: Path | None=None) -> int`

Re-hash drifted provenance targets; fail if the manifest stays inconsistent.

#### `def cmd_verify_ledger(args: argparse.Namespace) -> int`

Validate a completion ledger JSON file (evidence standard, fail-closed).

#### `def cmd_freshness(args: argparse.Namespace, root: Path | None=None) -> int`

Read-only, offline inventory of moving version pins (version-freshness).

#### `def cmd_validate(_args: argparse.Namespace | None=None, root: Path | None=None) -> int`

Run the schema and hygiene validators; fail on any error.

#### `def main(argv: list[str] | None=None) -> int`

Parse arguments and dispatch to the selected subcommand.

### `scripts/coacus_bench_retrieval.py`

Offline retrieval benchmark for Coacus router and catalog search.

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

#### `def load_jsonl(path: Path) -> list[dict[str, Any]]`

Load newline-delimited JSON objects from ``path``.

#### `def check_split_overlap(queries: list[dict[str, Any]]) -> list[str]`

Return any stemmed token-bag overlaps between ``dev`` and ``test`` splits.

#### `def dcg_at_k(relevances: list[int], k: int=5) -> float`

Compute Discounted Cumulative Gain at ``k``.

#### `def ndcg_at_k(ranked_doc_ids: list[str], qrels: dict[str, int], k: int=5) -> float`

Compute Leaf nDCG@k for one query against graded qrels.

#### `def mrr_at_k(ranked_doc_ids: list[str], qrels: dict[str, int], k: int=5) -> float`

Compute Reciprocal Rank at ``k`` (first doc with relevance >= 1).

#### `def hit_at_1(ranked_doc_ids: list[str], qrels: dict[str, int]) -> float`

Return 1.0 if top-1 result has relevance >= 1, else 0.0.

#### `def estimate_tokens(texts: list[str]) -> float`

Estimate token footprint of returned candidate snippets (~4 chars/token).

#### `def compute_snr(leaf_ndcg5: float, oos_admit_rate: float, token_tax: float) -> float`

Compute Signal-to-Noise Ratio combining Leaf nDCG@5, OOS admit, and TokenTax.

#### `def paired_bootstrap(base_scores: list[float], head_scores: list[float], *, iterations: int=BOOTSTRAP_ITERATIONS, seed: int=42) -> dict[str, float]`

Paired bootstrap mean delta and 95% confidence interval.

#### `def evaluate_corpus(root: Path, dataset_root: Path | None=None, *, split: str | None=None) -> dict[str, Any]`

Run the offline retrieval benchmark against ``root``.

#### `def main(argv: list[str] | None=None) -> int`

Parse CLI arguments and run the offline retrieval benchmark.

### `scripts/coacus_bootstrap.py`

Create the Coacus virtual environment and install a verified harness.

#### `def bootstrap(root: Path, harness: str) -> int`

Install the requested harness with the repository virtual environment.

#### `def main(argv: list[str] | None=None, root: Path | None=None) -> int`

Parse the harness target and run the shared Python bootstrap.

### `scripts/coacus_catalog_mcp.py`

Serve the installed Coacus catalog to Antigravity over MCP stdio.

The runtime reads one deterministic index generated by the installer. It does
not scan the corpus on each request; source files are opened only on demand.

#### `class Catalog`

Read the prebuilt index or repository corpus and resolve capability files safely.

- `def search(self, query: str, kind: str='all', limit: int=MAX_RESULTS) -> list[dict]` — Return a deterministic, bounded list of matching capabilities.
- `def get(self, name: str, kind: str) -> dict` — Return a canonical body and metadata for one exact capability.
- `def get_reference(self, name: str, relative_path: str, kind: str='skill') -> dict` — Read a referenced sibling file without permitting path escape.

#### `def handle_message(message: dict, catalog: Catalog) -> dict | None`

Handle one MCP JSON-RPC message; return None for notifications.

#### `def serve(input_stream: TextIO, output_stream: TextIO, catalog: Catalog) -> None`

Serve newline-delimited JSON-RPC messages over MCP stdio.

#### `def main(argv: list[str] | None=None) -> int`

Start the server from the installed plugin directory or repo root.

### `scripts/coacus_design_lint.py`

Coacus Design Linter CLI: Detect AI-slop visual anti-patterns in frontend code.

Portable Python 3.10+ standard library script. Zero external dependencies.
Usage:
    python3 scripts/coacus_design_lint.py <file-or-directory> [--strict] [--json]
    python3 scripts/coacus_design_lint.py --test

#### `def main(argv: list[str] | None=None) -> int`

CLI entry point for scanning frontend code for design anti-patterns.

### `scripts/coacus_eval.py`

Behavior-eval runner for Coacus (testing).

Deterministic by default; live evaluation is opt-in.

    # static validation only (safe for CI, no LLM, no network)
    python3 scripts/coacus_eval.py validate

    # live run against a harness CLI installed locally
    python3 scripts/coacus_eval.py run [--scenario <id>] [--harness codex]
        [--judge-cmd "<command that reads the transcript on stdin>"]
        [--judge-agent]            # unsupported; fails closed

Live scenarios drive a real agent CLI, so they need the CLI + credentials and
run outside CI. Each harness declares its non-interactive invocation in
`harnesses/<h>/harness.json` (`live_cli`); a harness without one is reported as
`NO_RUNNER`. `--harness` overrides the scenario's target so one scenario can be
exercised against any locally installed live CLI. Deterministic checks
(`contains`/`not_contains`/`regex`) run on the captured transcript; the `rubric`
is passed to the judge.

Legacy `--judge-cmd` input is {"scenario": {...}, "transcript": "..."}; an
explicit VERDICT: PASS or VERDICT: FAIL is required; unrecognized output fails.
For judge_required scenarios input includes instructions, scenario, and a
transcript object with trust, encoding, truncated, and base64 fields. Output
must be exactly {"verdicts": [true, ...]}, one boolean per rubric in order.
Judge commands are trusted by the operator, not sandboxed. `--judge-agent` is
unsupported because tool-free isolation is not verified.

#### `def validate_transcript_calibration(root: Path) -> list[str]`

Validate optional golden_transcript (100% pass) and antipattern_transcript (0% pass).

#### `def summarize_paired(records: list[dict]) -> dict`

Compute paired unguided-vs-guided summary metrics and diagnostic flags.

#### `def cmd_validate(root: Path) -> int`

Statically validate every eval scenario; return non-zero on any error.

#### `def cmd_run(root: Path, scenario_id: str | None, judge_cmd: str | None, judge_agent: bool, timeout: float, harness: str | None=None, paired: bool=False) -> int`

Run scenarios live and report check/judge results; fail if any did not pass.

#### `def main(argv: list[str] | None=None) -> int`

Parse arguments and dispatch to ``validate`` or ``run``.

### `scripts/coacus_governor.py`

Thin CLI over the concurrency governor (orchestration-governance).

Mirrors the reference command surface so harness adapters (the OpenCode gate
plugin) can call it directly:

    coacus_governor.py acquire <caller> [orchestrator-yes|no] [timeout-secs] [max-total] [--owner-pid PID] [--lease SECS]
    coacus_governor.py renew   <caller> --token TOKEN [--lease SECS]
    coacus_governor.py release <caller> [--token TOKEN]
    coacus_governor.py fail    <caller> [--token TOKEN]
    coacus_governor.py reclaim
    coacus_governor.py paused
    coacus_governor.py status  [max-total] [--all]
    coacus_governor.py reset

Every command works on one scope: ``--scope``, else ``COACUS_GOVERNOR_SCOPE``,
else ``global``. Pass the harness name (``claude-code``, ``codex``,
``opencode``, ``antigravity``) so each harness keeps its own ledger and limit.

``acquire`` prints the token on success (exit 0) or nothing (exit 1) when the
cap stayed saturated past the timeout. ``renew`` exits 1 when the row is gone.

#### `def main(argv: list[str] | None=None) -> int`

Parse arguments and run the requested governor action.

### `scripts/coacus_governor_hook.py`

Coacus governor hook for Antigravity (cross-platform, stdlib only).

Bridges Antigravity lifecycle hooks to the shared Coacus governor.
The payload on stdin is protojson camelCase:
toolCall.id, toolCall.name, toolCall.args, conversationId, rootConversationId,
stepIdx, result, error.
  - pretool : acquire a slot correlated by toolCall.id before a subagent spawn;
              allow manage_subagents list/kill/kill_all without acquiring.
  - posttool: bind the spawned child conversationId to the acquired slot, or
              release/park the slot if the spawn itself failed; release slots
              when manage_subagents kill/kill_all succeeds.
  - stop    : release (or park on 429) the child subagent's slot when its
              conversation finishes.
  - renewal : a tool call made inside a tracked child conversation renews that
              child's lease, so a working subagent keeps its slot while a slot
              whose Stop was lost expires with its lease.
  - preinv  : inject the concurrency budget + retry contract.

#### `def main() -> int`

Execute governor hook actions based on CLI mode and stdin protojson.

### `scripts/coacus_guard.py`

Coacus guardrail runtime: evaluate PAER policies for one lifecycle event.

The generated native hooks (shape A Python commands, shape B JS plugins) call this
CLI with the harness name and the bound event; the harness pipe the trigger
payload on stdin. The CLI:

1. reads the payload,
2. maps the tool call to a canonical ACTION (verb + resource),
3. evaluates the active policies (``engine.guardrail.evaluate``),
4. emits the harness-native effect JSON.

Failure semantics (D4): a decision the evaluator could not make is governed by
the matched policy's ``on_decision_failure``; a failure of this process itself
(no python3, malformed payload) degrades to ``on_mechanism_failure`` (default
allow) plus an advisory, so a broken guardrail cannot brick a session.

Events: ``tool.pre`` decides, blocks and may ask; ``prompt.submit`` can block a prompt;
``tool.post`` can only add a note for the model (ADR 0016, ADR 0018); any other event
answers "no opinion". On OpenCode an ``ask`` for a read or write is decided through the permission ``evaluate``
hook, and the harness approves it by itself under ``--auto``.

An ``ask`` decision is rendered as ``ask`` only when the operator opted in with
``COACUS_GUARD_ASK=1`` AND the harness declares a human channel for the event
(``can_ask`` and ``can_block`` in ``harness.json``). ``COACUS_GUARD_NO_ASK`` and a
set ``CI`` variable always win and force the degradation. In every other case
(the default, no capability data, a harness without a human channel) it degrades
to the matched policy's ``on_ask_unavailable``, which fails closed to ``deny`` when
absent or invalid. The hook payload carries no headless or subagent signal, so
asking is opt-in: a run with no human present cannot be detected from here.

Always exits 0: the decision travels in the JSON, not the exit code (OpenCode has
no exit code; Claude's exit-2 path is reserved for the explicit deny render).

#### `def run(harness: str, event: str, payload_text: str, root: Path, channel: str='default') -> str`

Evaluate one event and return the native effect JSON (never raises).

``channel`` is ``default`` except for OpenCode, whose plugin calls the guard
from ``tool.execute.before`` (``before`` when an evaluate hook is registered) and
from the permission ``evaluate`` hook (``evaluate``).

#### `def main(argv: list[str] | None=None) -> int`

Parse args, evaluate, print the native effect JSON, exit 0.

### `scripts/coacus_import.py`

Coacus corpus importer (F6).

Imports the source corpora into the repository per `templates/import/import-manifest.json`,
recording provenance in `sources.lock.json` (provenance) and leaving content in
its original language with `transform: [..., "pending-translation"]` (english-only:
PT-BR imports are translated in tracked batches).

    python3 scripts/coacus_import.py plan      [--source skills|superpowers|agents]
    python3 scripts/coacus_import.py apply     [--source ...]

`plan` writes nothing and prints the actions; `apply` performs the copy and
updates `sources.lock.json`. The import is idempotent: re-running refreshes the
target and the provenance entry (dedup keyed on source repo/commit/path).

Superpowers workflows are curated. Its source entries are consultative and
excluded from automatic imports. The legacy normalization command reports that
automatic normalization is disabled.

#### `def plan_skills(manifest: dict) -> list[dict]`

Plan the import (or exclusion) of every source skill into the taxonomy.

#### `def plan_superpowers(manifest: dict) -> list[dict]`

List the upstream workflows as consultative exclusions.

#### `def plan_agents(manifest: dict) -> list[dict]`

Plan agent imports, applying the manifest's merge and exclusion rules.

#### `def doc_title(doc) -> str`

Return the first ``# `` heading of a parsed document, or an empty string.

#### `def apply_actions(manifest: dict, actions: list[dict]) -> list[dict]`

Execute the planned actions and return the recorded provenance entries.

#### `def main(argv: list[str] | None=None) -> int`

Parse arguments and run the ``plan``, ``apply`` or ``normalize`` action.

### `scripts/coacus_improve.py`

Coacus self-improvement CLI (thin dispatch over ``engine.improve``).

OPT-IN and fail-open (P2): the loop does nothing unless invoked here, and it
never touches the deterministic build contract (``generate``/``check``). In v1 it
only PROPOSES; promotion is a human PR.

Usage:
    python3 scripts/coacus_improve.py run --transcript <path.jsonl> [--source transcript]
    python3 scripts/coacus_improve.py status

#### `def cmd_run(args: argparse.Namespace) -> int`

Run the improvement pipeline once and print the summary.

#### `def cmd_status(args: argparse.Namespace) -> int`

Report the availability of each episodic source on this machine.

#### `def main(argv: list[str] | None=None) -> int`

Parse arguments and dispatch to the selected subcommand.

### `scripts/coacus_install.py`

Coacus installer: activate rendered artifacts into a harness.

The repository GENERATES the per-harness artifacts (session-start-bootstrap); this script
INSTALLS them into a harness's own discovery locations. It is explicit and
idempotent — nothing runs at session start, and it never rewrites a harness
config file wholesale.

Mechanisms (verified against vendor docs, see docs/install.md):

- opencode    plugin -> <config_dir>/plugins/coacus.js  (`__COACUS_ROOT__`
              substituted) + governor gate, plus skill trees under
              <config_dir>/skills/ and agents under <config_dir>/agent/.
- claude-code skills   -> <config_dir>/skills/<skill>/  (documented personal path;
              real files land once in the shared ~/.agents/skills tree and a
              symlink per skill is placed here, unless --skills-mode copy)
              agents   -> <config_dir>/agents/<name>.md
              hook     -> plugin staged at <config_dir>/plugins/coacus/ with the
              JSON payload at bootstrap/session-start.json (matching hooks.json).
- antigravity plugin (manifest + compact rule + native agent selectors +
              on-demand catalog MCP by default; full native profile optional) ->
              <config_dir>/config/plugins/coacus/; activation is by directory,
              so no registry edit is needed.
- codex       skills   -> ~/.agents/skills/<skill>/  (Codex scans .agents/skills,
              not ~/.codex/skills); agents -> <config_dir>/agents/<name>.toml;
              plus the SessionStart hook at <config_dir>/hooks.json.

Usage:
    python3 scripts/coacus_install.py <harness|all> [--dry-run] [--uninstall]
    python3 scripts/coacus_install.py opencode --config-dir /tmp/oc

A manifest (`coacus-install.json`) is written next to each target so re-runs
are idempotent and `--uninstall` removes exactly what was installed.

Partial installs keep the session-start skills budget small: a harness that
indexes every skill pays for every description. Filter with `--only` (top-level
category, applied to skills and agents), `--skills` (skill name glob) and/or
`--agents` (agent name glob); `--list` prints what is available.

    python3 scripts/coacus_install.py codex --only security,engineering
    python3 scripts/coacus_install.py codex --skills 'lang-python,framework-*'
    python3 scripts/coacus_install.py codex --agents 'qa-*,*-architect'
    python3 scripts/coacus_install.py codex --list

#### `class Symlink`

An installed path that is a symbolic link to ``target`` (absolute).

A harness that scans its OWN skill home (Claude Code's ``~/.claude/skills``)
but shares the canonical ``~/.agents/skills`` tree gets a symlink per skill
instead of a second real copy. Single source of truth, and Orca's skill list
(which scans both homes) collapses the duplicate to one entry.


#### `def default_config_dir(harness: str, home: Path) -> Path`

Return the default config directory for ``harness`` under ``home``.

#### `def harness_present(harness: str, home: Path | None=None) -> bool`

True when ``harness`` appears installed on this machine.

Detection is by the harness's own environment variable, its executable on
PATH, or its Desktop/IDE installation paths.

#### `def discover_skills(root: Path, only: list[str] | None=None, skills: list[str] | None=None) -> list[Path]`

All skill directories (the parent of a SKILL.md) in the repository.

``only`` keeps skills whose path under its root contains one of the given
category tokens (matched against every path segment, so both ``domains`` and
``academic`` select the academic skills). ``skills`` keeps skills whose
directory name matches one of the given fnmatch globs. Both filters are
OR-ed within their own list and AND-ed with each other; an empty filter is
no filter.

#### `def list_skills(root: Path) -> dict[str, object]`

Inventory for `--list`: categories and skill names, no harness needed.

#### `def discover_agents(root: Path, only: list[str] | None=None, agents: list[str] | None=None) -> list[Path]`

All canonical agent sources: knowledge/agents/<category>/<name>/.

``only`` keeps agents whose path under ``knowledge/agents`` contains one of
the given category tokens (matched against every path segment). ``agents``
keeps agents whose directory name matches one of the given fnmatch globs.
Both filters are OR-ed within their own list and AND-ed with each other; an
empty filter is no filter. ``--skills`` never narrows agents.

#### `def ask_warnings(root: Path, harnesses: list[str], extra_docs: list[dict] | None=None, user_dir: Path | None=None, environ: dict[str, str] | None=None) -> list[dict]`

Return one warning per enabled ``ask`` policy that will degrade on a harness.

The directories read are the ones the runtime guard loads: the repository
policies, the machine-local policy directory (``COACUS_POLICY_DIR`` or the
per-user default) and ``extra_docs`` generated during this run. An ``ask``
degrades to its ``on_ask_unavailable`` when asking is off (``COACUS_GUARD_ASK``
is not ``1``) or the harness cannot ask for ``tool.pre``. A degradation to
``allow`` is flagged because it fails open. Only enabled policies count.

#### `def plan(harness: str, root: Path, config_dir: Path, only: list[str] | None=None, skills: list[str] | None=None, agents: list[str] | None=None, skills_mode: str='link', antigravity_profile: str='on-demand', python_executable: str | None=None, base_executable: str | None=None) -> list[tuple[Path, FileContent]]`

Compute the files to install for ``harness`` under the given filters.

Returns ``(target, content)`` pairs; nothing is written. ``only`` selects by
category across skills and agents; ``skills``/``agents`` narrow each tree by
name glob. Shared by ``install``, ``verify`` and ``uninstall``.

#### `def install(harness: str, root: Path, config_dir: Path, dry_run: bool, only: list[str] | None=None, skills: list[str] | None=None, agents: list[str] | None=None, allow_advisory: bool=False, force: bool=False, codex_skill_profile: str='compact', skills_mode: str='link', lock_skills: bool | None=None, extra_policy_docs: list[dict] | None=None, antigravity_profile: str='on-demand', legacy_backup_dir: Path | None=None) -> dict[str, object]`

Install a harness and write its manifest; report files written.

With ``dry_run``, returns the plan without touching disk. Every target is
containment-checked first, so an install never writes outside the allowed
roots (see ``_assert_contained``).

Enforcement is refused, not degraded (D3): a ``deny`` policy the harness
cannot block aborts the install unless ``allow_advisory`` records the
downgrade explicitly.

Detection is a gate (D13): a harness that is not present on this machine is
SKIPPED, never populated — unless ``force`` is set to provision ahead of the
harness's own installation.

#### `def verify(harness: str, root: Path, config_dir: Path) -> dict[str, object]`

Compare an installed harness against the repository, read-only.

Reports canonical component counts, the install root, and any file that is
missing or has drifted from the repository. Exits non-zero (via the caller)
when the harness is not installed or drift is found. The counts come from
the plan the installer would write — never inferred — so a report can quote
this output verbatim.

#### `def uninstall(harness: str, root: Path, config_dir: Path, dry_run: bool=False, only: list[str] | None=None, skills: list[str] | None=None, agents: list[str] | None=None) -> dict[str, object]`

Remove the recorded install, staying inside the allowed roots.

Without ``only``, ``skills`` or ``agents`` the whole install is removed. With
any of them only the matching recorded files are removed (partial removal):
the manifest keeps the rest and remembers what was removed, so ``--verify``
does not report it as missing. Merged configuration is left in place by a
partial removal.

Retired harnesses require a matching manifest and support full removal only.

Deletion is gated on containment under ``config_dir`` or the shared
``<config_dir>/../.agents`` tree — not on membership in a freshly re-derived
plan, which would orphan a file whose repository source was deleted after
install. Files still claimed by another harness's manifest (the shared
``.agents/skills`` tree) are skipped, so removing one install preserves the
others. Paths outside the allowed roots are skipped as well.

#### `def browser_policy_step(root: Path, mode: str, policy_dir: Path, primary: str | None=None, fallback: str | None=None, dry_run: bool=False, ask=input, say=print) -> dict[str, object]`

Detect installed browsers, choose primary/fallback and write the policy.

``mode`` is ``off`` (do nothing), ``auto`` (preference order, no fallback),
``prompt`` (interactive) or ``select`` (explicit ``primary``/``fallback``).
The generated policy is machine-local (D2: opt-in, never changes behaviour
unasked) and is returned alongside a summary so the installer can check it
can be enforced on each harness before writing anything.

#### `def self_protection_step(root: Path, mode: str, policy_dir: Path, dry_run: bool=False, ask=None, say=print) -> dict[str, object]`

Decide and write the guard self-protection policy.

``mode`` is ``off`` (do nothing), ``on`` or ``prompt`` (an interactive question whose
default answer is No). Like every generated policy it is machine-local and opt-in
(ADR 0006), and the question says how to release an edit that is legitimate.

#### `def main(argv: list[str] | None=None, root: Path | None=None) -> int`

Parse arguments and run install, uninstall, verify or list.

### `scripts/coacus_mcp_install.py`

Register the optional local Coacus search MCPs with a harness.

#### `def read_config(path: Path) -> dict`

Read a JSON object, treating only a missing file as empty.

#### `def search_servers(root: Path, selected: tuple[str, ...]) -> dict[str, list[str]]`

Resolve the selected stdio launch commands from the rendered manifests.

#### `def registration_command(harness: str, name: str, launch: list[str]) -> list[str]`

Build a native CLI registration command without a shell.

#### `def pending_servers(path: Path, servers: dict[str, list[str]], *, migrate_legacy: bool=False) -> tuple[dict, dict[str, list[str]]]`

Skip identical registrations and protect conflicting names in JSON configs.

#### `def register_desktop(path: Path, servers: dict[str, list[str]]) -> None`

Merge registrations into a desktop MCP configuration atomically.

#### `def desktop_config_path(home: Path) -> Path`

Prefer an existing desktop config or the detected package's config directory.

#### `def main(argv: list[str] | None=None) -> int`

Register selected search MCPs or preview the registration without writing.

### `scripts/coacus_route.py`

Select agents for a prompt (routing) — manual and automated modes.

    coacus_route.py "<prompt>" [--top N] [--all] [--raw] [--min-score X] # Mode A
    coacus_route.py --list [--category C] [--grep TERM]                  # Mode M
    coacus_route.py --agents name1,name2                                # Mode M

Mode A (automated curation) ranks the agents against the prompt and presents
the best candidates. In interactive terminals, output is formatted ergonomically
using Cognitive UX Laws (Fitts's Law quick actions, Cowan 4±1 chunking, Von Restorff
isolation, and Hick's Law progressive disclosure). When piped or given --raw, it prints
standard TSV: ``score<TAB>name<TAB>category<TAB>matched``.
Mode M (manual) browses or validates an explicit selection; an unknown name is an
error with suggestions and a non-zero exit.

The command only PROPOSES; it never spawns an agent. ``--max-slots`` caps the
proposal at the governor's free slots so a caller cannot over-subscribe.

#### `def detect_harness(root: Path, environ: 'os._Environ[str] | dict[str, str]') -> str | None`

Return the harness whose session marker is set, or None.

Reads the ``session_markers`` list of ``harnesses/<name>/harness.json`` under
``root``: variables the harness sets inside a running session. The ``detection``
list is not used, because those variables can be exported shell-wide and would
name the wrong harness. Only an unambiguous match (exactly one harness) is
returned, and unreadable data is skipped.

#### `def format_candidates(candidates: list[router.Candidate], *, raw: bool=False, use_color: bool=False, total_matches: int | None=None, harness: str | None=None) -> str`

Format candidate agent proposals for CLI output.

When raw=True, outputs standard TSV (score\tname\tcategory\tmatched).
When raw=False, outputs human-first presentation with Von Restorff isolation,
Cowan chunking (4±1), and Fitts zero-distance quick action on the last line.

#### `def main(argv: list[str] | None=None) -> int`

Parse arguments and dispatch to the selected routing mode.

### `scripts/coacus_scientific_search_mcp.py`

Serve compact, token-bounded scientific literature search tools over MCP stdio.

Uses only the Python 3.10+ standard library (zero external runtime
dependencies). Enforces http/https URL schemes, 10-second timeouts, bounded
result counts (<= 10), and abstract truncation (<= 350 chars).

#### `def search_arxiv(query: str, category: str='', sort_by: str='relevance', limit: int=DEFAULT_LIMIT) -> dict[str, Any]`

Query arXiv Atom XML API and parse bibliographic metadata.

#### `def search_openalex(query: str, filter_expr: str='', sort: str='', limit: int=DEFAULT_LIMIT) -> dict[str, Any]`

Query OpenAlex works with field projection and optional polite-pool mailto.

#### `def search_crossref(query: str='', filter_expr: str='', doi: str='', limit: int=DEFAULT_LIMIT) -> dict[str, Any]`

Query Crossref works API by keywords or exact DOI lookup.

#### `def search_scielo(query: str, limit: int=DEFAULT_LIMIT) -> dict[str, Any]`

Search SciELO Brazil journal articles indexed by Crossref.

#### `def handle_message(message: dict[str, Any]) -> dict[str, Any] | None`

Handle one MCP JSON-RPC 2.0 message; return None for notifications.

#### `def serve(input_stream: TextIO, output_stream: TextIO) -> None`

Serve newline-delimited JSON-RPC 2.0 messages over MCP stdio.

#### `def main(argv: list[str] | None=None) -> int`

Run the Coacus scientific search stdio MCP server.

### `scripts/coacus_secrets.py`

Run the pinned, checksum-verified secret scanner using portable Python tooling.

#### `def install_binary(content: bytes, checksum: str, target: Path) -> None`

Reject checksum drift, then copy only the named regular executable.

#### `def stage_tracked_files(root: Path, destination: Path) -> None`

Copy tracked regular worktree files without following any symlink.

#### `def main(argv: list[str] | None=None) -> int`

Download the host's verified scanner and return its scan exit status.

### `scripts/coacus_session_start.py`

SessionStart bootstrap runner for Shape A harnesses (cross-platform, stdlib only).

Emits the exact single-key native JSON payload declared by the harness.

#### `def main(argv: list[str] | None=None) -> int`

Emit the single-key native JSON SessionStart payload.

### `scripts/coacus_skill_search.py`

Find a canonical Coacus skill without loading every skill into model context.

#### `class Skill`

One validated skill entry from the canonical catalog.


#### `def load_skills(root: Path) -> list[Skill]`

Read and validate the generated index and its canonical skill paths.

#### `def search(root: Path, query: str, top: int=10) -> list[Skill]`

Rank matching skills; prefer full-query and name matches.

#### `def show(root: Path, name: str) -> Skill`

Resolve an exact canonical skill name, rejecting ambiguity.

#### `def main(argv: list[str] | None=None) -> int`

Run the search or exact-name command and return a CLI status code.

### `scripts/coacus_vertical.py`

Architecture-SI vertical CLI: document ingestion and analysis (F6c).

Unifies the former `pdf2md` / `doc2md` / `doc-analyze` entrypoints over one
dispatcher (knowledge-ingestion):

    coacus_vertical.py ingest  <file|--dir DIR> [output] [--toc-only] [--split-chapters]
    coacus_vertical.py analyze <file|--dir DIR> [--json]
    coacus_vertical.py formats

#### `def main(argv: list[str] | None=None) -> int`

Parse arguments and dispatch to the ``ingest`` or ``analyze`` subcommand.

### `scripts/coacus_web_search_mcp.py`

Serve compact, token-bounded open web search tools over MCP stdio.

Uses only the Python 3.10+ standard library (zero external runtime
dependencies). Enforces http/https URL schemes, 10-second timeouts, bounded
result counts (<= 10), and snippet truncation (<= 280 chars).

#### `def search_duckduckgo(query: str, region: str='', time_range: str='', limit: int=DEFAULT_LIMIT) -> dict[str, Any]`

Query DuckDuckGo Lite with graceful rate-limit/CAPTCHA detection.

#### `def fetch_wikipedia(query: str, lang: str='en', limit: int=DEFAULT_LIMIT) -> dict[str, Any]`

Query Wikipedia OpenSearch and enrich results with REST summaries.

#### `def handle_message(message: dict[str, Any]) -> dict[str, Any] | None`

Handle one MCP JSON-RPC 2.0 message; return None for notifications.

#### `def serve(input_stream: TextIO, output_stream: TextIO) -> None`

Serve newline-delimited JSON-RPC 2.0 messages over MCP stdio.

#### `def main(argv: list[str] | None=None) -> int`

Run the Coacus open web search stdio MCP server.

### `scripts/sync_pencil_skills.py`

scripts/sync_pencil_skills.py — Synchronize Coacus Canonical UI Styles to Pencil (pen.dev)

Performs deterministic, lossless adaptation of all 82 pure canonical UI styles
from knowledge/skills/domains/design/ui-style-* into ~/.pencil/skills/ui-style-*/,
purges obsolete hybrid directories, updates the central catalog, and verifies
structural integrity.

Author: Coacus Autonomous Pair Programming
Contract: ADR 0008, AGENTS.md (Python standard library only)

#### `def parse_coacus_skill(path: Path) -> tuple[str, str, str, str]`

Parse Coacus SKILL.md into (slug, clean_title, canonical_desc, body).

#### `def adapt_style_content(slug: str, clean_title: str, canonical_desc: str, body: str) -> str`

Adapt canonical Coacus skill markdown for Pencil (.pen) canvas environment.

#### `def generate_pencil_catalog(styles_data: list[tuple[str, str, str]]) -> str`

Generate the full pencil-style-catalog/SKILL.md indexing all 82 styles.

#### `def do_backup(pencil_dir: Path, backup_dir: Path, dry_run: bool=False) -> None`

Create a recursive backup of ~/.pencil/skills/.

#### `def do_purge_deprecated(pencil_dir: Path, dry_run: bool=False) -> list[str]`

Purge the 7 deprecated hybrid directories from ~/.pencil/skills/.

#### `def do_sync(coacus_styles_dir: Path, pencil_dir: Path, dry_run: bool=False) -> list[tuple[str, str, str]]`

Synchronize all 82 canonical UI styles from Coacus to Pencil.

#### `def do_verify(coacus_styles_dir: Path, pencil_dir: Path) -> bool`

Verify integrity of all 82 styles in Pencil.

#### `def main() -> int`

Parse CLI arguments and dispatch the Coacus-to-Pencil style synchronization pipeline.

### `verticals/architecture_si/pipelines/analyze/analyzer.py`

Analyze Markdown documents: outline, metrics, diagrams, security keywords.

Ported from the `agente-arquitetura-si` analyzer (F6c), translated and placed
under the vertical pipeline. Dual output: human report or stable JSON, ready to
be exposed as an MCP tool.

#### `class Analysis`

Structured result of analysing one Markdown document.


#### `def analyze_markdown(file_path: str) -> Analysis`

Analyse a Markdown file and return its metrics, outline and detected terms.

#### `def human_report(analysis: Analysis) -> str`

Render an analysis as a human-readable text report.

#### `def analyze_dir(directory: str, as_json: bool) -> str`

Analyse every ``*.md`` file in ``directory``, as JSON or human reports.

### `verticals/architecture_si/pipelines/ingest/handlers/_common.py`

Shared formatting helpers for ingest handlers.

#### `def format_markdown_table(rows: List[List[str]]) -> str`

Format a 2D list of strings as a GitHub-flavored Markdown table.

#### `def write_markdown(content: str, output_path: str | None, source: str) -> str`

Write ``content`` to ``output_path``.

Default output keeps the original extension to avoid stem collisions in a
mixed directory (e.g. ``data.csv`` -> ``data.csv.md``), so ``a.txt`` and
``a.csv`` never overwrite each other.

### `verticals/architecture_si/pipelines/ingest/handlers/csv_table.py`

CSV / TSV to a Markdown table.

#### `def handle_csv(input_path: str, output_path: str | None=None) -> str`

Convert a CSV/TSV file to a Markdown table and return the written path.

### `verticals/architecture_si/pipelines/ingest/handlers/docx.py`

DOCX to Markdown (headings, paragraphs, lists, tables).

#### `def convert_docx_to_md(docx_path: str) -> str`

Convert a DOCX document's headings, paragraphs, lists and tables to Markdown.

Legacy ``.doc`` (OLE) raises ``RuntimeError`` (unsupported by python-docx).

#### `def handle_docx(input_path: str, output_path: str | None=None) -> str`

Convert a DOCX file to Markdown and return the written path.

### `verticals/architecture_si/pipelines/ingest/handlers/html.py`

HTML to Markdown, with a stdlib HTMLParser fallback when BeautifulSoup is absent.

#### `def convert_html_to_md(html_path: str) -> str`

Convert an HTML file to Markdown, preferring BeautifulSoup when present.

#### `def handle_html(input_path: str, output_path: str | None=None) -> str`

Convert an HTML file to Markdown and return the written path.

### `verticals/architecture_si/pipelines/ingest/handlers/pdf.py`

PDF to structured Markdown, with PyMuPDF → pypdf fallback (knowledge-ingestion).

Preserves the upstream behavior: TOC/bookmark map, per-page anchors, list and
code heuristics, and the ``--toc-only`` / ``--split-chapters`` options. The
dependency is auto-detected so the framework runs with either library.

#### `def clean_text(text: str) -> str`

Fix hyphenation across line breaks and normalize whitespace.

#### `def convert_pdf_with_fitz(pdf_path: str, output_path: Optional[str]=None, split_chapters: bool=False, toc_only: bool=False) -> str`

Convert a PDF to Markdown using PyMuPDF (per-page anchors, TOC map).

``toc_only`` emits just the outline; ``split_chapters`` is accepted for
interface parity with the upstream converter.

#### `def convert_pdf_with_pypdf(pdf_path: str, output_path: Optional[str]=None) -> str`

Convert a PDF to Markdown using pypdf (plain per-page text extraction).

#### `def convert_pdf_with_pymupdf4llm(pdf_path: str, output_path: Optional[str]=None) -> str`

Convert a PDF to structured Markdown using pymupdf4llm.

#### `def convert_pdf_to_markdown(pdf_path: str, output_path: Optional[str]=None, **kwargs: Any) -> str`

Convert a PDF to Markdown, selecting pymupdf4llm, PyMuPDF or pypdf by availability.

#### `def handle_pdf(input_path: str, output_path: str | None=None, **options: Any) -> str`

Convert a PDF to Markdown and return the written path.

### `verticals/architecture_si/pipelines/ingest/handlers/pptx.py`

PPTX to Markdown slides (text frames and tables).

#### `def convert_pptx_to_md(pptx_path: str) -> str`

Convert a PPTX presentation's slides to Markdown.

Legacy ``.ppt`` (OLE) raises ``RuntimeError`` (unsupported by python-pptx).

#### `def handle_pptx(input_path: str, output_path: str | None=None) -> str`

Convert a PPTX file to Markdown and return the written path.

### `verticals/architecture_si/pipelines/ingest/handlers/structured.py`

JSON / YAML to a fenced Markdown code block.

#### `def handle_structured(input_path: str, output_path: str | None=None) -> str`

Convert a JSON/YAML file to a fenced Markdown block; return the path.

### `verticals/architecture_si/pipelines/ingest/handlers/text.py`

Text-like formats: TXT, RTF, LOG, and the raw fallback.

#### `def convert_txt_to_md(txt_path: str) -> str`

Read a text-like file and return it as Markdown with an H1 title.

#### `def handle_text(input_path: str, output_path: str | None=None) -> str`

Convert a text-like file to Markdown and return the written path.
