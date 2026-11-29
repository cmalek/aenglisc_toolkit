.. _adr_0020_qlockfile_single_instance:

==========================================================
ADR 0020: Guard the database with a QLockFile
==========================================================

:Status: Accepted
:Date: 2026-11-29

Context
=======

Trello card 128. A second copy of the app can open the same SQLite file. The
troubleshooting page already tells users to "close other instances", because
the database is in WAL mode but two running copies can still conflict (for
example in migrations, the backup service, and the runtime session).

Startup order today (``oeapp.main.main``):

1. ``migrate_legacy_data_path()``
2. ``configure_logging()``
3. ``create_application()``, which builds ``QApplication``, the tray, then
   ``MainWindow()``. ``MainWindow`` runs ``_handle_migrations``, which opens
   the database, runs Alembic, and may restore a backup.

The database path comes from ``get_project_db_path``. It honours
``AENGLISC_TOOLKIT_DB_PATH`` (an override of the file itself, used by tests)
and otherwise sits in ``<data path>/projects``. ADR 0016 fixed the data path.

On macOS, launching the bundle a second time from Finder is expected to only
activate the running app (unverified; ``open -n`` starts a new copy), so the
real exposure is launches from a terminal, ``open -n``, a second copy of the
bundle, and the dev workflow.

``QLockFile`` is built for this. It records PID, hostname and the *process*
name (not ``QCoreApplication.applicationName``) in the lock file and treats a
lock as stale when the owning process is gone (same host) or, optionally,
when it is older than a configured time.
The default stale time is 30 seconds and would let a second copy steal the
lock from a healthy but long-running first copy, so the card asks for
``setStaleLockTime(0)``. Qt documents that stale detection is unreliable on
network file systems.

Decision
========

D1 — A small guard class in ``oeapp.services``
----------------------------------------------

``SingleInstanceGuard`` wraps one ``QLockFile`` and has a small API:
``acquire()`` returns a result (acquired, held by another process, or
could not lock), ``holder()`` returns PID, hostname and application name of
the owner when known, and ``release()``. Constructor injection of the lock
path keeps it testable without a ``QApplication``.

D2 — The lock lives in the per-user runtime location, keyed by database path
----------------------------------------------------------------------------

``migrate_legacy_data_path`` does nothing when the new data directory
already exists, and it renames the legacy directory. It must therefore run
only while the lock is held (a second launch must not rename a directory a
running copy uses). A lock placed in the data directory, or computed with
``get_project_db_path`` (which creates ``projects/``), would create the new
directory first and silently disable the migration. So the lock cannot live
under the data directory on Linux, where the migration runs.

Lock path: ``QStandardPaths.RuntimeLocation`` / ``Ænglisc Toolkit`` /
``db-<first 16 hex of sha256 of the resolved database path>.lock``. The
database path is the ``AENGLISC_TOOLKIT_DB_PATH`` override if set, else
``get_app_data_path() / "projects" / DEFAULT_DB_NAME``, computed *without*
creating directories. That needs ``get_project_db_path`` split into a pure
path function and a ``mkdir`` step.

- Keyed by database path, so the override still gives tests and users with a
  custom database an independent lock. On macOS and Windows the resolved path
  is lower-cased before hashing, because their file systems ignore case by
  default and ``Proj.db`` and ``proj.db`` are one database. Linux keeps the
  case, where they are two files.
- If Qt reports no runtime location (an empty string; it does when it cannot
  determine or create the folder, for example ``$XDG_RUNTIME_DIR`` unset and
  ``/tmp`` unusable), the lock goes in the app data folder, so the guard still
  works. On Linux that folder is created before the legacy migration runs,
  which can then skip it; this needs the runtime folder to be unavailable and a
  legacy folder to exist, and is accepted.
- Stable across the legacy rename, because it is not under either data
  directory.
- The guard creates its own directory (``mkdir(parents=True,
  exist_ok=True)``), which also covers a missing parent for an override path.
- ``RuntimeLocation`` is Qt's per-user place for files that live as long as
  a login session. On Linux it is ``$XDG_RUNTIME_DIR`` (``/run/user/<uid>``):
  a tmpfs that is writable by the user, never purged while the user is logged
  in, and emptied at logout and reboot, which also removes the stale-lock
  and PID-reuse-after-reboot risk there. (Qt falls back to
  ``/tmp/runtime-<user>`` with a warning when the variable is unset.) On
  macOS Qt returns ``~/Library/Application Support`` (probed), which the
  system does not purge; macOS has no tmpfs-style runtime folder. On Windows
  the value is unverified and is pinned by the first implementation task
  (``test_runtime_location_is_usable_and_not_the_cache`` prints it per
  platform; macOS is confirmed as above).
- On macOS and Windows this folder can be the data directory itself. That is
  harmless: the legacy migration is Linux-only, and the app creates that
  directory anyway.
- Not ``/var/run``: it is root-owned (probed: creating a file there as a
  normal user fails) and does not exist on Windows. Not ``$TMPDIR``: macOS
  cleans the temporary directory of files left untouched for days. Not the
  cache location (``~/Library/Caches``): the system may clear it under disk
  pressure, which would delete a running copy's lock file and let a second
  copy start (deleting a held lock file does let a second lock in; probed).
- The lock sits next to neither the database nor a network drive, which fits
  D6: the guard protects a local database only.

D3 — Take the lock after ``QApplication``, before ``MainWindow``
----------------------------------------------------------------

The message must be shown with ``QMessageBox``, which needs a
``QApplication``. ``MainWindow.__init__`` runs migrations. So the guard is
acquired inside ``create_application`` immediately after
``QApplication(sys.argv)`` and before ``QSettings`` and ``apply_theme``.

Everything that writes to the data directory runs after the lock. Order in
``create_application``: ``QApplication``, guard, ``migrate_legacy_data_path()``,
``configure_logging()``, the "Application starting" log line, then the rest.
``main()`` no longer calls the migration or logging itself. A refused launch
therefore changes nothing in the data directory and writes nothing to the log
file; it reports to the user and to stderr. Nothing touches the database
before the lock is held.

``create_application`` keeps its return type. It keeps the guard alive in a
module-level reference and connects ``app.aboutToQuit`` to ``release``. On
failure it shows the dialog and calls ``sys.exit(1)`` before any tray or
window exists, so the tray welcome message is not shown for a refused launch.

``MainWindow._handle_migrations`` calls ``sys.exit(1)`` after the guard is
held, and ``aboutToQuit`` does not fire on that path. The lock file is then
left behind and recovered by dead-PID detection on the next launch (see D6a).

D3a — Importing ``oeapp.db`` must not create the data directory
----------------------------------------------------------------

Found while planning: ``oeapp/db.py`` runs ``create_engine_with_path()`` at
import time. That calls ``get_project_db_path()``, which creates
``<data path>/projects/``, and then touches the database file. Every package
that imports ``oeapp.db`` therefore creates the data directory on import,
including ``oeapp.services`` (its ``__init__`` imports every service),
``oeapp.ui.dialogs`` and ``oeapp.main`` itself. Probed with a fresh data
path: ``import oeapp.main`` creates ``projects/``; ``import oeapp.utils`` and
``import oeapp.ui`` do not.

Two consequences. D3's order cannot work while the import has this effect,
because the directory and the database file exist before any lock is taken.
And the ADR 0016 migration is already defeated in the shipped app: on Linux
``migrate_legacy_data_path()`` finds the new directory present and does
nothing.

Decision: ``oeapp.db`` creates its default engine lazily. ``get_engine()``
builds and caches it on first use; ``SessionLocal`` stays a module-level
``sessionmaker`` whose sessions bind to ``get_engine()`` when they have no
bind. Importing ``oeapp.db`` creates nothing. A subprocess test pins this for
every module on the startup path.

D4 — Parameters
---------------

- ``setStaleLockTime(0)``: never steal a lock because of age. A crashed
  first copy is still recovered because Qt checks whether the owning PID is
  alive on the same host.
- ``tryLock(timeout)`` with a short timeout, 200 ms, so a normal start is not
  delayed and a clean second launch still fails fast.

D5 — What a failed lock does
----------------------------

- Held by another process: ``QMessageBox`` stating that Ænglisc Toolkit is
  already running, with PID and host from ``getLockInfo`` when available,
  and the exit. No option to "remove the lock and continue" in the dialog: a
  wrong guess corrupts data, and the stale cases Qt can detect it already
  clears. The dialog also shows the recorded process name and says that if
  that process is not Ænglisc Toolkit (a restart can give its PID to another
  program, and Qt does not treat that as stale; probed), the user may delete
  the named lock file.
- Held, but ``getLockInfo`` gives no holder (PID 0, which is what an empty or
  garbage lock file returns; probed): a crash between Qt creating the file and
  writing it, or a full disk, leaves such a file, and Qt then reports it as
  held for ever. The dialog says no running copy could be identified and tells
  the user to delete the named lock file if no other copy is running. This is
  text only; there is still no button.
- ``PermissionError`` and ``UnknownError`` (ruled): the app does not start
  without the lock, because starting anyway would bypass the guard entirely.
  A ``QMessageBox`` states what failed (the lock path and the error text, from
  the operating system or Qt, on a ``Details:`` line), why the
  app will not run without it, and how to fix it for the current OS, then the
  app exits. Nothing is written to the data directory or the log file first
  (D3).

  The fix text is chosen by ``sys.platform`` and always names the exact lock
  directory:

  - macOS: the folder is under ``~/Library/Application Support``; check that
    it is owned by the user and writable (Finder, Get Info, Sharing &
    Permissions). The hint warns against deleting the folder: on macOS the
    lock folder is the data folder itself, so deleting it would delete the
    user's projects. No hint on any platform tells the user to delete it.
  - Windows: the folder is in the user's profile; check the folder's
    Security tab, and check whether antivirus or a managed-device policy
    blocks writes there.
  - Linux: the folder is under ``$XDG_RUNTIME_DIR`` (normally
    ``/run/user/<your user id>``); check that the variable is set, and check
    ownership and mode, for example ``ls -ld`` and ``chown``/``chmod``.

  The exact runtime directory per OS comes from ``QStandardPaths`` at run time,
  not from these examples; the wording of each hint is checked against a real
  failure on each platform the app ships on, or marked unverified. The dialog
  has no "start anyway" button.

D6 — Network-hosted data directories are unsupported
----------------------------------------------------

The database runs in WAL mode, and the SQLite documentation says "All
processes using a database must be on the same host computer; WAL does not
work over a network filesystem" (``wal.html``, section 1). It also says that
locking "has been known to operate incorrectly for some network filesystems"
and that "network filesystem sync and locking reliability vary among
implementations and installations" (``useovernet.html``). A database on a
network drive is therefore outside what the app supports, with or without
this guard, and the guard does not try to be correct there.

The data directory is local by default. A network location is reachable only
through the ``AENGLISC_TOOLKIT_DATA_PATH`` and ``AENGLISC_TOOLKIT_DB_PATH``
overrides.

What the guard does:

- When the lock is held under a different hostname, the dialog shows that
  host, the PID, and the lock path (from ``getLockInfo``), so the user can
  see that another machine owns it.
- It offers no "break the lock" button, and it does not try to detect network
  drives. Chrome offers an unlock prompt on Linux, but its data tolerates a
  wrong guess. Ours is a live SQLite file, and the prompt would invite the
  corruption SQLite warns about.
- ``troubleshooting.md`` states that the data folder must be on a local disk.

Precedent (Chromium, ``process_singleton_posix.cc``, read from a GitHub
mirror, not the primary repository): the lock is a symlink whose target is
``hostname-pid``. A lock from another host on Linux prompts the user to
unlock. On macOS Chromium always takes over the lock without a prompt. A lock
from the same host whose PID is dead (not a Chrome process) is deleted
silently. That is the same dead-PID rule this ADR relies on from
``QLockFile``.

What Qt compares (probed with a real lock file, macOS, Qt 6.12; pinned by
``tests/test_qlockfile_assumptions.py``): the lock file holds five lines (PID,
process name, hostname, machine id, boot id). "Same machine" is decided by
the machine id, not the hostname: renaming the host does not make a lock
foreign. A lock with a different machine id is never taken over, even with a
dead PID. A lock from an earlier boot (different boot id) is taken over when
its PID is dead.

D6a — Dead-PID recovery is verified only for the dev interpreter
----------------------------------------------------------------

On macOS with the project's PySide6, a lock naming a dead PID on the same
host was recovered with ``setStaleLockTime(0)``, and a live holder in
another process refused the second launch in about 200 ms. The recorded
process name is that of the interpreter. The PyInstaller bundle and
``setproctitle`` give a different process name, and whether Qt compares it
against the PID's current name was not verified. The first implementation
task is to test the guard against a frozen build (dead PID recovered, live
holder refused) and record the result here. PID reuse after a reboot with a
leftover lock is a known residual risk, and it is real: a lock from an
earlier boot whose PID now belongs to an unrelated live process stays held
(probed). On Linux the lock lives in a tmpfs that is emptied at reboot (D2),
so the case cannot arise. On macOS and Windows the user would see the held
dialog naming a PID that is not the app, and must delete the lock file named
there.

D7 — Help and tests
-------------------

``troubleshooting.md`` replaces "close other instances" with the new
message and what to do, and ships in the same change as the code (help is
mandatory in this repo). Tests, using a temporary lock path:

- a second guard on the same path fails while the first holds it;
- the lock is released and re-acquirable after ``release``;
- a lock file left by a dead PID is recovered (written with a PID that does
  not exist);
- an unwritable directory yields the permission result, and the app path
  shows the failure dialog and exits without touching the data directory;
- the dialog text per platform names the lock directory (``sys.platform``
  patched for each of macOS, Windows, Linux);
- the lock directory is created when missing, and locking creates nothing
  under the data directory;
- importing ``oeapp.db``, ``oeapp.services.logs``, ``oeapp.ui.application``
  and ``oeapp.main`` in a fresh interpreter creates nothing under the data
  path (D3a), and a refused launch run in a child process leaves the data
  path absent;
- an empty lock file gives the held result with no holder information, and
  the dialog tells the user to delete it;
- ``getLockInfo`` is a 3-tuple ``(pid, hostname, appname)``; the dialog flags
  another computer by comparing with ``QSysInfo.machineHostName()``, the
  name Qt records;
- ``AENGLISC_TOOLKIT_DB_PATH`` changes the lock path, and two different
  database paths get independent locks;
- with a legacy directory present and the new one absent (Linux), a refused
  launch leaves the legacy directory in place, and an accepted launch
  migrates it after taking the lock.

Consequences
============

- A second launch shows a message and exits without opening the database,
  migrating, or backing up.
- ``main()`` loses its calls to ``migrate_legacy_data_path()`` and
  ``configure_logging()``; they move into ``create_application`` after the
  guard (D3). Any code that logs or reads the data path before
  ``create_application`` runs must be found and moved or tolerated; the
  implementation plan lists the import-time and early callers.
- Making the ``oeapp.db`` import lazy (D3a) also repairs the ADR 0016
  migration, which the import-time engine had been defeating on Linux. That
  is a behaviour change outside this card: the first Linux launch after the
  upgrade will move the legacy directory, as ADR 0016 intended.
- ``get_project_db_path`` is split into a side-effect-free path function and
  a directory-creating step, so the lock can be keyed without creating
  ``projects/``.
- One gap remains: a copy of the app from before this guard exists takes no
  lock, so the Linux migration can still rename the directory under it. That
  needs an old build running during the first upgrade launch and cannot be
  closed from this side.
- ``create_application`` gains an early exit path. No test calls
  ``create_application`` or ``main()`` today (``MainWindow`` is built
  directly), and the test environment override gives each process its own
  database path and so its own lock, so no collision is expected.
- A runtime directory the user cannot write to stops the app from starting
  (D5). The dialog explains the fix, but a locked-down managed machine may
  need its administrator.
- A hung first copy blocks every later launch until it is killed. That is
  the cost of ``setStaleLockTime(0)`` and is the intended trade.
- The user never sees the old running copy brought to the front. See
  alternatives.
- A data directory on a network drive is unsupported (D6). A stale lock there
  is not recovered by the app, and the SQLite WAL database is unsafe there
  regardless.

Alternatives considered
=======================

Default 30-second stale time
    A busy first copy that does not refresh its lock would be treated as
    dead. Rejected by the card.

``QLocalServer`` or ``QSharedMemory`` plus an "activate first window" message
    Nicer behaviour (raise the existing window) but needs a client and server
    handshake and platform cleanup rules. Rejected for now; could replace the
    dialog later without touching the lock decision.

A PID file written by hand, or ``psutil`` to check the PID
    Reimplements what ``QLockFile`` does, and adds a dependency for the
    second case. Rejected.

Relying on SQLite locking
    SQLite serialises writers but does not stop two copies from running
    migrations, backups and the session at once. Rejected.

An unlock prompt for locks held by another host (Chrome on Linux)
    Reasonable for a browser profile. Rejected here because a wrong unlock
    on a live SQLite file risks corruption, and the other-host case only
    arises on an unsupported setup (D6).

Lock in the data directory (the card's wording) or beside the database
    Creates the new data directory before the legacy migration runs, which
    disables the migration, and ignores the override unless keyed by the
    database path. Rejected for D2.

Lock in ``$TMPDIR``
    Avoids the data directory, but macOS cleans stale temporary files, which
    could remove a running copy's lock. Rejected for D2.

Lock in the cache location (``~/Library/Caches``, ``~/.cache``)
    Was the first choice. The system may clear it under disk pressure, which
    deletes a running copy's lock file. Rejected for D2.

Lock in ``/var/run``
    Root-owned on macOS and Linux, absent on Windows. Rejected for D2; the
    per-user equivalent on Linux is ``$XDG_RUNTIME_DIR``, which is what
    ``RuntimeLocation`` returns.

Keep the migration and logging before the lock
    A refused launch could rename the data directory under a running copy and
    write to its log. Rejected for D3.

Start anyway when the lock cannot be taken (fail open)
    Never blocks a user, but bypasses the guard exactly when the environment
    is unusual, and the failure goes unnoticed. Rejected for D5 by the
    maintainer; the user gets a dialog with a per-OS fix instead.

Related
=======

- Trello card 128
- :ref:`adr_0016_qstandardpaths_app_data`
- :ref:`adr_0019_dialog_list_proxy_models`
