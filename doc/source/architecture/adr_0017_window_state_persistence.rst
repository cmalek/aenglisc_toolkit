.. _adr_0017_window_state_persistence:

==========================================================
ADR 0017: Persist and restore window geometry and splitter
==========================================================

:Status: Accepted
:Date: 2026-11-28

Context
=======

``MainWindow.create_application`` calls
``setGeometry(*MAIN_WINDOW_GEOMETRY)`` with the fixed
``(100, 100, 1600, 800)``. ``build_main_window`` sets splitter sizes from
``SIDEBAR_WIDTH``. Nothing calls ``saveGeometry`` or ``restoreGeometry``.
Every launch resets size, position, and splitter layout.

``MainWindow.closeEvent`` already runs shutdown work (stops the backup
timer, cancels autosave, runs ``PRAGMA optimize``) and is the natural save
point.

``QSettings`` is already used for theme, backup count, and migration
bookmarks (keys such as ``theme/name`` and ``backup/num_backups``).
``AppContext`` holds a ``settings`` object that ``MainWindow`` can reach
once ``__init__`` has built the context.

``QMainWindow.saveState`` records only dock widgets and ``QToolBar``
widgets. The window has neither today: ``main_toolbar``,
``navigation_toolbar`` and ``sidebar`` are plain widgets, so ``saveState``
would store an empty blob. :ref:`adr_0018_details_dock_widget` adds the
first dock and the splitter disappears with it.

``tests/conftest.py`` points ``QSettings`` at one temporary directory and
clears it before every test.

Decision
========

D1 — What is stored
-------------------

Two ``QSettings`` keys in a ``window/`` group, named like the existing
``theme/`` and ``backup/`` keys:

- ``window/geometry``: ``saveGeometry()``
- ``window/splitter``: ``main_splitter.saveState()``

``saveState`` and its layout version are not part of this ADR. They have
nothing to record until the dock exists, so ADR 0018 adds
``window/state`` together with the dock (without a layout version). ADR
0018 replaces ``window/splitter`` with ``window/state`` and removes the
splitter.

D2 — Typed, validated reads
---------------------------

``QSettings.value`` returns whatever the backing store gives: a
``QByteArray``, ``bytes``, ``str`` or ``None``. Tests use INI files and
macOS uses a plist. Reads go through one helper that returns a
``QByteArray`` or ``None``; anything else is treated as missing.

D3 — ``WindowStateStore``
-------------------------

A small class in ``oeapp.ui`` takes a ``QMainWindow``, the splitter, and
the ``QSettings`` from ``app_context.settings``. It exposes ``save()``,
``restore()`` and ``reset()``. Constructor injection keeps it testable
without a real ``MainWindow``.

``restore()`` runs at the end of ``build_main_window``, before ``show()``,
in this order: geometry, then the screen-fit clamp (D5a), then the
splitter, because splitter sizes depend on the final window width. The splitter is restored after the
``setSizes`` call that supplies its default.

D4 — Save on close, never break shutdown
----------------------------------------

``closeEvent`` calls ``save()`` first, wrapped so that no exception can
escape: a failure is logged and shutdown continues. ``save()`` ends with
``QSettings.sync()`` and then checks ``QSettings.status()``, because Qt
reports a failed write (for example a read-only preferences file) through
the status, not an exception; a non-clean status is logged. ``reset()``
also syncs, so a reset survives a crash. Nothing else is saved before
close, so a crash or force-quit loses the layout of that session. We accept this.

D5 — Safe fallback
------------------

Each key restores independently. A missing, mistyped, or rejected value
(``restoreGeometry`` and ``QSplitter.restoreState`` return ``False``)
leaves the defaults already applied: the first-run geometry (D5a) and the
``SIDEBAR_WIDTH`` splitter sizes. One bad value does not discard the
other.

D5a — The window always fits the launch screen
----------------------------------------------

The app is aimed at students, many on small screens (a 13-inch laptop
offers roughly 1440 by 900 points of usable space). The fixed 1600 by 800
default can be wider than the screen, and a saved size from a large
external monitor can be wider than the laptop screen it is launched on.

A ``ScreenFit`` helper in ``oeapp.ui`` answers one question: how much
room does the launch screen offer? It picks the screen under the mouse
cursor (``QGuiApplication.screenAt``), falls back to the primary screen,
and returns that screen's ``availableGeometry`` (the screen minus the menu
bar, Dock and taskbar). It is used twice:

1. **Default size.** ``MainWindow.apply_default_layout`` sizes the
   first-run window as ``MAIN_WINDOW_GEOMETRY``'s width and height, capped
   at 90% of the available area, centred in it. ``MAIN_WINDOW_GEOMETRY`` stays as the
   upper bound on large screens. **Reset Layout** applies the same default.
2. **Restored size.** After ``restoreGeometry``, ``ScreenFit`` takes the
   screen the window actually landed on and, if the window's frame is
   larger than that screen's available area, shrinks it to fit and moves
   it fully on screen. A saved size is therefore never larger than the
   screen it opens on. A user's own saved size is allowed up to the full
   available area, not only 90% of it.

   In practice Qt acts first. On macOS, ``restoreGeometry`` returns
   ``False`` when the saved screen differs a lot in width from the current
   one, so a window saved on a large monitor opens at the default size on a
   laptop rather than as a shrunken copy of the saved size. The clamp is
   the safety net behind Qt's own check. It measures ``frameGeometry``
   before the window is shown, when there is no title bar yet, so in the
   unlikely case that it fires at full screen height the shown window can
   be one title bar (about 32 pixels) taller than the usable area. We
   accept this.

   Splitter sizes saved on a wide window are scaled down to the current
   window width on restore, so the sidebar keeps its share, not its
   pixels.

The helper also gives the window a minimum size of at most the available
area, so the window cannot be sized below what its toolbars need yet
never demands more than the screen has. Measured with the toolbars,
sentence column and sidebar in place, the window's ``minimumSizeHint`` is
833 by 202 pixels, so a usable area 833 pixels wide or more is never
squeezed below what the content needs. On a narrower screen the minimum is
capped at the screen width.

D6 — Reset Layout
-----------------

``MainMenu`` adds a **View** menu with **Reset Layout**. It calls
``reset()``, which removes the ``window/`` keys and reapplies the default
geometry and splitter sizes. ADR 0018 adds the dock toggle to the same
menu. This is the recovery path for a layout Qt restores badly, such as a
window on a monitor that is no longer attached.

D7 — Tests do not share window state
------------------------------------

No new fixture is needed. The existing autouse ``isolated_qsettings``
fixture in ``tests/conftest.py`` calls ``QSettings().clear()`` before
every test, so a window closed in one test cannot restore its saved size
in the next. This matters because ``tests/test_main_window.py`` asserts
``sizes[1] == SIDEBAR_WIDTH``. A test that needs a saved layout writes the
keys itself.

Consequences
============

- Quit and relaunch reopens the same size, position and splitter layout.
  ADR 0018 later replaces the splitter with the details dock, whose state
  is saved under ``window/state``.
- On Wayland, Qt does not report window position. Size restores, position
  does not. We accept this.
- Qt's handling of a saved screen that no longer exists, and of mixed-DPI
  setups, is not proved by this ADR. The offscreen test platform has one
  screen and no window manager, so automated tests prove only that values
  round-trip and fall back. Verification on a real macOS desktop with a
  second monitor is a manual step before release. **Reset Layout** is the
  mitigation if it misbehaves.
- D5a fixes the first-run default for small screens. Whether the window
  *content* stays usable at that size is not proved here: the splitter
  keeps the sentence column at least as wide as its toolbars need, and the
  sidebar has a 200-pixel minimum. A manual check at about 1280 by 720 is
  part of the release verification, and ADR 0018 lets users hide the
  sidebar to recover width. Tests drive ``ScreenFit`` with a fake
  available area: the default fits a small screen and stays at
  ``MAIN_WINDOW_GEOMETRY`` on a large one, and a saved geometry larger than
  the screen is clamped. Which screen Qt reports under the cursor on a
  multi-monitor Mac is part of the manual release check.
- Only the main window is covered. ``FullTranslationWindow`` and the
  dialogs keep opening at fixed sizes.
- New tests: round trip, missing value, wrong-typed value, one bad key
  leaving the other restored, save failure not blocking ``closeEvent``,
  and ``reset()``.
- Help: a sentence in the start-here topic that the window remembers its
  layout, and a line for **View → Reset Layout**. The compiled help is
  rebuilt.

Alternatives considered
=======================

Store geometry in the project database
    Window layout belongs to the user's desktop, not to a project.
    Rejected.

Persist only the splitter
    Leaves size and position unsaved, which is the visible complaint.
    Rejected.

Store ``saveState`` and a layout version now
    Nothing to record until the dock exists, and the version could not be
    exercised by a real change. Deferred to ADR 0018.

Related
=======

- :ref:`adr_0018_details_dock_widget`
- :ref:`adr_0016_qstandardpaths_app_data`
