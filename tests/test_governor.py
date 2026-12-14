"""Tests for the concurrency governor (orchestration-governance)."""

from __future__ import annotations

import multiprocessing
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from engine.governor import ledger as ledger_module
from engine.governor import locking
from engine.governor.ledger import Ledger

ROOT = Path(__file__).resolve().parents[1]


def _contend_for_slot(directory: Path, caller: str, channel) -> None:
    ledger = Ledger(directory, max_total=3)
    with channel:
        channel.send("ready")
        if not channel.poll(10) or channel.recv() != "acquire":
            raise RuntimeError("Missing acquire command")
        token = ledger.acquire(caller, timeout=0)
        channel.send("acquired" if token else "full")
        if token:
            try:
                if not channel.poll(10) or channel.recv() != "release":
                    raise RuntimeError("Missing release command")
            finally:
                ledger.release(caller, token=token)


class TestGovernor(unittest.TestCase):
    def setUp(self) -> None:
        environment = patch.dict(os.environ, {})
        environment.start()
        self.addCleanup(environment.stop)
        for key in tuple(os.environ):
            if key.startswith("COACUS_MAX_") or key in {
                "CLAUDE_CODE_MAX_TOOL_USE_CONCURRENCY", "GOVERNOR_LEASE_SECONDS",
                "COACUS_GOVERNOR_SCOPE",
                "OLLAMA_NUM_PARALLEL", "ORCH_MAX_CONCURRENT",
            }:
                del os.environ[key]
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)

    def test_acquire_release_roundtrip(self) -> None:
        ledger = Ledger(self.dir, max_total=2)
        self.assertIsNotNone(ledger.acquire("a"))
        self.assertEqual(ledger.status()["running"], 1)
        ledger.release("a")
        self.assertEqual(ledger.status()["running"], 0)

    def test_ledger_does_not_read_state_when_lock_cannot_be_acquired(self) -> None:
        ledger = Ledger(self.dir)
        with (
            patch.object(ledger_module, "exclusive_lock", side_effect=OSError("Cannot lock ledger")) as lock,
            patch.object(ledger, "_read") as read,
        ):
            with self.assertRaisesRegex(OSError, "Cannot lock ledger"):
                ledger.status()
        lock.assert_called_once_with(self.dir / "ledger.lock")
        read.assert_not_called()

    def test_acquire_is_idempotent_per_exact_caller(self) -> None:
        ledger = Ledger(self.dir, max_total=2)
        self.assertEqual(ledger.acquire("a"), ledger.acquire("a"))
        self.assertEqual(ledger.status()["running"], 1)

    def test_prefix_callers_are_distinct(self) -> None:
        # Regression: "a" must not match the row of "a b".
        ledger = Ledger(self.dir, max_total=3)
        ledger.acquire("a")
        ledger.acquire("a-b")
        ledger.release("a")
        status = ledger.status()
        self.assertEqual(status["running"], 1)
        self.assertIn("a-b", status["ledger"][0])

    def test_cap_is_never_exceeded_and_matches_exactly(self) -> None:
        ledger = Ledger(self.dir, max_total=3)
        acquired = [ledger.acquire(name) for name in ("a", "b", "c")]
        self.assertTrue(all(acquired))
        self.assertIsNone(ledger.acquire("d", timeout=0.3))
        self.assertEqual(ledger.status()["running"], 3)

    def test_timeout_does_not_leak_a_slot(self) -> None:
        ledger = Ledger(self.dir, max_total=1)
        ledger.acquire("a")
        self.assertIsNone(ledger.acquire("b", timeout=0.2))
        self.assertEqual(ledger.status()["running"], 1)

    def test_blocked_acquirer_proceeds_after_release(self) -> None:
        ledger = Ledger(self.dir, max_total=1)
        ledger.acquire("a")
        polling = threading.Event()
        released = threading.Event()
        result: dict = {}

        def wait_for_release(_seconds: float) -> None:
            polling.set()
            if not released.wait(timeout=5):
                raise TimeoutError("slot holder did not release")

        def waiter() -> None:
            try:
                result["token"] = ledger.acquire("b", timeout=10)
            except Exception as exc:
                result["error"] = exc

        thread = threading.Thread(target=waiter)
        clock = Mock(wraps=time)
        clock.sleep.side_effect = wait_for_release
        with patch.object(ledger_module, "time", clock):
            thread.start()
            try:
                self.assertTrue(polling.wait(timeout=5), "waiter did not reach the full ledger")
                self.assertEqual(ledger.status()["running"], 1)
                self.assertNotIn("token", result)
                ledger.release("a")
            finally:
                released.set()
                thread.join(timeout=6)
        self.assertFalse(thread.is_alive())
        self.assertNotIn("error", result)
        self.assertIsNotNone(result.get("token"))

    def test_fail_is_idempotent_and_frees_slot(self) -> None:
        ledger = Ledger(self.dir, max_total=1)
        ledger.acquire("a")
        ledger.fail("a")
        ledger.fail("a")  # second call must not duplicate the PAUSED row
        status = ledger.status()
        self.assertEqual(status["running"], 0)
        self.assertEqual(status["paused"], 1)
        self.assertEqual(len(ledger.paused()), 1)

    def test_unmatched_release_does_not_raise_persisted_cap(self) -> None:
        ledger = Ledger(self.dir, max_total=1)
        stale = ledger.acquire("a")
        ledger.release("a", token=stale)
        token = ledger.acquire("a")
        self.assertNotEqual(stale, token)
        higher = Ledger(self.dir, max_total=3)
        before = ledger.path.read_text(encoding="utf-8")
        higher.release("a", token=stale)
        self.assertEqual(ledger.path.read_text(encoding="utf-8"), before)
        higher.release("other")
        self.assertEqual(ledger.path.read_text(encoding="utf-8"), before)
        self.assertIsNone(ledger.acquire("b", timeout=0))
        ledger.release("a", token=token)
        self.assertIsNotNone(ledger.acquire("b", timeout=0))

    def test_stale_token_cannot_release_or_pause_new_holder(self) -> None:
        ledger = Ledger(self.dir, max_total=1)
        old = ledger.acquire("a")
        ledger.release("a", token=old)
        current = ledger.acquire("a")
        self.assertNotEqual(old, current)
        ledger.release("a", token=old)
        ledger.fail("a", token=old)
        self.assertEqual(ledger.status()["running"], 1)
        self.assertEqual(ledger.status()["paused"], 0)
        ledger.fail("a", token=current)
        self.assertEqual(ledger.status()["running"], 0)
        self.assertEqual(ledger.status()["paused"], 1)

    def test_cli_acquire_requires_caller_but_status_and_reset_do_not(self) -> None:
        env = {**os.environ, "GOVERNOR_STATE_DIR": str(self.dir)}
        script = str(ROOT / "scripts" / "coacus_governor.py")
        def run(*args: str) -> subprocess.CompletedProcess:
            return subprocess.run([sys.executable, script, *args], cwd=ROOT, env=env,
                                  capture_output=True, text=True)
        for args in (("acquire",), ("acquire", "")):
            result = run(*args)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(result.stdout.strip(), "")
        self.assertEqual(Ledger(self.dir).status()["running"], 0)
        self.assertEqual(run("status").returncode, 0)
        self.assertEqual(run("reset").returncode, 0)
        self.assertEqual(run("acquire", "valid-caller").returncode, 0)

    def test_cli_token_fences_release_and_fail(self) -> None:
        import os

        env = {**os.environ, "GOVERNOR_STATE_DIR": str(self.dir)}
        script = str(ROOT / "scripts" / "coacus_governor.py")
        def run(*args: str) -> str:
            return subprocess.run([sys.executable, script, *args], cwd=ROOT, env=env,
                                  check=True, capture_output=True, text=True).stdout.strip()
        old = run("acquire", "a")
        run("release", "a", "--token", old)
        current = run("acquire", "a")
        run("release", "a", "--token", old)
        run("fail", "a", "--token", old)
        self.assertEqual(Ledger(self.dir).status()["running"], 1)
        run("fail", "a", "--token", current)
        self.assertEqual(Ledger(self.dir).status()["paused"], 1)

    def test_fail_on_unknown_caller_creates_no_paused_row(self) -> None:
        ledger = Ledger(self.dir, max_total=2)
        ledger.fail("ghost")
        self.assertEqual(ledger.status()["paused"], 0)

    def test_paused_reports_backoff(self) -> None:
        ledger = Ledger(self.dir, max_total=2)
        ledger.acquire("a")
        ledger.fail("a")
        row = ledger.paused()[0]
        self.assertEqual(row["caller"], "a")
        self.assertGreaterEqual(row["retry_after_s"], 2)

    def test_lease_expiry_reclaims_a_lost_slot(self) -> None:
        ledger = Ledger(self.dir, max_total=1, lease_seconds=60)
        ledger.acquire("holder")
        parts = ledger.path.read_text(encoding="utf-8").splitlines()[1].split()
        parts[6] = str(int(time.time()) - 1)
        ledger.path.write_text("MAX 1\n" + " ".join(parts) + "\n", encoding="utf-8")
        self.assertIsNotNone(ledger.acquire("other", timeout=0))
        records = ledger.status()["ledger"]
        self.assertIn("RECLAIMED holder lease-expired", " ".join(records))

    def test_renew_keeps_a_working_slot_and_reports_a_lost_one(self) -> None:
        ledger = Ledger(self.dir, max_total=1, lease_seconds=60)
        token = ledger.acquire("holder")
        parts = ledger.path.read_text(encoding="utf-8").splitlines()[1].split()
        parts[6] = str(int(time.time()) + 1)
        ledger.path.write_text("MAX 1\n" + " ".join(parts) + "\n", encoding="utf-8")
        self.assertTrue(ledger.renew("holder", token))
        expires = int(ledger.path.read_text(encoding="utf-8").splitlines()[1].split()[6])
        self.assertGreaterEqual(expires, int(time.time()) + 59)
        self.assertFalse(ledger.renew("holder", "stale-token"))
        ledger.release("holder", token=token)
        self.assertFalse(ledger.renew("holder", token))

    def test_disabled_lease_keeps_aged_rows_until_release(self) -> None:
        ledger = Ledger(self.dir, max_total=1, lease_seconds=0)
        token = ledger.acquire("holder")
        parts = ledger.path.read_text(encoding="utf-8").splitlines()[1].split()
        self.assertEqual(parts[6], "0")
        parts[5] = str(int(time.time()) - 86400)
        ledger.path.write_text("MAX 1\n" + " ".join(parts) + "\n", encoding="utf-8")
        self.assertIsNone(ledger.acquire("other", timeout=0))
        self.assertEqual(ledger.acquire("holder", timeout=0), token)

    def test_legacy_row_without_deadline_expires_by_reader_lease(self) -> None:
        old = int(time.time()) - 600
        (self.dir / "ledger").write_text(f"MAX 1\nRUNNING legacy no t 1 {old}\n", encoding="utf-8")
        self.assertIsNone(Ledger(self.dir, lease_seconds=3600).acquire("other", timeout=0))
        self.assertIsNotNone(Ledger(self.dir, lease_seconds=60).acquire("other", timeout=0))

    def test_exited_owner_frees_its_slots_and_live_owner_keeps_them(self) -> None:
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
        try:
            ledger = Ledger(self.dir, max_total=2)
            ledger.acquire("live", owner_pid=os.getpid())
            ledger.acquire("child", owner_pid=child.pid)
            self.assertEqual(ledger.status()["running"], 2)
        finally:
            child.kill()
            child.wait()
        status = ledger.status()
        self.assertEqual(status["running"], 1)
        self.assertIn("RECLAIMED child owner-exited", " ".join(status["ledger"]))
        self.assertIsNotNone(ledger.acquire("next", timeout=0))

    @unittest.skipUnless(Path("/proc/self/stat").is_file(), "Linux start ticks")
    def test_reused_owner_pid_is_not_mistaken_for_the_owner(self) -> None:
        ledger = Ledger(self.dir, max_total=1)
        ledger.acquire("holder", owner_pid=os.getpid())
        parts = ledger.path.read_text(encoding="utf-8").splitlines()[1].split()
        parts[7] = f"{os.getpid()}:1"
        ledger.path.write_text("MAX 1\n" + " ".join(parts) + "\n", encoding="utf-8")
        self.assertIsNotNone(ledger.acquire("other", timeout=0))

    def test_reclaim_history_is_bounded(self) -> None:
        ledger = Ledger(self.dir, max_total=50, lease_seconds=60)
        past = int(time.time()) - 1
        rows = [f"RUNNING c{i} no t{i} 1 {past} {past} -" for i in range(30)]
        ledger.path.write_text("MAX 50\n" + "\n".join(rows) + "\n", encoding="utf-8")
        self.assertEqual(len(ledger.reclaim()), 20)
        history = [r for r in ledger.status()["ledger"] if r.startswith("RECLAIMED ")]
        self.assertEqual(len(history), ledger_module.RECLAIM_HISTORY)

    def test_scope_comes_from_environment_so_harnesses_do_not_share_slots(self) -> None:
        env = {**os.environ, "GOVERNOR_STATE_DIR": str(self.dir)}
        script = str(ROOT / "scripts" / "coacus_governor.py")

        def run(scope: str, *args: str) -> subprocess.CompletedProcess:
            return subprocess.run([sys.executable, script, *args], cwd=ROOT,
                                  env={**env, "COACUS_GOVERNOR_SCOPE": scope},
                                  capture_output=True, text=True)

        self.assertEqual(run("claude-code", "acquire", "a", "no", "0", "1").returncode, 0)
        self.assertEqual(run("claude-code", "acquire", "b", "no", "0", "1").returncode, 1)
        self.assertEqual(run("codex", "acquire", "b", "no", "0", "1").returncode, 0)
        self.assertEqual(Ledger(self.dir, scope="claude-code").status()["running"], 1)
        self.assertEqual(Ledger(self.dir, scope="codex").status()["running"], 1)
        self.assertEqual(Ledger(self.dir, scope="global").status()["running"], 0)
        everything = run("global", "status", "--all").stdout
        for scope in ("scope=claude-code", "scope=codex"):
            self.assertIn(scope, everything)

    def test_cli_renew_and_reclaim(self) -> None:
        env = {**os.environ, "GOVERNOR_STATE_DIR": str(self.dir)}
        script = str(ROOT / "scripts" / "coacus_governor.py")

        def run(*args: str) -> subprocess.CompletedProcess:
            return subprocess.run([sys.executable, script, *args], cwd=ROOT, env=env,
                                  capture_output=True, text=True)

        token = run("acquire", "a", "--lease", "60").stdout.strip()
        self.assertEqual(run("renew", "a", "--token", token).returncode, 0)
        self.assertEqual(run("renew", "a", "--token", "stale").returncode, 1)
        self.assertNotEqual(run("renew", "a").returncode, 0)
        self.assertNotEqual(run("release", "a", "--owner-pid", "1").returncode, 0)
        self.assertEqual(run("reclaim").returncode, 0)

    def test_departed_acquiring_process_does_not_free_slot(self) -> None:
        code = (
            "from pathlib import Path; from engine.governor.ledger import Ledger; "
            "import sys; Ledger(Path(sys.argv[1]), max_total=1).acquire('holder')"
        )
        subprocess.run([sys.executable, "-c", code, str(self.dir)], cwd=ROOT, check=True)
        ledger = Ledger(self.dir, max_total=1)
        self.assertEqual(ledger.status()["running"], 1)
        self.assertIsNone(ledger.acquire("other", timeout=0))
        ledger.release("hold")
        self.assertIsNone(ledger.acquire("other", timeout=0))
        ledger.release("holder")
        self.assertIsNotNone(ledger.acquire("other", timeout=0))

    def test_lower_cap_does_not_reclaim_occupied_slots(self) -> None:
        ledger = Ledger(self.dir, max_total=2)
        ledger.acquire("a")
        ledger.acquire("b")
        ledger.set_max(1)
        self.assertEqual(ledger.status()["running"], 2)
        self.assertEqual(ledger.status()["slots_free"], 0)
        self.assertIsNone(ledger.acquire("c", timeout=0))
        ledger.release("a")
        self.assertIsNone(ledger.acquire("c", timeout=0))
        ledger.release("b")
        self.assertIsNotNone(ledger.acquire("c", timeout=0))

    def test_aged_paused_row_does_not_occupy_a_slot(self) -> None:
        ledger = Ledger(self.dir, max_total=1, lease_seconds=1)
        ledger.path.write_text("MAX 1\nPAUSED holder 1 1\n", encoding="utf-8")
        self.assertIsNotNone(ledger.acquire("other", timeout=0))
        self.assertEqual(ledger.status()["paused"], 1)

    def test_cap_cannot_be_raised_by_a_default_caller(self) -> None:
        Ledger(self.dir, max_total=2).acquire("a")  # persists MAX 2
        default_caller = Ledger(self.dir)  # default requested_max is 6 (DEFAULT_MAX_TOTAL)
        self.assertEqual(default_caller.status()["max"], 2)
        default_caller.acquire("b")
        self.assertIsNone(default_caller.acquire("c", timeout=0.2))

    def test_set_max_authoritatively_updates_cap(self) -> None:
        ledger = Ledger(self.dir, max_total=2)
        ledger.acquire("a")
        self.assertEqual(ledger.status()["max"], 2)
        ledger.set_max(10)
        self.assertEqual(ledger.status()["max"], 10)
        self.assertIsNotNone(ledger.acquire("b"))

    def test_scoped_ledgers_are_fully_isolated(self) -> None:
        # ollama cap is 2; antigravity cap is 6
        ollama = Ledger(self.dir, scope="ollama")
        antigravity = Ledger(self.dir, scope="antigravity")
        self.assertEqual(ollama.status()["max"], 2)
        self.assertEqual(antigravity.status()["max"], 6)

        # Fill ollama
        self.assertIsNotNone(ollama.acquire("o1"))
        self.assertIsNotNone(ollama.acquire("o2"))
        self.assertIsNone(ollama.acquire("o3", timeout=0.1))
        self.assertEqual(ollama.status()["slots_free"], 0)

        # Antigravity is unaffected
        self.assertEqual(antigravity.status()["slots_free"], 6)
        self.assertIsNotNone(antigravity.acquire("ag1"))
        self.assertEqual(antigravity.status()["slots_free"], 5)

    def test_default_cap_for_unknown_harness_is_six(self) -> None:
        custom = Ledger(self.dir, scope="unknown-custom-harness")
        self.assertEqual(custom.status()["max"], 6)

    def test_model_concurrency_resolution(self) -> None:
        flash = Ledger(self.dir, scope="antigravity", model="gemini-1.5-flash")
        self.assertEqual(flash.requested_max, 8)
        pro = Ledger(self.dir, scope="antigravity", model="gemini-1.5-pro")
        self.assertEqual(pro.requested_max, 5)

    def test_env_precedence_and_native_variables(self) -> None:
        import os
        orig = dict(os.environ)
        try:
            os.environ["COACUS_MAX_ANTIGRAVITY"] = "11"
            l1 = Ledger(self.dir, scope="antigravity")
            self.assertEqual(l1.requested_max, 11)

            os.environ["CLAUDE_CODE_MAX_TOOL_USE_CONCURRENCY"] = "14"
            l2 = Ledger(self.dir, scope="claude-code")
            self.assertEqual(l2.requested_max, 14)

            os.environ["OLLAMA_NUM_PARALLEL"] = "3"
            l3 = Ledger(self.dir, scope="ollama")
            self.assertEqual(l3.requested_max, 3)
        finally:
            os.environ.clear()
            os.environ.update(orig)

    def test_cli_set_max_action(self) -> None:
        from scripts.coacus_governor import main as gov_main
        with patch.dict(os.environ, {"GOVERNOR_STATE_DIR": str(self.dir)}):
            rc = gov_main(["set-max", "7", "--scope", "test-cli"])
        self.assertEqual(rc, 0)
        self.assertEqual(Ledger(self.dir, scope="test-cli").status()["max"], 7)

    def test_invalid_caller_is_rejected(self) -> None:
        ledger = Ledger(self.dir, max_total=2)
        with self.assertRaises(ValueError):
            ledger.acquire("bad caller\nRUNNING evil no t 1 1")

    def test_reset_clears_ledger(self) -> None:
        ledger = Ledger(self.dir, max_total=2)
        ledger.acquire("a")
        ledger.reset()
        self.assertEqual(ledger.status()["running"], 0)

    def test_orchestrator_flag_is_recorded(self) -> None:
        ledger = Ledger(self.dir, max_total=5)
        ledger.acquire("orch", orchestrator=True)
        self.assertTrue(ledger.status()["orchestrator_present"])


class TestGovernorLockCleanup(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "ledger.lock"

    def test_failed_acquire_closes_descriptor_without_unlocking(self) -> None:
        acquire = Mock(side_effect=OSError("Cannot lock ledger"))
        unlock = Mock()
        with (
            patch.object(locking, "_lock_operations", return_value=(acquire, unlock)),
            patch.object(locking.os, "close", wraps=os.close) as close,
        ):
            with self.assertRaisesRegex(OSError, "Cannot lock ledger"):
                with locking.exclusive_lock(self.path):
                    self.fail("Entered ledger transaction without a lock")
        unlock.assert_not_called()
        close.assert_called_once_with(acquire.call_args.args[0])

    def test_failed_unlock_still_closes_descriptor(self) -> None:
        operations = Mock()
        operations.unlock.side_effect = OSError("Cannot unlock ledger")
        operations.close.side_effect = os.close
        with (
            patch.object(locking, "_lock_operations", return_value=(operations.acquire, operations.unlock)),
            patch.object(locking.os, "close", operations.close),
        ):
            with self.assertRaisesRegex(OSError, "Cannot unlock ledger"):
                with locking.exclusive_lock(self.path):
                    operations.transaction()
        descriptor = operations.acquire.call_args.args[0]
        self.assertEqual(
            [call[0] for call in operations.mock_calls], ["acquire", "transaction", "unlock", "close"]
        )
        operations.unlock.assert_called_once_with(descriptor)
        operations.close.assert_called_once_with(descriptor)


class TestGovernorCrossProcess(unittest.TestCase):
    """Exercise exclusivity with independently spawned Python processes."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)

    def test_multi_process_cap(self) -> None:
        ledger = Ledger(self.dir, max_total=3)
        context = multiprocessing.get_context("spawn")

        def cleanup(process) -> None:
            if process.is_alive():
                process.kill()
            process.join(timeout=5)
            process.close()

        def receive(channel) -> str:
            self.assertTrue(channel.poll(10), "Child did not send a result")
            return channel.recv()

        workers = []
        for index in range(6):
            parent, child = context.Pipe()
            self.addCleanup(parent.close)
            with child:
                process = context.Process(target=_contend_for_slot, args=(self.dir, f"p{index}", child))
                process.start()
            workers.append((process, parent))
            self.addCleanup(cleanup, process)
        self.assertEqual([receive(channel) for _, channel in workers], ["ready"] * 6)
        for _, channel in workers:
            channel.send("acquire")
        outcomes = [receive(channel) for _, channel in workers]
        self.assertCountEqual(outcomes, ["acquired"] * 3 + ["full"] * 3)
        self.assertEqual(ledger.status()["running"], 3)
        for (_, channel), outcome in zip(workers, outcomes):
            if outcome == "acquired":
                channel.send("release")
        for process, _ in workers:
            process.join(timeout=8)
            self.assertEqual(process.exitcode, 0)
        self.assertEqual(ledger.status()["running"], 0)


if __name__ == "__main__":
    unittest.main()
