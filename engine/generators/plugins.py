"""Per-harness plugin renderers, dispatched by a data-driven kind registry (D8).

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
"""

from __future__ import annotations

import json
from pathlib import Path

_REGISTRY: dict[str, "object"] = {}


def register(kind: str, renderer) -> None:
    """Register a renderer for a plugin kind (idempotent overwrite)."""
    _REGISTRY[kind] = renderer


def registered_kinds() -> list[str]:
    """Known plugin kinds, sorted (for validators and tests)."""
    return sorted(_REGISTRY)


def native_context_json(native_key: str, event_name: str, text: str) -> str:
    """Build a single-key native JSON context payload.

    Supports a nested key (``hookSpecificOutput.additionalContext``, which needs
    ``hookEventName``) and a flat key (``additional_context``). The emitted
    object carries exactly one native context key (session-start-bootstrap).
    ``event_name`` is parameterised so a guardrail bound to ``PreToolUse`` does
    not inherit the bootstrap's ``SessionStart`` literal.
    """
    escaped = json.dumps(text)[1:-1]
    if "." in native_key:
        outer, inner = native_key.split(".", 1)
        return (
            "{\n"
            f'  "{outer}": {{\n'
            f'    "hookEventName": "{event_name}",\n'
            f'    "{inner}": "{escaped}"\n'
            "  }\n"
            "}"
        )
    return '{\n  "' + native_key + '": "' + escaped + '"\n}'


def _opencode_governor_gate() -> str:
    """Render the OpenCode governor gate."""
    return r'''// Coacus governor gate for opencode (generated — do not edit).
// Foreground calls release on tool completion. Background calls keep the slot
// until the child's execution settles or the operator reconciles the ledger.

import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { createHash, randomBytes } from 'node:crypto';

const COACUS_ROOT = "__COACUS_ROOT__";
const PYTHON = "__COACUS_PYTHON__";
const GOVERNOR = COACUS_ROOT + '/scripts/coacus_governor.py';
const MAX_TOTAL = String(process.env.ORCH_MAX_CONCURRENT ?? 5);
const VERIFIED_BACKGROUND_HOST = 'opencode v2.5.1';
const SPAWN_TOOLS = new Set(['task', 'subagent']);
const TERMINAL_EVENTS = new Set([
  'session.execution.succeeded', 'session.execution.failed',
  'session.execution.interrupted', 'session.deleted',
]);
const EARLY_EVENT_LIMIT = 128;
const RATE_LIMIT_RE = /(429|Too Many Requests|rate.?limit|quota exceeded|RPM|TPM)/i;

// Inspect bounded values locally; never log tool output.
const rateLimited = (value, depth = 0, seen = new Set()) => {
  if (typeof value === 'string') return RATE_LIMIT_RE.test(value.slice(0, 8192));
  if (!value || typeof value !== 'object' || depth >= 4 || seen.has(value)) return false;
  seen.add(value);
  try {
    let count = 0;
    for (const key in value) {
      if (++count > 64) break;
      if (Object.hasOwn(value, key) && rateLimited(value[key], depth + 1, seen)) return true;
    }
  } catch { return false; }
  return false;
};

const isSessionID = (id) => typeof id === 'string' && id.length > 0 && id.length <= 256;

const childSessionID = (result) => {
  const ids = new Set([
    result?.sessionID, result?.metadata?.sessionID, result?.metadata?.childSessionID,
    result?.output?.sessionID, result?.output?.metadata?.sessionID,
    result?.output?.metadata?.childSessionID, result?.output?.output?.sessionID,
  ].filter(isSessionID));
  return ids.size === 1 ? ids.values().next().value : undefined;
};

const exec = promisify(execFile);
const backgroundHostVerified = async () => {
  try {
    const {stdout} = await exec(process.execPath, ['--version'], {encoding: 'utf8', timeout: 3000});
    return process.platform === 'linux' && stdout.trim() === VERIFIED_BACKGROUND_HOST;
  } catch {
    return false;
  }
};

const gov = async (action, caller, timeout = '5', token = '') => {
  const { stdout } = await exec(PYTHON,
    ['-I', GOVERNOR, action, caller, 'no', timeout, MAX_TOTAL, '--scope', 'opencode', ...(token ? ['--token', token] : [])],
    { encoding: 'utf8', timeout: 70000 });
  return stdout.trim();
};

const reconciliation = (reason) => new Error(
  'Coacus governor: ' + reason + '; slot retained for reconciliation.'
);

const createGovernor = (ctx, {v2 = false, verified = false} = {}) => {
  const held = new Map();
  const children = new Map();
  const awaitingChild = new Set();
  const earlyChildren = new Map();
  let sequence = 0;
  let eventStreamActive = false;
  const controller = new AbortController();
  const instanceNonce = randomBytes(32).toString('hex');

  const callerFor = (input) => {
    if (!isSessionID(input.sessionID) || typeof input.callID !== 'string' || !input.callID) return '';
    const key = JSON.stringify([instanceNonce, input.tool, input.sessionID, input.callID]);
    return 'oc-' + createHash('sha256').update(key).digest('hex');
  };

  const finish = async (caller, entry, paused) => {
    entry.completing = true;
    try {
      await gov(paused ? 'fail' : 'release', caller, '5', entry.token);
    } catch {
      entry.completing = false;
      throw reconciliation('completion failed');
    }
    held.delete(caller);
    if (entry.child) children.delete(entry.child);
  };

  const handleEvent = async (event) => {
    const sid = event?.data?.sessionID;
    if (!isSessionID(sid)) return;
    if (event.type === 'session.created') {
      const parent = event.data.parentID;
      if (!isSessionID(parent) || ![...awaitingChild].some(entry => entry.parent === parent)) return;
      if (earlyChildren.has(sid)) return;
      if (earlyChildren.size === EARLY_EVENT_LIMIT) {
        for (const entry of awaitingChild) entry.earlyEventsLost = true;
        earlyChildren.clear();
      }
      earlyChildren.set(sid, {parent, created: ++sequence});
      return;
    }
    if (!TERMINAL_EVENTS.has(event.type)) return;
    // The host may resume an execution interrupted by server shutdown.
    if (event.type === 'session.execution.interrupted' && event.data.reason === 'shutdown') return;
    const failure = event.data.error;
    const paused = event.type === 'session.execution.failed' &&
      (failure?.status === 429 || rateLimited(failure));
    const caller = children.get(sid);
    if (!caller) {
      const early = earlyChildren.get(sid);
      if (early && early.paused === undefined) early.paused = paused;
      return;
    }
    const entry = held.get(caller);
    if (!entry || entry.completing) return;
    try {
      await finish(caller, entry, paused);
    } catch (error) {
      // Keep the association so a repeated terminal notification can retry.
      console.warn(error.message);
    }
  };

  if (typeof ctx?.event?.subscribe === 'function') {
    eventStreamActive = true;
    void (async () => {
      try {
        const stream = ctx.event.subscribe({
          types: ['session.created', ...TERMINAL_EVENTS], signal: controller.signal,
        });
        for await (const event of stream) {
          if (controller.signal.aborted) break;
          await handleEvent(event);
        }
      } catch {
        // Outstanding slots are deliberately retained if completion is unknown.
      } finally {
        eventStreamActive = false;
        earlyChildren.clear();
        if (awaitingChild.size || children.size) {
          console.warn(reconciliation('event subscription ended with background work').message);
        }
      }
    })();
  }

  const before = async (input, output) => {
    if (!SPAWN_TOOLS.has(input.tool)) return;
    const caller = callerFor(input);
    if (!caller) throw new Error('Coacus governor: missing stable session or call ID; spawn denied.');
    if (held.has(caller)) throw new Error('Coacus governor: duplicate active call ID; spawn denied.');
    const args = {...input?.input, ...input?.args, ...output?.args};
    // The v2 built-in subagent tool always dispatches asynchronously.
    const background = (v2 && input.tool === 'subagent') || Boolean(args?.background);
    if (background && (args?.sessionID || args?.task_id)) {
      throw new Error('Coacus governor: background follow-up cannot be tracked by session identity; spawn denied.');
    }
    if (background && !eventStreamActive) {
      throw new Error('Coacus governor: background subagent spawn requires event subscription support.');
    }
    if (background && !verified) {
      throw new Error('Coacus governor: background spawn denied on an unverified OpenCode version.');
    }
    const entry = {background, parent: input.sessionID};
    held.set(caller, entry);
    try {
      entry.token = await gov('acquire', caller, '30');
    } catch (error) {
      // The governor reports a clean capacity timeout with exit 1 and no output.
      if (error.code !== 1 || error.stdout !== '' || error.stderr !== '') {
        throw new Error('Coacus governor: slot acquisition failed; spawn denied; state may require reconciliation.');
      }
    }
    if (!entry.token) {
      held.delete(caller);
      throw new Error('Coacus governor: concurrency cap reached; retry after a running agent completes.');
    }
    if (!background) return;
    if (!eventStreamActive) {
      // This hook has not returned, so the tool has not started.
      await finish(caller, entry, false);
      throw new Error('Coacus governor: event subscription ended before background spawn; spawn denied.');
    }
    entry.startedAfter = sequence;
    awaitingChild.add(entry);
  };

  const after = async (input, result) => {
    if (!SPAWN_TOOLS.has(input.tool)) return;
    const caller = callerFor(input);
    const entry = held.get(caller);
    if (!entry?.token || entry.completing) return;
    if (!entry.background) {
      const paused = rateLimited(result.output);
      await finish(caller, entry, paused);
      if (paused) (result.metadata ??= {}).coacus = 'paused_rate_limit';
      return;
    }
    if (!awaitingChild.delete(entry)) return;
    const sid = childSessionID(result);
    const early = earlyChildren.get(sid);
    if (!awaitingChild.size) earlyChildren.clear();
    if (input.status === 'error' || result.error) {
      // Preserve the original tool failure for the caller and other hooks.
      console.warn(reconciliation('background tool failed before child confirmation').message);
      return;
    }
    if (!eventStreamActive || entry.earlyEventsLost || !sid || sid === entry.parent) {
      throw reconciliation('background child could not be correlated');
    }
    if (children.delete(sid) ||
        (early && (early.used || early.parent !== entry.parent || early.created <= entry.startedAfter))) {
      throw reconciliation('background child identity is ambiguous');
    }
    if (early) early.used = true;
    entry.child = sid;
    children.set(sid, caller);
    if (early?.paused !== undefined) await finish(caller, entry, early.paused);
  };

  const dispose = () => {
    eventStreamActive = false;
    controller.abort();
    earlyChildren.clear();
  };
  return {before, after, dispose};
};

export const CoacusGovernor = async (ctx) => {
  const gate = createGovernor(ctx);
  return {'tool.execute.before': gate.before, 'tool.execute.after': gate.after, dispose: gate.dispose};
};

export default {
  id: 'coacus-governor',
  server: CoacusGovernor,
  async setup(ctx) {
    const verified = typeof ctx.event?.subscribe === 'function' && await backgroundHostVerified();
    const gate = createGovernor(ctx, {v2: true, verified});
    try {
      await ctx.tool.hook('execute.before', (e) => gate.before({...e, callID: e.id}, {args: e.input}));
      await ctx.tool.hook('execute.after', (e) => {
        const result = {output: e.status === 'completed' ? e.result : e.error, metadata: e.metadata};
        return gate.after({...e, callID: e.id}, result);
      });
    } catch (error) {
      gate.dispose();
      throw error;
    }
    return gate.dispose;
  },
};
'''


def _render_governor_gate(harness: dict) -> dict[str, str]:
    """Render the governor-gate plugin files declared by a harness."""
    name = harness["name"]
    rendered: dict[str, str] = {}
    for plugin in harness.get("plugins", []):
        if plugin.get("kind") != "governor-gate":
            continue
        if name == "opencode":
            rendered[plugin["path"]] = _opencode_governor_gate()
    return rendered


def render_plugins(harness: dict, root: Path) -> dict[str, str]:
    """Render every declared plugin for a harness, by kind.

    Renders regardless of whether the harness supports a bootstrap, so a
    hooks-only harness is representable. Unknown kinds render nothing
    (test-pinned: a declared router-hook must stay inert).
    """
    rendered: dict[str, str] = {}
    if any(p.get("kind") == "governor-gate" for p in harness.get("plugins", [])):
        rendered.update(_render_governor_gate(harness))
    if any(p.get("kind") == "guardrail" for p in harness.get("plugins", [])):
        from engine.generators import guardrails as _guardrails

        rendered.update(_guardrails.render(harness, root))
    return rendered


register("governor-gate", _render_governor_gate)
