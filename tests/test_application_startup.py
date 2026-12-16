"""Tests for begin_session: the instance lock comes before anything else (ADR 0020)."""
# ruff: noqa: S101, ARG001, ARG002, ARG005, PLW0108

from __future__ import annotations

import inspect
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from oeapp import main as main_module
from oeapp.db import resolve_project_db_path
from oeapp.services.single_instance import LockResult, SingleInstanceGuard
from oeapp.ui import application
from oeapp.ui.dialogs.instance_lock_notice import InstanceLockNotice
from oeapp.utils import migrate_legacy_data_path

from tests.support.lockproc import start_holder

REPO = Path(__file__).resolve().parent.parent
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
def session(tmp_path, monkeypatch, qapp):
    """Patch the lock path to ``tmp_path`` and record migration and logging calls."""
    lock_path = tmp_path / "run" / NAME / "db-test.lock"
    calls: list[str] = []
    lock_args: list[Path] = []

    def lock_path_for(db_path, lock_dir=None):
        lock_args.append(db_path)
        return lock_path

    monkeypatch.setattr(
        SingleInstanceGuard, "lock_path_for", staticmethod(lock_path_for)
    )
    monkeypatch.setattr(
        application, "migrate_legacy_data_path", lambda: calls.append("migrate")
    )
    monkeypatch.setattr(
        application, "configure_logging", lambda: calls.append("logging")
    )
    monkeypatch.setattr(application, "get_logger", lambda *_a: _Logger(calls))
    shown: list[InstanceLockNotice] = []
    monkeypatch.setattr(InstanceLockNotice, "show", lambda self: shown.append(self))
    yield type(
        "S",
        (),
        {
            "lock_path": lock_path,
            "calls": calls,
            "shown": shown,
            "lock_args": lock_args,
        },
    )
    if application._guard is not None:
        application._guard.release()
        application._guard = None


class _Logger:
    def __init__(self, calls: list[str]) -> None:
        self._calls = calls

    def info(self, event: str, **_kw: object) -> None:
        self._calls.append(f"log:{event}")


def test_order_is_lock_then_migrate_then_logging(session, qapp, monkeypatch):
    original = SingleInstanceGuard.acquire

    def recording(self):
        session.calls.append("lock")
        return original(self)

    monkeypatch.setattr(SingleInstanceGuard, "acquire", recording)
    guard = application.begin_session(qapp)
    assert session.calls == ["lock", "migrate", "logging", "log:Application starting"]
    assert application._guard is guard


def test_begin_session_keys_the_lock_by_the_resolved_db_path(session, qapp):
    """Keying uses the pure path, so nothing is created to compute it."""
    application.begin_session(qapp)
    assert session.lock_args == [resolve_project_db_path()]


def test_refused_launch_changes_nothing(session, qapp, holders, capsys):
    proc = start_holder(session.lock_path)
    holders.append(proc)
    with pytest.raises(SystemExit) as exit_info:
        application.begin_session(qapp)
    assert exit_info.value.code == 1
    assert len(session.shown) == 1
    assert session.shown[0].result is LockResult.HELD
    assert session.calls == []  # no migration, no logging
    assert str(proc.pid) in capsys.readouterr().err
    assert application._guard is None


@pytest.mark.skipif(
    sys.platform == "win32" or (hasattr(os, "geteuid") and os.geteuid() == 0),
    reason="needs POSIX permissions and a non-root user",
)
def test_unwritable_lock_directory_exits_and_never_starts(session, qapp, tmp_path):
    locked = tmp_path / "run"
    locked.mkdir()
    locked.chmod(0o500)
    try:
        with pytest.raises(SystemExit) as exit_info:
            application.begin_session(qapp)
    finally:
        locked.chmod(0o700)
    assert exit_info.value.code == 1
    assert session.shown[0].result is LockResult.NO_PERMISSION
    assert session.calls == []


def test_failed_result_exits(session, qapp, monkeypatch):
    monkeypatch.setattr(SingleInstanceGuard, "acquire", lambda self: LockResult.FAILED)
    with pytest.raises(SystemExit) as exit_info:
        application.begin_session(qapp)
    assert exit_info.value.code == 1
    assert session.shown[0].result is LockResult.FAILED
    assert session.calls == []


def test_about_to_quit_releases_the_lock(session, qapp, monkeypatch):
    released = []
    monkeypatch.setattr(SingleInstanceGuard, "release", lambda self: released.append(1))
    guard = application.begin_session(qapp)
    assert application._guard is guard
    qapp.aboutToQuit.emit()
    assert released == [1]


def test_refused_launch_in_a_child_process_leaves_the_data_dir_untouched(
    tmp_path, holders
):
    lock_path = tmp_path / "run" / NAME / "db-child.lock"
    holders.append(start_holder(lock_path))
    data = tmp_path / "data"
    code = (
        f"import sys; sys.path.insert(0, {str(REPO)!r})\n"
        "from PySide6.QtWidgets import QApplication, QMessageBox\n"
        "from oeapp.services.single_instance import SingleInstanceGuard\n"
        "SingleInstanceGuard.lock_path_for = "
        "staticmethod(lambda *a, **k: __import__('pathlib').Path(sys.argv[1]))\n"
        "QMessageBox.critical = staticmethod(lambda *a: None)\n"
        "import oeapp.ui.application as application\n"
        "application.begin_session(QApplication([]))\n"
    )
    result = subprocess.run(
        [sys.executable, "-I", "-c", code, str(lock_path)],
        capture_output=True,
        text=True,
        cwd=REPO,
        env={
            "AENGLISC_TOOLKIT_DATA_PATH": str(data),
            "QT_QPA_PLATFORM": "offscreen",
            "PATH": "",
        },
        check=False,
        timeout=60,
    )
    assert result.returncode == 1, result.stderr
    assert "already running" in result.stderr
    assert not data.exists()


_BOOT_CHILD = """\
import json, sys
from pathlib import Path
sys.path.insert(0, {repo!r})
tmp = Path({tmp!r})
from PySide6.QtCore import QCoreApplication, QSettings
QSettings.setDefaultFormat(QSettings.Format.IniFormat)
for scope in (QSettings.Scope.UserScope, QSettings.Scope.SystemScope):
    QSettings.setPath(QSettings.Format.IniFormat, scope, str(tmp / "settings"))
from oeapp import __version__
from oeapp.services.single_instance import SingleInstanceGuard
SingleInstanceGuard.lock_path_for = staticmethod(lambda *a, **k: tmp / "app.lock")
from oeapp.ui.main_window import MainWindow
calls = []
MainWindow._show_startup_dialog = lambda self: calls.append(1)
from oeapp.ui.application import create_application
app = create_application()
QCoreApplication.processEvents()
windows = [w for w in app.topLevelWidgets() if type(w).__name__ == "MainWindow"]
print(json.dumps({{
    "app_name": app.applicationName(),
    "version_set": app.applicationVersion() == __version__,
    "window_visible": len(windows) == 1 and windows[0].isVisible(),
    "dialog_calls": len(calls),
    "settings_file": QSettings().fileName(),
}}))
"""


def test_create_application_builds_the_app_and_schedules_the_startup_dialog(
    tmp_path,
):
    """
    Boot ``create_application()`` offscreen in a child (ADR 0024 D5).

    A second ``QApplication`` cannot exist in the test process. The child
    redirects ``QSettings`` to ``tmp_path`` before anything creates one,
    because a ``HOME`` override does not isolate macOS preferences.
    """
    script = tmp_path / "boot_child.py"
    script.write_text(_BOOT_CHILD.format(repo=str(REPO), tmp=str(tmp_path)))
    result = subprocess.run(
        [sys.executable, "-I", str(script)],
        capture_output=True,
        text=True,
        cwd=tmp_path,
        env={
            "PATH": os.environ.get("PATH", ""),
            "QT_QPA_PLATFORM": "offscreen",
            "AENGLISC_TOOLKIT_DB_PATH": str(tmp_path / "t.db"),
            "AENGLISC_TOOLKIT_DATA_PATH": str(tmp_path / "data"),
            "AENGLISC_TOOLKIT_CACHE_PATH": str(tmp_path / "cache"),
        },
        check=False,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip(), f"boot printed nothing; stderr: {result.stderr}"
    report = json.loads(result.stdout.strip().splitlines()[-1])
    assert report["app_name"] == NAME
    assert report["version_set"] is True
    assert report["window_visible"] is True
    assert report["dialog_calls"] == 1
    assert report["settings_file"].startswith(str(tmp_path))


class TestLegacyDirectory:
    """The Linux legacy migration runs only for a launch that holds the lock."""

    @pytest.fixture
    def linux(self, tmp_path, monkeypatch):
        monkeypatch.delenv("AENGLISC_TOOLKIT_DATA_PATH", raising=False)
        monkeypatch.setattr(sys, "platform", "linux")
        monkeypatch.setattr(Path, "home", lambda: tmp_path)
        new = tmp_path / ".local/share" / NAME
        for module in ("oeapp.utils", "oeapp.db", "oeapp.services.logs"):
            monkeypatch.setattr(f"{module}.get_app_data_path", lambda: new)
        legacy = tmp_path / ".config" / NAME
        (legacy / "projects").mkdir(parents=True)
        (legacy / "projects" / "default.db").write_text("db")
        return legacy, new

    def test_refused_launch_keeps_the_legacy_directory(
        self, linux, session, qapp, holders, monkeypatch
    ):
        monkeypatch.setattr(application, "migrate_legacy_data_path", _real_migration())
        legacy, new = linux
        holders.append(start_holder(session.lock_path))
        with pytest.raises(SystemExit):
            application.begin_session(qapp)
        assert legacy.is_dir()
        assert not new.exists()

    def test_accepted_launch_migrates_after_taking_the_lock(
        self, linux, session, qapp, monkeypatch
    ):
        monkeypatch.setattr(application, "migrate_legacy_data_path", _real_migration())
        legacy, new = linux
        application.begin_session(qapp)
        assert not legacy.exists()
        assert (new / "projects" / "default.db").read_text() == "db"


def _real_migration():
    return migrate_legacy_data_path


def test_main_no_longer_touches_the_data_dir_before_the_lock():
    source = inspect.getsource(main_module.main)
    assert "migrate_legacy_data_path" not in source
    assert "configure_logging" not in source
