.. _adr_0036_qtscreenshotter:

==========================================================
ADR 0036: A scripted tool to retake documentation Shots
==========================================================

:Status: Accepted
:Date: 2026-12-14

Context
=======

The documentation and the README use 30 screenshots in
``doc/source/_static/``. After a UI change the maintainer retakes them by
hand. Nothing records which Shots exist, what size each one was, which project
and sentence each one shows, or which have been retaken since the last UI
change. The only aid is ``doc/screenshot_shotlist.md``, a prose list for one
feature.

Facts about the current Shots and the app:

- The 30 PNGs mix two scales. 24 are retina, tagged 144 dpi
  (``screenshot-themes.png`` is 2674x2012, a 1337x1006 point window at 2x).
  Six are not: five tagged 72 dpi (``annotation-sidebar`` 1336x1004,
  ``full-translation`` 1291x952, ``pos-presets-dialog`` 601x730,
  ``remembered-annotations-dialog`` 920x600, ``save-as-preset-button``
  1029x791) and ``settings`` (560x500, 96 dpi). Several have odd dimensions,
  so they cannot be halved to a whole number of points.
- Existing retina Shots are content crops with no window chrome (title bar,
  shadow). ``light`` is 2674x2012 and ``dark`` is 2674x2008.
- Most Shots show an open ``QMenu``, a context menu, or a modal dialog.
  ``screenshot-themes.png`` is derived from the light and dark Shots. Two
  Shots (``screenshot-pdf-glossary.png``, ``screenshot-heading-pdf.png``) are
  rendered PDF pages, not app windows.
- The Shots show the maintainer's real projects (Judith, The Seafarer, The
  Battle of Maldon, and others), including real annotations, notes, and
  remembered annotations.
- The app's per-user locations do not all follow one setting:

  - ``AENGLISC_TOOLKIT_DATA_PATH`` moves the data folder, which holds logs
    (``logs/``) and the help runtime (``help/``).
  - ``AENGLISC_TOOLKIT_DB_PATH`` moves the database file. Backups go to
    ``<db parent>/backups`` and so follow the DB path, not the data path.
  - The ``QLockFile`` of ADR 0020 sits in ``RuntimeLocation``, named by a
    hash of the resolved DB path.
  - Theme assets are cached under ``CacheLocation/theme`` (``theming.py``),
    independent of both variables.
  - Theme and window geometry live in ``QSettings``. On macOS the default
    backend is CFPreferences (a plist), which ``QSettings.setPath`` does not
    redirect; ``tests/conftest.py`` works around this with
    ``setDefaultFormat(IniFormat)`` before ``setPath``. Production code calls
    bare ``QSettings()`` in many places.
- Starting the app runs autosave, automatic backups, and Alembic migrations.
  Running it on the live database would write to that database.
- ``oeapp`` is the shipped package. ``pyproject.toml`` uses setuptools with
  ``packages.find where=["."]`` and has no ``[project.scripts]``.
- Pillow is already a dependency. No PDF rasterizer is.

"Deterministic" in this ADR means the tool is scripted and uses no inference.
It does not promise pixel-identical output across runs.

Decision
========

D1 - Capture from the real screen
---------------------------------

The tool runs the real ``MainWindow`` in a normal GUI session. It places the
window at a fixed position, drives it to the Shot's state, and captures a
screen rectangle with ``QScreen.grabWindow``. Popup menus, context menus, and
modal dialogs are captured as a human sees them. One capture path is used for
every window Shot.

The run needs a visible desktop and, on macOS, Screen Recording permission for
the terminal. A capture that is blank or shows only the desktop is a failed
Shot, with a message naming the permission.

Shots are crops of widget regions, as the existing ones are: the tool grabs a
rectangle in global screen coordinates, not a window frame. For a popup Shot
the rectangle is the union of the anchoring widget's region and the popup's
``geometry()``, since the popup is a separate top-level window. Before each
capture the worker activates and raises the window so the app owns focus. The
window must be on a screen whose ``devicePixelRatio()`` is 2, or every Shot
fails with a message saying so. Menu-bar (native ``NSMenu``) Shots are out of
scope; no current Shot shows one. The maintainer should not touch the machine
during a run; a notification banner over the region is not detectable.

D2 - Work on a Snapshot, never on the live database
---------------------------------------------------

Each run takes a **Snapshot** of the live database with SQLite's online backup
API: ``sqlite3.connect(uri, uri=True)`` and ``Connection.backup(dest,
pages=-1)`` in one step. The URI is ``file:<live>?mode=ro`` when
``<live>-wal`` exists (the real app is running and already owns the WAL
files), and ``file:<live>?immutable=1`` when it does not, so no ``-shm`` or
``-wal`` file is created beside the live database and nothing is
checkpointed. A ``-wal`` without a ``-shm`` (a stale WAL left by a crashed
app) is refused, since opening it would create the ``-shm``; with both
present the tool treats the app as running and reads with ``mode=ro``, which
may update the live ``-shm`` but never the ``.db`` or ``-wal`` bytes. This is
consistent while the app is open in WAL mode. A live
database on read-only media with a running app fails the run with a clear
message. The live DB path is the pre-existing
``AENGLISC_TOOLKIT_DB_PATH`` if set, else ``resolve_project_db_path()``; a
``--db PATH`` option overrides both.

The Snapshot lives in a scratch directory under ``.qtscreenshotter/``
(gitignored). The directory is removed at the end of a run and also at the
start of the next, so a killed run leaves nothing behind. Scratch and staged
images contain real project data and are never committed; the only artifacts
that are promoted are the images in ``doc/source/_static/``.

Isolation needs all of the following, not just the two environment variables.
The parent sets, and the worker verifies before it opens anything, that each
of these resolves under scratch:

- ``AENGLISC_TOOLKIT_DATA_PATH`` (logs, help runtime)
- ``AENGLISC_TOOLKIT_DB_PATH``, with the DB's parent directory in scratch
  (this also puts backups and the lock, which is named by the DB path, in
  scratch)
- ``QSettings``: the worker calls ``setDefaultFormat(IniFormat)`` and
  ``setPath(IniFormat, UserScope, scratch)`` immediately after
  ``setOrganizationName`` and ``setApplicationName`` and before any other
  ``oeapp`` code runs. A worker self-check asserts ``QSettings().fileName()``
  is under scratch. Scratch settings start empty, so the worker writes the
  theme key itself.
- the theme asset cache: the real app's stylesheet points at the shared
  ``CacheLocation/theme`` files and a dark-theme worker would rewrite them.
  ``theme()`` builds its singleton from ``default_assets_dir()``, so the
  worker cannot pass ``assets_dir`` to ``Theme``. ``default_assets_dir()``
  instead honours a new ``AENGLISC_TOOLKIT_CACHE_PATH`` variable, in the same
  style as the existing data and DB variables, and the parent sets it to
  scratch

If any resolved path is outside scratch the worker exits before touching it.
This check, not a file comparison, is the proof that the live data was not
touched. The tool additionally records the size and mtime of the live ``.db``
and its ``-wal`` and ``-shm`` before and after and reports a difference as
information only: with the real app open its autosave changes them, and
closing the last connection to a WAL file can itself checkpoint it.

The Snapshot of a live database older than the code is migrated, and backed
up, inside scratch on every run. That is slow and noisy but safe.

A live database whose Alembic revision is newer than the code knows is the
existing "Newer Database" case. ``MainWindow`` would show a modal dialog and
exit, which the parent would only see as a timeout. The worker therefore reads
the revision with ``read_alembic_revision`` first and exits with a distinct
code and message.

D3 - Shot List and scenes
-------------------------

``doc/screenshots.toml`` is the **Shot List**. Each entry declares the static
facts of one Shot:

- ``id`` and ``file`` (filename under ``doc/source/_static/``)
- ``kind``: ``window`` (default), ``composite``, or ``manual``
- ``width`` and ``height`` in points; output is exactly 2x (D5)
- ``theme``: ``light`` (default) or ``dark``
- ``scene``: the name of a scene function (for ``window`` Shots)
- ``project`` and a locator (D4) for the content shown
- typed-in text, where a scene needs it (for example the New Project dialog)
- ``inputs``: for a ``composite``, the Shot ids it is built from

The doc pages that use a Shot are not stored; ``check`` and ``status`` derive
them from the docs each time, so they cannot go stale.

A **scene** is a small Python function ``scene(ctx)``. ``ctx`` gives the main
window, the resolved locator, and the Shot's typed-in text. The scene drives
the UI to the Shot's state and returns the rectangle to grab, or, for a popup
or dialog, calls ``ctx.capture_while_open(opener, rect_fn)``. That second form
exists because ``QMenu.exec()``, ``showMenu()`` and modal dialogs run a nested
event loop, so a scene cannot return while the popup is open. The harness arms
a timer, waits for the popup to be shown and for the event loop to go idle,
grabs the rectangle (D1), closes the popup, and resumes. Each scene has a
timeout, enforced by the harness. Scenes are reused: the three heading-menu
Shots share one scene with different locators. UI driving is code and stays
in Python. The config is not a UI-automation language.

``composite`` Shots (``screenshot-themes.png``) are built with Pillow from the
staged images of their ``inputs`` and are never captured themselves.
``capture --only themes`` captures its inputs too. A composite declares a
point size like any other Shot, plus a ``split`` fraction of the width. The
existing ``screenshot-themes.png`` is a vertical split: ``light`` on the left,
``dark`` on the right, with the seam at about 0.515 of the width. The builder
crops both inputs to the shorter height and joins them there. ``dark`` and
``light`` are declared at the same point size, so the 4 px height difference
in the current files cannot recur. ``manual`` Shots (the two PDF pages) are
listed so ``status`` can report them, but the tool does not produce them.

D4 - Locators fail loudly
-------------------------

A locator is a structural path (``chapter``, ``section``, ``sentence`` in the
order the app shows them). A Shot can add ``expect``, a substring that the
located sentence's Old English must contain. If the project or position does
not exist, or ``expect`` is not found, the Shot fails with a message stating
what was found and what was expected. It never captures the wrong sentence.

D5 - Size: declared in points, output at 2x
-------------------------------------------

Every output is exactly 2x the declared point size. The six non-retina images
are retaken at 2x. A region that does not match its declared size is a failed
Shot, not a resized one, so the tool never resamples. If a region does not fit
the screen's ``availableGeometry``, the Shot fails with a message naming the
needed and available sizes. Other Shots still run.

A popup sizes itself to its content, so a new menu item or a macOS point
release changes its region. A Shot may therefore set ``size_tolerance`` in
points, and ``capture --accept-size`` updates the declared size from the
captured one after the maintainer has looked at the staged image. Neither is
the default.

``bootstrap`` seeds the Shot List once from the existing PNGs and the doc
references. The pixel size is halved when the file is tagged 144 dpi. For the
six others it records the pixel size and sets ``needs_review = true``, because
odd dimensions cannot be halved and the DPI tag is the only signal. It cannot
infer scenes or locators; Shots without a scene report as ``needs scene``.

D6 - Process model
------------------

The ``qtscreenshotter`` command is a parent process that never creates a
``QApplication`` or any GUI object. It may import ``QtCore`` and SQLAlchemy,
because ``oeapp.db.resolve_project_db_path`` does and the parent needs it to
find the live database. It reads the Shot List, takes the Snapshot, creates
scratch directories, sets the environment, and launches a worker subprocess
(``python -m qtscreenshotter.worker``, run from the repo root) per theme.
The worker runs the scenes and writes images to the staging directory. The
parent validates the results. A crash or hung dialog kills only the worker,
and a timeout is enforced by the parent. ``check`` and ``status`` never start
a ``QApplication``.

The worker does not call ``oeapp.ui.application.create_application``. That
function shows a tray "Welcome" notification (a macOS Notification Center
banner that can land over the capture region), schedules the startup
Open/New Project dialog, takes the single-instance lock, and runs legacy data
migration and logging setup. Instead the plan extracts from it a
``build_app_for_capture()`` that registers fonts, applies the UI font and the
theme, and builds ``MainWindow``, with no tray, no startup dialog, and no
lock. The worker's own first step is the QSettings redirect and path
verification of D2.

D7 - Stage, validate, then promote
----------------------------------

Captures go to ``.qtscreenshotter/staged/`` (gitignored; not ``build/``, which
``pyinstaller --clean`` and the packaging runbook wipe). A Shot is valid when its size matches
D5, it is not blank or desktop-only, and its scene reported success. ``promote``
copies valid staged images into ``doc/source/_static/``, only where the pixels
differ from the existing file (compared by pixel hash, not file bytes), so PNG
metadata does not create git churn. An unchanged image keeps its bytes but has
its mtime refreshed, so ``status`` sees a re-verified Shot as fresh without a
git change. A failed Shot never overwrites an existing image, and ``promote``
promotes only Shots whose result in the latest run was ``ok``, so a stale PNG
left in staging cannot be promoted. Git is the undo.

D8 - Commands and location
--------------------------

A top-level ``qtscreenshotter/`` package, outside ``oeapp/``, with a console
script ``qtscreenshotter = "qtscreenshotter.cli:main"`` in
``[project.scripts]``. The name avoids installing a generic top-level
``scripts`` package. Scenes live in ``qtscreenshotter/scenes/``.

``bootstrap``
    Seed the Shot List once (D5).

``check``
    No ``QApplication``, no app. A doc reference is an image from the
    ``thumbnail``, ``image``, or ``figure`` directive in ``doc/source/**/*.rst``
    or from ``![...](...)`` in ``README.md``, limited to files named
    ``screenshot-*.png`` so other images such as a logo are not Shots; prose mentions (the changelog,
    ``doc/screenshot_shotlist.md``) are ignored, and ``oeapp/help`` topics
    reference no images today. It reports:

    - a referenced image with no Shot List entry
    - a ``screenshot-*.png`` in ``_static`` that has neither an entry nor a
      reference
    - an entry that nothing references and that is not another Shot's
      ``inputs`` (``light`` and ``dark`` are unreferenced inputs of ``themes``
      and are fine)
    - an entry naming a scene that does not exist
    - a missing PNG, or one whose pixel size differs from the declaration

    It exits non-zero on any finding.

``status``
    Per Shot: ``fresh``, ``stale``, ``missing``, ``needs scene``, or
    ``manual``. ``stale`` means the image is older than the newest change to
    its scene, the Shot List file (mtime and git cannot resolve a single
    entry), or any file under ``oeapp/ui/`` or
    ``oeapp/themes/``. A change's time is its latest commit time, or its file
    mtime if it has uncommitted edits, so work in progress marks Shots stale.
    It is a prompt to look, not proof.

``capture [--only ID...] [--page PAGE] [--theme light|dark] [--promote]``
    Stage and validate; with ``--promote``, also promote.

``promote``
    Copy valid staged images into place.

D9 - Tests and CI
-----------------

Everything that does not need a display has ordinary unit tests: Shot List
parsing and validation, the doc-reference scan, ``check`` and ``status``,
locator resolution against a small temporary database, Snapshot creation and
the unchanged-live-file proof, composite building, and pixel-hash promotion.
The worker and scenes have a smoke test under a ``screenshots`` pytest marker,
skipped by default and run only locally with a display. ``qtscreenshotter
check`` runs in CI so a doc that references an unregistered image fails the
build.

D10 - Delivery order and the maintenance skill
----------------------------------------------

First the framework plus three pilot scenes chosen to cover the technically
distinct cases: a plain window (``screenshot-light.png``), a popup menu
(``screenshot-heading-section-menu.png``), and a modal dialog
(``screenshot-heading-refused.png``). Then a review gate, which passes when the
maintainer has compared all three promoted images against the existing ones
and accepted them. Then the remaining scenes. A repo-local skill under ``.claude/skills/``, written with the
``skill-creator`` skill, teaches the Shot List schema and scene conventions,
so adding or changing UI means adding or changing Shot List entries: run
``check``, add what it reports, run ``capture``.

Consequences
============

Good:

- One file answers "what Shots exist, at what size, showing what?"
- ``--page`` answers "I changed this page, which Shots do I retake?"
- Shots use the real data the maintainer works with, without any risk to it.
- A new ``thumbnail`` with no Shot List entry fails CI.
- Failures are explicit (wrong sentence, no permission, doesn't fit the
  screen) and never replace a good image with a bad one.

Bad or constrained:

- Capture is macOS- and display-bound. It cannot run headless or in CI.
- Output is not guaranteed pixel-identical across runs or machines. Noise
  sources (caret blink, animations, the pointer) are suppressed on a
  best-effort basis only.
- Because Shots show live data, a Shot's content changes when the live
  project changes, even if the UI did not. Locators plus ``expect`` make the
  structural cases loud but not the cosmetic ones (for example a renamed
  chapter).
- Each scene is hand-written code that can break when the UI is refactored.
  ``status`` cannot tell whether a scene still reaches the intended state.
- Six of the 30 images change pixel size on the first run (D5), and the
  retaken ones are larger on disk.
- The two PDF Shots remain manual.
- ``packages.find`` already takes every top-level directory
  (``top_level.txt`` lists ``assets bin build dist doc docs ... scripts
  tests``), so ``qtscreenshotter`` joins a wheel that is already broad. This
  ADR leaves that setting alone. The PyInstaller bundle follows imports and
  nothing in ``oeapp`` imports ``qtscreenshotter``, so the app is unaffected.
- The worker needs a small refactor of ``oeapp.ui.application`` (D6).
- Scenes are hand-written code. ``status`` cannot tell whether a scene still
  reaches the state it was written for after a UI refactor.

Alternatives considered
=======================

Offscreen ``QWidget.grab()`` (rejected)
    Headless and repeatable, but popup menus and dialogs are separate
    top-level windows that would be grabbed and composited by hand, and the
    pixels would not match the native macOS look of the existing Shots.

Running against the live database file (rejected)
    Shows real data with no copy step, but autosave, backup, and migration
    write to the file, and one bad scene step could change real annotations.

A fixture project built from text files (rejected for now)
    Fully reproducible, but it would not show the maintainer's real
    annotations, notes, or remembered annotations. The Shot List can add a
    per-Shot ``source = fixture`` later if needed.

A declarative UI-step language in the config (rejected)
    It looks neat but means maintaining a UI-automation DSL that still needs
    an escape hatch for the awkward Shots.

In-process capture (rejected)
    Less machinery, but environment variables must be set before any ``oeapp``
    import, ``check`` would pay Qt startup, and a stuck modal dialog would
    hang the tool.

Keeping the tool under ``scripts/`` or ``oeapp/`` (rejected)
    A console script needs an importable package. ``scripts`` would install a
    generic top-level name. ``oeapp`` is the shipped package.

Related
=======

- ADR 0016 (app data path) and ADR 0020 (single-instance lock, keyed by the DB
  path): the path and lock behaviour that D2's isolation depends on.
- ``doc/screenshot_shotlist.md``: the prose list this replaces for the
  retakes it covers.
