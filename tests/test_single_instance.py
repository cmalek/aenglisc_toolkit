"""Tests for SingleInstanceGuard (ADR 0020)."""
# ruff: noqa: S101

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

import pytest
from oeapp.db import resolve_project_db_path
from oeapp.services.single_instance import (
    LockHolder,
    LockResult,
    SingleInstanceGuard,
)
from oeapp.utils import get_app_data_path
from PySide6.QtCore import QStandardPaths

from tests.support.lockproc import start_holder

NAME = "Ænglisc Toolkit"


@pytest.fixture
def holders():
    """Kill and reap every holder a test started."""
    started = []
    yield started
    for proc in started:
        proc.kill()
        proc.wait()


@pytest.fixture
def lock_path(tmp_path) -> Path:
    return tmp_path / "run" / NAME / "db-test.lock"


def test_acquire_then_second_guard_is_held(lock_path):
    first = SingleInstanceGuard(lock_path)
    second = SingleInstanceGuard(lock_path)
    try:
        assert first.acquire() is LockResult.ACQUIRED
        assert second.acquire() is LockResult.HELD
        holder = second.holder()
        assert isinstance(holder, LockHolder)
        assert holder.pid == os.getpid()
    finally:
        first.release()
        second.release()


def test_release_allows_reacquire(lock_path):
    first = SingleInstanceGuard(lock_path)
    assert first.acquire() is LockResult.ACQUIRED
    first.release()
    second = SingleInstanceGuard(lock_path)
    try:
        assert second.acquire() is LockResult.ACQUIRED
    finally:
        second.release()


def test_release_without_acquire_is_safe(lock_path):
    SingleInstanceGuard(lock_path).release()


def test_second_process_holds_lock_refuses_us(lock_path, holders):
    proc = start_holder(lock_path)
    holders.append(proc)
    guard = SingleInstanceGuard(lock_path)
    assert guard.acquire() is LockResult.HELD
    holder = guard.holder()
    assert holder is not None
    assert holder.pid == proc.pid


def test_killed_holder_is_recovered(lock_path, holders):
    proc = start_holder(lock_path)
    holders.append(proc)
    proc.kill()
    proc.wait()
    guard = SingleInstanceGuard(lock_path)
    try:
        assert guard.acquire() is LockResult.ACQUIRED
    finally:
        guard.release()


def test_empty_lock_file_is_held_with_no_holder_info(lock_path):
    lock_path.parent.mkdir(parents=True)
    lock_path.write_text("")
    guard = SingleInstanceGuard(lock_path)
    assert guard.acquire() is LockResult.HELD
    assert guard.holder() is None


def test_missing_lock_directory_is_created_and_data_dir_untouched(tmp_path):
    lock_path = tmp_path / "run" / NAME / "x.lock"
    data = tmp_path / "data"
    guard = SingleInstanceGuard(lock_path)
    try:
        assert guard.acquire() is LockResult.ACQUIRED
        assert lock_path.parent.is_dir()
        assert not data.exists()
    finally:
        guard.release()


@pytest.mark.skipif(
    sys.platform == "win32" or (hasattr(os, "geteuid") and os.geteuid() == 0),
    reason="needs POSIX permissions and a non-root user",
)
def test_unwritable_directory_is_no_permission(tmp_path):
    parent = tmp_path / "locked"
    parent.mkdir()
    parent.chmod(0o500)
    try:
        guard = SingleInstanceGuard(parent / NAME / "x.lock")
        assert guard.acquire() is LockResult.NO_PERMISSION
    finally:
        parent.chmod(0o700)


def test_lock_path_for_is_keyed_by_resolved_db_path(tmp_path, monkeypatch):
    db = tmp_path / "a.db"
    db.write_text("")
    link = tmp_path / "link.db"
    link.symlink_to(db)
    other = tmp_path / "b.db"
    other.write_text("")
    lock_dir = tmp_path / "locks"

    absolute = SingleInstanceGuard.lock_path_for(db, lock_dir)
    monkeypatch.chdir(tmp_path)
    assert SingleInstanceGuard.lock_path_for(Path("a.db"), lock_dir) == absolute
    assert SingleInstanceGuard.lock_path_for(link, lock_dir) == absolute
    assert SingleInstanceGuard.lock_path_for(other, lock_dir) != absolute
    assert absolute.parent == lock_dir
    assert re.fullmatch(r"db-[0-9a-f]{16}\.lock", absolute.name)

    # A relative path means a different file from a different directory.
    sub = tmp_path / "sub"
    sub.mkdir()
    here = SingleInstanceGuard.lock_path_for(Path("c.db"), lock_dir)
    monkeypatch.chdir(sub)
    assert SingleInstanceGuard.lock_path_for(Path("c.db"), lock_dir) != here


def test_default_lock_dir_is_the_runtime_location(tmp_path, monkeypatch):
    """The folder comes from Qt's RuntimeLocation (not a copied formula)."""
    asked = []

    def fake(location):
        asked.append(location)
        return str(tmp_path / "rt")

    monkeypatch.setattr(QStandardPaths, "writableLocation", staticmethod(fake))
    path = SingleInstanceGuard.lock_path_for(tmp_path / "a.db")
    assert asked == [QStandardPaths.StandardLocation.RuntimeLocation]
    assert path.parent == tmp_path / "rt" / NAME


def test_empty_runtime_location_falls_back_to_the_app_data_folder(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(QStandardPaths, "writableLocation", staticmethod(lambda _l: ""))
    path = SingleInstanceGuard.lock_path_for(tmp_path / "a.db")
    assert path.is_absolute()
    assert path.parent == get_app_data_path()


@pytest.mark.parametrize("platform", ["darwin", "win32"])
def test_case_variants_share_a_lock_on_case_insensitive_platforms(
    platform, tmp_path, monkeypatch
):
    monkeypatch.setattr(sys, "platform", platform)
    lock_dir = tmp_path / "locks"
    upper = SingleInstanceGuard.lock_path_for(tmp_path / "Proj.DB", lock_dir)
    lower = SingleInstanceGuard.lock_path_for(tmp_path / "proj.db", lock_dir)
    assert upper == lower
    assert upper.name == upper.name.lower()


def test_case_variants_stay_distinct_on_linux(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    lock_dir = tmp_path / "locks"
    upper = SingleInstanceGuard.lock_path_for(tmp_path / "Proj.db", lock_dir)
    lower = SingleInstanceGuard.lock_path_for(tmp_path / "proj.db", lock_dir)
    assert upper != lower


def test_last_error_is_empty_before_and_after_a_good_lock(lock_path):
    guard = SingleInstanceGuard(lock_path)
    assert guard.last_error == ""
    try:
        assert guard.acquire() is LockResult.ACQUIRED
        assert guard.last_error == ""
    finally:
        guard.release()


def test_mkdir_failure_records_the_os_error(tmp_path):
    blocker = tmp_path / "blocker"
    blocker.write_text("a file where the lock folder should be")
    guard = SingleInstanceGuard(blocker / NAME / "x.lock")
    assert guard.acquire() is LockResult.FAILED
    assert str(blocker) in guard.last_error or "Not a directory" in guard.last_error


@pytest.mark.skipif(
    sys.platform == "win32" or (hasattr(os, "geteuid") and os.geteuid() == 0),
    reason="needs POSIX permissions and a non-root user",
)
def test_permission_failure_records_the_error(tmp_path):
    parent = tmp_path / "locked"
    parent.mkdir()
    parent.chmod(0o500)
    try:
        guard = SingleInstanceGuard(parent / NAME / "x.lock")
        assert guard.acquire() is LockResult.NO_PERMISSION
        assert "ermission" in guard.last_error
    finally:
        parent.chmod(0o700)


def test_env_db_override_changes_the_lock_path(tmp_path, monkeypatch):
    lock_dir = tmp_path / "locks"
    monkeypatch.setenv("AENGLISC_TOOLKIT_DB_PATH", str(tmp_path / "one.db"))
    one = SingleInstanceGuard.lock_path_for(resolve_project_db_path(), lock_dir)
    monkeypatch.setenv("AENGLISC_TOOLKIT_DB_PATH", str(tmp_path / "two.db"))
    two = SingleInstanceGuard.lock_path_for(resolve_project_db_path(), lock_dir)
    assert one != two
