.. _adr_0022_reveal_first_search_match:

=====================================================================
ADR 0022: Reveal the first search match as the user types
=====================================================================

:Status: Accepted
:Date: 2026-11-30

Context
=======

Trello card 112 says that when searching, each match should be scrolled into
the viewport. Today a user types a query and sees the highlights and a counter
reading ``1 / N``, but the first match may be off screen, or in another
section, until they press Enter, Ctrl+G or N.

How search works today (read from ``oeapp/ui/search_controller.py``,
``oeapp/ui/main_window.py`` and ``oeapp/ui/project_workspace.py``):

- ``MainWindow.search_input.textChanged`` and
  ``search_scope_combo.currentIndexChanged`` call
  ``SearchController.perform_search``. It runs the project search, stores the
  results, sets ``current_match_index = 0``, highlights the *loaded* cards and
  writes the counter. It does not load a section, scroll or move focus.
- Enter in the search box calls ``focus_first_match``. Ctrl+G does the same.
  N and Shift+N call ``next_match`` and ``prev_match`` through the global
  ``QShortcut`` objects in ``shortcuts.py``. All four end in
  ``_focus_current_match`` and then ``_focus_result``.
- ``_focus_result`` calls ``ProjectWorkspace.navigate_to_sentence`` (which
  loads another section when needed and ends the open Typed Run), re-applies
  the highlights, calls ``MainWindow.ensure_visible(card)`` and then moves
  focus: ``card.focus_token_by_id`` for OE matches, ``card.focus_translation``
  for ModE matches, ``card.setFocus`` otherwise.
- ``perform_search`` has other callers that must stay free of navigation:
  ``ProjectWorkspace.load`` with ``clear_search=False`` (which calls it
  *before* ``current_project_id`` is set and then opens a section itself),
  ``ProjectUI.refresh`` and, through them, the reload after a structure change
  and after undo or redo (``UndoPresenter.show_step``).
- With an empty pattern, ``perform_search`` resets the results and sets
  ``_search_origin = None``. Escape does nothing when the search box is empty
  (``MainWindow.on_escape_pressed`` and ``keyPressEvent`` both test
  ``search_input.text()``), so nothing returns the view to where the user was.
  Today that is harmless because typing never moves the view.

Four consequences follow.

1. After typing, the counter says ``1 / N`` while match 1 is not shown. N then
   increments from index 0 to 1, so the first N press shows match **2**. The
   user's "hit N to find the first occurrence" is this off-by-one in practice.
   Enter, Ctrl+G, or cycling round with Shift+N or N, are the other ways to
   reach match 1.
2. Moving focus from ``perform_search`` is not an option. It runs on every
   keystroke, and focus in a read-only token editor turns the user's next
   ``n`` into the global ``N`` shortcut (``shortcuts.py``). (The ``Key_N``
   branches in ``OldEnglishTextEdit.keyPressEvent`` are nested under a test
   for Left, Right, Return and Enter, so they never run; the shortcut is the
   mechanism.)
3. ``_focus_result`` calls ``ensure_visible`` synchronously, right after
   ``navigate_to_sentence`` has rebuilt every card in the section with
   ``load_section``. ``undo_presenter.py`` already works around this: after
   ``show_section_of`` it scrolls, then comments "The new cards are not laid
   out yet; scroll again once they are" and scrolls again from a zero-delay
   timer. Probing a freshly loaded 40-card section offscreen confirmed it:
   right after ``navigate_to_sentence``, and still one event-loop turn later,
   a card is 8 px high and the vertical scrollbar's maximum is 0, so the
   scroll does nothing. Layout settles later. A single zero-delay turn is not
   enough (D4).
4. Once typing can move the view (this ADR), emptying the box would strand the
   user in the revealed section, and the next query would capture a *wrong*
   origin: ``load_section`` clears the selected card, so
   ``_capture_search_origin`` falls back to the first card of the revealed
   section. D6 addresses this.

ADR 0004 records that the search box is disabled while any card is in edit
mode, and ``edit_mode_started`` clears the search, so a reveal does not run
against unsaved edits.

Decision
========

D1 — Reveal without taking focus
--------------------------------

When the user changes the query or the scope and there is at least one match,
the first match is *revealed*: its section is loaded if it is not the one
shown, its card is re-highlighted and scrolled into view. Focus stays in the
search box. Ctrl+G, N and Shift+N keep their meaning: reveal, then focus.
Enter in the search box changes from "focus match 1" to "focus the current
match" (D8).

After this change the counter's ``1 / N`` is true on screen, and the first N
press shows match 2 of N, as the counter says.

D2 — Split ``_focus_result`` into show and focus
------------------------------------------------

In ``SearchController``:

- ``_show_result(result) -> SentenceCard | None`` does the navigate,
  re-highlight and scroll steps of today's ``_focus_result`` and returns the
  card, or ``None`` when the card cannot be found.
- ``_focus_result(result)`` calls ``_show_result`` and then applies the
  existing focus rules, unchanged.
- ``reveal_current_match()`` is the new public entry point. It shows the result
  at ``current_match_index`` and does nothing when the index is out of range.

``perform_search`` still does not navigate, so ``ProjectWorkspace.load`` and
``ProjectUI.refresh`` are unaffected.

D3 — Trigger, debounce and staleness
------------------------------------

``MainWindow._on_search_text_changed`` and ``_on_search_scope_changed`` call
``perform_search`` as today and then, only when ``search_results`` is not
empty, ``search_controller.schedule_reveal()``.

``schedule_reveal`` restarts a single-shot ``QTimer`` created as
``QTimer(main_window)`` (``SearchController`` is not a ``QObject``, so the
parent must be explicit) with ``REVEAL_DELAY_MS = 200``. Search, highlights and
the counter stay immediate; only the reveal waits, so fast typing does not
rebuild a section on every keystroke. It records the current section id when
scheduled.

Staleness is handled structurally rather than by listing every path that could
leave a timer running:

- ``perform_search`` stops the pending reveal as its first step. Every reload
  path (``load``, ``refresh``, structure change, undo/redo) goes through
  ``perform_search``, so each cancels it; only the two user-driven handlers
  schedule a new one afterwards.
- ``clear_search`` and ``focus_current_match`` (today's ``_focus_current_match``,
  made public) stop it too, so an explicit
  Enter, Ctrl+G or N is never followed by a stale reveal.
- When the timer fires, the callback returns without doing anything if the
  current section id differs from the recorded one (the user changed section
  or chapter in the meantime), if a modal widget is active
  (``QApplication.activeModalWidget()``), if the main window is not the active
  window, if the search box is disabled (it is disabled exactly while a card is in edit
  mode, ADR 0004), if ``project_ui`` does not exist yet, or
  if the current result is out of range. It reads the result from the
  controller's state when it fires, not from values captured earlier.
- ``MainWindow.closeEvent`` stops the timer, next to the backup timer and
  autosave.

D4 — Scroll once layout has settled, by lookup
----------------------------------------------

``_show_result`` schedules the scroll with
``QTimer.singleShot(0, main_window, callback)``. The callback calls
``main_window.project_ui.find_sentence_card(sentence_id)`` and does nothing
when the card is gone. While the scroll area's vertical scrollbar still has
a maximum of 0 (layout has not happened), it re-arms itself every
``SCROLL_RETRY_MS = 10`` ms, at most ``SCROLL_RETRIES = 20`` times. Then it
calls ``MainWindow.ensure_visible``. The bound matters: a short section
legitimately has a maximum of 0, and the call is then a harmless no-op after
at most 200 ms. This differs on purpose from the existing sites, which capture the card object:
``load_section`` removes cards with ``deleteLater``, so a held reference can be
a deleted C++ object by the time the timer fires, and the ``main_window``
context cancels the call if the window is destroyed first.

The lookup must go through ``project_ui``. ``tests/test_runtime_session_freeze.py``
allows only ``SearchController._project_search_matches`` to call
``get_runtime_session`` in ``search_controller.py``.

This changes the N, Shift+N, Enter and Ctrl+G path: the scroll now happens
after the event loop turns, even when the section did not change. No existing test asserts scroll position (the
plan re-checks this). ``ensure_visible``'s algorithm is not changed.

D5 — Re-scroll on every pause is accepted
-----------------------------------------

If the user scrolls away by hand while still typing, the next pause reveals
match 1 again, because the match, not the scroll position, is the anchor.
``ensure_visible`` already does nothing when the card is fully visible, so a
user who leaves match 1 in view is not disturbed.

D6 — Emptying the box returns the view
--------------------------------------

``SearchController`` remembers the section a reveal moved the view into, away
from the search origin's section. When ``perform_search`` receives an empty
pattern and that section is still the one shown (so a section the user chose
by hand afterwards is left alone), it navigates back to ``_search_origin`` (chapter, section, sentence),
scrolls the card into view with the D4 deferral, and does **not** move focus.
It then forgets the revealed section and the origin. Moves made by N,
Shift+N, Enter and Ctrl+G are the user's own navigation and are not undone. ``clear_search`` already restores the
origin and focus, and forgets the revealed section too. Without this, typing a character and
deleting it can leave the user in another section with no way back and a wrong
origin for the next query.

D7 — Help and changelog
-----------------------

The Search Guide's *Navigating Matches* section says that typing shows the
first match, that Enter focuses the current match, and that Ctrl+G focuses the
first. The source is
``oeapp/help/topics/search-guide.md``; ``make help-assets`` generates
``oeapp/help/assets/*.html`` and the QtHelp files from it. The macOS help
book under ``oeapp/help/macos`` is generated by
``scripts/build_macos_helpbook.py`` (covered by
``tests/test_build_macos_helpbook.py``) and copies this page verbatim, so
the shortcut is written "Ctrl+G (Command+G on macOS)". The regenerated
files are part of the change. The page's "another chapter or section"
paragraph and its Exiting Search Mode text are reworded to match. ``keybindings.html`` mentions N and Find and is
checked for consistency. A bullet goes in ``doc/source/changelog.rst``.

D8 — Enter focuses the current match
------------------------------------

``search_input.returnPressed`` is connected to a new public
``SearchController.focus_current_match()``, which does the same as
``_focus_current_match`` today but does nothing when there are no results.
Right after typing the current match is match 1, so the first Enter behaves as
before; after N or Shift+N it focuses where the user is, instead of jumping
back to match 1. Ctrl+G stays on ``focus_first_match``. (My call: the ruling
named Enter only, and the Search Guide describes Ctrl+G as "first result".)

Non-goals
=========

- Scrolling to the matched *token* inside a card. ``ensure_visible`` keeps the
  card's top in view for a card taller than the viewport, as today.
- Debouncing or moving the search itself off the keystroke path.
- Any change to ``Project.search_matches`` or the search scopes.
- Removing the dead ``Key_N`` branches in ``OldEnglishTextEdit``. Noted, left
  alone.

Consequences
============

Good:

- The first match is on screen as soon as the user stops typing, wherever it
  is in the project.
- The counter and the screen agree; N reaches match 2 first.
- Enter/Ctrl+G/N/Shift+N share one show path with the reveal, so the scroll
  behaviour cannot diverge between them.
- Emptying the box puts the user back where they were.

Costs and risks:

- Typing can change the chapter and section combos and end the open Typed Run
  (``navigate_to_sentence`` does this when the section differs). Changing the
  scope and using Find already end the run (ADR 0010), so this is a smaller
  step than it looks, but it is the first time typing does it. It happens only
  after a 200 ms pause and not during edit mode.
- A query whose first match changes section as it narrows reloads sections
  while the user types, one reload per pause.
- A new ``QTimer`` with a lifetime to manage (D3), one more public method and
  one more piece of state (D6).
- **Existing tests:** the ``window`` fixture in ``tests/test_search.py`` runs a
  real event loop, but the counter updates synchronously, so each
  ``waitUntil(counter != "0 / 0")`` is true on its first check, the loop never
  spins and the 200 ms timer never fires there. Those tests therefore pass
  unchanged. Several leave a pending timer at teardown, and
  ``tests/test_typed_run.py`` calls the real ``_on_search_scope_changed``. That
  is why the timer is parented to the main window and stopped in
  ``closeEvent`` (D3). New tests must spin the loop
  (``qtbot.wait(REVEAL_DELAY_MS + margin)``) to exercise a reveal.

Alternatives considered
=======================

``perform_search`` calls ``focus_first_match``
   Rejected. It moves focus out of the search box mid-typing and turns the
   user's next ``n`` into the global next-match shortcut (Context, point 2).

Reveal only matches in the loaded section; cross-section on Enter
   Cheaper: no section reloads while typing, no Typed Run change, and no D6.
   Rejected as the default because the counter would still say ``1 / N`` for a
   match that is not shown whenever match 1 lives elsewhere, which is the
   complaint on the card. It is the documented fallback if reloads while typing
   prove too heavy or disorienting.

No debounce
   Simpler. Rejected because ``load_section`` builds every ``SentenceCard`` in
   a section, and a narrowing query can alternate between sections keystroke by
   keystroke.

Leave the user in the revealed section when the box is emptied
   Simplest for D6. Rejected: no key returns the view (Escape needs text) and
   the next query captures a wrong origin.

Fix only the N path (defer the scroll)
   Does not address the card: nothing would be revealed after typing.

Scroll to the match inside the card
   A different feature. Listed as a non-goal.

Maintainer rulings
==================

1. ``REVEAL_DELAY_MS = 200`` is right (D3).
2. Typing may change the chapter and section combos when the first match is
   elsewhere. This is already what Enter in the search box does today, so the
   cross-section reveal stands and the "loaded section only" fallback is not
   used (D1).
3. When the box is emptied after a reveal, the view returns to where the search
   started (D6).
4. Enter focuses the *current* match (D8).

Related
=======

- Trello card 112.
- :ref:`adr_0004_highlight_layers` (search box disabled in edit mode; search
  highlight layer).
- :ref:`adr_0010_typed_run_undo` (``navigate_to_sentence`` ends the Typed Run).
