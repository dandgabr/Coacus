#!/usr/bin/env python3
"""Thin CLI over the concurrency governor (orchestration-governance).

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
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine.governor.ledger import Ledger, default_scope  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    """Parse arguments and run the requested governor action."""
    parser = argparse.ArgumentParser(prog="coacus-governor", description=__doc__)
    parser.add_argument(
        "action",
        choices=[
            "acquire", "renew", "release", "fail", "reclaim", "paused",
            "status", "health", "reset", "set-max",
        ],
    )
    parser.add_argument("caller", nargs="?", default="")
    parser.add_argument("orchestrator", nargs="?", default="no")
    parser.add_argument("timeout", nargs="?", type=float, default=30.0)
    parser.add_argument("max_total", nargs="?", type=int, default=None)
    parser.add_argument(
        "--scope",
        default=None,
        help="Harness or provider scope (default: COACUS_GOVERNOR_SCOPE or global)",
    )
    parser.add_argument("--model", default=None, help="Active model name (e.g. flash, pro, sonnet)")
    parser.add_argument("--token", default=None, help="Fence release, fail or renew to this acquisition token")
    parser.add_argument("--owner-pid", type=int, default=None,
                        help="Long-lived process owning the worker; its exit frees the slot")
    parser.add_argument("--lease", type=int, default=None,
                        help="Lease seconds for acquire or renew (0 disables expiry)")
    parser.add_argument("--all", action="store_true", help="With status: report every scope")
    args = parser.parse_args(argv)
    if args.token is not None and args.action not in ("release", "fail", "renew"):
        parser.error("--token is only valid for release, fail or renew")
    if args.action in ("acquire", "renew") and not args.caller:
        parser.error(f"{args.action} requires a caller")
    if args.action == "renew" and not args.token:
        parser.error("renew requires --token")
    if args.owner_pid is not None and args.action != "acquire":
        parser.error("--owner-pid is only valid for acquire")

    if args.action == "status" and args.all:
        ledger = Ledger(scope=args.scope or default_scope())
        for scope in Ledger.scopes(ledger.dir) or [ledger.scope]:
            _print_status(Ledger(directory=ledger.dir, scope=scope).status())
        return 0

    ledger = Ledger(scope=args.scope, model=args.model, max_total=args.max_total,
                    lease_seconds=args.lease)
    if args.action == "set-max":
        val = args.max_total if args.max_total is not None else (int(args.caller) if args.caller.isdigit() else 6)
        new_cap = ledger.set_max(val)
        print(f"scope={ledger.scope} max={new_cap}")
        return 0
    if args.action == "acquire":
        token = ledger.acquire(
            args.caller,
            orchestrator=args.orchestrator == "yes",
            timeout=args.timeout,
            owner_pid=args.owner_pid,
        )
        if token:
            print(token)
            return 0
        return 1
    if args.action == "renew":
        return 0 if ledger.renew(args.caller, args.token) else 1
    if args.action == "reclaim":
        for caller in ledger.reclaim():
            print(f"reclaimed {caller}")
        return 0
    if args.action == "release":
        ledger.release(args.caller or "unknown", token=args.token)
        return 0
    if args.action == "fail":
        ledger.fail(args.caller or "unknown", token=args.token)
        return 0
    if args.action == "reset":
        ledger.reset()
        return 0
    if args.action == "paused":
        for row in ledger.paused():
            print(f"{row['caller']} attempts={row['attempts']} retry_after_s={row['retry_after_s']}")
        return 0
    if args.action == "health":
        # Wiring check: ledger dir writable, lock acquirable, cap read.
        token = ledger.acquire("__health__", timeout=1.0)
        ok = token is not None
        if ok:
            ledger.release("__health__")
        status = ledger.status()
        print(
            f"health={'ok' if ok else 'fail'} dir={ledger.dir} "
            f"max={status['max']} running={status['running']}"
        )
        return 0 if ok else 1
    _print_status(ledger.status())
    return 0


def _print_status(status: dict) -> None:
    print(
        f"scope={status['scope']} running={status['running']} paused={status['paused']} "
        f"max={status['max']} orchestrator={str(status['orchestrator_present']).lower()} "
        f"slots_free={status['slots_free']}"
    )
    for line in status["ledger"]:
        print(line)


if __name__ == "__main__":
    raise SystemExit(main())
