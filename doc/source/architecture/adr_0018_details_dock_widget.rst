.. _adr_0018_details_dock_widget:

==========================================================
ADR 0018: Host the token details sidebar in a QDockWidget
==========================================================

:Status: Accepted
:Date: 2026-11-28

Context
=======

``MainWindow.build_main_window`` places the content column and the
``TokenDetailsSidebar`` in a horizontal ``QSplitter`` inside the central
widget. ``setChildrenCollapsible(False)`` was added because a collapsed
pane cannot be restored: the code comment says there is no View-menu
toggle. The sidebar therefore cannot be hidden at all.

:ref:`adr_0017_window_state_persistence` is implemented. Its View menu
(``ViewMenu``, holding **Reset Layout**) exists, and ``WindowStateStore``
saves and restores ``window/geometry`` and ``window/splitter``. Several
pieces of that work are specific to the splitter and change here:
``WindowStateStore.__init__`` takes the splitter, ``restore`` calls
``_scale_splitter_to``, and ``MainWindow.apply_default_layout`` calls
``main_splitter.setSizes``.

Existing tests (``tests/test_main_window.py``) assert on
``main_splitter``, its count, its collapsibility, and its sizes.
``FullTranslationWindow`` has its own separate sidebar, which this ADR
does not touch. It differs on one point: selecting a token there opens its
sidebar. The follow-up card for that window
(https://trello.com/c/kxz3gLoC) decides whether to match this ADR.

The two toolbars (``main_toolbar``, ``navigation_toolbar``) are plain
``QWidget`` rows styled by stylesheet and stacked inside the content
column. They hold a search field, scope combo, and navigation buttons.

Spike results
-------------

A throwaway script ran on the real macOS platform (PySide6 6.12, Cocoa,
one 1728 by 1083 screen). A content widget with a 480 pixel minimum and a
dock holding a 200 pixel widget stood in for the main window.

- ``resizeDocks`` works **before** ``show()``: a 350 pixel request gave a
  350 pixel dock. Called right after ``show()`` and before the event loop
  runs it gave 200, and 350 once events were processed. We call it before
  show.
- With no ``resizeDocks`` the dock opens at its minimum, 200 pixels.
- Restoring dock state saved on a wide window into a narrow one does not
  squeeze the content. A 600 pixel dock saved in a 1700 pixel window came
  back at 395 pixels in a 900 pixel window, with the content column at its
  504 pixel minimum. A 1000 pixel dock came back at 200 and the window grew
  five pixels to fit. Qt protects the central widget's minimum; no custom
  scaling is needed.
- A floating dock saved at the bottom edge of the screen was restored
  fully on screen. Hiding and showing it through ``toggleViewAction`` left
  it where it was. ``setFloating(False)`` re-docked it.
- Resetting by ``removeDockWidget``, ``addDockWidget``, ``setFloating(False)``,
  ``show()`` and ``resizeDocks`` returned a floating, hidden dock to docked,
  visible, 350 pixels.
- A floating dock saved at (300, 324) and a hidden dock both restore
  correctly when ``restoreState`` runs **before** ``show()``, which is
  when ``MainWindow`` restores. The floating dock came back floating at
  the same place.
- A hidden dock stays hidden after ``saveState`` and ``restoreState``.
  ``restoreState`` returns ``False`` for garbage or an empty value and
  leaves the dock as built.
- ``QMainWindow.minimumSizeHint`` changes with the dock: 705 by 40 docked
  and 504 by 40 when the dock is floating or hidden.

On the offscreen test platform a floating dock still reads the docked
minimum (835 px), unlike Cocoa (504 px); see D7.

A second spike (real Cocoa) tried a custom title bar on the dock:

- A custom widget set with ``setTitleBarWidget`` receives enter and leave
  events, so a hover tint, an open-hand cursor and a tooltip work.
- Double-clicking it floats the dock and a second double-click re-docks
  it. A synthesized press, move and release detached it. Our own float
  and close buttons work, the View toggle follows the close button, and
  ``saveState`` and ``restoreState`` still succeed.
- A stylesheet ``:hover`` rule showed no change in the probes. A
  ``paintEvent`` that blends ``palette(window)`` with ``palette(highlight)``
  while hovered does not depend on it. In the test environment
  ``midlight`` equalled ``window``, so a ``midlight`` hover would be
  invisible.
- With a blank title the toggle action's text is empty, so D1 sets it.

Not covered by the spike, and left to a manual check: a monitor that is no
longer attached (the spike had one screen), floating docks when another
application is active, and dark-theme styling of the dock title bar.

Decision
========

D1 — Wrap the sidebar in a QDockWidget
--------------------------------------

``build_sidebar_area`` returns a ``QDockWidget`` with a blank title bar (the sidebar already says "Word details") and
``objectName`` ``token_details_dock``, containing the existing
``TokenDetailsSidebar``. The dock is added to the right dock area with
``addDockWidget``. Features: closable, movable, floatable. Allowed areas:
left and right only. A top or bottom dock would be wider than the content
on a small screen. The content column becomes the central widget directly.
``main_splitter`` and the ``setChildrenCollapsible`` workaround are
removed.

``MainWindow.token_details_sidebar`` keeps pointing at the inner sidebar
widget, so ``render_token``, ``clear_sidebar`` and ``show_empty`` callers
do not change. ``MainWindow.token_details_dock`` is the new attribute for
the dock.

The dock sets ``WA_MacAlwaysShowToolWindow``. Qt treats a floating dock as
a tool window, and on macOS tool windows hide while another application is
active by default. A student who floats the dock and switches to a PDF
would otherwise find it gone.

D2 — View menu toggle
---------------------

``ViewMenu`` gains ``dock.toggleViewAction()``, so Qt keeps the check
state in sync with close, float and redock. It carries the shortcut
**Ctrl+Shift+D**, which no other action uses, so a student on a small
screen can reclaim the width from the keyboard. Hide, float and restore
all work from this menu and from the dock's title bar.

D3 — State persistence
----------------------

Visibility, area, size and floating state persist through
``WindowStateStore`` from :ref:`adr_0017_window_state_persistence`. The
store changes as follows:

- The constructor becomes ``WindowStateStore(window, settings,
  apply_defaults)``. It no longer takes a splitter.
- ``save()`` writes ``window/geometry`` and ``window/state``
  (``window.saveState()``), syncs, and checks the status as before. It
  also removes the stale ``window/splitter`` key written by development
  builds of 0017 (0017 has not been released, so no user has one).
- ``restore()`` applies, in this order: geometry, the screen-fit clamp,
  then ``window/state``. State comes last because the dock changes the
  central widget's width. A missing, wrong-typed or rejected value skips
  only that step, as in 0017.
- ``_scale_splitter_to`` and ``SPLITTER_KEY`` are deleted. The spike shows
  Qt already keeps the central widget at its minimum when it restores a
  dock saved on a wider window.
- ``reset()`` removes the keys, syncs and calls ``apply_defaults``.

There is no layout version. ``saveState`` and ``restoreState`` take one,
but a rule that says "bump it when the structure changes" has nothing that
enforces it. Qt ignores docks it does not know and returns ``False`` for
a state it cannot read, and the dock's ``objectName`` is its identity.
Renaming ``objectName`` is the way to invalidate saved state.

D3a — Default layout and Reset Layout
-------------------------------------

``MainWindow.apply_default_layout`` is rewritten around the dock. It
leaves maximized state, sizes the window with ``ScreenFit`` as in 0017,
and returns the dock to its default: ``removeDockWidget``,
``addDockWidget`` to the right area, ``setFloating(False)``, ``show()``,
then ``resizeDocks([dock], [SIDEBAR_WIDTH])``. This also recovers a dock
that was floating, hidden, or left somewhere unreachable. The spike ran
exactly this sequence from a floating, hidden dock.
**View → Reset Layout** calls it through ``reset()``.

Because the same function builds the first-run layout, Reset Layout and a
first launch always agree.

D4 — Hidden dock stays hidden
-----------------------------

Rendering a token while the dock is hidden does not re-show it. The user
hid it on purpose, and the sidebar widget still receives the render, so
showing the dock later displays the current token. A render happens on
selection and also on a refresh after an annotation save or undo. This differs from the
Full Translation window (see Context). Silence would look broken, so the
first time the sidebar renders while the dock is hidden in a session, the
status bar shows "Word details are hidden. Show them with View > Word
Details." The message appears once per session, not on every render. Other status
bar messages (autosave, backups) can overwrite it within seconds; that
is acceptable for a hint shown only once.

D5 — Toolbars stay as they are
------------------------------

The card allows ``QToolBar`` "if cheap". It is not cheap. Converting the
two widget rows changes their layout, stylesheets, the edit-mode
enabling logic in ``MainWindow``, and their tests, and a movable toolbar
could be dragged away from the content it controls. Toolbar conversion is
out of scope and would get its own ADR.

D6 — Styling
------------

``SIDEBAR_STYLE`` keeps the ``#sidebar`` selector on the inner widget and
its ``palette(base)`` background. The 3 pixel ``palette(highlight)`` left
border is dropped: inside a dock, the dock's own frame and title bar
already separate the sidebar from the content, and the border would sit
against them. The dock title bar uses the application palette and is
checked by hand in both themes.

D7 — Window minimum size
------------------------

``minimumSizeHint`` depends on whether the dock is docked, floating or
hidden (705 by 40 against 504 by 40 in the spike). ``MainWindow`` stops
calling ``setMinimumSize`` unconditionally. It sets a minimum only when
the content's hint is larger than the screen's usable area, using
``ScreenFit.bound_minimum``. Otherwise the window keeps Qt's own minimum,
which follows the dock as the user floats or hides it. ADR 0017's measured
minimum (833 by 202) described the splitter layout. Measured with the dock
on the offscreen platform at implementation: 835 by 202 docked, 629 by
202 with the dock hidden. A floating dock still read 835 by 202 there,
unlike the Cocoa spike (504); the real-desktop value is a manual check.

D8 — Custom title bar that shows the dock can be detached
----------------------------------------------------------

*Added after D1-D7 were accepted; accepted on review.* The native title bar
gives no hint that the dock can be pulled off the window. ``oeapp.ui``
gains ``DockTitleBar``, a ``QWidget`` set as the dock's title bar widget:

- A grip glyph at the left, a float button (detach or reattach) and a
  close button at the right.
- While the mouse is over it the bar is tinted by blending
  ``palette(window)`` with ``palette(highlight)`` in ``paintEvent``, and the
  cursor is an open hand. Both follow the light and dark themes. No
  stylesheet ``:hover`` is used.
- Tooltip on the bar: "Drag to detach, double-click to detach or
  reattach". The float button's tooltip changes between "Detach" and
  "Reattach" as the dock floats.
- Dragging and double-clicking the bar use Qt's own dock handling.
- The bar has no title text: the sidebar already says "Word details".

The dock's ``objectName``, the toggle action and the saved state do not
change. The help topic says the sidebar can be detached and reattached.

Consequences
============

- Users can hide the sidebar to widen the sentence column, float it onto
  a second monitor, and bring it back from the View menu or with
  Ctrl+Shift+D.
- ``SIDEBAR_WIDTH`` becomes the dock's initial width via
  ``resizeDocks``, called before the window is shown. A user's dragged
  width persists by D3.
- Tests that change:

  - ``tests/test_main_window.py``: ``TestSidebarResizing`` is rewritten
    around the dock (object name, features, allowed areas, initial width,
    ``toggleViewAction`` toggling, hide and restore, float and redock,
    ``WA_MacAlwaysShowToolWindow``). ``TestWindowStatePersistence`` drops
    its splitter assertions and adds one for ``window/state``.
  - ``tests/test_window_state_store.py``: the splitter tests become state
    tests. New cases: a saved state is restored; a state saved on a wider
    window leaves the content column at least at its minimum; the stale
    ``window/splitter`` key is removed on save; a floating, hidden dock
    returns to docked and visible through ``reset()``.
  - ``tests/conftest.py``: ``MockMainWindow`` gains
    ``token_details_dock``.
  - ``tests/test_menus.py``: the View menu lists the dock toggle and
    **Reset Layout**, and the toggle action has the shortcut.
  - A new test for the once-per-session hidden-dock message.

- A new help topic section and the ``start-here`` "Details Sidebar" text
  describe the View menu entry and shortcut. The compiled help is rebuilt.
- Manual release checks, to run together with ADR 0017's: float the dock and
  switch to another application (it stays visible); float it on a second
  monitor, quit, unplug the monitor and relaunch (the dock is on screen, or
  **Reset Layout** brings it back); read the dock title bar in the light
  and dark themes; confirm ``resizeDocks`` gives about 350 pixels at
  launch.
- The old ``window/splitter`` value of 0017 development builds is deleted
  on their first save.
- Depends on ADR 0017, which is implemented and merged.

Alternatives considered
=======================

Keep the native title bar and add only a cursor and tooltip
    Cheap, but the bar cannot be highlighted, so nothing shows that it can
    be dragged. Rejected for D8.

Style the native title with ``QDockWidget::title:hover``
    The hover rule did not apply in the spike, and styling the title also
    replaces the native buttons. Rejected.

Keep the splitter and add a hide button
    Reinvents ``toggleViewAction``, gives no floating, and keeps the
    splitter state bookkeeping. Rejected.

Convert the toolbars in the same change
    See D5. Rejected for now.

Keep a ``LAYOUT_VERSION`` for ``saveState``
    Nothing enforces a bump, and Qt already handles unknown docks.
    Renaming ``objectName`` does the job. Rejected.

Re-show the dock when a token is selected
    Matches the Full Translation window, but overrides a deliberate hide.
    Rejected in favour of a one-time hint. The Full Translation card may
    revisit it.

Related
=======

- :ref:`adr_0017_window_state_persistence`
- :ref:`adr_0016_qstandardpaths_app_data`
