# Orchestration Governance

**Status:** normative
**Scope:** every multi-agent run launched from or inside this repository.

## Rule

Parallel work is governed, executable and testable. No agent may spawn a subagent
without a slot acquired from the shared ledger, and ungoverned parallel spawning
is prohibited. Use exactly one acquisition per dispatch: when an adapter manages
acquisition, let it acquire and release the slot; otherwise the caller must use
the governor lifecycle. Never acquire manually in addition to the adapter.

### The governor

The concurrency governor stores slot transactions in a disk ledger. A standard
library lock adapter preserves locks on the existing ledger lock files.
It MUST be consulted before dispatching a subagent.
Adapter wiring and live enforcement must be verified for the actual host; the
existence of a hook or ledger alone does not establish enforcement.

- Concurrency is managed per harness/provider scope (`ledger-{scope}`) without a
  shared global bottleneck. An exhausted local model (e.g. Ollama cap = 2) does not
  starve cloud harnesses (Antigravity cap = 6, Claude Code cap = 8, Codex cap = 10).
- For unlisted or custom harnesses/providers, the default fallback cap is 6.
- Adapters name their scope (`opencode`, `antigravity`). Manual acquisition must
  name the harness too, with `--scope <harness>` or `COACUS_GOVERNOR_SCOPE`.
  Without either, the caller uses the shared `global` ledger, where harnesses
  that omit the scope compete for one cap. `status --all` reports every scope.
- The cap is dynamically configurable via environment variables (`COACUS_MAX_<SCOPE>`,
  `COACUS_MAX_<MODEL>`, `CLAUDE_CODE_MAX_TOOL_USE_CONCURRENCY`, `OLLAMA_NUM_PARALLEL`,
  `ORCH_MAX_CONCURRENT`) or authoritatively updated via `coacus_governor.py set-max <n> [--scope <scope>]`.
- An existing scope ledger persists its effective cap. A higher requested cap may
  raise it, but lowering configuration alone does not reduce a persisted cap;
  lower the relevant caller configuration as well as using `set-max` for a durable
  decrease. A subsequent caller with a higher resolved cap can raise it again.
  Verify the effective result with `status`.
- A caller parks as PAUSED on a 429 rate-limit and reports the backoff hint the
  orchestrator uses to retry (2s → 60s).
- The adapter releases a slot after the task when its lifecycle is supported.
- Every RUNNING slot carries a lease deadline (`GOVERNOR_LEASE_SECONDS`, default
  7200; `0` disables expiry). A holder that still observes its worker renews the
  lease. A holder that loses track of its worker stops renewing, and the ledger
  reclaims the slot when the deadline passes. A lost release therefore costs at
  most one lease period, never a permanently blocked scope.
- A slot may name an owner process (`--owner-pid`), such as a harness server
  whose exit also ends its workers. The ledger reclaims the slot as soon as that
  process exits, using the process start time to reject a reused PID. The
  short-lived acquiring CLI is never an owner.
- Reclaimed rows are listed as `RECLAIMED <caller> <reason>` (bounded history).
  A reclaim can briefly admit over-cap work if a worker outlives its lease
  without renewal. Prefer a longer lease to disabling expiry. Never reset the
  ledger or increase its cap merely to clear congestion; use `reclaim` and
  `status` to see whether a slot is really held.

The OpenCode gate treats the v2 `subagent` tool as a background dispatch,
including calls that omit a background flag. It allows fresh child sessions
on verified OpenCode releases and requires a live event subscription. The
slot stays RUNNING until a terminal event matches the structured child session
ID. A terminal event received before the tool returns is used only when the
gate also observed that child being created by the calling parent during the
dispatch. An ordinary terminal rate-limit failure parks the slot as PAUSED.
An interruption for server shutdown keeps the slot because the host can resume
the worker. The gate names the server process as owner, so a server that exits
frees its slots at once.

The gate renews the lease of every call it still tracks. A missing or
conflicting child ID, a lost event stream, or a release that still fails after
retries stops renewal, and the slot is reclaimed when its lease ends. A tool
error before child confirmation releases the slot immediately when the live
stream shows that no child was created for that parent since acquisition and no
other dispatch from that parent is pending. Otherwise the slot stops renewing
and expires with its lease. The gate denies
follow-ups to existing background sessions because a session ID alone cannot
distinguish successive executions. Use a supported foreground dispatch where
available on unverified versions.

The verified Linux releases are
[OpenCode 2.5.1](https://github.com/anomalyco/opencode/releases/tag/v2.5.1) and
[OpenCode 2.6.4](https://github.com/anomalyco/opencode/releases/tag/v2.6.4).
Isolated runs with a simulated model exercised the native `subagent` tool.
On 2.5.1 with a cap of one, the second child waited for the first child to
finish. On 2.6.4 with a cap of seven, the eighth child waited for a slot.
Both runs released all slots while the server was still running. The offline
adapter suite also exercises early, duplicate, unrelated and missing events,
shutdown interruption, and ledger failure.

The Antigravity hook correlates subagent dispatch and worker lifetime across
`PreToolUse`, `PostToolUse`, and `Stop` using `toolCall.id` and the spawned
child `conversationId`. On `PreToolUse`, recognized spawn calls require a valid
`toolCall.id` and acquire a slot from the `antigravity` ledger (denying when
the cap is saturated or the ledger is unavailable); `manage_subagents` `list`,
`kill`, and `kill_all` remain allowed. On `PostToolUse`, a spawn error releases
or parks (on 429) the slot immediately, while a successful `invoke_subagent`
binds `toolCall.id` to the child `conversationId` from `result` and keeps the
slot `RUNNING` until the child conversation emits `Stop` (handling early `Stop`
before `PostToolUse` as well) or `manage_subagents` `kill`/`kill_all` succeeds.
Missing or unidentifiable call IDs fail closed. A tool call made inside a
tracked child conversation renews that child's lease (at most once per third of
the lease), so a working child keeps its slot. A slot whose child ID was missing,
whose `Stop` was lost, or whose spawn never ran expires with its lease. Verified
live on Antigravity CLI 1.5.30 on Linux; lease renewal is covered offline.

The command surface is `scripts/coacus_governor.py`:
`acquire`, `renew`, `release`, `fail`, `reclaim`, `paused`, `status` (`--all`),
`health`, `reset`, `set-max`.

### The orchestrator

The main chat acts as orchestrator for delegated work; it need not spawn a
separate `multi-agent-orchestrator`. Delegate substantive specialist work to
routed specialists when delegation is available and permitted. A dispatched
subagent executes its bounded assignment and does not recursively orchestrate
unless explicitly tasked to coordinate.

Decompose work into dependency-aware, non-overlapping tasks. Dispatch independent
ready tasks concurrently up to the actual free governor capacity and any lower
applicable limit; queue the remainder. A proposal or status check does not reserve
a slot: each dispatch still requires acquisition. If delegation is unavailable,
prohibited, or cannot be governed, report the explicit blocker; do not silently
substitute ungoverned delegation. Follow the user's instructions on whether to
proceed inline. Delegation never grants approval for destructive, privileged,
external, or otherwise approval-gated actions; obtain required human approval.

The orchestrator:

1. Anchors the initial goal and acceptance criteria against scope drift.
2. Supervises each subagent's progress using quantitative tool caps and mentor checks.
3. Mediates conflicts through TOON evidence in `@FILES` (see
   [`toon-protocol.md`](toon-protocol.md)).
4. Intervenes or terminates a subagent that loops, drifts or acts out of scope.

Handoffs between agents MUST be TOON payloads. Free-text handoffs are
non-compliant.

### Quantitative supervision and mentor loop

The supervisor MUST enforce quantitative execution bounds:

- **Differentiated tool-call budgets**: general/deep execution agents operate under
  `MAX_GENERAL_AGENT_TOOL_CALLS = 100`, while limited/refinement/search agents operate
  under `MAX_LIMITED_AGENT_TOOL_CALLS = 20`.
- **Sliding-window loop detection**: `same_tool_limit` triggers after 3–5 identical
  consecutive calls with unchanged inputs or repetitive errors. Exceeding `total_tool_limit`
  forces an immediate pause and supervisor evaluation.
- **`<mentor_analysis>` progress checkpoint**: before redelegating or accepting completion,
  the supervisor answers a 6-question progress check:
  1. Did the subagent produce concrete artifacts or verifiable evidence?
  2. Are tools being called in a repetitive or unproductive loop?
  3. Is the subagent performing unrequested work or touching out-of-scope files?
  4. Can the question be answered directly from the existing context without further calls?
  5. Has the tool-call budget reached 80% without measurable progress?
  6. Is the next step clearly grounded in the user's initial objective?

### Hierarchical budget (advisory)

This rule is advisory: no code enforces it. The unit is tool calls, the same unit as
`MAX_*_TOOL_CALLS`, and a child never sub-delegates.

- A child's own budget is the applicable `MAX_*_TOOL_CALLS`. The parent keeps a
  reserve for its own wrap-up, 10% by default. A child receives the smaller of its own
  budget and the parent's remaining budget minus that reserve.
- The minimum a task needs is declared in its delegation brief. If the amount is below
  it, report `BLOCKED` to the human at once: a budget only goes down, so waiting does
  not help. Queue a task only when the shortfall is governor capacity, and only while
  a slot is expected to free up.
- A child that reaches its budget gets exactly one wrap-up round. It is the one
  sanctioned exception to the hard pause at `total_tool_limit`, and its calls come
  from the reserve, so the cap holds. The round writes resumable state (the
  `executing-plans` ledger) into a TOON `BLOCKED` payload. The governor slot is
  released by whoever acquired it, exactly once.
- The wrap-up runs after the 80% `<mentor_analysis>` check (question 5), never in
  its place.
- A `BLOCKED` caused by an exhausted budget is not environmental; the
  [environmental blockers](../../methodology/workflows/diagnosing-bugs/environmental-blockers.md)
  page applies only when the cause is environmental.

Adapted from patterns recorded in ADR 0009 (revision
`6337341602be6aa5860b1e83138f03bdd0b78f71`, reviewed 2026-11-17; see
[`THIRD-PARTY-NOTICES.md`](../../THIRD-PARTY-NOTICES.md)).

### Language policy: English-first and dual-channel

To maintain semantic precision in cross-model reasoning and retrieval:

- **Technical wire and memory channel (100% `en`)**: all TOON handoff payloads, tool arguments,
  vector queries, graph triples, and long-term memory entries MUST be strictly in English (`en`).
- **Human communication and reporting channel (`en` default; `en | pt-BR | es` supported)**:
  when interacting with human operators or rendering final deliverables, the supervisor supports
  the three official languages: `en` (canonical default), `pt-BR`, and `es`.

### Cryptographic evidence receipt chain

For high-assurance and security audits, multi-agent workflows MAY emit an Ed25519-signed,
hash-linked DAG of execution receipts:

```text
flow_start -> task_created -> subtask_started -> toolcall_finished -> artifact_recorded -> report_created
```

Each receipt records `receipt_id`, `parent_receipt_ids`, `event_type`, `input_hash`,
`output_hash`, and `artifact_hashes` (SHA-256). Any receipt validation failure halts downstream
processing fail-closed.

### State-through-tools context hygiene and CLI portability

To preserve LLM context windows and prevent token saturation during long-running or multi-agent sessions:

1. **State moves through tools, never context:**
   - Append-only or cumulative state files (e.g. `seen_jobs.json`, processed message IDs, triage queues, audit event streams) MUST NOT be ingested in their entirety into conversational context.
   - Agents interact with state strictly through deterministic helper CLI tools that expose filtered candidate queries, dry-run sweeps, and atomic update flags (`apply --results <temp.json>`).
2. **Cross-platform CLI I/O and process hygiene:**
   - Helper scripts written in Python MUST defensively reconfigure `sys.stdout` and `sys.stderr` to UTF-8 on Windows (`reconfigure(encoding="utf-8")`) without closing underlying binary streams.
   - Scripts that discover Python interpreters on Windows MUST detect and skip Microsoft Store `WindowsApps` 0-byte redirection stubs, resolving only fully qualified Python executables.

### Health

`coacus_governor.py health` verifies the ledger is readable and consistent. A
cross-process cap test ships with the governor; the rendered gate
`harnesses/opencode/bootstrap/governor-gate.js` enforces the same ledger from the
OpenCode adapter.

## Rationale

Multi-agent runs need bounded concurrency, deterministic rate-limit handling and a
hard ban on ungoverned spawning. A disk ledger makes governance
executable and testable rather than prose, subject to host and adapter limitations,
and adds no external broker dependency
before multi-host operation is actually required.

## Enforcement

- `scripts/coacus_governor.py` exposes the runtime command surface
  (`acquire/release/fail/paused/status/health/reset`) over
  `engine/governor/ledger.py`.
- `harnesses/opencode/bootstrap/governor-gate.js` is the OpenCode gate; it tracks
  subagent lifecycle across foreground and background via session execution events.
  `harnesses/*/harness.json` declares plugin wiring.
- `tests/test_governor.py` exercises governor behavior, including cross-process capacity
  through Python multiprocessing and a shared test contract.
- The TOON half is enforced by `engine/toon.py` via
  `python3 scripts/coacus.py toon <file>`.
