"""A cross-process file lock for `publish.lock`. A 35-line copy of the rotation skill's lock (ADR 0051): skills do not import each other."""

import contextlib
import sys
import time

if sys.platform == "win32":
    import msvcrt
else:
    import fcntl


class LockTimeout(TimeoutError):
    pass


def _try_lock(fh):
    if sys.platform == "win32":
        fh.seek(0)
        msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)


def _unlock(fh):
    if sys.platform == "win32":
        fh.seek(0)
        msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        fcntl.flock(fh.fileno(), fcntl.LOCK_UN)


@contextlib.contextmanager
def file_lock(path, timeout=60.0, poll=0.05):
    path.parent.mkdir(parents=True, exist_ok=True)
    fh = path.open("a+b", buffering=0)
    try:
        deadline = time.monotonic() + timeout
        while True:
            try:
                _try_lock(fh)
                break
            except OSError:
                if time.monotonic() >= deadline:
                    raise LockTimeout(f"lock {path.name} busy") from None
                time.sleep(poll)
        try:
            yield
        finally:
            _unlock(fh)
    finally:
        fh.close()
