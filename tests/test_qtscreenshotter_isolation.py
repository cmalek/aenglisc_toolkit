"""Tests for the worker isolation guard (ADR 0036, D2).

Anything calling ``redirect_settings()`` runs in a fresh subprocess because
``tests/conftest.py`` pins ``QSettings`` for the whole session.
"""

from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest
from oeapp.ui.theming import default_assets_dir as real_default_assets_dir
from qtscreenshotter.scratch import ScratchArea
from qtscreenshotter.worker.isolation import (
    EXIT_ISOLATION,
    EXIT_NEWER_DB,
    IsolationGuard,
    NewerDatabaseError,
)

REPO = Path(__file__).resolve().parent.parent


def _run(code: str, scratch: ScratchArea, **extra_env: str):
    env = {k: v for k, v in os.environ.items() if not k.startswith("AENGLISC_")}
    env.update(scratch.environment())
    env["QT_QPA_PLATFORM"] = "offscreen"
    env["PYTHONPATH"] = str(REPO)
    env.update(extra_env)
    return subprocess.run(  # noqa: S603
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        env=env,
        cwd=REPO,
        check=False,
    )


@pytest.fixture
def scratch(tmp_path: Path) -> ScratchArea:
    area = ScratchArea(tmp_path / "scratch")
    area.create()
    return area


def test_exit_codes() -> None:
    assert EXIT_ISOLATION == 4
    assert EXIT_NEWER_DB == 3


def test_identity_sets_org_and_app_names() -> None:
    result = subprocess.run(  # noqa: S603
        [
            sys.executable,
            "-c",
            "from PySide6.QtCore import QCoreApplication as C;"
            "from oeapp.identity import configure_identity;"
            "configure_identity();"
            "print(C.organizationName(), '|', C.applicationName())",
        ],
        capture_output=True,
        text=True,
        cwd=REPO,
        check=False,
    )
    assert result.stdout.strip() == "Chris Malek | Ænglisc Toolkit"


def test_identity_module_imports_only_qtcore() -> None:
    result = subprocess.run(  # noqa: S603
        [
            sys.executable,
            "-c",
            "import sys, oeapp.identity;"
            "print('oeapp.ui.application' in sys.modules,"
            " 'oeapp.db' in sys.modules, 'PySide6.QtWidgets' in sys.modules)",
        ],
        capture_output=True,
        text=True,
        cwd=REPO,
        check=False,
    )
    assert result.stdout.strip() == "False False False"


_VERIFY = (
    "from pathlib import Path;"
    "from qtscreenshotter.worker.isolation import IsolationGuard, IsolationError;"
    "g = IsolationGuard(Path({root!r}));"
    "g.redirect_settings();"
    "{tail}"
)


def test_verify_paths_passes_when_all_under_scratch(scratch: ScratchArea) -> None:
    code = _VERIFY.format(root=str(scratch.root), tail="g.verify_paths();print('ok')")
    result = _run(code, scratch)
    assert result.stdout.strip() == "ok", result.stderr


def test_verify_paths_names_each_offender(scratch: ScratchArea, tmp_path: Path) -> None:
    outside = tmp_path / "elsewhere"
    code = _VERIFY.format(root=str(scratch.root), tail="")
    code += "\ntry:\n    g.verify_paths()\nexcept IsolationError as e:\n    print(e)\n"
    result = _run(
        code,
        scratch,
        AENGLISC_TOOLKIT_CACHE_PATH=str(outside / "cache"),
        AENGLISC_TOOLKIT_DB_PATH=str(outside / "db" / "x.db"),
        AENGLISC_TOOLKIT_DATA_PATH=str(outside / "data"),
    )
    out = result.stdout
    assert "theme cache" in out, result.stderr
    assert "app data path" in out
    assert "project database" in out
    assert "database directory" in out
    assert "backups directory" in out
    assert "settings file" not in out


def test_settings_file_is_under_scratch_after_redirect(scratch: ScratchArea) -> None:
    code = _VERIFY.format(
        root=str(scratch.root),
        tail=("from PySide6.QtCore import QSettings;print(QSettings().fileName())"),
    )
    result = _run(code, scratch)
    assert result.stdout.strip().startswith(str(scratch.root.resolve())) or (
        result.stdout.strip().startswith(str(scratch.root))
    ), result.stderr


def test_check_revision_raises_for_unknown_revision(
    scratch: ScratchArea, monkeypatch: pytest.MonkeyPatch
) -> None:
    conn = sqlite3.connect(scratch.db_path)
    conn.execute("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)")
    conn.execute("INSERT INTO alembic_version VALUES ('deadbeef0000')")
    conn.commit()
    conn.close()
    monkeypatch.setenv("AENGLISC_TOOLKIT_DB_PATH", str(scratch.db_path))
    monkeypatch.setenv("AENGLISC_TOOLKIT_DATA_PATH", str(scratch.data_dir))
    with pytest.raises(NewerDatabaseError):
        IsolationGuard(scratch.root).check_revision()


def test_default_assets_dir_honours_cache_env(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("AENGLISC_TOOLKIT_CACHE_PATH", str(tmp_path))
    assert real_default_assets_dir() == tmp_path / "theme"


def test_importing_isolation_module_does_not_import_oeapp_ui(
    scratch: ScratchArea,
) -> None:
    code = _VERIFY.format(
        root=str(scratch.root),
        tail=(
            "import sys;"
            "print('oeapp.ui.application' in sys.modules,"
            " 'oeapp.db' in sys.modules)"
        ),
    )
    result = _run(code, scratch)
    assert result.stdout.strip() == "False False", result.stderr
