#!/usr/bin/env python3
"""Coacus governor hook for Antigravity (cross-platform, stdlib only).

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
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path

# Add repo root to sys.path so engine can be imported directly
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

RATE_RE = re.compile(
    r"(429|Too Many Requests|rate.?limit|quota exceeded|RPM|TPM|tokens_per_minute|tokens per minute)",
    re.IGNORECASE,
)
SAFE_ID_RE = re.compile(r"^[A-Za-z0-9._:-]+$")
CHILD_CONV_RE = re.compile(r'"conversationId"\s*:\s*"([^"]+)"')
EARLY_STOP_TTL_SECONDS = 900.0
DEFAULT_ACQUIRE_TIMEOUT = 2.0


def _get_nested(data: dict, path: str):
    cur = data
    for part in path.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return None
    return cur


def _read_stdin_json() -> dict:
    try:
        content = sys.stdin.read()
        if not content.strip():
            return {}
        loaded = json.loads(content)
        return loaded if isinstance(loaded, dict) else {}
    except Exception:
        return {}


def _manage_action(payload: dict):
    args = _get_nested(payload, "toolCall.args")
    if not isinstance(args, dict):
        return None
    if "Action" in args and "action" in args and args["Action"] != args["action"]:
        return None
    return args.get("Action", args.get("action"))


def _valid_identifier(value) -> str | None:
    if not isinstance(value, str):
        return None
    if not value or any(c.isspace() or not c.isprintable() for c in value):
        return None
    return value


def _slot_id(call_id: str) -> str:
    if SAFE_ID_RE.match(call_id) and len(call_id) <= 80:
        return f"agy-{call_id}"
    digest = hashlib.sha256(call_id.encode("utf-8")).hexdigest()[:16]
    return f"agy-{digest}"


def _extract_child_conversation_id(payload: dict) -> str | None:
    result = payload.get("result")
    if isinstance(result, dict):
        return _valid_identifier(result.get("conversationId"))
    if isinstance(result, str) and result.strip():
        try:
            parsed = json.loads(result)
            if isinstance(parsed, dict):
                cid = _valid_identifier(parsed.get("conversationId"))
                if cid:
                    return cid
        except Exception:
            pass
        match = CHILD_CONV_RE.search(result)
        if match:
            return _valid_identifier(match.group(1))
    return None


def _acquire_timeout() -> float:
    raw = os.environ.get("COACUS_GOVERNOR_ACQUIRE_TIMEOUT")
    if raw is None:
        return DEFAULT_ACQUIRE_TIMEOUT
    try:
        return max(min(float(raw), 15.0), 0.0)
    except ValueError:
        return DEFAULT_ACQUIRE_TIMEOUT


def _state_paths(ledger_dir: Path) -> tuple[Path, Path]:
    return ledger_dir / "antigravity-slots.json", ledger_dir / "antigravity-slots.lock"


def _load_state(state_path: Path) -> dict:
    empty = {"calls": {}, "children": {}, "early_stops": {}}
    if not state_path.is_file():
        return empty
    try:
        data = json.loads(state_path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return empty
        calls = data.get("calls")
        children = data.get("children")
        early_stops = data.get("early_stops")
        return {
            "calls": calls if isinstance(calls, dict) else {},
            "children": children if isinstance(children, dict) else {},
            "early_stops": early_stops if isinstance(early_stops, dict) else {},
        }
    except Exception:
        return empty


def _save_state(state_path: Path, state: dict) -> None:
    tmp = state_path.with_suffix(f".tmp.{os.getpid()}")
    tmp.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    os.chmod(tmp, 0o600)
    os.replace(tmp, state_path)


def _prune_early_stops(state: dict, now: float) -> None:
    early = state["early_stops"]
    expired = [
        cid
        for cid, info in early.items()
        if not isinstance(info, dict) or (now - float(info.get("ts", 0))) > EARLY_STOP_TTL_SECONDS
    ]
    for cid in expired:
        early.pop(cid, None)


def _open_ledger():
    from engine.governor.ledger import Ledger, resolve_concurrency_cap

    scope = "antigravity"
    max_total = resolve_concurrency_cap(scope=scope)
    ledger = Ledger(scope=scope, max_total=max_total)
    return ledger, max_total


def _release_or_fail(ledger, slot: str, token: str | None, rate_limited: bool) -> None:
    if rate_limited:
        ledger.fail(slot, token=token)
    else:
        ledger.release(slot, token=token)


def _renew_child_lease(payload: dict) -> None:
    """Renew the slot of the child conversation making this tool call.

    Throttled to once per third of the lease; never blocks the tool call.
    """
    conv_id = _valid_identifier(payload.get("conversationId"))
    if not conv_id:
        return
    try:
        from engine.governor.locking import exclusive_lock

        ledger, _ = _open_ledger()
        if not ledger.lease_seconds:
            return
        state_path, lock_path = _state_paths(ledger.dir)
        if not state_path.is_file():
            return
        now = time.time()
        renewal = None
        with exclusive_lock(lock_path):
            state = _load_state(state_path)
            call_id = state["children"].get(conv_id)
            entry = state["calls"].get(call_id) if call_id else None
            if isinstance(entry, dict) and entry.get("slot") and entry.get("token"):
                last = float(entry.get("renewed", 0) or 0)
                if now - last >= ledger.lease_seconds / 3:
                    entry["renewed"] = now
                    _save_state(state_path, state)
                    renewal = (entry["slot"], entry["token"])
        if renewal:
            ledger.renew(*renewal)
    except Exception:  # nosec B110  # Renewal is best-effort; the lease bounds a miss.
        pass


def _handle_pretool(payload: dict) -> int:
    tool = _valid_identifier(_get_nested(payload, "toolCall.name"))
    if not tool:
        sys.stdout.write(json.dumps({"decision": "deny", "reason": "Unidentifiable tool call."}) + "\n")
        return 0

    if tool == "manage_subagents":
        action = _manage_action(payload)
        if action in ("list", "kill", "kill_all"):
            sys.stdout.write('{"decision": "allow"}\n')
            return 0
        if action != "spawn":
            sys.stdout.write(json.dumps({"decision": "deny", "reason": "Unknown subagent action."}) + "\n")
            return 0

    if tool not in ("invoke_subagent", "manage_subagents", "task"):
        _renew_child_lease(payload)
        sys.stdout.write('{"decision": "allow"}\n')
        return 0

    call_id = _valid_identifier(_get_nested(payload, "toolCall.id"))
    if not call_id:
        sys.stdout.write(
            json.dumps({"decision": "deny", "reason": "Governor requires a valid toolCall.id to correlate subagent dispatch."})
            + "\n"
        )
        return 0

    try:
        from engine.governor.locking import exclusive_lock

        ledger, max_total = _open_ledger()
        slot = _slot_id(call_id)
        token = ledger.acquire(slot, orchestrator=False, timeout=_acquire_timeout())
    except Exception:
        sys.stdout.write(json.dumps({"decision": "deny", "reason": "Governor ledger unavailable."}) + "\n")
        return 0

    if not token:
        sys.stdout.write(
            json.dumps(
                {
                    "decision": "deny",
                    "reason": f"Governor concurrency cap reached (max={max_total}). Wait for a running subagent to finish.",
                }
            )
            + "\n"
        )
        return 0

    parent_conv = _valid_identifier(payload.get("conversationId"))
    state_path, lock_path = _state_paths(ledger.dir)
    try:
        lock_path.touch(exist_ok=True)
        with exclusive_lock(lock_path):
            state = _load_state(state_path)
            state["calls"][call_id] = {
                "slot": slot,
                "token": token,
                "parent": parent_conv,
                "child": None,
                "tool": tool,
            }
            _save_state(state_path, state)
    except Exception:
        try:
            ledger.release(slot, token=token)
        except Exception:  # nosec B110  # Best-effort rollback on correlation state write failure.
            pass
        sys.stdout.write(json.dumps({"decision": "deny", "reason": "Governor correlation state unavailable."}) + "\n")
        return 0

    sys.stdout.write('{"decision": "allow"}\n')
    return 0


def _handle_posttool(payload: dict) -> int:
    tool = _valid_identifier(_get_nested(payload, "toolCall.name"))
    if not tool:
        sys.stdout.write("{}\n")
        return 0

    try:
        from engine.governor.locking import exclusive_lock

        ledger, _ = _open_ledger()
    except Exception:
        sys.stdout.write("{}\n")
        return 0

    err = payload.get("error") or ""
    rate_limited = bool(err and RATE_RE.search(str(err)))
    state_path, lock_path = _state_paths(ledger.dir)

    if tool == "manage_subagents":
        action = _manage_action(payload)
        if action in ("kill", "kill_all") and not err:
            to_release: list[tuple[str, str | None]] = []
            try:
                lock_path.touch(exist_ok=True)
                with exclusive_lock(lock_path):
                    state = _load_state(state_path)
                    if action == "kill":
                        args = _get_nested(payload, "toolCall.args") or {}
                        cids = args.get("ConversationIds", args.get("conversationIds"))
                        if isinstance(cids, list):
                            for raw_cid in cids:
                                cid = _valid_identifier(raw_cid)
                                if not cid:
                                    continue
                                call_id = state["children"].pop(cid, None)
                                if call_id:
                                    entry = state["calls"].pop(call_id, None)
                                    if isinstance(entry, dict) and entry.get("slot"):
                                        to_release.append((entry["slot"], entry.get("token")))
                    elif action == "kill_all":
                        parent_conv = _valid_identifier(payload.get("conversationId"))
                        if parent_conv:
                            matching = [
                                cid_key
                                for cid_key, entry in state["calls"].items()
                                if isinstance(entry, dict) and entry.get("parent") == parent_conv
                            ]
                            for call_id in matching:
                                entry = state["calls"].pop(call_id, None)
                                if isinstance(entry, dict):
                                    child = entry.get("child")
                                    if child:
                                        state["children"].pop(child, None)
                                    if entry.get("slot"):
                                        to_release.append((entry["slot"], entry.get("token")))
                    if to_release:
                        _save_state(state_path, state)
            except Exception:  # nosec B110  # PostToolUse is advisory; retain slots on state error.
                pass
            for slot, token in to_release:
                try:
                    ledger.release(slot, token=token)
                except Exception:  # nosec B110  # Best-effort release for killed worker.
                    pass
        sys.stdout.write("{}\n")
        return 0

    if tool not in ("invoke_subagent", "task"):
        sys.stdout.write("{}\n")
        return 0

    call_id = _valid_identifier(_get_nested(payload, "toolCall.id"))
    if not call_id:
        sys.stdout.write("{}\n")
        return 0

    child_conv = _extract_child_conversation_id(payload) if not err else None
    action_to_run: tuple[str, str | None, bool] | None = None
    try:
        lock_path.touch(exist_ok=True)
        with exclusive_lock(lock_path):
            state = _load_state(state_path)
            _prune_early_stops(state, time.time())
            entry = state["calls"].get(call_id)
            if isinstance(entry, dict) and entry.get("slot"):
                if err:
                    state["calls"].pop(call_id, None)
                    action_to_run = (entry["slot"], entry.get("token"), rate_limited)
                    _save_state(state_path, state)
                elif child_conv:
                    early = state["early_stops"].pop(child_conv, None)
                    if isinstance(early, dict):
                        state["calls"].pop(call_id, None)
                        action_to_run = (entry["slot"], entry.get("token"), bool(early.get("rate_limited")))
                    else:
                        entry["child"] = child_conv
                        state["children"][child_conv] = call_id
                    _save_state(state_path, state)
    except Exception:  # nosec B110  # Retain slot if correlation state cannot be updated.
        pass

    if action_to_run:
        slot, token, is_rate_limited = action_to_run
        try:
            _release_or_fail(ledger, slot, token, is_rate_limited)
        except Exception:  # nosec B110  # PostToolUse must remain non-crashing.
            pass

    sys.stdout.write("{}\n")
    return 0


def _handle_stop(payload: dict) -> int:
    conv_id = _valid_identifier(payload.get("conversationId"))
    root_conv_id = _valid_identifier(payload.get("rootConversationId"))
    if not conv_id:
        sys.stdout.write('{"decision": "stop"}\n')
        return 0

    try:
        from engine.governor.locking import exclusive_lock

        ledger, _ = _open_ledger()
    except Exception:
        sys.stdout.write('{"decision": "stop"}\n')
        return 0

    err = payload.get("error") or ""
    rate_limited = bool(err and RATE_RE.search(str(err)))
    state_path, lock_path = _state_paths(ledger.dir)
    action_to_run: tuple[str, str | None, bool] | None = None

    try:
        lock_path.touch(exist_ok=True)
        with exclusive_lock(lock_path):
            state = _load_state(state_path)
            now = time.time()
            _prune_early_stops(state, now)
            call_id = state["children"].pop(conv_id, None)
            if call_id:
                entry = state["calls"].pop(call_id, None)
                if isinstance(entry, dict) and entry.get("slot"):
                    action_to_run = (entry["slot"], entry.get("token"), rate_limited)
                _save_state(state_path, state)
            elif root_conv_id and root_conv_id != conv_id:
                state["early_stops"][conv_id] = {"ts": now, "rate_limited": rate_limited}
                _save_state(state_path, state)
    except Exception:  # nosec B110  # Stop hook must never block conversation exit.
        pass

    if action_to_run:
        slot, token, is_rate_limited = action_to_run
        try:
            _release_or_fail(ledger, slot, token, is_rate_limited)
        except Exception:  # nosec B110  # Stop hook must never block conversation exit.
            pass

    sys.stdout.write('{"decision": "stop"}\n')
    return 0


def _handle_preinv() -> int:
    try:
        ledger, max_total = _open_ledger()
    except Exception:
        ledger = None
        max_total = 6

    status_line = "unavailable"
    if ledger:
        try:
            st = ledger.status()
            status_line = (
                f"running={st['running']} paused={st['paused']} max={st['max']} "
                f"orchestrator={str(st['orchestrator_present']).lower()} "
                f"slots_free={st['slots_free']}"
            )
        except Exception:  # nosec B110  # Advisory status remains unavailable on ledger error.
            pass
    msg = (
        f"[CONCURRENCY GOVERNOR] Max concurrent agents counting the orchestrator = {max_total}. "
        f"Current ledger: {status_line}. Do not spawn a new subagent while running >= cap: "
        f"enqueue it (QUEUED) and wait for a running agent to finish. If a subagent fails with "
        f"HTTP 429 / Too Many Requests / quota, kill it, mark it PAUSED, wait until running < cap "
        f"and relaunch with exponential backoff."
    )
    sys.stdout.write(json.dumps({"injectSteps": [{"ephemeralMessage": msg}]}) + "\n")
    return 0


def main() -> int:
    """Execute governor hook actions based on CLI mode and stdin protojson."""
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode == "pretool":
        return _handle_pretool(_read_stdin_json())
    if mode == "posttool":
        return _handle_posttool(_read_stdin_json())
    if mode == "stop":
        return _handle_stop(_read_stdin_json())
    if mode == "preinv":
        return _handle_preinv()
    sys.stdout.write("{}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
