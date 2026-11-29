"""Importing startup modules must not touch the data directory (ADR 0020 D3a)."""
# ruff: noqa: S101

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest
from oeapp.db import SessionLocal, get_engine

REPO = Path(__file__).resolve().parent.parent

#: Modules on the startup path; later tasks add the modules they create.
MODULES = [
    "oeapp.db",
    "oeapp.utils",
    "oeapp.services.logs",
    "oeapp.services.single_instance",
    "oeapp.ui.application",
    "oeapp.ui.dialogs.instance_lock_notice",
    "oeapp.main",
]


def _run(code: str, data: Path) -> subprocess.CompletedProcess[str]:
    """Run ``code`` in a fresh interpreter whose data path is ``data``."""
    return subprocess.run(
        [
            sys.executable,
            "-I",
            "-c",
            f"import sys; sys.path.insert(0, {str(REPO)!r}); {code}",
        ],
        capture_output=True,
        text=True,
        cwd=REPO,
        env={
            "AENGLISC_TOOLKIT_DATA_PATH": str(data),
            "QT_QPA_PLATFORM": "offscreen",
            "PATH": "",
        },
        check=False,
    )


@pytest.mark.parametrize("module", MODULES)
def test_import_creates_nothing_under_the_data_path(module, tmp_path):
    data = tmp_path / "data"
    result = _run(f"import {module}", data)
    assert result.returncode == 0, result.stderr
    assert not data.exists(), f"importing {module} created {data}"


def test_default_engine_is_created_on_first_use(tmp_path):
    data = tmp_path / "data"
    code = (
        "import oeapp.db as d, pathlib; "
        f"data = pathlib.Path({str(data)!r}); "
        "assert not data.exists(); d.get_engine(); "
        "assert (data / 'projects').is_dir(), 'engine did not create projects/'"
    )
    result = _run(code, data)
    assert result.returncode == 0, result.stderr


def test_session_local_still_binds_to_the_default_engine():
    session = SessionLocal()
    try:
        assert session.get_bind() is get_engine()
    finally:
        session.close()
