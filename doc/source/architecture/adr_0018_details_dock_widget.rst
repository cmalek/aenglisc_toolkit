.. _adr_0018_details_dock_widget:

==========================================================
ADR 0018: Host the token details sidebar in a QDockWidget
==========================================================

:Status: Proposed
:Date: 2026-11-28

Context
=======

``MainWindow.build_main_window`` places the content column and the
``TokenDetailsSidebar`` in a horizontal ``QSplitter`` inside the central
widget. ``setChildrenCollapsible(False)`` was added because a collapsed
pane cannot be restored: the code comment says there is no View-menu
toggle. The sidebar therefore cannot be hidden at all. The menu bar is
built in ``oeapp.ui.menus``. ADR 0017 adds its View menu.

Existing tests (``tests/test_main_window.py``) assert on
``main_splitter``, its count, its collapsibility, and its sizes.
``FullTranslationWindow`` has its own separate sidebar, which this ADR
does not touch.

The two toolbars (``main_toolbar``, ``navigation_toolbar``) are plain
``QWidget`` rows styled by stylesheet and stacked inside the content
column. They hold a search field, scope combo, and navigation buttons.

Decision
========

D1 — Wrap the sidebar in a QDockWidget
--------------------------------------

``build_sidebar_area`` returns a ``QDockWidget`` titled "Token Details"
with ``objectName`` ``token_details_dock``, containing the existing
``TokenDetailsSidebar``. The dock is added to the right dock area with
``addDockWidget``. Features: closable, movable, floatable. Allowed areas:
left and right. The content column becomes the central widget directly.
``main_splitter`` and the ``setChildrenCollapsible`` workaround are
removed.

``MainWindow.token_details_sidebar`` keeps pointing at the inner sidebar
widget, so ``render_token``, ``clear_sidebar`` and ``show_empty`` callers
do not change.

D2 — View menu toggle
---------------------

The View menu created by ADR 0017 (which holds **Reset Layout**) gains
``dock.toggleViewAction()``, so Qt keeps the check state in sync with
close, float and redock. Hide, float and restore all work from this menu
and from the dock's title bar.

D3 — State persistence
----------------------

Visibility, area, size and floating state persist through
``WindowStateStore`` from :ref:`adr_0017_window_state_persistence`. This
ADR extends it with ``window/state`` (``saveState(LAYOUT_VERSION)``,
restored with ``restoreState(state, LAYOUT_VERSION)``) and adds the
integer ``MainWindow.LAYOUT_VERSION`` constant, starting at 1. Any later
change to the dock or toolbar structure bumps it; a mismatch makes
``restoreState`` return ``False`` and the defaults stay. Qt already
ignores docks it does not know, so the version only protects against
changes in meaning, and nothing forces the bump.

The splitter is gone, so this ADR drops the ``window/splitter`` key's
reader and writer. A stale stored value is ignored. **View → Reset
Layout** also restores the dock's default area and visibility.

D4 — Hidden dock stays hidden
-----------------------------

Selecting a token while the dock is hidden does not re-show it. The
sidebar widget still receives the selection, so showing the dock later
displays the current token.

D5 — Toolbars stay as they are
------------------------------

The card allows ``QToolBar`` "if cheap". It is not cheap. Converting the
two widget rows changes their layout, stylesheets, the edit-mode
enabling logic in ``MainWindow``, and their tests, and a movable toolbar
could be dragged away from the content it controls. Toolbar conversion is
out of scope and would get its own ADR.

Consequences
============

- Users can hide the sidebar to widen the sentence column, float it onto
  a second monitor, and bring it back from the View menu.
- ``SIDEBAR_WIDTH`` becomes the dock's initial width via
  ``resizeDocks``. A user's dragged width persists by D3.
- ``tests/test_main_window.py`` splitter tests are rewritten around the
  dock: object name, features, initial width, View action toggling,
  hide and restore, float and redock.
- A new help topic section and the ``start-here`` "Details Sidebar" text
  describe the View menu entry. The compiled help is rebuilt.
- The sidebar's stylesheet targets ``#sidebar``. Moving it inside a dock
  must keep that selector valid.
- Depends on ADR 0017. Landing the dock without it would lose the dock
  state every launch.

Alternatives considered
=======================

Keep the splitter and add a hide button
    Reinvents ``toggleViewAction``, gives no floating, and keeps the
    splitter state bookkeeping. Rejected.

Convert the toolbars in the same change
    See D5. Rejected for now.

Open questions
==============

1. Should selecting a token re-show a hidden dock (D4), or stay quiet?
2. Allow only left and right dock areas, or also top and bottom?

Related
=======

- :ref:`adr_0017_window_state_persistence`
