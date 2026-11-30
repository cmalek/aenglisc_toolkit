"""Importing startup modules must not touch the data directory (ADR 0020 D3a)."""
# ruff: noqa: S101

from __future__ import annotations

import subprocess
import sys
import threading
from pathlib import Path

import pytest
from oeapp import db
from oeapp.db import SessionLocal, get_engine
from sqlalchemy import create_engine

REPO = Path(__file__).resolve().parent.parent

#: Threads used by the shared-engine test.
THREADS = 8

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


def test_explicit_bind_wins_over_the_default_engine():
    other = create_engine("sqlite://")
    session = SessionLocal(bind=other)
    try:
        assert session.get_bind() is other
    finally:
        session.close()
        other.dispose()


def test_sessions_in_many_threads_share_one_default_engine():
    engines = []

    def worker():
        session = SessionLocal()
        try:
            engines.append(session.get_bind())
        finally:
            session.close()

    threads = [threading.Thread(target=worker) for _ in range(THREADS)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len(engines) == THREADS
    assert all(engine is get_engine() for engine in engines)


def test_engine_creation_failure_is_not_chained_to_the_unbound_error(monkeypatch):
    """The real error (here a permission problem) must not look like a bind bug."""
    monkeypatch.setattr(db, "_DEFAULT_ENGINE", None)

    def boom():
        msg = "cannot write the data folder"
        raise PermissionError(msg)

    monkeypatch.setattr(db, "create_engine_with_path", boom)
    with pytest.raises(PermissionError) as info:
        SessionLocal().get_bind()
    assert info.value.__context__ is None
    # A failed creation is retried next time rather than cached.
    assert db._DEFAULT_ENGINE is None


def _oeapp_modules() -> list[str]:
    """Every importable ``oeapp`` module except Alembic's, found from the files."""
    root = REPO / "oeapp"
    names = []
    for path in sorted(root.rglob("*.py")):
        parts = path.relative_to(REPO).with_suffix("").parts
        if "alembic" in parts or parts[-1] == "__main__":
            continue
        names.append(".".join(parts[:-1] if parts[-1] == "__init__" else parts))
    return names


def test_importing_every_oeapp_module_creates_nothing(tmp_path):
    """Guards modules nobody listed in ``MODULES`` (found from the files)."""
    data = tmp_path / "data"
    code = (
        "import importlib, sys\n"
        f"names = {_oeapp_modules()!r}\n"
        "bad = []\n"
        "for name in names:\n"
        "    try:\n"
        "        importlib.import_module(name)\n"
        "    except Exception as exc:\n"
        "        bad.append(f'{name}: {exc!r}')\n"
        "print('\\n'.join(bad))\n"
        "sys.exit(1 if bad else 0)\n"
    )
    result = _run(code, data)
    assert result.returncode == 0, result.stdout + result.stderr
    assert not data.exists()
