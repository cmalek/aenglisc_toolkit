"""Hold a QLockFile until stdin closes. Usage: python lock_holder.py <lock path>."""

import sys
from pathlib import Path

from PySide6.QtCore import QLockFile

lock_path = Path(sys.argv[1])
lock_path.parent.mkdir(parents=True, exist_ok=True)
lock = QLockFile(str(lock_path))
lock.setStaleLockTime(0)
if not lock.tryLock(200):
    sys.exit(2)
print("locked", flush=True)  # noqa: T201
sys.stdin.read()  # blocks until the parent closes the pipe or dies
lock.unlock()
