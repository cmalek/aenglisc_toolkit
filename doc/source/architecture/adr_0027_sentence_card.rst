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
header shows **Save OE** and **Cancel Edit** in place of Edit OE and Add
Note; the pill, Highlight ▾ and ⋯ stay, as today. Header actions that take
focus away from the Modern English box do not end a Typed Run except where
the Typed Run rules already say so; the first click that selects a card and
places the caret does not end one.

D5 — The ⋯ menu
---------------

In order: Add Sentence ▸ (Before, After); Merge with next; Token table (a
checkable action; the card shows a small "table open" mark while it is
on, because the toggle button is no longer visible); a divider; Delete (danger
color, last). Enabled and hidden states follow the current button logic and
any confirmation Delete has today is kept.

D6 — Keyboard reachability
--------------------------

Every card action is also a menu-bar command acting on the current
selection, in a new **Sentence** menu, with enabled states mirroring the
header. New shortcuts (proposed; the plan confirms they do not collide):

==========================  ==========================
Edit Old English            ⌘E (File > DOCX Export moves to ⌘⇧E)
Save OE / Cancel Edit       ⌘↩ / Esc (routed through the existing global Esc handler)
Add Note                    ⌘⇧N
Add Sentence After / Before ⌘⇧A / ⌘⌥A
Merge with Next             ⌘⇧M
Toggle Token Table          ⌘T
Mark as…                    opens the pill menu, ⌘⇧P
==========================  ==========================

Cancel Edit's Esc is routed through the global Escape handler.

Tab order walks the selected card's header left to right. A plan task
verifies on macOS which controls Tab actually reaches today, since that
depends on the system keyboard-navigation setting.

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
23 px; verse DOE's natural 27 px). The full translation window uses 29 px
because the brief specifies it for the two-column reading layout; the
difference is intentional.

D10 — Structure of the code
---------------------------

``sentence_card.py`` (1285 lines) is not grown. The plan extracts a
``SentenceCardHeader`` widget (reference label, pill, action buttons), the
``SentenceSelection`` state, and the ⋯ and Mark-as menu builders as
collaborators, each with methods of at most 60 lines.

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

Related
=======

- :ref:`adr_0014_heading_sentences`, :ref:`adr_0004_highlight_layers`.
- :ref:`adr_0026_visual_system`, :ref:`adr_0028_inline_highlighting`.
