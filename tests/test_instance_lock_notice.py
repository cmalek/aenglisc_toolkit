"""Tests for InstanceLockNotice, the held/failed lock dialog text."""
# ruff: noqa: S101

from __future__ import annotations

from pathlib import Path

import pytest
from oeapp.services.single_instance import LockHolder, LockResult
from oeapp.ui.dialogs.instance_lock_notice import InstanceLockNotice
from PySide6.QtCore import QSysInfo
from PySide6.QtWidgets import QMessageBox

LOCK = Path("/run/user/501/Ænglisc Toolkit/db-0123456789abcdef.lock")


class _Guard:
    """Stand-in for SingleInstanceGuard: just a path and a holder."""

    def __init__(self, holder: LockHolder | None = None) -> None:
        self.lock_path = LOCK
        self.last_error = ""
        self._holder = holder

    def holder(self) -> LockHolder | None:
        return self._holder


def _here(pid: int = 4242) -> LockHolder:
    return LockHolder(pid, QSysInfo.machineHostName(), "Python")


def _notice(result, holder=None, platform="linux") -> InstanceLockNotice:
    return InstanceLockNotice(_Guard(holder), result, platform)


def test_held_message_has_pid_host_and_path():
    text = _notice(LockResult.HELD, _here()).message()
    assert "already running" in text
    assert "4242" in text
    assert QSysInfo.machineHostName() in text
    assert str(LOCK) in text
    assert "another computer" not in text


def test_held_message_flags_other_computer():
    other = LockHolder(77, "someone-elses-mac", "Python")
    text = _notice(LockResult.HELD, other).message()
    assert "someone-elses-mac" in text
    assert "another computer" in text


def test_held_message_without_holder_info():
    text = _notice(LockResult.HELD, None).message()
    assert "delete" in text
    assert str(LOCK) in text
    assert "4242" not in text


@pytest.mark.parametrize(
    ("platform", "marker"),
    [
        ("darwin", "Get Info"),
        ("win32", "Security"),
        ("linux", "XDG_RUNTIME_DIR"),
    ],
)
def test_no_permission_message_per_platform(platform, marker):
    text = _notice(LockResult.NO_PERMISSION, platform=platform).message()
    assert marker in text
    assert str(LOCK.parent) in text
    assert "will not run without" in text


def test_failed_result_uses_the_same_fix_text():
    perm = _notice(LockResult.NO_PERMISSION, platform="darwin").message()
    failed = _notice(LockResult.FAILED, platform="darwin").message()
    assert "Get Info" in failed
    assert str(LOCK.parent) in failed
    assert perm != failed  # the reason line differs


@pytest.mark.parametrize(
    "result", [LockResult.HELD, LockResult.NO_PERMISSION, LockResult.FAILED]
)
def test_messages_offer_no_way_around_the_lock(result):
    text = _notice(result, _here()).message().lower()
    assert "start anyway" not in text
    assert "remove the lock" not in text
    assert "ignore" not in text


def test_show_uses_critical_box(monkeypatch):
    calls = []
    monkeypatch.setattr(
        QMessageBox, "critical", staticmethod(lambda *a: calls.append(a))
    )
    notice = _notice(LockResult.HELD, _here())
    notice.show()
    assert len(calls) == 1
    assert calls[0][0] is None
    assert calls[0][1] == notice.title
    assert calls[0][2] == notice.message()


def test_stderr_line_is_single_line():
    for result in (LockResult.HELD, LockResult.NO_PERMISSION, LockResult.FAILED):
        line = _notice(result, _here()).stderr_line()
        assert "\n" not in line
        assert line
    assert "4242" in _notice(LockResult.HELD, _here()).stderr_line()


@pytest.mark.parametrize("platform", ["darwin", "win32", "linux"])
@pytest.mark.parametrize("result", [LockResult.NO_PERMISSION, LockResult.FAILED])
def test_failure_messages_never_suggest_deleting_the_folder(platform, result):
    """On macOS the lock folder is the app's data folder: never advise deleting."""
    text = _notice(result, platform=platform).message().lower()
    warning = "do not delete the folder"
    assert "delet" not in text.replace(warning, "")
    assert (warning in text) == (platform == "darwin")


def test_held_message_shows_process_name_and_how_to_clear_a_wrong_holder():
    text = _notice(LockResult.HELD, _here()).message()
    assert "Python" in text  # the recorded process name
    assert "not Ænglisc Toolkit" in text
    assert "delete the lock file" in text
    assert str(LOCK) in text


@pytest.mark.parametrize("result", [LockResult.NO_PERMISSION, LockResult.FAILED])
def test_failure_message_and_stderr_include_the_error_text(result):
    guard = _Guard()
    guard.last_error = "[Errno 13] Permission denied: '/run/x'"
    notice = InstanceLockNotice(guard, result, "linux")
    assert "Permission denied: '/run/x'" in notice.message()
    assert "Permission denied: '/run/x'" in notice.stderr_line()
    assert "\n" not in notice.stderr_line()


def test_failure_message_without_error_text_has_no_empty_details_line():
    assert "Details" not in _notice(LockResult.FAILED).message()
