"""Behavioral checks for the managed brainstorming session."""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

SCRIPTS = Path(__file__).resolve().parents[1] / 'methodology/workflows/brainstorming/scripts'
SECURE_DIRECTORIES = os.open in os.supports_dir_fd and all(
    hasattr(os, flag) for flag in ('O_DIRECTORY', 'O_NOFOLLOW', 'O_NONBLOCK')
)


def load(name: str):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f'{name}.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def command(script: str, *args):
    return subprocess.run(
        [sys.executable, str(SCRIPTS / f'{script}.py'), *map(str, args)],
        capture_output=True, text=True, timeout=10,
    )


class BrainstormSecurityTests(unittest.TestCase):
    def launch(self, *args):
        result = command('start_server', *args, '--background')
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        report = json.loads(result.stdout)
        session = Path(report['state_dir']).parent
        if not args:
            self.addCleanup(shutil.rmtree, session, ignore_errors=True)
        self.addCleanup(command, 'stop_server', session)
        return report, session

    @unittest.skipUnless(SECURE_DIRECTORIES, 'needs secure state directory operations')
    def test_background_launch_without_process_identity_apis(self):
        start = load('start_server')
        with tempfile.TemporaryDirectory() as directory:
            api = {name: value for name, value in vars(os).items() if name != 'pidfd_open'}
            processes = []

            def spawn(*args, **kwargs):
                child = subprocess.Popen(*args, **kwargs)
                processes.append(child)
                return child

            output = StringIO()
            with mock.patch.object(start, 'os', SimpleNamespace(**api)), \
                    mock.patch.object(start, 'sys', SimpleNamespace(executable=sys.executable, platform='portable-host')), \
                    mock.patch.object(start, 'subprocess', SimpleNamespace(**dict(vars(subprocess), Popen=spawn))), \
                    redirect_stdout(output):
                try:
                    self.assertEqual(start.main(['--project-dir', directory, '--background']), 0, output.getvalue())
                    report = json.loads(output.getvalue())
                    session = Path(report['state_dir']).parent
                    capability = session / 'state/server-control'
                    self.assertNotIn(json.loads(capability.read_text())['key'], output.getvalue())
                    target = session / 'content/user.html'
                    target.write_text('kept', encoding='utf-8')
                    result = command('stop_server', session)
                    self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
                    self.assertEqual(json.loads(result.stdout), {'status': 'stopped'})
                    self.assertEqual(target.read_text(encoding='utf-8'), 'kept')
                    self.assertFalse((session / 'state/server-info').exists())
                    self.assertFalse(capability.exists())
                    self.assertEqual(processes[0].wait(timeout=5), 0)
                    self.assertEqual(json.loads(command('stop_server', session).stdout), {'status': 'not_running'})
                finally:
                    for child in processes:
                        start.stop_child(child)

    @unittest.skipUnless(SECURE_DIRECTORIES, 'needs secure state directory operations')
    def test_moved_control_metadata_cannot_stop_another_session(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        _, session = self.launch('--project-dir', directory.name)
        other = Path(directory.name) / 'other'
        (other / 'state').mkdir(parents=True)
        target = other / 'state/server-control'
        fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'wb') as copied:
            copied.write((session / 'state/server-control').read_bytes())
        result = command('stop_server', other)
        self.assertEqual(result.returncode, 1)
        self.assertTrue((session / 'state/server-info').exists())
        self.assertTrue(target.is_file())

    @unittest.skipUnless(SECURE_DIRECTORIES, 'needs secure state directory operations')
    def test_shutdown_cleanup_keeps_its_original_directory_identity(self):
        control = load('server_control')
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        _, session = self.launch('--project-dir', directory.name)
        endpoint = control.read_control(session)
        state = session / 'state'
        original = session / 'original-state'
        state.rename(original)
        state.mkdir()
        user_file = state / 'server-info'
        user_file.write_text('keep', encoding='utf-8')
        try:
            control.stop_at(session, *endpoint)
            self.assertEqual(user_file.read_text(encoding='utf-8'), 'keep')
            self.assertFalse((state / 'server-stopped').exists())
            self.assertTrue((original / 'server-stopped').is_file())
            self.assertFalse((original / 'server-info').exists())
        finally:
            user_file.unlink()
            state.rmdir()
            original.rename(state)

    @unittest.skipUnless(SECURE_DIRECTORIES, 'needs secure state directory operations')
    def test_shutdown_acknowledgment_waits_for_http_listener_release(self):
        control = load('server_control')
        code = """import os, runpy, sys, time
from http.server import ThreadingHTTPServer
from pathlib import Path
close = ThreadingHTTPServer.server_close
def deferred_close(server):
    state = Path(os.environ['BRAINSTORM_DIR']) / 'state'
    (state / 'closing').touch()
    deadline = time.monotonic() + 4
    while not (state / 'allow-close').exists() and time.monotonic() < deadline:
        time.sleep(.01)
    close(server)
ThreadingHTTPServer.server_close = deferred_close
sys.path.insert(0, str(Path(sys.argv[1]).parent))
runpy.run_path(sys.argv[1], run_name='__main__')
"""
        with tempfile.TemporaryDirectory() as directory:
            session = Path(directory).resolve()
            state = session / 'state'
            ready = state / 'server-info'
            started_closing = state / 'closing'
            allow_close = state / 'allow-close'
            env = dict(os.environ, BRAINSTORM_DIR=str(session), BRAINSTORM_PORT='0', BRAINSTORM_MANAGED='1')
            child = subprocess.Popen(
                [sys.executable, '-c', code, str(SCRIPTS / 'server.py')], env=env, stdout=subprocess.DEVNULL
            )

            def wait_for(path):
                deadline = time.monotonic() + 4
                while not path.is_file() and child.poll() is None and time.monotonic() < deadline:
                    time.sleep(.01)
                self.assertTrue(path.is_file(), str(path))

            try:
                wait_for(ready)
                http_port = json.loads(ready.read_text(encoding='utf-8'))['port']
                port, secret = control.read_control(session)
                with socket.create_connection((control.LOOPBACK, port), timeout=2) as connection:
                    data = control.receive(connection, 2 * control.PROOF_SIZE, 2)
                    challenge = data[:control.PROOF_SIZE]
                    connection.sendall(control.proof(secret, b'stop', session, challenge))
                    wait_for(started_closing)
                    connection.settimeout(.2)
                    with self.assertRaises(TimeoutError):
                        connection.recv(1)
                    allow_close.touch()
                    confirmation = control.receive(connection, control.PROOF_SIZE, 2)
                    self.assertEqual(confirmation, control.proof(secret, b'stopped', session, challenge))
                with socket.create_server((control.LOOPBACK, http_port)):
                    pass
                self.assertEqual(child.wait(timeout=3), 0)
            finally:
                allow_close.touch()
                if child.poll() is None:
                    child.terminate()
                    child.wait(timeout=5)

    @unittest.skipUnless(SECURE_DIRECTORIES, 'needs secure state directory operations')
    def test_rejects_legacy_pid_and_preserves_existing_data(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            state = root / 'state'
            state.mkdir()
            pid_file = state / 'server.pid'
            pid_file.write_text(str(os.getpid()), encoding='utf-8')
            unrelated = root / 'user-data'
            unrelated.write_text('keep', encoding='utf-8')
            result = command('stop_server', root)
            self.assertEqual(result.returncode, 1)
            self.assertIn('Cannot verify', json.loads(result.stdout)['error'])
            self.assertEqual(pid_file.read_text(encoding='utf-8'), str(os.getpid()))
            self.assertEqual(unrelated.read_text(encoding='utf-8'), 'keep')

    @unittest.skipUnless(SECURE_DIRECTORIES, 'needs secure state directory operations')
    def test_symlinked_sessions_state_and_control_files_are_untouched(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            external = root / 'external'
            external.mkdir()
            protected = external / 'user-data'
            protected.write_text('keep', encoding='utf-8')
            session = root / 'session'
            session.mkdir()
            alias = root / 'alias'
            try:
                (session / 'state').symlink_to(external, target_is_directory=True)
                alias.symlink_to(session, target_is_directory=True)
            except (NotImplementedError, OSError) as error:
                self.skipTest(f'symlink unavailable: {error}')
            for candidate in (session, alias):
                self.assertEqual(command('stop_server', candidate).returncode, 1)
            (session / 'state').unlink()
            (session / 'state').mkdir()
            (session / 'state/server-control').symlink_to(protected)
            self.assertEqual(command('stop_server', session).returncode, 1)
            self.assertEqual(protected.read_text(encoding='utf-8'), 'keep')

    @unittest.skipUnless(SECURE_DIRECTORIES, 'needs secure state directory operations')
    def test_default_temporary_session_preserves_contents_after_stop(self):
        _, session = self.launch()
        self.assertEqual(session.parent, Path(tempfile.gettempdir()).resolve())
        user_file = session / 'content' / 'user.html'
        user_file.write_text('keep', encoding='utf-8')
        result = command('stop_server', session)
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertEqual(user_file.read_text(encoding='utf-8'), 'keep')

    def test_foreground_mode_follows_environment_and_explicit_choice(self):
        start = load('start_server')
        for ci, args, foreground in (
            ('1', [], True),
            ('', ['--foreground'], True),
            ('1', ['--background'], False),
            ('', [], False),
        ):
            with self.subTest(ci=ci, args=args), tempfile.TemporaryDirectory() as directory:
                with mock.patch.dict(os.environ, {'CODEX_CI': ci}), \
                        mock.patch.object(start.subprocess, 'Popen') as popen, \
                        mock.patch.object(start, 'wait_until_ready', return_value={'type': 'server-started'}), \
                        redirect_stdout(StringIO()):
                    popen.return_value.poll.return_value = None
                    popen.return_value.wait.return_value = 0
                    self.assertEqual(start.main(['--project-dir', directory, *args]), 0)
                    self.assertEqual(popen.return_value.wait.called, foreground)
                    self.assertEqual(popen.call_args.kwargs.get('start_new_session', False), not foreground)

    def test_startup_timeout_stops_owned_child_only(self):
        start = load('start_server')
        with tempfile.TemporaryDirectory() as directory, \
                mock.patch.object(start.subprocess, 'Popen') as popen, \
                mock.patch.object(start, 'wait_until_ready', return_value=None), \
                redirect_stdout(StringIO()) as output:
            child = popen.return_value
            child.poll.return_value = None
            self.assertEqual(start.main(['--project-dir', directory, '--background']), 1)
        child.terminate.assert_called_once_with()
        child.wait.assert_called_once_with(timeout=2)
        self.assertIn('failed to start', json.loads(output.getvalue())['error'])

    def test_default_session_never_adopts_an_existing_directory(self):
        start = load('start_server')
        with tempfile.TemporaryDirectory() as directory:
            existing = Path(directory) / 'brainstorm-fixed'
            existing.mkdir()
            (existing / 'user-data').write_text('keep', encoding='utf-8')
            with mock.patch.object(start.tempfile, 'gettempdir', return_value=directory), \
                    mock.patch.object(start.subprocess, 'Popen') as popen:
                popen.return_value.wait.return_value = 0
                self.assertEqual(start.main(['--foreground']), 0)
            created = Path(popen.call_args.kwargs['env']['BRAINSTORM_DIR'])
            self.assertNotEqual(created, existing)
            self.assertEqual(created.parent, Path(directory).resolve())
            self.assertEqual((existing / 'user-data').read_text(encoding='utf-8'), 'keep')

    def test_browser_uses_stdlib_and_override_preserves_argument_boundaries(self):
        for override in ('', 'user-browser'):
            with self.subTest(override=override), mock.patch.dict(
                os.environ, {'BRAINSTORM_OPEN': '1', 'BRAINSTORM_OPEN_CMD': override}
            ):
                server = load('server')
                server.HOST = '127.0.0.1'
                address = 'http://localhost:9182/?key=example'
                launched = threading.Event()
                with mock.patch.object(server, 'url', return_value=address), \
                        mock.patch.object(server.webbrowser, 'open', side_effect=lambda *_: launched.set()) as default, \
                        mock.patch.object(server.subprocess, 'Popen', side_effect=lambda *_, **__: launched.set()) as custom:
                    server.maybe_open()
                    self.assertTrue(launched.wait(timeout=1))
                    server.maybe_open()
                    if override:
                        custom.assert_called_once_with(
                            [override, address], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
                        )
                        default.assert_not_called()
                    else:
                        default.assert_called_once_with(address)
                        custom.assert_not_called()

    def test_no_external_image_beacon(self):
        for name in ('helper.js', 'frame-template.html'):
            text = (SCRIPTS / name).read_text(encoding='utf-8')
            self.assertNotRegex(text, r"""https?://[^\s"']+""")


if __name__ == '__main__':
    unittest.main()
