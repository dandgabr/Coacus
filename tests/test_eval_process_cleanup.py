import io
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from scripts import coacus_eval


def descendant_probe(directory: str, *, redirected=False, parent_output=''):
    """Return a parent command and an assertion for its live, synchronized child."""
    ready, release, survived = (Path(directory) / name for name in ('ready', 'release', 'survived'))
    child = f"""\
import time
from pathlib import Path
Path({str(ready)!r}).touch()
release = Path({str(release)!r})
deadline = time.monotonic() + 10
while not release.exists() and time.monotonic() < deadline:
    time.sleep(.01)
if release.exists():
    Path({str(survived)!r}).touch()
"""
    channels = ', stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL' if redirected else ''
    parent = f"""\
import subprocess
import sys
import time
from pathlib import Path
subprocess.Popen([sys.executable, '-c', {child!r}]{channels})
deadline = time.monotonic() + 5
while not Path({str(ready)!r}).exists() and time.monotonic() < deadline:
    time.sleep(.01)
{parent_output}
"""

    def assert_stopped(test):
        release.touch()
        test.assertTrue(ready.is_file(), 'Child did not reach its readiness marker')
        deadline = time.monotonic() + 1
        while not survived.exists() and time.monotonic() < deadline:
            time.sleep(.01)
        test.assertFalse(survived.exists(), 'Descendant kept running after cleanup')

    return [sys.executable, '-c', parent], assert_stopped


class ProcessCleanupTests(unittest.TestCase):
    def test_successful_parent_cleans_up_redirected_descendant(self):
        with tempfile.TemporaryDirectory() as directory:
            command, assert_stopped = descendant_probe(directory, redirected=True, parent_output='print("ok")')
            result = coacus_eval._bounded_run(command, 8)
            self.assertEqual((result[0].strip(), result[3]), ('ok', None))
            assert_stopped(self)

    def test_keyboard_interrupt_terminates_and_reaps_process(self):
        processes = []
        waited = []
        popen = subprocess.Popen

        def start(*args, **kwargs):
            proc = popen(*args, **kwargs)
            processes.append(proc)
            wait = proc.wait

            def wait_with_fallback(*args, **kwargs):
                time.sleep(.001)  # Exercise the sleep used by subprocess.wait's fallback.
                result = wait(*args, **kwargs)
                waited.append(True)
                return result

            proc.wait = mock.Mock(side_effect=wait_with_fallback)
            return proc

        eval_time = mock.Mock(wraps=time)
        eval_time.sleep.side_effect = KeyboardInterrupt
        try:
            with mock.patch.object(subprocess, 'Popen', side_effect=start), \
                 mock.patch.object(coacus_eval, 'time', eval_time):
                with self.assertRaises(KeyboardInterrupt):
                    coacus_eval._bounded_run([sys.executable, '-c', 'import time; time.sleep(30)'], 5)
            eval_time.sleep.assert_called_once_with(.01)
            processes[0].wait.assert_called_once_with(timeout=5)
            self.assertEqual(waited, [True])
            self.assertIsNotNone(processes[0].returncode)
        finally:
            if processes and processes[0].poll() is None:
                processes[0].kill()
                processes[0].wait(timeout=5)

    def test_non_executable_harness_reports_failure(self):
        backend = mock.Mock()
        backend.start.side_effect = PermissionError('Runner cannot be started')
        with mock.patch.object(coacus_eval, 'process_tree', return_value=backend):
            transcript, status = coacus_eval._run_harness(
                {'harness': 'test', 'prompt': ''}, 5, {'test': ['runner']})
        self.assertEqual(transcript, '')
        self.assertEqual(status, 'RUNNER_ERROR (PermissionError)')
        backend.terminate.assert_not_called()

    def test_unsupported_platform_returns_explicit_status(self):
        with mock.patch.object(coacus_eval, 'process_tree', return_value=None):
            result = coacus_eval._run_harness({'harness': 'test', 'prompt': ''}, 5, {'test': [sys.executable]})
        self.assertEqual(result, ('', 'UNSUPPORTED_PLATFORM'))

    def test_unsupported_platform_reported_by_strict_judge(self):
        with mock.patch.object(coacus_eval, 'process_tree', return_value=None):
            result = coacus_eval._strict_judge({'rubric': ['rule']}, 'ok', 'judge', False, {})
        self.assertFalse(result['passed'])
        self.assertIn('UNSUPPORTED_PLATFORM', result['verdict'])

    def test_backend_receives_argv_and_owns_cleanup_after_success(self):
        command = [sys.executable, '-c', 'import sys; print(sys.stdin.read())']
        process = subprocess.Popen(
            command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        backend = mock.Mock()
        backend.start.return_value = process
        backend.terminate.return_value = []
        try:
            with mock.patch.object(coacus_eval, 'process_tree', return_value=backend), \
                 mock.patch.object(process, 'wait', wraps=process.wait) as wait:
                stdout, stderr, _, status = coacus_eval._bounded_run(command, 5, 'sample payload', cwd=None)
            self.assertEqual((stdout.splitlines(), stderr, status), (['sample payload'], '', None))
            backend.start.assert_called_once_with(command, None, True)
            backend.terminate.assert_called_once_with(process)
            wait.assert_called_once_with(timeout=5)
        finally:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=5)

    def test_backend_cleanup_failure_still_reaps_process_and_closes_pipes(self):
        process = mock.Mock(stdin=None, stdout=io.BytesIO(b'output'), stderr=io.BytesIO())
        process.poll.return_value = 0
        backend = mock.Mock()
        backend.start.return_value = process
        backend.terminate.side_effect = OSError('Unable to clean up process tree')
        with mock.patch.object(coacus_eval, 'process_tree', return_value=backend):
            with self.assertRaisesRegex(RuntimeError, 'Process cleanup failed: Unable to clean up process tree'):
                coacus_eval._bounded_run(['runner'], 5)
        process.wait.assert_called_once_with(timeout=5)
        self.assertTrue(process.stdout.closed)
        self.assertTrue(process.stderr.closed)

    def test_harness_does_not_run_when_command_adapter_refuses_arguments(self):
        with mock.patch.object(coacus_eval, 'prepare_harness_command', return_value=None) as prepare, \
             mock.patch.object(coacus_eval, 'process_tree') as backend:
            result = coacus_eval._run_harness({'harness': 'test', 'prompt': 'question'}, 5, {'test': ['runner']})
        self.assertEqual(result, ('', 'UNSAFE_CLI_ARGUMENT'))
        prepare.assert_called_once_with(['runner', 'question'])
        backend.assert_not_called()
