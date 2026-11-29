"""Pin the QLockFile and QStandardPaths behaviours ADR 0020 relies on."""
# ruff: noqa: S101, PLR2004, T201

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import pytest
from oeapp.utils import get_app_data_path
from PySide6.QtCore import QLockFile, QStandardPaths, QSysInfo

from tests.support.lockproc import start_holder

LOCKED = QLockFile.LockError


@pytest.fixture
def holders():
    """Kill and reap every holder a test started."""
    started = []
    yield started
    for proc in started:
        proc.kill()
        proc.wait()


def _lock(path: Path) -> QLockFile:
    lock = QLockFile(str(path))
    lock.setStaleLockTime(0)
    return lock


@pytest.fixture
def lock_path(tmp_path) -> Path:
    """Lock file in a non-ASCII folder, as the app's folder name is."""
    return tmp_path / "Ænglisc Toolkit" / "x.lock"


def test_second_process_is_refused_fast(lock_path, holders):
    holders.append(start_holder(lock_path))
    lock = _lock(lock_path)
    started = time.monotonic()
    assert lock.tryLock(200) is False
    assert time.monotonic() - started < 1.5
    assert lock.error() == LOCKED.LockFailedError


def test_lock_info_names_the_holder(lock_path, holders):
    proc = start_holder(lock_path)
    holders.append(proc)
    pid, hostname, appname = _lock(lock_path).getLockInfo()
    assert pid == proc.pid
    assert hostname == QSysInfo.machineHostName()
    assert appname  # the process name, not the application name


@pytest.mark.parametrize("content", ["", "garbage"])
def test_lock_info_is_zero_for_empty_or_garbage_file(lock_path, content):
    lock_path.parent.mkdir(parents=True)
    lock_path.write_text(content)
    lock = _lock(lock_path)
    assert lock.tryLock(200) is False
    assert lock.error() == LOCKED.LockFailedError
    assert lock.getLockInfo() == (0, "", "")


def test_killed_holder_is_recovered(lock_path, holders):
    proc = start_holder(lock_path)
    holders.append(proc)
    proc.kill()
    proc.wait()
    lock = _lock(lock_path)
    assert lock.tryLock(200) is True
    lock.unlock()


def test_release_then_reacquire(lock_path):
    lock_path.parent.mkdir(parents=True)
    first = _lock(lock_path)
    assert first.tryLock(200)
    first.unlock()
    second = _lock(lock_path)
    assert second.tryLock(200)
    second.unlock()


@pytest.mark.skipif(
    sys.platform == "win32" or (hasattr(os, "geteuid") and os.geteuid() == 0),
    reason="needs POSIX permissions and a non-root user",
)
def test_read_only_directory_gives_permission_error(lock_path):
    lock_path.parent.mkdir(parents=True)
    lock_path.parent.chmod(0o500)
    try:
        lock = _lock(lock_path)
        assert lock.tryLock(200) is False
        assert lock.error() == LOCKED.PermissionError
    finally:
        lock_path.parent.chmod(0o700)


def test_missing_directory_gives_unknown_error(lock_path):
    lock = _lock(lock_path)  # parent was never created
    assert lock.tryLock(200) is False
    assert lock.error() == LOCKED.UnknownError


#: Qt's lock file lines: pid, process name, hostname, machine id, boot id.
_PID, _HOSTNAME, _MACHINE_ID, _BOOT_ID = 0, 2, 3, 4
_OTHER_ID = "AAAAAAAA-0000-0000-0000-000000000000"


def _rewritten_lock(lock_path, holders, edits, *, kill):
    """Start a holder, optionally kill it, then rewrite lines of its lock file."""
    proc = start_holder(lock_path)
    holders.append(proc)
    lines = lock_path.read_text().splitlines()
    if len(lines) < 5:
        pytest.skip("this Qt/platform does not record machine and boot ids")
    if kill:
        proc.kill()
        proc.wait()
    for index, value in edits.items():
        lines[index] = value
    lock_path.write_text("\n".join(lines) + "\n")
    return _lock(lock_path)


def test_hostname_alone_does_not_make_a_lock_foreign(lock_path, holders):
    """Qt compares the machine id, not the hostname (probed, macOS, Qt 6.12)."""
    lock = _rewritten_lock(lock_path, holders, {_HOSTNAME: "other"}, kill=True)
    assert lock.tryLock(200) is True


def test_lock_from_another_machine_is_not_recovered(lock_path, holders):
    """Documents ADR D6: a lock whose machine id differs is never taken over."""
    lock = _rewritten_lock(
        lock_path, holders, {_HOSTNAME: "other", _MACHINE_ID: _OTHER_ID}, kill=True
    )
    assert lock.tryLock(200) is False
    assert lock.error() == LOCKED.LockFailedError


def test_lock_from_previous_boot_with_dead_pid_is_recovered(lock_path, holders):
    lock = _rewritten_lock(lock_path, holders, {_BOOT_ID: _OTHER_ID}, kill=True)
    assert lock.tryLock(200) is True


def test_lock_from_previous_boot_with_live_pid_stays_held(lock_path, holders):
    """Documents the PID-reuse risk: an unrelated live PID keeps the lock held."""
    lock = _rewritten_lock(lock_path, holders, {_BOOT_ID: _OTHER_ID}, kill=False)
    assert lock.tryLock(200) is False


def test_deleting_a_held_lock_file_lets_a_second_lock_in(lock_path):
    lock_path.parent.mkdir(parents=True)
    first = _lock(lock_path)
    assert first.tryLock(200)
    lock_path.unlink()
    second = _lock(lock_path)
    try:
        assert second.tryLock(200) is True
    finally:
        second.unlock()


def test_runtime_location_is_usable_and_not_the_cache(capsys):
    runtime = Path(QStandardPaths.writableLocation(QStandardPaths.RuntimeLocation))
    cache = Path(QStandardPaths.writableLocation(QStandardPaths.GenericCacheLocation))
    with capsys.disabled():
        print(f"\nRuntimeLocation on {sys.platform}: {runtime}")
    assert str(runtime)
    assert runtime != cache
    assert runtime != Path.home()
    probe = runtime / "Ænglisc Toolkit Probe"
    probe.mkdir(parents=True, exist_ok=True)
    try:
        (probe / "x").write_text("ok")
    finally:
        for child in probe.iterdir():
            child.unlink()
        probe.rmdir()
    if sys.platform.startswith("linux") and os.environ.get("XDG_RUNTIME_DIR"):
        assert runtime == Path(os.environ["XDG_RUNTIME_DIR"])
    assert runtime != get_app_data_path() or sys.platform in {"darwin", "win32"}
