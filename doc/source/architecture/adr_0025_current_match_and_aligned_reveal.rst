.. _adr_0025_current_match_and_aligned_reveal:

=====================================================================
ADR 0025: Mark the Current Match and align the view to it
=====================================================================

:Status: Accepted
:Date: 2026-12-03

Context
=======

ADR 0022 made search reveal the first match as the user types. Using it, the
translator reports what works (incremental search, Escape returning to the
sentence they were working on, first-match focus) and two defects:

1. ``n`` and ``Shift+n`` move to the next match, but the match is nearly always
   off screen, especially across a chapter or section boundary, and the
   translator has to hunt for it.
2. Every match is the same bright yellow, so with several matches in view the
   translator cannot tell which one is current.

How it works today (read from ``oeapp/ui/search_controller.py``,
``oeapp/ui/main_window.py``, ``oeapp/ui/sentence_card.py``,
``oeapp/ui/highlight_layers.py``, ``oeapp/ui/highlighting.py``,
``oeapp/ui/notes_panel.py`` and ``oeapp/ui/mixins.py``):

- ``SearchController._show_result`` navigates to the result's sentence and
  schedules ``_scroll_to_sentence_later`` (ADR 0022 D4), which ends in
  ``MainWindow.ensure_visible(card)``. That method reasons about the *card*
  only. ADR 0022 lists "scrolling to the matched token inside a card" as a
  non-goal.
- A match can be in three places on a card, painted by three different paths:

  - Old English text: ``HighlightLayers`` (the Search Layer) paints
    ``QTextEdit.ExtraSelection`` runs per token. One ``SearchResult`` per token.
  - Modern English text: ``SearchHighlighter.highlight_text`` paints
    ``ExtraSelection`` runs on ``translation_edit``. One ``SearchResult`` per
    sentence, with ``match_count`` greater than one when it holds several
    occurrences. The box is **read-only whenever a query is present**
    (``SentenceCard.highlight_search``), so no typing, Typed Run or undo step
    can happen in it while a Current Match shows.
  - Notes: ``NotesPanel.highlight_search`` rewrites each note's HTML with an
    inline ``<span style="background-color: yellow; color: black;">`` in a
    ``QLabel`` (``ClickableNoteLabel``). There is no layer or palette. The
    panel is always shown; it has no collapse.

- Matches are yellow (``SEARCH_COLOR = QColor(255, 255, 0)``, the same in both
  themes). In a dark theme the text is already set to the palette's Base colour
  (``highlight_layers.py`` ``_selection`` and ``highlight_text``), so it is dark
  on yellow today. That colour is palette-derived, not fixed. Notes hard-code
  black.
- ``QTextEdit.ExtraSelection`` honours a background, a foreground, an
  underline (solid or wavy) and a text outline. It **ignores bold and italic**
  (measured: the rendered pixels are identical with and without
  ``setFontWeight(Bold)``). HTML in a note supports ``<b>`` and ``<u>``.
- ``_update_search_ui`` writes ``current_match_index + 1`` over
  ``search_total_matches``. The numerator counts results (the stops ``n``
  visits) and the denominator counts occurrences, so they disagree whenever a
  result covers more than one occurrence.
- ``next_match`` and ``prev_match`` wrap with ``% len(results)`` and give no
  sign that they wrapped.
- ``reapply_search`` on ``SentenceCard`` repaints one card's search highlights
  after edit mode ends. It reads the search box directly and knows nothing
  about which result is current. ADR 0004 disables the search box in edit mode
  and clears the search when edit mode starts.

Root cause of the off-screen match
----------------------------------

The reporter's observation is that the card is not scrolled into view,
especially across a chapter or section boundary. The code explains how that can
happen: ``load_section`` has built the cards but Qt has not finished laying them
out, so each card briefly has an interim size and position. ADR 0022 D4's retry
waits only while the scrollbar maximum is 0; once the maximum is non-zero
``ensure_visible`` runs once against the interim geometry and nothing scrolls
again after layout moves the card.

This is a **hypothesis**, now backed by a repeatable reproduction (below) but
not yet by a trace of the exact Qt event that moves the card. Evidence:

- **Real project, repeatable.** On a copy of the reporter's database (project
  "The Institutes of Polity (2)", 230 sentences, search ``scylan``, OE Text scope,
  dark theme, 1280x720), pressing ``n`` lands off screen at the sections the
  reporter named. 1.5 s after the press: in "Be eorlum" the match is **above**
  the viewport (scrollbar 3238 of a maximum 3238, content 3844 px, card at
  y = 1457; the section is short, so the scrollbar is clamped at its maximum and
  never reaches the card); in "Be sacerdum" it is **below** (scrollbar 3107 of
  17519, card at y = 13842; the value carried over from the previous section and
  was never moved to the card). A press inside one section usually ends in view.
  At 0 ms after the press the new card is at an interim y = 0 with height 480 and
  the content height still belongs to the previous section.
- **Synthetic, deterministic.** Three chapters of 40, 8 and 40 sentences (a note
  on each, Modern English search ``king``, 88 results) fail all four crossings
  tried: 39 to 40 (short section after a long one), 47 to 48, the wrap from the
  last result to the first, and 41 to 42. Each ends ABOVE the viewport, with the
  scrollbar either clamped at its maximum or left at the previous section's value.
  The reproduction test keeps this shape (section sizes 40, 8, 40).
- Earlier probes with two 400-sentence sections were intermittent, which is why
  this ADR first called the cause a hypothesis. The pattern that matters is a
  freshly loaded section: a short section after a long one, or any load where the
  scrollbar is stale.

The common failure is a one-shot scroll against geometry that is not final: the
scrollbar maximum is already non-zero (or stale from the previous section), so
ADR 0022 D4's retry does not run, and nothing scrolls again once layout settles.

Two other candidates are not excluded and are covered by the same
verify-and-correct step: a focus change right after the scroll
(``setFocus`` on a token or the translation box) scrolling the area itself, and
the Modern English box scrolling internally (below).

The Modern English box (``translation_edit``) has a maximum height of 100 px and
scrolls its own text, so a match on a hidden line has a ``cursorRect`` outside
that box's viewport. Scrolling the main column cannot reveal it. D2 handles this.

The audience matters (project memory: students on small macOS screens, checked
at about 1280x720). Windows are short, so a card that does not fit is common.

Decision
========

D1 — The Current Match
----------------------

``CONTEXT.md`` defines **Current Match**: the one match ``n`` and ``Shift+n``
step from and the one the counter names. It is the result at
``current_match_index`` (the existing name is kept), including right after
typing, when it is match 1. It is painted differently from the other matches
in the Search Layer:

- Other matches stay yellow (``SEARCH_COLOR``).
- The Current Match is **orange** (``CURRENT_SEARCH_COLOR``, about ``#FF9632``)
  **with a solid underline**.
- The Current Match's text is a fixed near-black (``SEARCH_TEXT_COLOR``,
  ``#111111``) in both themes, not the palette's Base colour, so its contrast
  does not depend on the theme. Orange with that colour is about 9:1, above WCAG
  AA (4.5:1). Ordinary matches keep their present foreground: the palette's Base
  colour in a dark theme and the default text colour in a light one, both dark on
  yellow (about 19:1 against black). Changing them would also change
  ``FullTranslationWindow``, which shares ``SearchHighlighter`` (see Non-goals),
  for no visible gain.
- Colour is not the only signal. The underline marks the Current Match without
  colour vision. Bold is **not** used: ``ExtraSelection`` ignores it. A wavy
  underline is not used because it reads as "misspelt" and Old English words
  often look misspelt to the editor.

A painted outline box is not used: it would need a custom overlay that follows
scrolling and re-layout.

The same cue is used in all three places: ``ExtraSelection`` with
``setBackground`` and ``setFontUnderline(True)`` for the text boxes, and
``<u>`` plus the orange background in the note HTML.

``HighlightStyle`` is extended so a style can carry a foreground colour and an
underline. ``CURRENT_SEARCH_COLOR`` and a ``CURRENT_SEARCH_STYLE`` sit beside
``SEARCH_COLOR`` and ``SEARCH_STYLE``.

Where the "first occurrence" and the note come from
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

A Modern English result is one stop for the whole sentence, so its **first
occurrence** is the Current Match and the rest stay yellow. A note result is one
stop **per matching note** (``Project._sentence_search_matches`` emits one
``note_text`` result per note), and carries no note identity. ``SearchResult`` is
**not** changed and ``Project.search_matches`` stays as it is. The controller
derives the note's **ordinal**: the number of earlier results in
``search_results`` with the same ``sentence_id`` and kind ``note_text``. The
ordinal-th note whose ``note_text_md`` contains the pattern (the criterion
``Project`` uses) is the Current Match's note, and its first occurrence is the
Current Match. Without this, ``n`` over two matching notes in one sentence would
advance the counter and leave the mark where it was.

The paint pass records where the match is. ``SearchHighlighter`` finds the first
Modern English occurrence, and ``NotesPanel`` exposes the matching labels, so the
scroll target and the mark come from the same record: one source of truth for
"where is the match". The mark is recomputed on every paint; no widget reference
is kept, because ``NotesPanel.update_notes`` deletes and rebuilds the labels.

``SearchHighlighter`` is shared with ``FullTranslationWindow``. Those changes
default to today's behaviour, so that window's highlights do not change
(see Non-goals).

One owner of the Current Match
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

``SearchController`` owns the Current Match. Every path that paints search
highlights (``_apply_visible_highlights``, ``_show_result``,
``SentenceCard.reapply_search``) asks it which result is current and passes
that to ``highlight_search``, so no path repaints without it. Only the current
result's card gets a Current Match; every other loaded card is repainted with
none. With no results (``current_match_index == -1``) no Current Match is
painted. In edit mode the layer composes nothing and the search box is
disabled, so there is nothing to mark.

"Focus" in ``focus_current_match`` and ``focus_first_match`` means keyboard
focus; it is unrelated to the Current Match mark.

D2 — Align the view to the match, once layout has settled
---------------------------------------------------------

A new collaborator, ``MatchScroller`` (``oeapp/ui/match_scroller.py``), owned by
``SearchController``, scrolls to a search match. It uses a second collaborator,
``MatchLocator`` (``oeapp/ui/match_locator.py``), to find the match rectangle
inside a card. They are classes, not ``MainWindow`` methods, so ``MainWindow``
does not grow and each has one job. ``ensure_visible`` is **not** changed: undo,
section changes and the other callers keep today's behaviour. The constants are
``SETTLE_POLL_MS`` (10), ``SETTLE_STABLE_READS`` (2), ``MAX_POLLS`` (20),
``VERIFY_DELAY_MS`` (30) and ``MAX_CORRECTIONS`` (3); ``SearchController.SCROLL_RETRY_MS`` and
``SCROLL_RETRIES`` stay for the cancel and empty-box path.

Settling (this is the fix for the root cause above). ADR 0022 D4's "wait while
the maximum is 0" is replaced for the search path by "wait until the layout is
stable". A single-shot timer re-reads, every ``SETTLE_POLL_MS``, the content
widget's height, the target card's top and height, the scrollbar maximum
(``bar_max``) and the viewport height. A read whose scrollbar maximum is not the
content height minus the viewport height has a stale range and never counts as
settled. When a consistent geometry is unchanged for ``SETTLE_STABLE_READS``
(2) consecutive reads, it aligns. After ``MAX_POLLS`` reads it aligns anyway
with whatever geometry it has. It looks the card up by
sentence id on every read, as D4 does, because ``load_section`` removes cards
with ``deleteLater``. A new scroll request replaces any pending one, so
pressing ``n`` quickly twice ends on the second match, and a stale retry from
the first cannot scroll after it. The match position inside a text box is read
inside this callback, after layout, never before.

Alignment, given the result's card and the field that holds the match:

1. If the card fits in the viewport and is fully visible, do nothing. Stepping
   between matches already on screen moves only the orange.
2. If the card fits but is not fully visible, scroll so the card's top is at
   the top of the viewport with the existing 8 px padding.
3. If the card is taller than the viewport, scroll so the match is at the top
   with the same padding:

   - Old English and Modern English text: the line of the match, from
     ``QTextEdit.cursorRect`` mapped into the scroll area's content
     coordinates. For Modern English text the cursor is first placed at the match
     and ``ensureCursorVisible()`` is called, so the box's own scroll shows the
     line before it is measured.
   - A note: the top of that note's label. A ``QLabel`` has no cursor
     rectangle. For a note label taller than the viewport, the match's line is
     measured with a ``QTextDocument`` (document margin 0, text width the
     label's contents width, the label's font and rich text) and aligned
     directly, with no label-first attempt.

The scroll is an instant jump, not an animation.

The match must be in view
~~~~~~~~~~~~~~~~~~~~~~~~~

An off-screen Current Match confuses the translator, so this is an invariant,
not a best effort: **after a reveal, the match's own rectangle lies inside the
viewport**. The card-level rules above are the normal path; this step checks
the result and corrects it.

After aligning, a later timer tick (``VERIFY_DELAY_MS`` = 30 ms, not the same
callback, so layout can move after the scroll) re-measures the match rectangle
in content coordinates and compares it with the viewport (the scrollbar value
and the viewport height). The reveal ends when the match is inside the viewport
and the layout has not changed since the previous read; the verify pass repeats
until then, or until ``MAX_POLLS`` passes. If the match is not inside, it
corrects and re-measures on the next tick, in this order, at most
``MAX_CORRECTIONS`` times (3):

1. Align the match's own rectangle to the top with the padding. The rectangle
   comes from ``MatchLocator``: the line from ``cursorRect`` for Old English and
   Modern English text; the label's rectangle for a note; and, only for a note
   label taller than the viewport (the one case where the label is not the
   match), the match's line measured from a ``QTextDocument`` built with the
   label's font, rich text and width.
2. Re-measure and repeat step 1, so a field that grew or a window that resized
   after the first scroll is corrected.
3. If it is still not inside after the last correction (for example a viewport
   shorter than one line plus padding), scroll so the match rectangle's top is
   at the viewport's top edge and show "Match could not be fully shown" in the
   status bar for 2 seconds, so the translator knows it is a limit and not a
   fault.

If the locator finds no match in the card (a result gone stale after an edit),
no Current Match is painted and the scroller aligns the card by rules 1 and 2.

Every path that can leave the match out of view is covered by this check: the
settle timeout (``MAX_POLLS`` reached before the layout was stable), a
card taller than the viewport, a long note, a match in a field that grew after
the first scroll, and a window resized during the reveal. A test asserts the
invariant for each.

Which reveals use it
~~~~~~~~~~~~~~~~~~~~

Typing (ADR 0022's reveal), Enter, Ctrl+G, ``n`` and ``Shift+n`` all go through
``_show_result``, so all four use D2. ADR 0022 D5 (a re-scroll on every pause is
accepted) is unchanged; with rule 1 it is a no-op while the match is in view.

**Leaving the search (Escape, Clear, the empty box)** also goes through the
scroller, via ``MatchScroller.reveal_sentence``, which settles, aligns and
verifies the card with no match to locate. The one-shot
``_scroll_to_sentence_later`` that ADR 0022 D4 and D6 used here (since removed) scrolled before
the reloaded section had been laid out, so the translator landed at the top of
the section. The sentence to return to is **the first card fully in view when
the search started**, not the focused or selected card: when the translator only
scrolls, the selected card is the section's first card, which is not where they
were. If no card fits in the view, the first partly visible one is used.

D3 — The counter counts stops
-----------------------------

``_update_search_ui`` shows ``current_match_index + 1`` over ``len(results)``,
not over ``search_total_matches``, and both of its callers
(``perform_search`` and ``focus_current_match``) use the same call. ``6 / 6``
is the last stop ``n`` reaches. The occurrence total stays available as
``search_total_matches`` and may go in a tooltip later. The tests in
``tests/test_search.py`` that assert a ``"1 / N"`` string built from
occurrences are updated; the plan lists them.

D4 — Wrapping is announced
--------------------------

When ``next_match`` wraps from the last result to the first, or ``prev_match``
from the first to the last, ``MainWindow.statusBar().showMessage`` shows
"Wrapped to first match" or "Wrapped to last match" for 2 seconds. Wrap is
detected in ``next_match`` and ``prev_match``, before the modulo hides it, and
the message is shown only after the result was shown successfully. With exactly
one result, ``n`` does nothing visible and shows no message. A result whose card
cannot be found leaves the view where it is and shows no message.

D5 — A reload keeps the Current Match
-------------------------------------

ADR 0022 says every reload path (section load, structure change, undo and
redo through ``UndoPresenter.show_step``) goes through ``perform_search``,
which resets ``current_match_index`` to 0. With a visible Current Match that
would move the orange and the counter to match 1 while the view stays
elsewhere. Instead ``perform_search`` remembers the Current Match's identity
(sentence id, match kind, token id) before it rebuilds the results and, after,
selects the same result if it still exists, provided the pattern, scope and
project are unchanged since the previous search. If it no longer does (the edit
removed it), it selects the nearest remaining result at or after the old
position. "Nearest" means the result now at the old index (the next one in
project order) or, when the old index is past the end, the last result. Typing a
new query or changing the scope still starts at match 1. Reload paths still do
not scroll or move focus (ADR 0022). The identity is computed by a controller
helper; ``SearchResult`` itself is not changed. ``ProjectWorkspace.load()`` passes
``project_id`` to ``perform_search``, so the project is part of the kept key
and the Current Match is not carried across a project switch.

D6 — Help, tests and changelog
------------------------------

- ``oeapp/help/topics/search-guide.md`` describes the orange underlined
  Current Match, that ``n`` brings the match's sentence to the top of the
  window when it is not already in view, and the wrap message. ``make
  help-assets`` regenerates the QtHelp files, and
  ``scripts/build_macos_helpbook.py`` rebuilds the macOS help book.
- A bullet goes in ``doc/source/changelog.rst``, and says the counter now counts
  results, not occurrences.
- The gating failing tests are **deterministic scroller tests**: a card whose
  geometry changes between polls (interim height, then final), driven through
  ``MatchScroller``, asserting that the match rectangle ends inside the viewport
  rectangle. They fail before the settle rule and verification exist and pass
  after. An end-to-end test over the repeatable fixture (chapters of 40, 8 and
  40 sentences, ``n`` across each boundary and the wrap, at 1280x720) also
  fails on the old code and passes after the fix.
  Other tests cover: the alignment rules (fits and visible,
  fits and not visible, taller than the viewport, in a note); the **in-view
  invariant** for each case the check lists (settle timeout, a card taller than
  the viewport, a note label taller than the viewport, a field that grows after
  the first scroll, a resize during the reveal, a viewport shorter than a line);
  the Current Match colours and underline in a light and a dark theme; the
  counter denominator; the wrap message; a reload that keeps the Current Match;
  and that ``FullTranslationWindow`` highlights are unchanged. Scroll tests wait
  out the retry window with ``qtbot.wait`` and assert rectangles, not pixel
  values, because font metrics vary.
- Theme in tests. The suite's autouse ``QSettings`` fixture isolates the
  settings store, so ``QSettings().setValue("theme/name", ...)`` is safe. Two
  theme sources exist and can disagree:
  ``SearchHighlighter.highlight_text`` reads ``theme/name`` (and treats an
  unset value as ``"dark"``), while the Search Layer reads the palette through
  ``ThemeMixin.is_dark_theme``. Tests set both: the ``QSettings`` value and
  ``monkeypatch.setattr(ThemeMixin, "is_dark_theme", ...)`` as
  ``tests/test_highlight_layers.py`` already does. Because D1 uses the same
  fixed colours and a fixed text colour in both themes, the assertion is that the
  format is identical in dark and light.

Non-goals
=========

- The Full Translation window. It has its own ``highlight_search`` and
  navigation and no test covering them. It is tracked on a Trello card.
- One stop per occurrence inside a Modern English field or a note.
- A painted outline, a pulse or an animated scroll.
- Any change to ``SearchResult``, ``Project.search_matches``, the search scopes
  or ``ensure_visible``.

Consequences
============

Good:

- The match is on screen after ``n``, including across sections, which is what
  was reported.
- The Current Match is findable among many yellow ones, in both themes and
  without colour vision.
- The counter, the wrap message and ``n`` agree.
- Search-only code: undo and section loading behave as before; Escape and Clear
  return to the sentence that was in view.
- Undo or redo while searching no longer moves the Current Match to match 1.

Costs and risks:

- ``ensure_visible`` and the new method are two scroll routines that must stay
  in step on padding (8 px). The settle rule exists only on the search path.
- Waiting for layout to be stable delays the scroll by a few event-loop turns
  after a section load; in the measurement above layout was stable within about
  5 ms.
- A note label taller than the viewport needs a ``QTextDocument`` that mimics
  the label's layout. It is the one place where we duplicate Qt's layout, kept to
  that rare case and checked by the in-view invariant.
- The three paint paths (layer, plain ``ExtraSelection``, note HTML) each need
  the Current Match added, and the first-occurrence record adds a return value
  to a helper shared with ``FullTranslationWindow``.
- A bright search colour on a dark theme is louder than the dimmed
  part-of-speech colours. This is intended, but may glare for some users; a
  muted dark palette is the fallback.
- The counter denominator changes for Modern English and note results, so the
  number a translator saw before changes.
- Reverses ADR 0022's non-goal: the view now looks inside a card.

Alternatives considered
=======================

Change ``ensure_visible`` for every caller
   One routine, consistent top-alignment. Rejected: it moves the view in undo,
   section changes and focus, which nobody asked for.

Extend ``ensure_visible`` with an optional anchor
   Rejected for the same reason: every caller then shares the new rule.

Always top-align, even when the match is visible
   Predictable position, but the page moves on every ``n`` through close
   matches. Rejected in favour of scrolling only when needed.

Bold text for the Current Match
   Rejected: ``ExtraSelection`` ignores it.

Orange fill only, or a wavy underline
   Fill only fails for a red-green deficiency; wavy reads as a spelling error.

Outline box around the Current Match
   Best-looking, but needs a custom-painted overlay. Deferred; it can be added
   over D1 without redoing it.

Theme-specific muted colours in dark themes
   Easier on the eyes, but muted search colours sit close to the dimmed
   part-of-speech colours and each pair needs its own contrast check. Kept as
   the fallback.

Add ``note_id`` and an offset to ``SearchResult``
   Exact, but it gives the model knowledge of rendered text positions that only
   hold if the UI text matches the model text. Rejected for the paint-pass
   record.

One stop per occurrence in a field
   The counter would match every visible word. Rejected for now: it reworks
   ``ProjectSearchMatches`` and its tests.

Animated scroll
   Adds a timer to the settle logic and a moving target when ``n`` repeats.

Raise ``SCROLL_RETRIES`` only
   Does not address the cause: the retry condition is wrong (it waits for a
   maximum of 0), not too short.

Related
=======

- :ref:`adr_0022_reveal_first_search_match` (the reveal, D4 settle-and-retry
  scroll, D5 re-scroll on pause, D6 return to origin; this ADR replaces D4's
  settle condition on the search path and reverses its non-goal about looking
  inside a card).
- :ref:`adr_0004_highlight_layers` (the Search Layer; search disabled in edit
  mode).
- Trello card "Full Translation window: search Current Match highlight +
  scroll to match".
