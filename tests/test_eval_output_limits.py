import shlex
import tempfile
import sys
import time
import unittest

from scripts import coacus_eval
from tests.test_eval_process_cleanup import descendant_probe


def command(code):
    return [sys.executable, '-c', code]


class OutputLimitsTests(unittest.TestCase):
    def test_invalid_timeouts_rejected(self):
        for value in (float('nan'), float('inf'), -1.0, 0.0):
            with self.subTest(value=value), self.assertRaises(ValueError):
                coacus_eval._bounded_run(command('pass'), value)
        for value in ('nan', 'inf', '-1', '0'):
            with self.subTest(value=value), self.assertRaises(SystemExit):
                coacus_eval.main(['validate', '--timeout', value])

    def test_descendant_killed_after_parent_exits_with_inherited_pipe(self):
        with tempfile.TemporaryDirectory() as directory:
            argv, assert_stopped = descendant_probe(directory)
            result = coacus_eval._bounded_run(argv, 2)
            self.assertEqual(result[2], 0)
            self.assertEqual(result[3], 'TIMEOUT')
            assert_stopped(self)

    def test_descendant_killed_on_output_limit(self):
        with tempfile.TemporaryDirectory() as directory:
            argv, assert_stopped = descendant_probe(
                directory, parent_output='sys.stdout.write("x" * 2000000); sys.stdout.flush()',
            )
            result = coacus_eval._bounded_run(argv, 8)
            self.assertEqual(result[3], 'OUTPUT_LIMIT')
            assert_stopped(self)

    def test_harness_rejects_oversized_stdout_and_stderr(self):
        for stream in ('stdout', 'stderr'):
            with self.subTest(stream=stream):
                scenario = {'harness': 'test', 'prompt': ''}
                code = f'import sys; sys.{stream}.write("x" * 2000000)'
                transcript, status = coacus_eval._run_harness(scenario, 5, {'test': command(code)})
                self.assertEqual(transcript, '')
                self.assertEqual(status, 'OUTPUT_LIMIT')

    def test_harness_timeout_and_normal_output(self):
        scenario = {'harness': 'test', 'prompt': ''}
        self.assertEqual(coacus_eval._run_harness(scenario, 5, {'test': command('print("ok")')}), ('ok', 'OK'))
        start = time.monotonic()
        self.assertEqual(coacus_eval._run_harness(scenario, .2, {'test': command('import time; time.sleep(5)')})[1], 'TIMEOUT')
        self.assertLess(time.monotonic() - start, 3)

    def test_strict_judge_rejects_oversized_output(self):
        scenario = {'rubric': ['rule']}
        for stream in ('stdout', 'stderr'):
            with self.subTest(stream=stream):
                code = (
                    f'import sys; sys.stdin.read(); sys.{stream}.write(" " * 2000000); '
                    'print(\'{"verdicts": [true]}\')'
                )
                result = coacus_eval._strict_judge(scenario, 'ok', shlex.join(command(code)), False, {})
                self.assertFalse(result['passed'])
                self.assertEqual(result['reason_code'], 'OUTPUT_LIMIT')

    def test_strict_judge_accepts_valid_output(self):
        code = 'import sys; sys.stdin.read(); print(\'{"verdicts": [true]}\')'
        result = coacus_eval._strict_judge({'rubric': ['rule']}, 'ok', shlex.join(command(code)), False, {})
        self.assertTrue(result['passed'])
