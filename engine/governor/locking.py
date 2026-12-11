"""Host file-lock operations for transactions on a persistent ledger."""

from __future__ import annotations

import os
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path


def ensure_state_directory(path: Path) -> None:
    """Create the state directory and restrict its POSIX permission bits."""
    path.mkdir(parents=True, exist_ok=True)
    if os.name != "nt":
        path.chmod(0o700)


def _lock_operations() -> tuple[Callable[[int], None], Callable[[int], None]]:
    try:
        import fcntl
    except ImportError:
        import msvcrt

        def acquire(descriptor: int) -> None:
            os.lseek(descriptor, 0, os.SEEK_SET)
            msvcrt.locking(descriptor, msvcrt.LK_LOCK, 1)

        def unlock(descriptor: int) -> None:
            os.lseek(descriptor, 0, os.SEEK_SET)
            msvcrt.locking(descriptor, msvcrt.LK_UNLCK, 1)
    else:
        def acquire(descriptor: int) -> None:
            fcntl.flock(descriptor, fcntl.LOCK_EX)

        def unlock(descriptor: int) -> None:
            fcntl.flock(descriptor, fcntl.LOCK_UN)

    return acquire, unlock


@contextmanager
def exclusive_lock(path: Path) -> Iterator[None]:
    """Hold the existing whole-file or first-byte lock for one transaction."""
    acquire, unlock = _lock_operations()
    descriptor = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        acquire(descriptor)
        try:
            yield
        finally:
            unlock(descriptor)
    finally:
        os.close(descriptor)
