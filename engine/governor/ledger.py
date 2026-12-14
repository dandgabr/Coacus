"""On-disk concurrency governor with exclusive ledger transactions (orchestration-governance).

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
"""

from __future__ import annotations

import os
import re
import sys
import tempfile
import time
import uuid
from pathlib import Path

from engine.governor.locking import ensure_state_directory, exclusive_lock

DEFAULT_MAX_TOTAL = 6
POLL_SECONDS = 0.2
DEFAULT_LEASE_SECONDS = 7200
RECLAIM_HISTORY = 20
CALLER_RE = re.compile(r"^[A-Za-z0-9._:-]+$")

HARNESS_CONCURRENCY_MAP: dict[str, int] = {
    "ollama": 2,
    "opencode": 5,
    "antigravity": 6,
    "claude-code": 8,
    "codex": 10,
}

MODEL_CONCURRENCY_MAP: dict[str, int] = {
    "flash": 8,
    "pro": 5,
    "haiku": 10,
    "sonnet": 8,
    "opus": 4,
    "mini": 10,
}


def resolve_concurrency_cap(
    scope: str = "global",
    model: str | None = None,
    explicit_max: int | None = None,
) -> int:
    """Resolve the concurrency cap dynamically following precedence rules:

    1. Explicit max_total parameter if supplied.
    2. Model-specific environment variable (COACUS_MAX_<MODEL>).
    3. Harness-specific environment variable (COACUS_MAX_<SCOPE>).
    4. Harness-native environment variable (e.g. CLAUDE_CODE_MAX_TOOL_USE_CONCURRENCY, OLLAMA_NUM_PARALLEL).
    5. Model canonical mapping if model is known.
    6. Harness canonical mapping if scope is known in HARNESS_CONCURRENCY_MAP.
    7. Global override ORCH_MAX_CONCURRENT if set in environment.
    8. Default fallback for other/unlisted harnesses: 6.
    """
    if explicit_max is not None:
        return max(int(explicit_max), 1)

    norm_scope = (scope or "global").strip().lower()
    norm_model = (model or "").strip().lower() if model else ""

    # 2. Model-specific env var (e.g. COACUS_MAX_FLASH=8)
    if norm_model:
        model_env = f"COACUS_MAX_{norm_model.upper().replace('-', '_')}"
        if model_env in os.environ:
            try:
                return max(int(os.environ[model_env]), 1)
            except ValueError:
                pass

    # 3. Scope/Harness-specific env var (e.g. COACUS_MAX_ANTIGRAVITY=6, COACUS_MAX_CODEX=10)
    scope_env = f"COACUS_MAX_{norm_scope.upper().replace('-', '_')}"
    if scope_env in os.environ:
        try:
            return max(int(os.environ[scope_env]), 1)
        except ValueError:
            pass

    # 4. Harness-native environment variables
    if norm_scope in ("claude", "claude-code") and "CLAUDE_CODE_MAX_TOOL_USE_CONCURRENCY" in os.environ:
        try:
            return max(int(os.environ["CLAUDE_CODE_MAX_TOOL_USE_CONCURRENCY"]), 1)
        except ValueError:
            pass
    if norm_scope == "ollama" and "OLLAMA_NUM_PARALLEL" in os.environ:
        try:
            return max(int(os.environ["OLLAMA_NUM_PARALLEL"]), 1)
        except ValueError:
            pass

    # 5. Model canonical mapping
    if norm_model:
        for key, cap in MODEL_CONCURRENCY_MAP.items():
            if key in norm_model:
                return cap

    # 6. Harness canonical mapping
    if norm_scope in HARNESS_CONCURRENCY_MAP:
        return HARNESS_CONCURRENCY_MAP[norm_scope]

    # 7. Legacy ORCH_MAX_CONCURRENT
    if "ORCH_MAX_CONCURRENT" in os.environ:
        try:
            return max(int(os.environ["ORCH_MAX_CONCURRENT"]), 1)
        except ValueError:
            pass

    # 8. Default fallback for others
    return DEFAULT_MAX_TOTAL


def state_dir() -> Path:
    """The governor's state directory (``GOVERNOR_STATE_DIR`` or a runtime default)."""
    override = os.environ.get("GOVERNOR_STATE_DIR")
    if override:
        return Path(override)
    runtime = os.environ.get("XDG_RUNTIME_DIR") or tempfile.gettempdir()
    return Path(runtime) / "coacus-governor"


def default_scope() -> str:
    """The scope used when none is given: ``COACUS_GOVERNOR_SCOPE`` or ``global``."""
    return (os.environ.get("COACUS_GOVERNOR_SCOPE") or "global").strip().lower() or "global"


def _process_start_ticks(pid: int) -> str | None:
    """Return the Linux start time of ``pid`` in clock ticks, or None when unknown."""
    try:
        raw = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
    except OSError:
        return None
    fields = raw.rsplit(")", 1)[-1].split()
    return fields[19] if len(fields) > 19 else None


def owner_identity(pid: int) -> str:
    """Encode ``pid`` with its start time so a reused PID is not mistaken for it."""
    return f"{int(pid)}:{_process_start_ticks(int(pid)) or '0'}"


def _windows_process_alive(pid: int) -> bool:
    import ctypes

    process_query_limited_information = 0x1000
    still_active = 259
    kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
    handle = kernel32.OpenProcess(process_query_limited_information, False, pid)
    if not handle:
        return False
    try:
        code = ctypes.c_ulong()
        if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
            return True
        return code.value == still_active
    finally:
        kernel32.CloseHandle(handle)


def owner_alive(owner: str) -> bool:
    """Whether the owner process recorded as ``<pid>:<start-ticks>`` still runs.

    Unknown or unparsable owners count as alive, so doubt never frees a slot.
    """
    if not owner or owner == "-":
        return True
    pid_text, _, start = owner.partition(":")
    try:
        pid = int(pid_text)
    except ValueError:
        return True
    if pid <= 0:
        return True
    if sys.platform == "win32":
        try:
            return _windows_process_alive(pid)
        except Exception:
            return True
    current = _process_start_ticks(pid)
    if current is not None:
        return start in ("", "0") or current == start
    if Path("/proc/self/stat").is_file():
        return False  # Linux without /proc/<pid>: the process is gone.
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        return True
    return True


def _env_max_total(scope: str = "global", model: str | None = None) -> int:
    return resolve_concurrency_cap(scope=scope, model=model)


def _lease_seconds() -> int:
    raw = os.environ.get("GOVERNOR_LEASE_SECONDS", str(DEFAULT_LEASE_SECONDS))
    try:
        return max(int(raw), 1)
    except ValueError:
        return DEFAULT_LEASE_SECONDS


class Ledger:
    """A file-backed slot ledger serialized by an exclusive file lock."""

    def __init__(
        self,
        directory: Path | None = None,
        max_total: int | None = None,
        lease_seconds: int | None = None,
        scope: str | None = None,
        model: str | None = None,
    ):
        """Open the ledger and prepare its state directory.

        ``lease_seconds`` defaults to ``GOVERNOR_LEASE_SECONDS`` (7200); ``0``
        disables expiry. ``scope`` defaults to :func:`default_scope`.
        """
        self.scope = (scope or default_scope()).strip().lower()
        self.model = model
        self.dir = Path(directory) if directory else state_dir()
        self.requested_max = (
            int(max_total)
            if max_total is not None
            else resolve_concurrency_cap(self.scope, self.model)
        )
        self.lease_seconds = (
            max(int(lease_seconds), 0) if lease_seconds is not None else _lease_seconds()
        )
        file_suffix = "" if self.scope == "global" else f"-{self.scope}"
        self.path = self.dir / f"ledger{file_suffix}"
        self.lock_path = self.dir / f"ledger{file_suffix}.lock"
        ensure_state_directory(self.dir)
        self.lock_path.touch(exist_ok=True)

    # -- storage ---------------------------------------------------------

    def _read(self) -> tuple[int, list[str]]:
        """Return (max_total, record lines). The persisted cap is authoritative."""
        if not self.path.is_file():
            return self.requested_max, []
        max_total = self.requested_max
        records: list[str] = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            if line.startswith("MAX "):
                try:
                    max_total = int(line.split()[1])
                except (IndexError, ValueError):
                    pass
            else:
                records.append(line)
        # If an explicit higher max was requested by this instance or environment,
        # it updates the persisted cap authoritatively.
        if self.requested_max != DEFAULT_MAX_TOTAL and self.requested_max > max_total:
            max_total = self.requested_max
        return max_total, records

    def set_max(self, new_max: int) -> int:
        """Authoritatively set a new maximum concurrency cap in the ledger."""
        cap = max(int(new_max), 1)
        with exclusive_lock(self.lock_path):
            _, records = self._read()
            self._write(cap, records)
            self.requested_max = cap
            return cap

    def _write(self, max_total: int, records: list[str]) -> None:
        lines = [f"MAX {max_total}", *records]
        tmp = self.path.with_suffix(f".tmp.{os.getpid()}")
        tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
        os.chmod(tmp, 0o600)
        os.replace(tmp, self.path)  # atomic swap

    @staticmethod
    def _running(records: list[str]) -> list[list[str]]:
        return [r.split() for r in records if r.startswith("RUNNING ")]

    @staticmethod
    def _token_for(records: list[str], caller: str) -> str | None:
        for parts in Ledger._running(records):
            if len(parts) >= 4 and parts[1] == caller:
                return parts[3]
        return None

    @staticmethod
    def _validate_caller(caller: str) -> None:
        if not CALLER_RE.match(caller):
            raise ValueError(
                f"caller must match {CALLER_RE.pattern!r}, got {caller!r}"
            )

    def _expiry(self, now: float, lease_seconds: int | None = None) -> int:
        lease = self.lease_seconds if lease_seconds is None else max(int(lease_seconds), 0)
        return int(now) + lease if lease else 0

    def _sweep(self, records: list[str], now: float) -> tuple[list[str], bool]:
        """Drop RUNNING rows whose lease expired or whose owner exited."""
        kept: list[str] = []
        reclaimed: list[str] = []
        for record in records:
            if not record.startswith("RUNNING "):
                kept.append(record)
                continue
            parts = record.split()
            started = int(parts[5]) if len(parts) > 5 and parts[5].isdigit() else int(now)
            if len(parts) > 6 and parts[6].isdigit():
                expires = int(parts[6])
            else:
                expires = started + self.lease_seconds if self.lease_seconds else 0
            owner = parts[7] if len(parts) > 7 else "-"
            if expires and now >= expires:
                reclaimed.append(f"RECLAIMED {parts[1]} lease-expired {int(now)}")
            elif not owner_alive(owner):
                reclaimed.append(f"RECLAIMED {parts[1]} owner-exited {int(now)}")
            else:
                kept.append(record)
        if not reclaimed:
            return records, False
        history = [r for r in kept if r.startswith("RECLAIMED ")] + reclaimed
        others = [r for r in kept if not r.startswith("RECLAIMED ")]
        return others + history[-RECLAIM_HISTORY:], True

    # -- operations ------------------------------------------------------

    def acquire(
        self,
        caller: str,
        orchestrator: bool = False,
        timeout: float = 30.0,
        owner_pid: int | None = None,
        lease_seconds: int | None = None,
    ) -> str | None:
        """Reserve a slot. Returns the token, or None if the cap stayed full.

        ``owner_pid`` names a long-lived process whose exit also ends the
        worker; the slot is reclaimed when it exits. ``lease_seconds``
        overrides this instance's lease for the new row.
        """
        self._validate_caller(caller)
        owner = owner_identity(owner_pid) if owner_pid else "-"
        deadline = time.monotonic() + float(timeout)
        while True:
            with exclusive_lock(self.lock_path):
                max_total, records = self._read()
                now = time.time()
                records, swept = self._sweep(records, now)
                existing = self._token_for(records, caller)
                if existing:
                    if swept:
                        self._write(max_total, records)
                    return existing
                if len(self._running(records)) < max_total:
                    token = f"{caller}-{os.getpid()}-{uuid.uuid4().hex[:8]}"
                    records.append(
                        f"RUNNING {caller} {'yes' if orchestrator else 'no'} "
                        f"{token} {os.getpid()} {int(now)} "
                        f"{self._expiry(now, lease_seconds)} {owner}"
                    )
                    self._write(max_total, records)
                    return token
                if swept:
                    self._write(max_total, records)
            if time.monotonic() >= deadline:
                return None
            time.sleep(POLL_SECONDS)

    def release(self, caller: str, token: str | None = None) -> None:
        """Release caller's slot; if supplied, the token must match atomically."""
        self._validate_caller(caller)
        with exclusive_lock(self.lock_path):
            max_total, records = self._read()
            remaining = [
                r
                for r in records
                if not (r.startswith("RUNNING ") and r.split()[1] == caller
                        and (token is None or (len(r.split()) >= 4 and r.split()[3] == token)))
            ]
            if len(remaining) != len(records):
                self._write(max_total, remaining)

    def renew(self, caller: str, token: str, lease_seconds: int | None = None) -> bool:
        """Extend the lease of the caller's row held under ``token``.

        Returns False when the row is gone (released, reclaimed or replaced);
        the holder must then stop treating the slot as its own.
        """
        self._validate_caller(caller)
        with exclusive_lock(self.lock_path):
            max_total, records = self._read()
            now = time.time()
            records, swept = self._sweep(records, now)
            renewed = False
            updated: list[str] = []
            for record in records:
                parts = record.split()
                if (record.startswith("RUNNING ") and len(parts) >= 6
                        and parts[1] == caller and parts[3] == token):
                    owner = parts[7] if len(parts) > 7 else "-"
                    record = " ".join(
                        parts[:6] + [str(self._expiry(now, lease_seconds)), owner]
                    )
                    renewed = True
                updated.append(record)
            if renewed or swept:
                self._write(max_total, updated)
            return renewed

    def reclaim(self) -> list[str]:
        """Reclaim expired and orphaned rows now; return the callers reclaimed."""
        with exclusive_lock(self.lock_path):
            max_total, records = self._read()
            before = {r for r in records if r.startswith("RECLAIMED ")}
            records, swept = self._sweep(records, time.time())
            if not swept:
                return []
            self._write(max_total, records)
            return [r.split()[1] for r in records if r.startswith("RECLAIMED ") and r not in before]

    def fail(self, caller: str, attempts: int = 1, token: str | None = None) -> None:
        """Park a caller as PAUSED after a rate-limit (429) for retry.

        Idempotent: only a caller that was actually RUNNING is parked, and an
        existing PAUSED row for the same caller is replaced, not duplicated.
        """
        self._validate_caller(caller)
        with exclusive_lock(self.lock_path):
            max_total, records = self._read()
            was_running = any(
                r.startswith("RUNNING ") and r.split()[1] == caller
                and (token is None or (len(r.split()) >= 4 and r.split()[3] == token))
                for r in records
            )
            if not was_running:
                # Not holding a slot: leave the ledger untouched (do not create
                # a phantom PAUSED row, and do not drop an existing one).
                return
            records = [
                r
                for r in records
                if not (r.startswith("RUNNING ") and r.split()[1] == caller
                        and (token is None or (len(r.split()) >= 4 and r.split()[3] == token)))
                and not (r.startswith("PAUSED ") and r.split()[1] == caller)
            ]
            records.append(f"PAUSED {caller} {int(time.time())} {attempts}")
            self._write(max_total, records)

    def paused(self) -> list[dict]:
        """Callers parked for retry, with a backoff hint (2s -> 60s)."""
        with exclusive_lock(self.lock_path):
            _, records = self._read()
            result = []
            for record in records:
                if not record.startswith("PAUSED "):
                    continue
                parts = record.split()
                caller = parts[1]
                attempts = int(parts[3]) if len(parts) > 3 and parts[3].isdigit() else 1
                delay = min(2 ** attempts, 60)
                result.append({"caller": caller, "attempts": attempts, "retry_after_s": delay})
            return result

    def clear_paused(self, caller: str | None = None) -> None:
        """Drop PAUSED rows for ``caller``, or for every caller when ``None``."""
        with exclusive_lock(self.lock_path):
            max_total, records = self._read()
            if caller:
                records = [
                    r
                    for r in records
                    if not (r.startswith("PAUSED ") and r.split()[1] == caller)
                ]
            else:
                records = [r for r in records if not r.startswith("PAUSED ")]
            self._write(max_total, records)

    def status(self) -> dict:
        """Return the running/paused/slots snapshot after reclaiming dead rows."""
        with exclusive_lock(self.lock_path):
            max_total, records = self._read()
            records, swept = self._sweep(records, time.time())
            if swept:
                self._write(max_total, records)
            running = self._running(records)
            paused = [r for r in records if r.startswith("PAUSED ")]
            return {
                "scope": self.scope,
                "running": len(running),
                "paused": len(paused),
                "max": max_total,
                "orchestrator_present": any(
                    len(p) >= 3 and p[2] == "yes" for p in running
                ),
                "slots_free": max(max_total - len(running), 0),
                "ledger": records,
            }

    @staticmethod
    def scopes(directory: Path | None = None) -> list[str]:
        """Scopes with a ledger file in ``directory`` (``global`` first)."""
        base = Path(directory) if directory else state_dir()
        if not base.is_dir():
            return []
        found = []
        for path in sorted(base.iterdir()):
            name = path.name
            if name == "ledger":
                found.append("global")
            elif name.startswith("ledger-") and "." not in name:
                found.append(name[len("ledger-"):])
        return sorted(found, key=lambda s: (s != "global", s))

    def reset(self) -> None:
        """Clear every record, returning the ledger to an idle state."""
        with exclusive_lock(self.lock_path):
            self._write(self.requested_max, [])
