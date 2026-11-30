"""SQLAlchemy database setup for Ænglisc Toolkit."""

import logging
import os
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final, cast

from sqlalchemy import Engine, create_engine, event, inspect, text
from sqlalchemy.exc import UnboundExecutionError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

if TYPE_CHECKING:
    import sqlite3

from oeapp.utils import get_app_data_path

#: The default database name.
DEFAULT_DB_NAME: Final[str] = "default.db"

#: SQLite environment variable names.
ENV_SQLITE_SYNCHRONOUS: Final[str] = "OE_SQLITE_SYNCHRONOUS"
#: Env sqlite cache size kib.
ENV_SQLITE_CACHE_SIZE_KIB: Final[str] = "OE_SQLITE_CACHE_SIZE_KIB"
#: Env sqlite mmap size mb.
ENV_SQLITE_MMAP_SIZE_MB: Final[str] = "OE_SQLITE_MMAP_SIZE_MB"
#: Env sqlite busy timeout ms.
ENV_SQLITE_BUSY_TIMEOUT_MS: Final[str] = "OE_SQLITE_BUSY_TIMEOUT_MS"
#: Env sqlite temp store.
ENV_SQLITE_TEMP_STORE: Final[str] = "OE_SQLITE_TEMP_STORE"
#: Env sqlite wal autocheckpoint pages.
ENV_SQLITE_WAL_AUTOCHECKPOINT_PAGES: Final[str] = "OE_SQLITE_WAL_AUTOCHECKPOINT_PAGES"

#: Default SQLite PRAGMA tuning values.
DEFAULT_SQLITE_SYNCHRONOUS: Final[str] = "NORMAL"
#: Default sqlite cache size kib.
DEFAULT_SQLITE_CACHE_SIZE_KIB: Final[int] = 16384
#: Default sqlite mmap size mb.
DEFAULT_SQLITE_MMAP_SIZE_MB: Final[int] = 128
#: Default sqlite busy timeout ms.
DEFAULT_SQLITE_BUSY_TIMEOUT_MS: Final[int] = 10000
#: Default sqlite temp store.
DEFAULT_SQLITE_TEMP_STORE: Final[str] = "MEMORY"
#: Default sqlite wal autocheckpoint pages.
DEFAULT_SQLITE_WAL_AUTOCHECKPOINT_PAGES: Final[int] = 2000

#: Logger.
_LOGGER = logging.getLogger(__name__)


class _RuntimeState:
    """Mutable runtime database state shared across modules."""

    #: Runtime SQLAlchemy session shared by non-UI model and command helpers.
    session: Session | None = None


#: Runtime state.
_RUNTIME_STATE = _RuntimeState()
#: Per-thread session installed by :func:`thread_runtime_session`.
_THREAD_SESSION = threading.local()


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy models."""


def _parse_env_int(name: str, default: int, minimum: int = 0) -> int:
    """
    Parse an integer environment variable with safe fallback.

    Args:
        name: Name.
        default: Default.
        minimum: Minimum.

    Returns:
        The computed value.

    """
    raw = os.environ.get(name)
    if raw is None:
        return default
    try:
        value = int(raw)
    except ValueError:
        _LOGGER.warning(
            "Invalid SQLite integer env var; using default",
            extra={"env_var": name},
        )
        return default
    if value < minimum:
        _LOGGER.warning(
            "SQLite integer env var below minimum; using default",
            extra={"env_var": name, "minimum": minimum},
        )
        return default
    return value


def _parse_env_choice(name: str, default: str, allowed_values: set[str]) -> str:
    """
    Parse a constrained string environment variable with safe fallback.

    Args:
        name: Name.
        default: Default.
        allowed_values: Allowed values.

    Returns:
        The computed value.

    """
    raw = os.environ.get(name)
    if raw is None:
        return default
    value = raw.strip().upper()
    if value not in allowed_values:
        _LOGGER.warning(
            "Invalid SQLite enum env var; using default",
            extra={"env_var": name, "allowed_values": sorted(allowed_values)},
        )
        return default
    return value


def _sqlite_pragma_settings() -> dict[str, str | int]:
    """
    Build SQLite PRAGMA settings from defaults and optional env overrides.

    Returns:
        The computed value.

    """
    synchronous = _parse_env_choice(
        ENV_SQLITE_SYNCHRONOUS,
        DEFAULT_SQLITE_SYNCHRONOUS,
        {"OFF", "NORMAL", "FULL", "EXTRA"},
    )
    cache_size_kib = _parse_env_int(
        ENV_SQLITE_CACHE_SIZE_KIB, DEFAULT_SQLITE_CACHE_SIZE_KIB, minimum=1
    )
    mmap_size_mb = _parse_env_int(
        ENV_SQLITE_MMAP_SIZE_MB, DEFAULT_SQLITE_MMAP_SIZE_MB, minimum=0
    )
    busy_timeout_ms = _parse_env_int(
        ENV_SQLITE_BUSY_TIMEOUT_MS, DEFAULT_SQLITE_BUSY_TIMEOUT_MS, minimum=0
    )
    temp_store = _parse_env_choice(
        ENV_SQLITE_TEMP_STORE,
        DEFAULT_SQLITE_TEMP_STORE,
        {"DEFAULT", "FILE", "MEMORY"},
    )
    wal_autocheckpoint = _parse_env_int(
        ENV_SQLITE_WAL_AUTOCHECKPOINT_PAGES,
        DEFAULT_SQLITE_WAL_AUTOCHECKPOINT_PAGES,
        minimum=1,
    )

    return {
        "foreign_keys": "ON",
        "journal_mode": "WAL",
        "synchronous": synchronous,
        # Negative cache_size value is KiB in SQLite.
        "cache_size": -cache_size_kib,
        "mmap_size": mmap_size_mb * 1024 * 1024,
        "busy_timeout": busy_timeout_ms,
        "temp_store": temp_store,
        "wal_autocheckpoint": wal_autocheckpoint,
    }


def resolve_project_db_path() -> Path:
    """
    Return the project database path without creating anything.

    - If AENGLISC_TOOLKIT_DB_PATH environment variable is set, use that.
    - Otherwise, ``<app data path>/projects/default.db``.

    Returns:
        Path to the database file (it and its folders may not exist yet)

    """
    env_path = os.environ.get("AENGLISC_TOOLKIT_DB_PATH")
    if env_path:
        return Path(env_path)
    return get_app_data_path() / "projects" / DEFAULT_DB_NAME


def get_project_db_path() -> Path:
    """
    Get the path to the project database, creating ``projects/`` if needed.

    Side Effects:
        For the default path (no AENGLISC_TOOLKIT_DB_PATH), creates the
        ``projects`` folder under the app data path.

    Returns:
        Path to the database file

    """
    path = resolve_project_db_path()
    if not os.environ.get("AENGLISC_TOOLKIT_DB_PATH"):
        path.parent.mkdir(parents=True, exist_ok=True)
    return path


def create_engine_with_path(db_path: Path | None = None) -> Engine:
    """
    Create SQLAlchemy engine with proper SQLite settings.

    Args:
        db_path: Optional path to database file. If None, uses default path.

    Returns:
        SQLAlchemy engine

    """
    if db_path is None:
        db_path = get_project_db_path()

    # Create the file if it doesn't exist
    db_path.touch(exist_ok=True)

    # Create engine with SQLite-specific settings
    engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False},  # Allow multi-threaded access
        echo=False,  # Set to True for SQL debugging
    )

    # Apply SQLite performance and safety pragmas on each connection.
    @event.listens_for(engine, "connect")
    def set_sqlite_pragma(
        dbapi_conn: "sqlite3.Connection | Any", _connection_record: Any
    ) -> None:
        """Set SQLite pragmas on connection."""
        cursor = cast("sqlite3.Cursor", dbapi_conn.cursor())
        for pragma, value in _sqlite_pragma_settings().items():
            cursor.execute(f"PRAGMA {pragma}={value}")
        cursor.close()

    return engine


def read_alembic_revision(engine: Engine) -> str | None:
    """
    Read the database's current Alembic revision.

    Args:
        engine: Engine for the database to inspect

    Returns:
        The revision in ``alembic_version``, or None when the table is missing
        or empty

    """
    if "alembic_version" not in inspect(engine).get_table_names():
        return None
    with engine.connect() as conn:
        row = conn.execute(
            text("SELECT version_num FROM alembic_version LIMIT 1")
        ).fetchone()
    return cast("str", row[0]) if row else None


#: The default engine, created on first use so that importing this module never
#: creates the data directory or the database file (ADR 0020 D3a).
_DEFAULT_ENGINE: Engine | None = None
#: Guards creation of the default engine across threads.
_DEFAULT_ENGINE_LOCK = threading.Lock()


def get_engine() -> Engine:
    """
    Return the default engine, creating it on first use.

    Side Effects:
        The first call creates the data directory and the database file.

    Returns:
        The shared engine for the default (or ``AENGLISC_TOOLKIT_DB_PATH``)
        database.

    """
    global _DEFAULT_ENGINE  # noqa: PLW0603
    with _DEFAULT_ENGINE_LOCK:
        if _DEFAULT_ENGINE is None:
            _DEFAULT_ENGINE = create_engine_with_path()
        return _DEFAULT_ENGINE


class _DefaultEngineSession(Session):
    """Session that binds to the default engine when it was given no bind."""

    def get_bind(self, *args: Any, **kwargs: Any) -> Any:
        """
        Return the session's bind, falling back to the default engine.

        Args:
            *args: Forwarded to :meth:`sqlalchemy.orm.Session.get_bind`.

        Keyword Args:
            **kwargs: Forwarded to :meth:`sqlalchemy.orm.Session.get_bind`.

        Returns:
            The configured bind, else :func:`get_engine`.

        """
        try:
            return super().get_bind(*args, **kwargs)
        except UnboundExecutionError:
            pass  # fall through: an engine-creation error must not chain to this
        return get_engine()


#: Session factory for the default engine. It has no ``bind`` (so
#: ``session.bind`` and ``SessionLocal.kw["bind"]`` are ``None``); sessions
#: resolve their engine through ``get_bind()``, which falls back to
#: :func:`get_engine`. An explicit ``SessionLocal(bind=...)`` still wins.
SessionLocal = sessionmaker(
    autocommit=False, autoflush=False, class_=_DefaultEngineSession
)


def get_runtime_session(create: bool = True) -> Session:
    """
    Return the process runtime SQLAlchemy session.

    Keyword Args:
        create: Whether to lazily create a session when none is registered.

    Raises:
        RuntimeError: If no runtime session is registered and creation is disabled.

    A thread inside :func:`thread_runtime_session` receives that session so a
    worker does not touch the UI thread's session.

    Returns:
        Shared runtime session, or the current thread's override.

    """
    override = getattr(_THREAD_SESSION, "session", None)
    if override is not None:
        return override
    if _RUNTIME_STATE.session is None:
        if not create:
            msg = "Runtime database session is not configured."
            raise RuntimeError(msg)
        _RUNTIME_STATE.session = SessionLocal()
    return _RUNTIME_STATE.session


@contextmanager
def thread_runtime_session(session: Session) -> Iterator[Session]:
    """
    Bind ``session`` as the runtime session on this thread only.

    The process session used by the UI thread is left in place.

    Args:
        session: Session the calling thread should see from
            :func:`get_runtime_session`.

    Yields:
        ``session``.

    """
    previous = getattr(_THREAD_SESSION, "session", None)
    _THREAD_SESSION.session = session
    try:
        yield session
    finally:
        _THREAD_SESSION.session = previous


class _DbBusy:
    """How many background database jobs are in flight."""

    #: In-flight job count.
    count = 0


#: Called when the last of those jobs finishes.
_UI_DB_IDLE: list[Callable[[], None]] = []


def ui_db_busy() -> bool:
    """
    Return whether a background database job is in flight.

    Returns:
        True while a pool task has reserved the UI database connection.

    """
    return _DbBusy.count > 0


def push_ui_db_busy() -> None:
    """
    Reserve the UI database connection for one background job.

    Side Effects:
        Increments the in-flight count. Autosave and automatic backup wait.

    """
    _DbBusy.count += 1


def pop_ui_db_busy() -> None:
    """
    Release one background database job.

    Side Effects:
        Decrements the in-flight count and runs idle callbacks at zero.

    """
    _DbBusy.count = max(0, _DbBusy.count - 1)
    if _DbBusy.count == 0:
        for callback in tuple(_UI_DB_IDLE):
            callback()


def on_ui_db_idle(callback: Callable[[], None]) -> None:
    """
    Run ``callback`` when no background database job is in flight.

    Args:
        callback: Called on the GUI thread, including immediately from
            :func:`pop_ui_db_busy`.

    """
    _UI_DB_IDLE.append(callback)


def drop_ui_db_idle(callback: Callable[[], None]) -> None:
    """
    Remove an idle callback registered with :func:`on_ui_db_idle`.

    Args:
        callback: The same callable that was registered.

    """
    try:
        _UI_DB_IDLE.remove(callback)
    except ValueError:
        return


def set_runtime_session(session: Session) -> None:
    """
    Register the process runtime SQLAlchemy session.

    Args:
        session: Session to expose through :func:`get_runtime_session`.

    Side Effects:
        Replaces the module-level runtime session reference.

    """
    _RUNTIME_STATE.session = session


def clear_runtime_session(close: bool = True) -> None:
    """
    Clear the process runtime SQLAlchemy session.

    Keyword Args:
        close: Whether to close the registered session before clearing it.

    Side Effects:
        May close and always unregister the module-level runtime session.

    """
    if _RUNTIME_STATE.session is not None and close:
        _RUNTIME_STATE.session.close()
    _RUNTIME_STATE.session = None


def run_pragma_optimize(engine: Engine | None = None) -> bool:
    """
    Run ``PRAGMA optimize`` as a lightweight best-effort maintenance operation.

    Args:
        engine: Optional SQLAlchemy engine. Defaults to the shared app engine.

    Returns:
        True when optimize executes successfully, False otherwise.

    """
    target_engine = get_engine() if engine is None else engine
    try:
        with target_engine.connect() as conn:
            conn.exec_driver_sql("PRAGMA optimize")
            conn.commit()
    except Exception:
        _LOGGER.exception("sqlite.optimize.failed")
        return False
    return True


def table_to_model_name(table_name: str) -> str:
    """
    Convert table name to model name.

    Args:
        table_name: Database table name

    Returns:
        Model name

    """
    # Simple mapping: plural table names to singular model names
    # This is a basic implementation - may need refinement
    if table_name.endswith("s"):
        return table_name[:-1].capitalize()
    return table_name.capitalize()
