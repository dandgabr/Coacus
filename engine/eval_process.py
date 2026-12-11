"""Platform adapters for evaluator process trees and executable conventions."""

from __future__ import annotations

import ctypes
import ntpath
import os
import re
import shutil
import signal
import subprocess
import time
from pathlib import Path
from typing import Protocol


class ProcessTree(Protocol):
    """Run one command and release its process tree even when its leader exits."""

    def start(self, argv: list[str] | str, cwd: Path | None, with_input: bool) -> subprocess.Popen:
        """Start the command inside the containment boundary."""

    def terminate(self, process: subprocess.Popen) -> list[str]:
        """Terminate the tree and return any cleanup failures."""


def _popen(argv, cwd, with_input, **platform_options):
    return subprocess.Popen(
        argv,
        cwd=cwd,
        stdin=subprocess.PIPE if with_input else subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        **platform_options,
    )


class _PosixProcessTree:
    def start(self, argv, cwd, with_input):
        return _popen(argv, cwd, with_input, start_new_session=True)

    def terminate(self, process):
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        return []


class _JobAccounting(ctypes.Structure):
    _fields_ = [(name, ctypes.c_int64) for name in (
        'TotalUserTime', 'TotalKernelTime', 'ThisPeriodTotalUserTime', 'ThisPeriodTotalKernelTime')]
    _fields_ += [(name, ctypes.c_uint32) for name in (
        'TotalPageFaultCount', 'TotalProcesses', 'ActiveProcesses', 'TotalTerminatedProcesses')]


def _wait_windows_job_empty(kernel, job, timeout):
    deadline = time.monotonic() + timeout
    while True:
        info = _JobAccounting()
        if not kernel.QueryInformationJobObject(job, 1, ctypes.byref(info), ctypes.sizeof(info), None):
            raise RuntimeError('QueryInformationJobObject failed')
        if not info.ActiveProcesses:
            return
        if time.monotonic() >= deadline:
            raise RuntimeError('Windows job still has active processes after cleanup deadline')
        time.sleep(.01)


def _windows_job():
    from ctypes import wintypes

    class Basic(ctypes.Structure):
        _fields_ = [('PerProcessUserTimeLimit', ctypes.c_longlong), ('PerJobUserTimeLimit', ctypes.c_longlong),
                    ('LimitFlags', wintypes.DWORD), ('MinimumWorkingSetSize', ctypes.c_size_t),
                    ('MaximumWorkingSetSize', ctypes.c_size_t), ('ActiveProcessLimit', wintypes.DWORD),
                    ('Affinity', ctypes.c_size_t), ('PriorityClass', wintypes.DWORD), ('SchedulingClass', wintypes.DWORD)]

    class Io(ctypes.Structure):
        _fields_ = [(name, ctypes.c_ulonglong) for name in ('ReadOperationCount', 'WriteOperationCount',
                    'OtherOperationCount', 'ReadTransferCount', 'WriteTransferCount', 'OtherTransferCount')]

    class Extended(ctypes.Structure):
        _fields_ = [('BasicLimitInformation', Basic), ('IoInfo', Io), ('ProcessMemoryLimit', ctypes.c_size_t),
                    ('JobMemoryLimit', ctypes.c_size_t), ('PeakProcessMemoryUsed', ctypes.c_size_t),
                    ('PeakJobMemoryUsed', ctypes.c_size_t)]

    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    kernel.CreateJobObjectW.restype = wintypes.HANDLE
    kernel.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    kernel.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
    kernel.QueryInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p,
                                                 wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
    kernel.QueryInformationJobObject.restype = wintypes.BOOL
    kernel.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
    kernel.TerminateProcess.restype = wintypes.BOOL
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    job = kernel.CreateJobObjectW(None, None)
    if not job:
        raise ctypes.WinError(ctypes.get_last_error())
    info = Extended()
    info.BasicLimitInformation.LimitFlags = 0x2000  # KILL_ON_JOB_CLOSE
    if not kernel.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info)):
        error = ctypes.WinError(ctypes.get_last_error())
        kernel.CloseHandle(job)
        raise error
    return kernel, job


class _WindowsProcessTree:
    def start(self, argv, cwd, with_input):
        kernel, job = _windows_job()
        try:
            process = _popen(argv, cwd, with_input, creationflags=0x4)  # CREATE_SUSPENDED
        except BaseException:
            kernel.CloseHandle(job)
            raise
        try:
            if not kernel.AssignProcessToJobObject(job, int(process._handle)):
                raise ctypes.WinError(ctypes.get_last_error())
            ntdll = ctypes.WinDLL('ntdll')
            ntdll.NtResumeProcess.argtypes = [ctypes.c_void_p]
            ntdll.NtResumeProcess.restype = ctypes.c_long
            if ntdll.NtResumeProcess(int(process._handle)) != 0:
                raise OSError('Unable to resume contained process')
        except BaseException:
            try:
                self._discard_suspended_process(kernel, process)
            finally:
                kernel.CloseHandle(job)
                for stream in (process.stdin, process.stdout, process.stderr):
                    if stream is not None:
                        stream.close()
            raise
        self.kernel, self.job = kernel, job
        return process

    @staticmethod
    def _discard_suspended_process(kernel, process):
        try:
            process.kill()
        except OSError as kill_error:
            try:
                terminated = kernel.TerminateProcess(int(process._handle), 1)
            except OSError:
                terminated = False
            if not terminated and process.poll() is None:
                raise RuntimeError(
                    f'Unable to terminate suspended process {process.pid}; it may still be running'
                ) from kill_error
        try:
            process.wait(timeout=5)
        except (OSError, subprocess.TimeoutExpired) as wait_error:
            raise RuntimeError(
                f'Unable to confirm termination of process {process.pid}; it may still be running'
            ) from wait_error

    def terminate(self, process):
        kernel, job = self.kernel, self.job
        errors = []
        try:
            if not kernel.TerminateJobObject(job, 1):
                errors.append('TerminateJobObject failed')
        except OSError as exc:
            errors.append(f'TerminateJobObject failed: {exc}')
        try:
            _wait_windows_job_empty(kernel, job, 5)
        except (OSError, RuntimeError) as exc:
            errors.append(str(exc))
        try:
            if not kernel.CloseHandle(job):
                errors.append('CloseHandle failed')
        except OSError as exc:
            errors.append(f'CloseHandle failed: {exc}')
        return errors


def process_tree() -> ProcessTree | None:
    """Select the host's containment adapter, or report no supported adapter."""
    if os.name == "posix":
        return _PosixProcessTree()
    if os.name == "nt":
        return _WindowsProcessTree()
    return None


def apply_harness_executable_override(clis: dict[str, list[str]]) -> None:
    """Apply the optional native OpenCode executable to the declared CLI."""
    native = os.environ.get('COACUS_EVAL_OPENCODE_EXE')
    if native and os.name == 'nt' and 'opencode' in clis:
        _replace_opencode_executable(clis, native)


def _replace_opencode_executable(clis: dict[str, list[str]], native: str) -> None:
    if not ntpath.isabs(native) or not native.lower().endswith('.exe'):
        raise ValueError('COACUS_EVAL_OPENCODE_EXE must be an absolute .exe path')
    clis['opencode'] = [native, *clis['opencode'][1:]]


def _batch_command(resolved: str, arguments: list[str], processor: str | None = None) -> str | None:
    parts = [resolved, *arguments]
    # Limit the wrapper to literal arguments that cmd can handle without expansion.
    if any(part.endswith('\\') or re.search(r'["%!?&|<>^\r\n\x00-\x1f]', part) for part in parts):
        return None
    cmd = processor or os.path.join(os.environ['SystemRoot'], 'System32', 'cmd.exe')
    command = ' '.join('"' + part + '"' for part in parts)
    return subprocess.list2cmdline([cmd, '/d', '/v:off', '/s', '/c']) + ' "' + command + '"'


def prepare_harness_command(argv: list[str]) -> list[str] | str | None:
    """Adapt a native wrapper invocation, or refuse unsafe batch arguments."""
    if os.name == 'nt':
        resolved = shutil.which(argv[0])
        if resolved and resolved.lower().endswith(('.cmd', '.bat')):
            return _batch_command(resolved, argv[1:])
    return argv
