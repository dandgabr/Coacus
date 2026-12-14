"""Run the Antigravity Python hook against its real isolated ledger."""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import coacus_governor_hook

from engine.governor.ledger import Ledger


ROOT = Path(__file__).resolve().parents[1]


def _run_hook(mode: str, payload: dict, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(ROOT / "scripts/coacus_governor_hook.py"), mode],
        input=json.dumps(payload),
        text=True,
        capture_output=True,
        env=env,
        check=True,
        timeout=10,
    )


class TestGovernorHook(unittest.TestCase):
    def test_preinv_reports_unavailable_ledger_without_exception_details(self) -> None:
        for failure in ("status", "init"):
            with self.subTest(failure=failure), \
                 patch("engine.governor.ledger.Ledger" if failure == "init" else "engine.governor.ledger.Ledger.status", side_effect=RuntimeError("synthetic-secret-token")), \
                 patch.object(sys, "argv", ["hook", "preinv"]), \
                 patch.object(sys, "stdout", new_callable=io.StringIO) as output, \
                 patch.object(sys, "stderr", new_callable=io.StringIO) as errors:
                self.assertEqual(coacus_governor_hook.main(), 0)
                message = json.loads(output.getvalue())["injectSteps"][0]["ephemeralMessage"]
                self.assertIn("Current ledger: unavailable", message)
                self.assertNotIn("slots_free=", message)
                self.assertNotIn("synthetic-secret-token", output.getvalue() + errors.getvalue())

    def test_preinv_reports_real_ledger_status(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, \
             patch.dict(os.environ, {"GOVERNOR_STATE_DIR": tmp}), \
             patch.object(sys, "argv", ["hook", "preinv"]), \
             patch.object(sys, "stdout", new_callable=io.StringIO) as output:
            self.assertEqual(coacus_governor_hook.main(), 0)
            message = json.loads(output.getvalue())["injectSteps"][0]["ephemeralMessage"]
            self.assertIn("slots_free=", message)
            self.assertNotIn("Current ledger: unavailable", message)
            self.assertNotIn("dispatch is disabled", message)

    def test_pretool_requires_identifiable_tool_name_without_leaking_payload(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ, GOVERNOR_STATE_DIR=tmp)
            cases = [
                ({}, "deny"),
                ({"toolCall": {}}, "deny"),
                ({"toolCall": {"name": ""}}, "deny"),
                ({"toolCall": {"name": "  "}}, "deny"),
                ({"toolCall": {"name": "task\nother"}}, "deny"),
                ({"toolCall": {"name": ["synthetic-secret-token"]}}, "deny"),
                ({"toolCall": {"name": {"synthetic-secret-token": 1}}}, "deny"),
                ({"toolCall": {"name": "other"}}, "allow"),
            ]
            for payload, decision in cases:
                with self.subTest(payload=payload):
                    result = _run_hook("pretool", payload, env)
                    self.assertEqual(json.loads(result.stdout)["decision"], decision)
                    self.assertNotIn("synthetic-secret-token", result.stdout + result.stderr)

    def test_uncorrelated_spawns_fail_closed_and_post_cannot_release(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ, GOVERNOR_STATE_DIR=tmp)
            ledger = Ledger(Path(tmp), scope="antigravity")
            ledger.acquire("agy-test-0", timeout=0)
            for payload in (
                {"toolCall": {"name": "task"}},
                {"toolCall": {"name": "task"}, "conversationId": "test", "stepIdx": 0},
                {"toolCall": {"name": "invoke_subagent", "id": ""}},
                {"toolCall": {"name": "invoke_subagent", "id": "bad id"}},
            ):
                for mode in ("pretool", "posttool"):
                    result = _run_hook(mode, payload, env)
                    if mode == "pretool":
                        self.assertEqual(json.loads(result.stdout)["decision"], "deny")
                    self.assertEqual(ledger.status()["running"], 1)

    def test_correlated_invoke_subagent_lifecycle_holds_until_stop(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ, GOVERNOR_STATE_DIR=tmp, COACUS_GOVERNOR_ACQUIRE_TIMEOUT="0.1")
            ledger = Ledger(Path(tmp), scope="antigravity")
            pre = _run_hook(
                "pretool",
                {"conversationId": "parent-1", "toolCall": {"id": "call_101", "name": "invoke_subagent", "args": {}}},
                env,
            )
            self.assertEqual(json.loads(pre.stdout)["decision"], "allow")
            self.assertEqual(ledger.status()["running"], 1)

            post = _run_hook(
                "posttool",
                {
                    "conversationId": "parent-1",
                    "toolCall": {"id": "call_101", "name": "invoke_subagent", "args": {}},
                    "error": "",
                    "result": 'Created the following subagent:\n{\n  "conversationId": "child-101"\n}',
                },
                env,
            )
            self.assertEqual(json.loads(post.stdout), {})
            # Slot must remain RUNNING while background child is active.
            self.assertEqual(ledger.status()["running"], 1)

            stop = _run_hook(
                "stop",
                {"conversationId": "child-101", "rootConversationId": "parent-1", "error": "", "terminationReason": "NO_TOOL_CALL"},
                env,
            )
            self.assertEqual(json.loads(stop.stdout)["decision"], "stop")
            self.assertEqual(ledger.status()["running"], 0)

    def test_early_stop_before_posttool_releases_on_bind(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ, GOVERNOR_STATE_DIR=tmp, COACUS_GOVERNOR_ACQUIRE_TIMEOUT="0.1")
            ledger = Ledger(Path(tmp), scope="antigravity")
            pre = _run_hook(
                "pretool",
                {"conversationId": "parent-1", "toolCall": {"id": "call_early", "name": "invoke_subagent", "args": {}}},
                env,
            )
            self.assertEqual(json.loads(pre.stdout)["decision"], "allow")
            self.assertEqual(ledger.status()["running"], 1)

            # Child stops before parent's PostToolUse finishes.
            _run_hook(
                "stop",
                {"conversationId": "child-early", "rootConversationId": "parent-1", "error": ""},
                env,
            )
            self.assertEqual(ledger.status()["running"], 1)

            _run_hook(
                "posttool",
                {
                    "conversationId": "parent-1",
                    "toolCall": {"id": "call_early", "name": "invoke_subagent", "args": {}},
                    "error": "",
                    "result": {"conversationId": "child-early"},
                },
                env,
            )
            self.assertEqual(ledger.status()["running"], 0)

    def test_stop_with_rate_limit_parks_slot_as_paused(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ, GOVERNOR_STATE_DIR=tmp, COACUS_GOVERNOR_ACQUIRE_TIMEOUT="0.1")
            ledger = Ledger(Path(tmp), scope="antigravity")
            _run_hook(
                "pretool",
                {"conversationId": "parent-1", "toolCall": {"id": "call_429", "name": "invoke_subagent", "args": {}}},
                env,
            )
            _run_hook(
                "posttool",
                {
                    "conversationId": "parent-1",
                    "toolCall": {"id": "call_429", "name": "invoke_subagent", "args": {}},
                    "result": {"conversationId": "child-429"},
                },
                env,
            )
            _run_hook(
                "stop",
                {"conversationId": "child-429", "rootConversationId": "parent-1", "error": "HTTP 429 Too Many Requests"},
                env,
            )
            st = ledger.status()
            self.assertEqual(st["running"], 0)
            self.assertEqual(st["paused"], 1)

    def test_posttool_error_releases_or_parks_slot(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ, GOVERNOR_STATE_DIR=tmp, COACUS_GOVERNOR_ACQUIRE_TIMEOUT="0.1")
            ledger = Ledger(Path(tmp), scope="antigravity")

            _run_hook("pretool", {"toolCall": {"id": "call_err", "name": "invoke_subagent"}}, env)
            _run_hook("posttool", {"toolCall": {"id": "call_err", "name": "invoke_subagent"}, "error": "spawn failed"}, env)
            self.assertEqual(ledger.status()["running"], 0)
            self.assertEqual(ledger.status()["paused"], 0)

            _run_hook("pretool", {"toolCall": {"id": "call_rl", "name": "invoke_subagent"}}, env)
            _run_hook("posttool", {"toolCall": {"id": "call_rl", "name": "invoke_subagent"}, "error": "429 quota exceeded"}, env)
            self.assertEqual(ledger.status()["running"], 0)
            self.assertEqual(ledger.status()["paused"], 1)

    def test_cap_enforcement_denies_when_saturated_and_allows_after_stop(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(
                os.environ,
                GOVERNOR_STATE_DIR=tmp,
                COACUS_MAX_ANTIGRAVITY="1",
                COACUS_GOVERNOR_ACQUIRE_TIMEOUT="0.1",
            )
            r1 = _run_hook("pretool", {"conversationId": "p1", "toolCall": {"id": "c1", "name": "invoke_subagent"}}, env)
            self.assertEqual(json.loads(r1.stdout)["decision"], "allow")
            _run_hook("posttool", {"conversationId": "p1", "toolCall": {"id": "c1", "name": "invoke_subagent"}, "result": {"conversationId": "child-1"}}, env)

            r2 = _run_hook("pretool", {"conversationId": "p1", "toolCall": {"id": "c2", "name": "invoke_subagent"}}, env)
            body2 = json.loads(r2.stdout)
            self.assertEqual(body2["decision"], "deny")
            self.assertIn("cap", body2["reason"].lower())

            _run_hook("stop", {"conversationId": "child-1", "rootConversationId": "p1"}, env)
            r3 = _run_hook("pretool", {"conversationId": "p1", "toolCall": {"id": "c2", "name": "invoke_subagent"}}, env)
            self.assertEqual(json.loads(r3.stdout)["decision"], "allow")

    def test_manage_subagents_kill_and_kill_all_release_slots(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ, GOVERNOR_STATE_DIR=tmp, COACUS_GOVERNOR_ACQUIRE_TIMEOUT="0.1")
            ledger = Ledger(Path(tmp), scope="antigravity")
            for idx in (1, 2):
                _run_hook("pretool", {"conversationId": "p1", "toolCall": {"id": f"k{idx}", "name": "invoke_subagent"}}, env)
                _run_hook(
                    "posttool",
                    {"conversationId": "p1", "toolCall": {"id": f"k{idx}", "name": "invoke_subagent"}, "result": {"conversationId": f"child-{idx}"}},
                    env,
                )
            self.assertEqual(ledger.status()["running"], 2)

            _run_hook(
                "posttool",
                {"conversationId": "p1", "toolCall": {"id": "kill1", "name": "manage_subagents", "args": {"Action": "kill", "ConversationIds": ["child-1"]}}},
                env,
            )
            self.assertEqual(ledger.status()["running"], 1)

            _run_hook(
                "posttool",
                {"conversationId": "p1", "toolCall": {"id": "killall", "name": "manage_subagents", "args": {"Action": "kill_all"}}},
                env,
            )
            self.assertEqual(ledger.status()["running"], 0)

    def test_vendor_action_casing_and_conflict(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            for args, expected in (({"Action": "spawn"}, "deny"),
                                   ({"Action": "kill"}, "allow"),
                                   ({"Action": "spawn", "action": "kill"}, "deny")):
                with self.subTest(args=args), patch.dict(os.environ, {"GOVERNOR_STATE_DIR": tmp}), \
                     patch.object(Ledger, "acquire", return_value="slot"), \
                     patch.object(sys, "argv", ["hook", "pretool"]), \
                     patch.object(sys, "stdin", io.StringIO(json.dumps({"toolCall": {"name": "manage_subagents", "args": args}}))), \
                     patch.object(sys, "stdout", new_callable=io.StringIO) as output:
                    self.assertEqual(coacus_governor_hook.main(), 0)
                    self.assertEqual(json.loads(output.getvalue())["decision"], expected)

    def test_posttool_nonspawn_never_releases_or_parks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            for action in ("list", "kill", "kill_all", "unknown"):
                for error in ("", "HTTP 429"):
                    with self.subTest(action=action, error=error), \
                         patch.dict(os.environ, {"GOVERNOR_STATE_DIR": tmp}), \
                         patch.object(Ledger, "release") as release, patch.object(Ledger, "fail") as fail, \
                         patch.object(sys, "argv", ["hook", "posttool"]), \
                         patch.object(sys, "stdin", io.StringIO(json.dumps({"toolCall": {"name": "manage_subagents", "args": {"Action": action}}, "error": error}))), \
                         patch.object(sys, "stdout", new_callable=io.StringIO) as output:
                        self.assertEqual(coacus_governor_hook.main(), 0)
                        self.assertEqual(json.loads(output.getvalue()), {})
                        release.assert_not_called()
                        fail.assert_not_called()

    def test_manage_subagents_actions_with_unavailable_ledger(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp) / "not-a-directory"
            state.write_text("x")
            for action in ("spawn", "list", "kill", "kill_all", "unknown", None):
                with self.subTest(action=action):
                    args = {} if action is None else {"action": action}
                    result = _run_hook(
                        "pretool",
                        {"toolCall": {"id": "call_x", "name": "manage_subagents", "args": args}},
                        dict(os.environ, GOVERNOR_STATE_DIR=str(state)),
                    )
                    expected = "allow" if action in ("list", "kill", "kill_all") else "deny"
                    self.assertEqual(json.loads(result.stdout)["decision"], expected)

    def test_manage_subagents_unknown_action_denied_with_healthy_ledger(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, \
             patch.dict(os.environ, {"GOVERNOR_STATE_DIR": tmp}), \
             patch.object(Ledger, "acquire", return_value="slot") as acquire, \
             patch.object(sys, "argv", ["hook", "pretool"]), \
             patch.object(sys, "stdin", io.StringIO('{"toolCall":{"id":"c1","name":"manage_subagents","args":{"action":"unknown"}}}')), \
             patch.object(sys, "stdout", new_callable=io.StringIO) as output:
            self.assertEqual(coacus_governor_hook.main(), 0)
            self.assertEqual(json.loads(output.getvalue())["decision"], "deny")
            acquire.assert_not_called()

    def test_pretool_denies_ledger_initialization_failure_without_leaking_path(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp) / "synthetic-secret-token"
            state.write_text("not a directory")
            env = dict(os.environ, GOVERNOR_STATE_DIR=str(state))
            for tool in ("invoke_subagent", "manage_subagents", "task", "other"):
                result = _run_hook("pretool", {"toolCall": {"id": "c1", "name": tool}}, env)
                response = json.loads(result.stdout)
                self.assertEqual(response["decision"], "allow" if tool == "other" else "deny")
                if tool != "other":
                    self.assertTrue(response.get("reason"))
                self.assertNotIn("synthetic-secret-token", result.stdout + result.stderr)

    def test_pretool_denies_acquisition_failure_without_leaking_payload(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ, GOVERNOR_STATE_DIR=tmp)
            result = _run_hook(
                "pretool",
                {"toolCall": {"name": "task"}, "conversationId": "synthetic secret token"},
                env,
            )
            response = json.loads(result.stdout)
            self.assertEqual(response["decision"], "deny")
            self.assertTrue(response.get("reason"))
            self.assertNotIn("synthetic secret token", result.stdout + result.stderr)



class ChildLeaseRenewalTests(unittest.TestCase):
    def test_child_tool_call_renews_its_slot(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ, GOVERNOR_STATE_DIR=tmp, COACUS_GOVERNOR_ACQUIRE_TIMEOUT="0.1",
                       GOVERNOR_LEASE_SECONDS="60")
            ledger = Ledger(Path(tmp), scope="antigravity", lease_seconds=60)
            spawn = {"toolCall": {"name": "invoke_subagent", "id": "renew-1"}, "conversationId": "parent"}
            self.assertEqual(json.loads(_run_hook("pretool", spawn, env).stdout)["decision"], "allow")
            _run_hook("posttool", {**spawn, "result": {"conversationId": "child-1"}}, env)
            parts = ledger.path.read_text(encoding="utf-8").splitlines()[1].split()
            parts[6] = str(int(time.time()) + 5)
            ledger.path.write_text("MAX 6\n" + " ".join(parts) + "\n", encoding="utf-8")
            call = {"toolCall": {"name": "read_file", "id": "x"}, "conversationId": "child-1"}
            self.assertEqual(json.loads(_run_hook("pretool", call, env).stdout)["decision"], "allow")
            expires = int(ledger.path.read_text(encoding="utf-8").splitlines()[1].split()[6])
            self.assertGreaterEqual(expires, int(time.time()) + 55)
            other = {"toolCall": {"name": "read_file", "id": "y"}, "conversationId": "unknown"}
            self.assertEqual(json.loads(_run_hook("pretool", other, env).stdout)["decision"], "allow")

if __name__ == "__main__":
    unittest.main()
