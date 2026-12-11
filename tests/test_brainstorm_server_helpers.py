"""Test the shutdown control protocol over a real loopback connection."""

from __future__ import annotations

import importlib.util
import socket
import tempfile
import threading
import unittest
from pathlib import Path

from scripts import coacus_install


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "methodology/workflows/brainstorming/scripts/server_control.py"
spec = importlib.util.spec_from_file_location("brainstorm_server_control", SCRIPT)
control = importlib.util.module_from_spec(spec)
spec.loader.exec_module(control)


class TestBrainstormControl(unittest.TestCase):
    def test_copied_workflows_include_the_control_module_beside_both_entrypoints(self):
        with tempfile.TemporaryDirectory() as directory:
            for harness in ("opencode", "claude-code", "antigravity"):
                with self.subTest(harness=harness):
                    plan = dict(coacus_install.plan(
                        harness, ROOT, Path(directory) / harness,
                        skills=["brainstorming"], agents=["no-selected-agents"], skills_mode="copy",
                    ))
                    [start] = [path for path in plan if path.name == "start_server.py"]
                    for name in ("server.py", "stop_server.py", "server_control.py"):
                        self.assertEqual(plan[start.with_name(name)], SCRIPT.with_name(name).read_text(encoding="utf-8"))

    def start_control(self, session):
        listener = socket.create_server((control.LOOPBACK, 0))
        self.addCleanup(listener.close)
        port = listener.getsockname()[1]
        shutdowns = []
        finished, cleaned = threading.Event(), threading.Event()

        def shutdown(reason):
            shutdowns.append(reason)
            cleaned.set()
            finished.set()

        key = bytes(range(control.PROOF_SIZE))
        thread = threading.Thread(
            target=control.listen_for_stop,
            args=(listener, key, session, shutdown, finished, cleaned),
            daemon=True,
        )
        thread.start()

        def close():
            finished.set()
            thread.join(timeout=2)
            self.assertFalse(thread.is_alive())

        self.addCleanup(close)
        return port, key, shutdowns

    def test_accepts_the_authorized_session_and_rejects_another_path_and_key(self):
        with tempfile.TemporaryDirectory() as root:
            session = Path(root) / "session"
            port, key, shutdowns = self.start_control(session)
            for path, candidate in ((session, b"x" * len(key)), (session.with_name("other"), key)):
                with self.subTest(path=path):
                    with self.assertRaisesRegex(ValueError, "identity did not match"):
                        control.stop_at(path, port, candidate)
                    self.assertEqual(shutdowns, [])
            control.stop_at(session, port, key)
            self.assertEqual(shutdowns, ["stop_server.py"])

    def test_unverified_endpoint_receives_no_shutdown_request(self):
        observations = []
        with socket.create_server((control.LOOPBACK, 0)) as unrelated:
            unrelated.settimeout(2)

            def observe():
                with unrelated.accept()[0] as connection:
                    connection.settimeout(2)
                    connection.sendall(b"?" * (control.PROOF_SIZE * 2))
                    observations.append(connection.recv(1))

            thread = threading.Thread(target=observe, daemon=True)
            thread.start()
            with self.assertRaisesRegex(ValueError, "identity did not match"):
                control.stop_at(Path.cwd(), unrelated.getsockname()[1], b"x" * control.PROOF_SIZE)
            thread.join(timeout=2)
        self.assertFalse(thread.is_alive())
        self.assertEqual(observations, [b""])

    def test_shutdown_response_requires_confirmation_of_cleanup(self):
        with socket.create_server((control.LOOPBACK, 0)) as listener:
            session = Path.cwd()
            port, key = listener.getsockname()[1], b"x" * control.PROOF_SIZE
            finished, cleaned = threading.Event(), threading.Event()

            def shutdown(_):
                finished.set()

            thread = threading.Thread(
                target=control.listen_for_stop,
                args=(listener, key, session, shutdown, finished, cleaned),
                daemon=True,
            )
            thread.start()
            with self.assertRaisesRegex(ConnectionError, "connection closed"):
                control.stop_at(session, port, key)
            thread.join(timeout=2)
        self.assertFalse(thread.is_alive())
        self.assertTrue(finished.is_set())


if __name__ == "__main__":
    unittest.main()
