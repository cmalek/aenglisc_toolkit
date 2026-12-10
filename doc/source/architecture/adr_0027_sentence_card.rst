.. _adr_0027_sentence_card:

=====================================================================
ADR 0027: Sentence card: quiet header, actions on the selected card
=====================================================================

:Status: Accepted
:Date: 2026-12-06

Context
=======

``SentenceCard`` shows every control on every card: Add Sentence, Mark as…,
Merge with next, Delete, Add Note, Edit OE, Highlighting, Show Token Table,
plus Save OE and Cancel Edit while editing. With many sentences on screen
that is the clutter the redesign targets. A verse Sentence already is a
stanza span (``Sentence.is_verse``, ``verse_line_start`` /
``verse_line_end``) and verse cards already differ from prose cards, so verse
is a styling and labeling question, not a structural one.

Facts that shape the design:

- There is no real "selected card" today. ``SentenceCard.unfocus()`` has no
  callers and ``focus()`` is called only from the full translation window.
  The only selection is ``ProjectWorkspace.selected_sentence_card``
  (``set_selected_sentence_card`` / ``clear_selected_sentence_card``), set
  when a token or idiom is selected and cleared when it is deselected.
- Mark as… is not a status. ``_build_paragraph_menu`` and
  ``_build_heading_actions`` build Paragraph, Section and Chapter start
  actions, their "Not …" inverses and the heading roles
  (:ref:`adr_0014_heading_sentences`). Their visibility is gated by
  ``_update_paragraph_button_state``. One sentence can be a chapter start,
  a section start and a paragraph start at once, and ``heading_role`` is
  orthogonal.
- Save OE and Cancel Edit exist only in edit mode and stay visible while the
  card is edited (``sentence_card_controller.py``). They have no keyboard
  shortcut today; Edit OE, Add Note, Merge, Add Sentence and Delete have none
  either. Add Note is enabled only when a Shift-click token range exists.
- The Sentence model has no status field, so the mockups' pills have no data.
- Header controls today are plain buttons on every card, reachable by Tab.
- Typed Run rules (CONTEXT.md) say which actions end a run: Add Note, Edit OE,
  Add Sentence, Merge, Delete and Mark as end it (``test_sentence_actions_end_run``
  pins Merge and Delete); Highlight, the token table and menus with
  no choice keep it.

Decision
========

D1 — Header
-----------

Each card header holds the reference label (``5 · ¶3 S5``; for verse
``1 · Lines 1–5``), then the **structure pill**, then the actions.

D2 — The structure pill is the Mark-as menu
-------------------------------------------

The pill opens the existing Mark-as menu with all its items. Its gating
follows the current rules: the pill exists only when the menu would be
non-empty. The label shows one role by precedence: a heading role if set
(Chapter, Section or Subsection heading), else Chapter start, then Section
start, then Paragraph start. A sentence with none of these shows "Mark as ▾"
on the selected card and no pill on an unselected card. The menu lists every
applicable action, not just the shown role. There is no status pill and no
schema change.

D3 — Selection model
--------------------

A workspace-owned ``SentenceSelection`` replaces both the dead
``focus``/``unfocus`` pair and the token-tied ``selected_sentence_card`` as the
meaning of "selected". It is set by any click or focus-in within a card
(header, Old English, Modern English, notes) and by token or idiom
selection. It clears when another card is selected or on Esc in the card
list; it does **not** clear when focus moves to a popup menu or a dialog the
card opened, or to the details dock. A card in Old English edit mode is
pinned: it counts as selected and keeps its header until Save OE or Cancel
Edit, even if the user clicks elsewhere. Token deselection no longer
deselects the card.

D4 — Actions of the selected card
---------------------------------

The selected card shows, in order: Highlight ▾
(:ref:`adr_0028_inline_highlighting`), Edit OE (pen), Add Note, and the ⋯
menu, plus the pill. Add Note is disabled with a tooltip ("Shift-click a
token range first") until a range is selected. During Old English editing the
header shows **Save** and **Cancel** (the Save OE and Cancel Edit actions) in place of Edit OE and Add
Note; the pill, Highlight ▾ and ⋯ stay, as today. Header actions that take
focus away from the Modern English box do not end a Typed Run except where
the Typed Run rules already say so; the first click that selects a card and
places the caret does not end one.

D5 — The ⋯ menu
---------------

In order: Add Sentence ▸ (Before, After); Merge with next; Token table (a
checkable action; the card shows a small "table open" mark while it is
on, because the toggle button is no longer visible); a divider; Delete (last;
danger color was planned and is not met, see Implementation notes). Enabled and hidden states follow the current button logic and
any confirmation Delete has today is kept.

D6 — Keyboard reachability
--------------------------

Every card action is also a menu-bar command acting on the current
selection, in a new **Sentence** menu, with enabled states mirroring the
header. New shortcuts (proposed; the plan confirms they do not collide):

- Edit Old English: ⌘E (File > DOCX Export moves to ⌘⇧E).
- Save OE / Cancel Edit: ⌘↩ / Esc (routed through the existing global Esc
  handler).
- Add Note: ⌘⇧N.
- Add Sentence After / Before: ⌘⇧A / ⌘⌥A.
- Merge with Next: ⌘⇧M.
- Toggle Token Table: ⌘T.
- Mark as…: opens the pill menu, ⌘⇧P.

Cancel Edit's Esc is routed through the global Escape handler.

Tab order walks the selected card's header left to right. Which controls
Tab reaches natively on macOS depends on the system keyboard-navigation
setting; see the verification paragraph below.

Verified on macOS: Qt's Fusion style gives ``QPushButton`` the default focus
policy ``StrongFocus`` (``11``, Tab and click), so header buttons keep the
default and are not forced. The System Settings "Keyboard navigation" toggle
was not exercised in this session; it governs only native-style controls and
must be confirmed by hand on a Mac before release.

D7 — Modern English and notes
-----------------------------

Modern English is plain text on an unselected card and sits in an inset
editable box on the selected card. A first click on an unselected card's
Modern English selects the card and places the caret in one gesture. Notes
become footnotes under the card with superscript markers in the Old English
text. Add Note and everything ``NotesPanel`` does today (edit, delete,
highlight the tokens a note covers) remain.

D8 — Idiom highlight mode removed
---------------------------------

The Idiom entry is removed from the highlight modes, along with
``IdiomHighlighterCommand``. Idiom data, idiom creation, idiom annotation and
the selected-idiom span stay.

D9 — Verse and typography
-------------------------

Verse cards use the same header. The verse card background is a theme color
(replacing the baked color in ``_apply_verse_background_style``). Old English
line height follows :ref:`adr_0026_visual_system` D5 (prose fixed 30 px at
23 px; verse fixed 27 px at 21 px; the first draft said "natural 27 px", which
was a measurement error, see Implementation notes). The full translation window uses 29 px
because the brief specifies it for the two-column reading layout; the
difference is intentional.

D10 — Structure of the code
---------------------------

``sentence_card.py`` (1254 lines at the base of this work) is not grown by
it; its length after later work is whatever ``wc -l`` reports, so no
after-count is kept here. The plan extracts a
``SentenceCardHeader`` widget (reference label, pill, action buttons), the
``SentenceSelection`` state, and the ⋯ and Mark-as menu builders as
collaborators, each with methods of at most 60 lines.

Implementation notes
====================

Written after the plan was carried out. Where the build departs from the
Decision above, the departure is stated here; the Decision text is left as it
was agreed, with pointers.

Shortcuts and menus
-------------------

- Edit Old English is ``Ctrl+E`` (⌘E on macOS). DOCX Export moved to
  ``Ctrl+Shift+E`` (⌘⇧E). ``SENTENCE_SHORTCUTS`` in
  ``oeapp/ui/sentence_actions.py`` is the single table; the Sentence menu
  (``oeapp/ui/sentence_menu.py``) lists Edit Old English, Save OE, Cancel
  Edit, Add Note, Add Sentence After, Add Sentence Before, Merge with Next,
  Toggle Token Table, Mark as…, Delete Sentence, in that order.
- Cancel Edit and Delete have no shortcut of their own. Delete is unbound on
  purpose; Cancel Edit is reached through Esc.
- Escape stays owned by ``GlobalShortcuts``. ``MainWindow.on_escape_pressed``
  routes it: search handling comes first, then Esc cancels an Old English edit
  on the selected card, and only when no edit is open does it clear the
  sentence selection.
- Merge with Next and Delete still end a Typed Run (pinned by
  ``test_sentence_actions_end_run``), as do Edit OE, Add Note, Add Sentence
  and Mark as. Highlighting, the token table and menus with no choice keep
  it.

Delete in the ⋯ menu (deviation from D5)
----------------------------------------

D5 asked for Delete in the danger color. That is **not met**. Delete is a
plain, uncolored ``QAction``. The first implementation used a
``QWidgetAction`` hosting a danger-text button, and it passed its own tests.
Measured afterwards, a ``QWidgetAction`` per card crashes PySide 6.12.0 with a
segmentation fault when about 100 cards are built or reloaded
(``tests/test_search.py``): eager build with a lambda connection crashed in 2
of 3 runs, eager build with a direct connection in 3 of 4, and a plain
``QAction`` passed 3 of 3. A shipped crash outweighs a color. Revisiting it
needs a PySide release that no longer crashes with many ``QWidgetAction``
instances, or a way to color one menu item that does not create a widget per
card (for example a single shared menu populated when it is shown, and a
styled item through a ``QProxyStyle``). The regression test
``test_reloading_many_cards_does_not_crash`` is probabilistic and guards the
reload path.

Highlighting
------------

The Idiom highlight mode and ``IdiomHighlighterCommand`` are removed, as D8
says. The remaining modes are None, Part of Speech, Case and Number. The
legacy highlighting combo box is still mounted, without its label, in the
header's ``highlight_slot`` and exposed as ``SentenceCard.highlight_widget``.
It stays there until ADR 0028 (inline highlighting) replaces it. Idioms are
still created with Cmd/Ctrl-click and shown in italics.

Card details
------------

- Reference labels: prose ``5 · ¶3 S5``; verse ``1 · Lines 1–5`` with an en
  dash, and ``1 · Line 3`` when a stanza spans one line.
- The ``Old English:``, ``Modern English Translation:`` and ``Notes:`` field
  labels and the ``Highlighting:`` label are removed. The editors keep their
  placeholder text and carry accessible names (``Old English text``,
  ``Modern English translation``).
- The pill, ⋯ menu, Add Note, Edit and Save/Cancel are in
  ``SentenceCardHeader``; the pill and ⋯ menu are filled by builders in
  ``oeapp/ui/sentence_card_menus.py``. The ⋯ menu lists Add Sentence (Before,
  After), Merge with Next, Token Table and Delete.
- The selected card's Modern English sits in an inset box. Notes render as
  footnotes under the card, each with a superscript marker that matches the
  marker in the Old English text.
- The verse background is painted by the application stylesheet through a
  ``verse`` dynamic property on the card, not by a ``Palette`` read in
  Python code. Flash on add uses the ``flash`` property the same way. Tests
  pin both.

Line height correction
----------------------

ADR 0026 D5 and the first text of D9 above said DOE's natural line pitch at
21 px is 27 px, so verse needed no explicit line height. Measured in the
Task 15 spike, the natural pitch is 26 px at 21 px (and 29 px at 23 px). The
card therefore uses explicit **fixed** line heights: 30 px for prose at 23 px
and 27 px for verse at 21 px, set through ``QTextBlockFormat.setLineHeight``
with ``FixedHeight``. The default 4 px document margin is kept (top and
bottom) so top diacritics are not clipped; the spike's 54/60 px heights were
measured with the margin set to 0, so the real document is 8 px taller than
those figures. The tallest glyph box (þ at 23 px, 24 px) fits both. Applying the format does not add an undo
step or emit ``textChanged``. The full translation window keeps 29 px.

Keyboard navigation on macOS
----------------------------

The Tab-order work is covered in the D6 paragraph above. What remains
unverified is the System Settings "Keyboard navigation" toggle. No agent
exercised it. A person must confirm by hand on a Mac, with the toggle on and
off, which header controls Tab reaches before release.

Consequences
============

- A screen of cards is quiet; paragraph and section structure becomes more
  visible, not less.
- Selection becomes explicit and testable instead of a side effect of token
  selection. ``focus``/``unfocus`` are deleted; the full translation window's
  one ``focus()`` call changes with ADR 0030.
- Keyboard access increases over today, since the actions gain shortcuts.
- ``flash_added`` (an inline style that reads ``theme/name``) becomes a
  dynamic property styled by the application stylesheet. The pill, footnote
  marker and ghost buttons are styled through ``variant`` and ``role``
  properties (string ``"true"`` or a name, never a Python bool).
- Existing tests that assert header-button visibility are rewritten around the
  selection state; about 27 test-side references touch the header buttons.
- Highlighting mode is not persisted, so removing Idiom needs no data
  migration.

Alternatives considered
=======================

- **A plain extra icon beside the pen and note.** Rejected: it crowds the
  header and hides structure on unselected cards.
- **A status field.** Rejected: invented by the mockups, needs a migration,
  and the translator does not want it.

Amendment (2026-12-08): Junicode replaces DOE
=============================================

DOE's GPL licence does not allow the app to bundle and redistribute it, so
the Old English face is now Junicode (SIL Open Font License 1.1, family
"Junicode", ``assets/Junicode-Regular.ttf``, licence in
``assets/licenses/Junicode-OFL.txt``). Junicode was checked against every Old
English character in the translator's corpus (ash, eth, thorn, wynn,
precomposed macron vowels, dotted c and g, combining marks) and covers all of
them. ``DOE.ttf`` and its licence file are removed. The decisions above are
kept as written for the record; wherever they say DOE, read Junicode. The 23/30 prose and 21/27 verse fixed pitches are unchanged: Junicode's ascent plus descent is 29 px at 23 px and 27 px at 21 px, and its tallest diacritic stack is 24 px at 23 px. Its natural verse pitch is 27 px, not DOE's 26 px.

Related
=======

- :ref:`adr_0014_heading_sentences`, :ref:`adr_0004_highlight_layers`.
- :ref:`adr_0026_visual_system`, :ref:`adr_0028_inline_highlighting`.
