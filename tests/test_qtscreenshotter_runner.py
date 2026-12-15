"""
Tests for the worker entry point and the parent capture runner (ADR 0036, D6).

The runner tests drive a stub worker module put on ``PYTHONPATH`` through
``extra_env``; every path and ``AENGLISC_TOOLKIT_*`` variable is under
``tmp_path``. The real-worker tests only exercise the isolation and
newer-database exits, which happen before any ``QApplication`` exists.
"""
# ruff: noqa: S101

from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
import textwrap
import time
from pathlib import Path

import pytest
from qtscreenshotter.runner import CaptureRunner, ResultCollector, ShotResult
from qtscreenshotter.scratch import ScratchArea
from qtscreenshotter.shotlist import Shot, ShotList
from qtscreenshotter.worker.isolation import EXIT_ISOLATION, EXIT_NEWER_DB

REPO = Path(__file__).resolve().parent.parent

#: A killed worker must be reported well within this many seconds.
KILL_LIMIT_S = 30

#: A stalled worker (stall limit 1 s) must be killed within this many seconds,
#: far below the 60 s worker timeout used by the stall test.
STALL_KILL_LIMIT_S = 20

#: Upper bound for any subprocess a test starts directly.
SUBPROCESS_LIMIT_S = 120

_STUB = textwrap.dedent(
    """
    import argparse, json, os, sys, time
    from pathlib import Path

    p = argparse.ArgumentParser()
    for flag in ("--scratch", "--shotlist", "--theme", "--ids"):
        p.add_argument(flag, required=True)
    a = p.parse_args()
    plan = json.loads(os.environ.get("STUB_PLAN", "{}"))
    staged = Path(a.scratch).parent / "staged"
    staged.mkdir(parents=True, exist_ok=True)
    if "exit" in plan:
        print("noise line", file=sys.stderr)
        print(plan.get("stderr", "boom"), file=sys.stderr)
        sys.exit(plan["exit"])
    if plan.get("sleep_at") == -1:
        time.sleep(600)
    db_ok = Path(os.environ["AENGLISC_TOOLKIT_DB_PATH"]).is_file()
    results = staged / f"results-{a.theme}.jsonl"
    with results.open("a") as out:
        for n, shot_id in enumerate(i for i in a.ids.split(",") if i):
            if plan.get("sleep_at") == n:
                time.sleep(600)
            if plan.get("slow_at") == n:
                end = time.monotonic() + plan["slow_s"]
                while time.monotonic() < end:
                    beat = {"heartbeat": shot_id, "stage": "scene-started"}
                    out.write(json.dumps(beat) + "\\n")
                    out.flush()
                    time.sleep(plan["beat_s"])
            ok = shot_id not in plan.get("fail", [])
            if ok:
                (staged / f"{shot_id}.png").write_bytes(b"fake png")
            if plan.get("echo_qpa"):
                msg = os.environ.get("QT_QPA_PLATFORM", "<unset>")
            else:
                msg = f"{a.theme} db={db_ok}" if ok else "scene broke"
            out.write(json.dumps({"id": shot_id, "ok": ok, "message": msg}) + "\\n")
            out.flush()
    """
)


def _shot(shot_id: str, theme: str = "light", kind: str = "window") -> Shot:
    if kind == "composite":
        return Shot(
            id=shot_id,
            file=f"{shot_id}.png",
            kind="composite",
            width=10,
            height=10,
            inputs=("a",),
        )
    return Shot(
        id=shot_id,
        file=f"{shot_id}.png",
        width=10,
        height=10,
        theme=theme,  # type: ignore[arg-type]
        scene="s",
        project="P",
    )


@pytest.fixture
def shotlist() -> ShotList:
    return ShotList(
        (
            _shot("a"),
            _shot("b"),
            _shot("c", "dark"),
            _shot("d", kind="composite"),
        )
    )


@pytest.fixture
def live_db(tmp_path: Path) -> Path:
    path = tmp_path / "live" / "default.db"
    path.parent.mkdir()
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE t (x INTEGER)")
    conn.commit()
    conn.close()
    return path


@pytest.fixture
def scratch(tmp_path: Path) -> ScratchArea:
    return ScratchArea(tmp_path / ".qtscreenshotter" / "scratch")


@pytest.fixture
def stub_dir(tmp_path: Path) -> Path:
    directory = tmp_path / "stubs"
    directory.mkdir()
    (directory / "stub_worker.py").write_text(_STUB, encoding="utf-8")
    return directory


def _runner(  # noqa: PLR0913, PLR0917
    scratch: ScratchArea,
    shotlist: ShotList,
    live_db: Path,
    stub_dir: Path,
    plan: dict[str, object] | None = None,
    timeout_s: int = 60,
    stall_s: float = 90,
) -> CaptureRunner:
    return CaptureRunner(
        scratch,
        shotlist,
        live_db,
        timeout_s=timeout_s,
        stall_s=stall_s,
        worker_module="stub_worker",
        extra_env={"PYTHONPATH": str(stub_dir), "STUB_PLAN": json.dumps(plan or {})},
    )


def _by_id(results: list[ShotResult]) -> dict[str, ShotResult]:
    return {r.id: r for r in results}


def test_runner_collects_results_per_theme(scratch, shotlist, live_db, stub_dir):
    results = _runner(scratch, shotlist, live_db, stub_dir).run(None, ["light", "dark"])
    assert [r.id for r in results] == ["a", "b", "c"]
    assert results[0] == ShotResult("a", ok=True, message="light db=True")
    assert results[1] == ShotResult("b", ok=True, message="light db=True")
    assert results[2] == ShotResult("c", ok=True, message="dark db=True")
    for shot_id in ("a", "b", "c"):
        assert (scratch.staged_dir / f"{shot_id}.png").is_file()


def test_runner_runs_only_requested_themes_and_ids(
    scratch, shotlist, live_db, stub_dir
):
    results = _runner(scratch, shotlist, live_db, stub_dir).run(["b", "c"], ["light"])
    assert [r.id for r in results] == ["b"]


def test_failed_shot_does_not_stop_others(scratch, shotlist, live_db, stub_dir):
    results = _runner(scratch, shotlist, live_db, stub_dir, {"fail": ["a"]}).run(
        None, ["light"]
    )
    by_id = _by_id(results)
    assert by_id["a"] == ShotResult("a", ok=False, message="scene broke")
    assert by_id["b"].ok
    assert not (scratch.staged_dir / "a.png").exists()


def test_stale_staged_image_and_results_are_removed_before_run(
    scratch, shotlist, live_db, stub_dir
):
    scratch.staged_dir.mkdir(parents=True)
    (scratch.staged_dir / "a.png").write_bytes(b"old")
    (scratch.staged_dir / "results-dark.jsonl").write_text("{}\n")
    _runner(scratch, shotlist, live_db, stub_dir, {"fail": ["a"]}).run(["a"], ["light"])
    assert not (scratch.staged_dir / "a.png").exists()
    assert not (scratch.staged_dir / "results-dark.jsonl").exists()


def test_timeout_kills_worker_and_reports_every_pending_shot(
    scratch, shotlist, live_db, stub_dir
):
    runner = _runner(scratch, shotlist, live_db, stub_dir, {"sleep_at": -1}, 2)
    start = time.monotonic()
    results = runner.run(None, ["light"])
    assert time.monotonic() - start < KILL_LIMIT_S
    assert [r.id for r in results] == ["a", "b"]
    for result in results:
        assert not result.ok
        assert "timed out" in result.message


def test_partial_results_survive_a_kill(scratch, shotlist, live_db, stub_dir):
    runner = _runner(scratch, shotlist, live_db, stub_dir, {"sleep_at": 1}, 2)
    by_id = _by_id(runner.run(None, ["light"]))
    assert by_id["a"].ok
    assert not by_id["b"].ok
    assert "timed out" in by_id["b"].message


def test_stalled_worker_is_killed_at_stall_limit_keeping_earlier_results(
    scratch, shotlist, live_db, stub_dir
):
    """A Shot that hangs costs the stall limit, not the whole-worker timeout."""
    runner = _runner(
        scratch, shotlist, live_db, stub_dir, {"sleep_at": 1}, timeout_s=60, stall_s=1
    )
    start = time.monotonic()
    by_id = _by_id(runner.run(None, ["light"]))
    assert time.monotonic() - start < STALL_KILL_LIMIT_S
    assert by_id["a"].ok
    assert not by_id["b"].ok
    assert "sent no heartbeat or result for 1 s" in by_id["b"].message
    assert (scratch.staged_dir / "a.png").read_bytes() == b"fake png"


def test_slow_shot_that_heartbeats_is_not_killed(scratch, shotlist, live_db, stub_dir):
    """A Shot longer than the stall limit survives while it keeps heartbeating."""
    plan = {"slow_at": 0, "slow_s": 3, "beat_s": 0.3}
    runner = _runner(scratch, shotlist, live_db, stub_dir, plan, stall_s=1)
    by_id = _by_id(runner.run(None, ["light"]))
    assert by_id["a"] == ShotResult("a", ok=True, message="light db=True")
    assert by_id["b"].ok


def test_result_reader_ignores_heartbeat_lines(tmp_path):
    results = tmp_path / "results-light.jsonl"
    results.write_text(
        '{"heartbeat": null, "stage": "startup-done"}\n'
        '{"heartbeat": "a", "stage": "project-loaded"}\n'
        '{"id": "a", "ok": true, "message": ""}\n'
        '{"heartbeat": "b", "stage": "shot-started"}\n',
        encoding="utf-8",
    )
    assert ResultCollector.read(results) == {"a": ShotResult("a", ok=True, message="")}


@pytest.mark.usefixtures("qapp")
def test_worker_stops_background_before_first_shot(scratch, shotlist, monkeypatch):
    """Backup timer and autosave are stopped before any Shot is taken."""
    from unittest.mock import MagicMock  # noqa: PLC0415

    events: list[str] = []
    window = MagicMock()
    window.backup_timer.stop.side_effect = lambda: events.append("backup stopped")
    window.autosave_service.cancel.side_effect = lambda: events.append(
        "autosave cancelled"
    )
    monkeypatch.setattr(
        "oeapp.ui.application.build_app_for_capture", lambda _theme: (None, window)
    )
    worker = _worker(scratch, shotlist)
    monkeypatch.setattr(
        worker, "take", lambda _w, _p, i: events.append(f"take {i}") or (True, "")
    )
    worker.capture_all()
    assert events[:3] == ["backup stopped", "autosave cancelled", "take a"]
    lines = worker.results_file.read_text(encoding="utf-8").splitlines()
    stages = [json.loads(line).get("stage") for line in lines]
    assert stages[:3] == ["worker-started", "startup-done", "shot-started"]


def test_staged_images_from_earlier_shots_survive_timeout(
    scratch, shotlist, live_db, stub_dir
):
    _runner(scratch, shotlist, live_db, stub_dir, {"sleep_at": 1}, 2).run(
        None, ["light"]
    )
    assert (scratch.staged_dir / "a.png").read_bytes() == b"fake png"
    assert not (scratch.staged_dir / "b.png").exists()


def test_scratch_removed_after_run_even_after_timeout(
    scratch, shotlist, live_db, stub_dir
):
    _runner(scratch, shotlist, live_db, stub_dir, {"sleep_at": -1}, 2).run(
        None, ["light"]
    )
    assert not scratch.root.exists()
    assert scratch.staged_dir.is_dir()


def test_exit_code_3_reports_newer_database(scratch, shotlist, live_db, stub_dir):
    plan = {"exit": EXIT_NEWER_DB, "stderr": "revision deadbeef is newer"}
    results = _runner(scratch, shotlist, live_db, stub_dir, plan).run(
        None, ["light", "dark"]
    )
    assert [r.id for r in results] == ["a", "b", "c"]
    for result in results:
        assert not result.ok
        assert "newer" in result.message.lower()
        assert "revision deadbeef is newer" in result.message


def test_exit_code_4_reports_isolation_failure(scratch, shotlist, live_db, stub_dir):
    plan = {"exit": EXIT_ISOLATION, "stderr": "paths outside scratch: x"}
    results = _runner(scratch, shotlist, live_db, stub_dir, plan).run(None, ["light"])
    for result in results:
        assert not result.ok
        assert "isolation" in result.message.lower()
        assert "paths outside scratch: x" in result.message


def test_worker_exiting_without_result_reports_the_exit(
    scratch, shotlist, live_db, stub_dir
):
    plan = {"exit": 1, "stderr": "Traceback: kaboom"}
    results = _runner(scratch, shotlist, live_db, stub_dir, plan).run(None, ["dark"])
    assert results == [
        ShotResult(
            "c",
            ok=False,
            message="Worker for theme 'dark' exited with code 1 before "
            "reporting this Shot: Traceback: kaboom",
        )
    ]


def test_child_environment_has_no_qt_qpa_platform(
    scratch, shotlist, live_db, stub_dir, monkeypatch
):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    results = _runner(scratch, shotlist, live_db, stub_dir, {"echo_qpa": True}).run(
        ["a"], ["light"]
    )
    assert results == [ShotResult("a", ok=True, message="<unset>")]


def test_runner_reports_live_file_witness(scratch, shotlist, live_db, stub_dir):
    runner = _runner(scratch, shotlist, live_db, stub_dir)
    runner.run(["a"], ["light"])
    assert runner.witness is not None
    assert not runner.witness.changed


def test_runner_module_stays_light() -> None:
    code = (
        "import sys, qtscreenshotter.runner;"
        "print('PySide6.QtWidgets' in sys.modules,"
        " 'qtscreenshotter.worker.__main__' in sys.modules,"
        " 'oeapp.ui' in sys.modules)"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        cwd=REPO,
        check=False,
        timeout=SUBPROCESS_LIMIT_S,
    )
    assert result.stdout.strip() == "False False False", result.stderr


# --- the real worker: isolation and newer-database exits --------------------


def _real_worker(
    scratch: ScratchArea, shotlist_path: Path, **override: str
) -> subprocess.CompletedProcess[str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("AENGLISC_")}
    env.update(scratch.environment())
    env["QT_QPA_PLATFORM"] = "offscreen"
    env.update(override)
    args = ["--scratch", str(scratch.root), "--shotlist", str(shotlist_path)]
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "qtscreenshotter.worker",
            *args,
            *("--theme", "light", "--ids", "a"),
        ],
        capture_output=True,
        text=True,
        env=env,
        cwd=REPO,
        check=False,
        timeout=SUBPROCESS_LIMIT_S,
    )


@pytest.fixture
def shotlist_path(tmp_path: Path) -> Path:
    path = tmp_path / "screenshots.toml"
    path.write_text(
        '[[shot]]\nid = "a"\nfile = "a.png"\nwidth = 10\nheight = 10\n'
        'scene = "s"\nproject = "P"\n',
        encoding="utf-8",
    )
    return path


def _stamp_unknown_revision(db: Path) -> None:
    db.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db)
    conn.execute("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)")
    conn.execute("INSERT INTO alembic_version VALUES ('deadbeef0000')")
    conn.commit()
    conn.close()


def test_real_worker_exits_4_when_a_path_is_outside_scratch(
    tmp_path: Path, scratch: ScratchArea, shotlist_path: Path
) -> None:
    scratch.create()
    outside = tmp_path / "elsewhere" / "x.db"
    result = _real_worker(scratch, shotlist_path, AENGLISC_TOOLKIT_DB_PATH=str(outside))
    assert result.returncode == EXIT_ISOLATION, result.stderr
    lines = result.stderr.strip().splitlines()
    assert len(lines) == 1
    assert "outside scratch" in lines[0]
    assert not outside.exists()


def test_real_worker_exits_3_for_unknown_revision(
    scratch: ScratchArea, shotlist_path: Path
) -> None:
    scratch.create()
    _stamp_unknown_revision(scratch.db_path)
    result = _real_worker(scratch, shotlist_path)
    assert result.returncode == EXIT_NEWER_DB, result.stderr
    lines = result.stderr.strip().splitlines()
    assert len(lines) == 1
    record = json.loads(lines[0])
    assert record["level"] == "error"
    assert "deadbeef0000" in record["event"]


def test_runner_with_real_worker_reports_newer_database(
    tmp_path: Path, scratch: ScratchArea, shotlist: ShotList
) -> None:
    live = tmp_path / "live" / "default.db"
    _stamp_unknown_revision(live)
    results = CaptureRunner(
        scratch,
        shotlist,
        live,
        timeout_s=SUBPROCESS_LIMIT_S,
        extra_env={"QT_QPA_PLATFORM": "offscreen"},
    ).run(["a"], ["light"])
    assert len(results) == 1
    assert not results[0].ok
    assert "deadbeef0000" in results[0].message
    assert "newer" in results[0].message.lower()
    assert not scratch.root.exists()


# --- the worker's per-Shot handling, in process ------------------------------


def _worker(scratch: ScratchArea, shotlist: ShotList, theme: str = "light"):
    from qtscreenshotter.worker.__main__ import CaptureWorker  # noqa: PLC0415

    scratch.staged_dir.mkdir(parents=True, exist_ok=True)
    return CaptureWorker(scratch, shotlist, theme, ["a"])


def test_worker_fails_shot_without_registered_scene(scratch, shotlist):
    ok, message = _worker(scratch, shotlist).take(None, None, "a")
    assert not ok
    assert "no scene registered" in message


def test_worker_fails_shot_of_another_theme_or_unknown_id(scratch, shotlist):
    worker = _worker(scratch, shotlist, "dark")
    assert worker.take(None, None, "a") == (
        False,
        "Shot 'a' is not a dark window Shot",
    )
    ok, message = worker.take(None, None, "zz")
    assert not ok
    assert "unknown shot id 'zz'" in message


def test_worker_appends_one_line_per_shot(scratch, shotlist):
    worker = _worker(scratch, shotlist)
    worker.record("a", ok=True, message="")
    worker.record("b", ok=False, message="broke")
    lines = worker.results_file.read_text(encoding="utf-8").splitlines()
    assert [json.loads(line) for line in lines] == [
        {"id": "a", "ok": True, "message": ""},
        {"id": "b", "ok": False, "message": "broke"},
    ]


def test_worker_stops_backup_timer_and_autosave_without_closing():
    from unittest.mock import MagicMock  # noqa: PLC0415

    from qtscreenshotter.worker.__main__ import CaptureWorker  # noqa: PLC0415

    window = MagicMock()
    CaptureWorker.stop_background(window)
    window.backup_timer.stop.assert_called_once_with()
    window.autosave_service.cancel.assert_called_once_with()
    window.close.assert_not_called()
