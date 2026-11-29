.. _adr_0016_qstandardpaths_app_data:

==========================================================
ADR 0016: Locate application data with QStandardPaths
==========================================================

:Status: Accepted
:Date: 2026-11-28

Context
=======

``oeapp.utils.get_app_data_path`` hand-builds the data directory per
platform. On Linux it returns ``~/.config/Ænglisc Toolkit``. The XDG
Base Directory spec puts configuration in ``XDG_CONFIG_HOME``
(``~/.config``) and user data in ``XDG_DATA_HOME`` (``~/.local/share``).
The SQLite database, its backups, logs, and the runtime help package are
data, not configuration.

Callers of ``get_app_data_path``: ``oeapp.db`` (``projects/`` database
directory), ``oeapp.services.logs`` (``logs/``), and
``oeapp.help.help_paths`` (``help/``). ``BackupService`` derives its
``backups/`` directory from the database path's parent, so backups sit
beside the database. ``AENGLISC_TOOLKIT_DATA_PATH`` overrides the base
path and ``AENGLISC_TOOLKIT_DB_PATH`` overrides the database file. Tests
rely on both.

Current paths on the other platforms:

- macOS: ``~/Library/Application Support/Ænglisc Toolkit``
- Windows: ``%LOCALAPPDATA%\Ænglisc Toolkit``

Every known user runs macOS. Their data must not move.

``QCoreApplication`` sets organization ``Chris Malek`` and application
``Ænglisc Toolkit``. With both set, ``QStandardPaths.AppDataLocation``
returns ``<base>/Chris Malek/Ænglisc Toolkit`` on macOS and Windows,
which would move every macOS user's data. On Windows it also uses
``%APPDATA%`` (Roaming), which syncs and is wrong for a live SQLite file
with WAL sidecars. ``QStandardPaths.GenericDataLocation`` has no
organization or application component, so appending ``Ænglisc Toolkit``
to it reproduces today's macOS and Windows paths exactly and gives
``~/.local/share/Ænglisc Toolkit`` on Linux.

The runtime ``help/`` directory holds the compiled help package. It is
built before the app ships because rebuilding it at each start was too
slow, so it is data to keep, not a cache to rebuild.

Decision
========

D1 — Base path comes from ``GenericDataLocation``
-------------------------------------------------

``get_app_data_path`` returns
``Path(QStandardPaths.writableLocation(GenericDataLocation)) / "Ænglisc Toolkit"``.
The ``AENGLISC_TOOLKIT_DATA_PATH`` override keeps priority. The
per-platform ``sys.platform`` branches and the ``ValueError`` for an
unsupported platform go away. Qt supplies the platform answer.

This deviates from the card's ``AppDataLocation`` wording on purpose: the
card's done-condition (fresh Linux install writes to
``~/.local/share/<app>``) is met, and macOS and Windows paths do not
change. ``QStandardPaths`` needs no running ``QCoreApplication`` for this
location, so ``configure_logging`` can call it at the start of ``main``.

D2 — No cache location
----------------------

The card also asks for the cache location. Nothing in the app is
regenerable at runtime, so nothing moves there. The database, backups,
logs, and compiled help stay under the data path.

D3 — Linux first-run migration
------------------------------

``migrate_legacy_data_path`` in ``oeapp.utils`` runs at the very start of
``main``, before ``configure_logging`` creates the new directory and
before the database opens. It does nothing unless every condition holds:
platform is Linux, ``AENGLISC_TOOLKIT_DATA_PATH`` is unset, the legacy
``~/.config/Ænglisc Toolkit`` directory exists, and the new directory
does not exist. It then calls ``os.replace`` on the whole directory, so
the database and its ``-wal`` and ``-shm`` sidecars move as one unit.

If ``os.replace`` raises ``OSError`` (for example when
``~/.config`` and ``~/.local/share`` are on different filesystems), the
function writes the error to stderr and returns. The legacy directory is
untouched, nothing is lost, and the app starts with a fresh data
directory. Falling back to a copy was considered and rejected as
untestable for zero known Linux users.

D4 — Backups are never excluded
-------------------------------

No code marks the data directory, database, or backups with an
exclude-from-backup attribute (for example macOS
``NSURLIsExcludedFromBackup``).

Consequences
============

- macOS and Windows users see no change and no migration runs for them.
- Linux users get ``~/.local/share/Ænglisc Toolkit``. An existing folder
  moves on first launch of the new version.
- A user who sets ``XDG_DATA_HOME`` gets their custom location.
- ``tests/test_db.py`` drops its per-platform ``sys.platform`` checks.
  Those tests patched ``sys.platform``, which no longer selects the path.
  New tests cover the migration with ``tmp_path``.
- ``doc/source/overview/faq.rst`` updates the Linux path and the Windows
  path (``%LOCALAPPDATA%``).

Alternatives considered
=======================

``AppDataLocation`` (the card's wording)
    Adds the organization directory on macOS and Windows and moves Windows
    to Roaming. It forces a migration for macOS users. Rejected.

``platformdirs``
    Solves the same problem with a new dependency. Qt is already a hard
    dependency and exposes the same locations. Rejected.

Related
=======

- :ref:`adr_0007_migration_backup_consolidation` (backup layout)
