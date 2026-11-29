"""Start a subprocess that holds a QLockFile, for two-process tests."""

import queue
import subprocess
import sys
import threading
from pathlib import Path

_SCRIPT = Path(__file__).with_name("lock_holder.py")


def start_holder(lock_path: Path, timeout: float = 10.0) -> subprocess.Popen:
    """
    Start a process that holds ``lock_path`` and wait until it has locked it.

    Args:
        lock_path: Lock file the child locks (parent folders are created).
        timeout: Seconds to wait for the child to report the lock.

    Returns:
        The running child. Kill and wait it when done.

    Raises:
        RuntimeError: When the child exits early or does not lock in time.

    """
    proc = subprocess.Popen(
        [sys.executable, "-I", str(_SCRIPT), str(lock_path)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    )
    lines: queue.Queue[str] = queue.Queue()
    assert proc.stdout is not None  # noqa: S101
    threading.Thread(
        target=lambda: lines.put(proc.stdout.readline()), daemon=True
    ).start()
    try:
        line = lines.get(timeout=timeout)
    except queue.Empty:
        proc.kill()
        proc.wait()
        msg = "lock holder did not report within the timeout"
        raise RuntimeError(msg) from None
    if line.strip() != "locked":
        proc.kill()
        proc.wait()
        msg = f"lock holder exited early (output {line!r}, code {proc.returncode})"
        raise RuntimeError(msg)
    return proc
