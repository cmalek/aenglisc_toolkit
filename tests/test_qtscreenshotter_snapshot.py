"""Tests for the scratch area and live-DB Snapshot (ADR 0036, D2)."""

from __future__ import annotations

import hashlib
import sqlite3
from pathlib import Path

import pytest
from qtscreenshotter.scratch import ScratchArea
from qtscreenshotter.snapshot import (
    LiveFileWitness,
    Snapshot,
    SnapshotError,
    resolve_live_db,
)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _make_wal_db(path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("CREATE TABLE t (x INTEGER)")
    conn.executemany("INSERT INTO t VALUES (?)", [(1,), (2,)])
    conn.commit()
    return conn


def _rows(path: Path) -> list[int]:
    conn = sqlite3.connect(path)
    try:
        return [r[0] for r in conn.execute("SELECT x FROM t ORDER BY x")]
    finally:
        conn.close()


def test_snapshot_copies_rows_from_wal_db(tmp_path: Path) -> None:
    live = tmp_path / "live.db"
    writer = _make_wal_db(live)
    writer.execute("INSERT INTO t VALUES (99)")  # uncommitted
    dest = tmp_path / "snap.db"
    Snapshot.take(live, dest)
    assert _rows(dest) == [1, 2]
    writer.commit()
    dest2 = tmp_path / "snap2.db"
    Snapshot.take(live, dest2)
    assert _rows(dest2) == [1, 2, 99]
    check = sqlite3.connect(dest2)
    assert check.execute("PRAGMA integrity_check").fetchone() == ("ok",)
    check.close()
    writer.close()


def test_snapshot_leaves_live_files_untouched_when_app_closed(
    tmp_path: Path,
) -> None:
    live = tmp_path / "live.db"
    _make_wal_db(live).close()
    for suffix in ("-wal", "-shm"):
        live.with_name(live.name + suffix).unlink(missing_ok=True)
    before = _sha(live)
    Snapshot.take(live, tmp_path / "snap.db")
    assert _sha(live) == before
    assert not live.with_name("live.db-wal").exists()
    assert not live.with_name("live.db-shm").exists()
    assert _rows(tmp_path / "snap.db") == [1, 2]


def test_snapshot_reads_through_wal_when_app_running(tmp_path: Path) -> None:
    live = tmp_path / "live.db"
    writer = _make_wal_db(live)
    wal = live.with_name("live.db-wal")
    assert wal.exists()
    db_before, wal_before = _sha(live), _sha(wal)
    listing = {p.name for p in tmp_path.iterdir()}
    Snapshot.take(live, tmp_path / "snap.db")
    assert {p.name for p in tmp_path.iterdir()} - listing == {"snap.db"}
    assert _rows(tmp_path / "snap.db") == [1, 2]
    assert _sha(live) == db_before
    assert _sha(wal) == wal_before
    writer.close()


def test_snapshot_fails_clearly_on_missing_db(tmp_path: Path) -> None:
    ro = tmp_path / "ro"
    ro.mkdir()
    ro.chmod(0o555)
    try:
        with pytest.raises(SnapshotError, match=r"missing\.db"):
            Snapshot.take(ro / "missing.db", tmp_path / "snap.db")
    finally:
        ro.chmod(0o755)
    assert not (ro / "missing.db").exists()


def test_snapshot_refuses_stale_wal_without_shm(tmp_path: Path) -> None:
    live = tmp_path / "live.db"
    _make_wal_db(live).close()
    wal = live.with_name("live.db-wal")
    wal.write_bytes(b"\x00" * 64)
    shm = live.with_name("live.db-shm")
    shm.unlink(missing_ok=True)
    before = _sha(live)
    with pytest.raises(SnapshotError, match="Stale WAL"):
        Snapshot.take(live, tmp_path / "snap.db")
    assert not shm.exists()
    assert _sha(live) == before
    assert not (tmp_path / "snap.db").exists()


def test_snapshot_refuses_stale_wal_in_read_only_directory(
    tmp_path: Path,
) -> None:
    ro = tmp_path / "ro"
    ro.mkdir()
    live = ro / "live.db"
    _make_wal_db(live).close()
    live.with_name("live.db-wal").write_bytes(b"\x00" * 64)
    live.with_name("live.db-shm").unlink(missing_ok=True)
    ro.chmod(0o555)
    try:
        with pytest.raises(SnapshotError):
            Snapshot.take(live, tmp_path / "snap.db")
    finally:
        ro.chmod(0o755)
    assert not live.with_name("live.db-shm").exists()


def test_snapshot_rejects_non_database(tmp_path: Path) -> None:
    live = tmp_path / "junk.db"
    live.write_bytes(b"not a database" * 100)
    with pytest.raises(SnapshotError):
        Snapshot.take(live, tmp_path / "snap.db")


def test_environment_paths_all_under_root(tmp_path: Path) -> None:
    root = tmp_path / ".qtscreenshotter" / "scratch"
    scratch = ScratchArea(root)
    scratch.create()
    env = scratch.environment()
    assert set(env) == {
        "AENGLISC_TOOLKIT_DATA_PATH",
        "AENGLISC_TOOLKIT_DB_PATH",
        "AENGLISC_TOOLKIT_CACHE_PATH",
    }
    for value in env.values():
        assert root in (*Path(value).parents, root)
    assert scratch.db_path == root / "projects" / "default.db"
    assert scratch.db_path.parent.is_dir()
    assert scratch.settings_dir == root / "settings"
    assert scratch.staged_dir == root.parent / "staged"
    assert scratch.data_dir.is_dir()
    assert scratch.cache_dir.is_dir()


def test_cleanup_removes_scratch_but_not_staged(tmp_path: Path) -> None:
    root = tmp_path / ".qtscreenshotter" / "scratch"
    scratch = ScratchArea(root)
    scratch.create()
    scratch.staged_dir.mkdir(parents=True, exist_ok=True)
    (scratch.staged_dir / "a.png").write_bytes(b"x")
    scratch.cleanup()
    assert not root.exists()
    assert (scratch.staged_dir / "a.png").exists()


def test_purge_stale_removes_leftover_scratch(tmp_path: Path) -> None:
    root = tmp_path / ".qtscreenshotter" / "scratch"
    (root / "projects").mkdir(parents=True)
    (root / "projects" / "default.db").write_bytes(b"old")
    ScratchArea(root).purge_stale()
    assert not root.exists()
    ScratchArea(root).purge_stale()  # idempotent


def test_witness_reports_info_not_error_on_change(tmp_path: Path) -> None:
    live = tmp_path / "live.db"
    writer = _make_wal_db(live)
    witness = LiveFileWitness(live)
    witness.before()
    unchanged = witness.after()
    assert unchanged.changed is False
    writer.execute("INSERT INTO t VALUES (7)")
    writer.commit()
    changed = witness.after()
    assert changed.changed is True
    assert "live.db" in changed.details
    writer.close()


def test_resolve_live_db_override_wins(tmp_path: Path) -> None:
    assert resolve_live_db(tmp_path / "x.db") == tmp_path / "x.db"


def test_resolve_live_db_honours_env(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AENGLISC_TOOLKIT_DB_PATH", str(tmp_path / "env.db"))
    assert resolve_live_db(None) == tmp_path / "env.db"
