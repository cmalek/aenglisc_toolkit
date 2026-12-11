.. _adr_0029_chrome_dock_dialogs:

=====================================================================
ADR 0029: Main window chrome, details dock and dialogs
=====================================================================

:Status: Accepted
:Date: 2026-12-06
:Amended: 2026-12-11 by :ref:`adr_0032_open_dialog_and_breadcrumb_amendments` (breadcrumb hides a lone chapter)

Context
=======

The main window has two toolbar rows: a search field, scope combo, match
counter and Clear button, and a second row with Chapter and Section combos
each flanked by ``<`` and ``>``. Navigation state lives in
``project_workspace.py`` (``chapter_combo``, ``section_combo`` with
``blockSignals``), and the search scope is read as
``search_scope_combo.currentText()`` in six places; the strings "OE Text",
"ModE text", "Notes" and "All" are the de facto contract. Section prev and
next stop at the ends; changing chapter selects its first section. Chapter
stepping is one click today and has no shortcut; there is no Go menu (menus
are File, Edit, View, Project, Tools, Window, Help). During Old English edit
mode ``update_search_ui_state`` disables search, clear and scope.

Search stepping today: Enter in the box focuses the current match, N and
Shift+N step (global shortcuts, search mode only), Ctrl+G steps, Esc clears.
Shift+Enter is not bound.

The details sidebar is already a ``QDockWidget`` with a custom
``DockTitleBar`` (grip, detach/re-attach, close; hover tint painted in
``paintEvent`` because a stylesheet ``:hover`` does not apply on macOS), reopened from
the View menu (:ref:`adr_0018_details_dock_widget`). It renders per-POS fields
through renderers (noun, verb, pronoun, article, preposition, adverb,
conjunction, interjection, number, none), idioms (``_render_idiom``), the
sentence reference label and an empty state, with a compact grammatical
summary in superscript and subscript. It has no chip row and no "Edit
annotation" button; the annotation modal opens on double-click or Enter on a
token. ``FullTranslationSidebar`` is a separate subclass with its own
open/close behavior.

.. note::

   ``FullTranslationSidebar`` was replaced by a details dock built on the
   shared sidebar, as :ref:`ADR 0030 <adr_0030_full_translation_table>`
   records.

The Annotate dialog is today three ``QGroupBox`` sections (Part of Speech,
Annotation Fields, Metadata) at a fixed 500 × 600 size. Grammar fields are
already a ``QFormLayout`` (``pos_form_system.py``). It also has: the 0 to 100
confidence slider, the TODO checkbox, a "Meaning/Sense in this instance" edit,
a Root edit, a root-definition one-line edit, an idiom header with clickable
token buttons, a status summary label, a "Remember Annotation" mode that
disables confidence, TODO, sense and presets, single-letter POS shortcuts and
Ctrl+S (``AnnotationModalShortcuts``), and a preset combo filtered by POS with
an Apply button. "Save as Preset" is disabled until a POS is chosen. Preset
management is also reachable from Tools > "POS Presets…". The root-definition
widget is used by ``annotation_form_state.py``, ``annotation_modal.py``
and about a dozen tests.

The brief collapses the toolbars into one 56 px bar and shows only the search
field and a Full translation button. The app is used by students on small
screens (check at ~1280×720).

Decision
========

D1 — One toolbar
----------------

A 56 px bar holds a breadcrumb (project / chapter ▾ / section ▾), previous
and next arrows, the search field, and a Full translation button. Long
chapter and section titles elide, and the search field has a minimum width,
verified at 1280 px.

D2 — Navigation keeps every jump
--------------------------------

Chapter and Section segments are menu buttons listing the same items the
combos list today. The navigation state machine moves from the two combos to a
small ``SectionNavigator`` object with the same signals, so the rest of the
code and the tests keep one entry point; the combos' tests are rewritten
against it. The arrows step by section and **carry across a chapter
boundary**: next at the last section lands on the next chapter's first
section, previous at the first lands on the previous chapter's last section.
This replaces the stop-at-the-end behavior. A new **Go** menu adds Previous
and Next Section (⌘[ / ⌘]) and Previous and Next Chapter (⌘⇧[ / ⌘⇧]).

D3 — Search keeps scope, counter, clear and stepping
----------------------------------------------------

The search field holds an inline scope chip ("OE Text ▾"), the ``n / m``
counter and a clear control. A ``SearchScope`` enum replaces the strings read
from the combo. Enter focuses the current match, **Shift+Enter** steps to the
previous match (new), and N, Shift+N, Ctrl+G and Esc keep their meaning
(:ref:`adr_0022_reveal_first_search_match`). The new controls join
``update_search_ui_state``'s edit-mode disabling.

D4 — Details dock
-----------------

:ref:`adr_0018_details_dock_widget`'s mechanics are unchanged. ``DockTitleBar`` is restyled to the
brief and adds a "Word details" label; its hover tint stays painted in
``paintEvent``. The body keeps its **per-POS renderers**, so a verb still
shows tense, mood, person and the rest; the label/value layout is a shared
style across renderers, not a noun-shaped fixed list. The brief's word at
32 px uses DOE, with the part of speech as a plain label. The superscript and
subscript summary is removed. The idiom view, the reference label and the
empty state remain. A primary **Edit annotation…** button is added (new; it
opens the same modal as double-click and Enter, with an idiom variant), and a
⋯ menu repeats Remember globally, Remember for project, Propagate annotation
and Force propagate meaning so they do not depend on right-click; the
right-click menu keeps them in the same order. The full translation dock
reuses this widget (:ref:`adr_0030_full_translation_table`).

D5 — Annotate dialog
--------------------

Sections Grammar, Meaning, Review. Grammar is one column in a ``QFormLayout``
(88 px label column, 8 px row gap). Meaning holds Root, Root definition and
Sense in this instance. Review holds the confidence slider and a TODO toggle
bound to the same field, labeled "TODO (needs review)" to match the domain
term. The idiom header, status summary, single-letter POS shortcuts, Ctrl+S
and Remember mode (with its disabled fields) are kept. Presets are one
"Apply preset ▾" menu button listing only the presets for the chosen POS, with
**Manage presets…** as its last item (a second path beside Tools); Save as
preset stays disabled until a POS is chosen. Footer: Clear all (danger text),
Save as preset, Cancel, Apply (primary).

D6 — Root definition is a text area that stays one string
---------------------------------------------------------

A ``QPlainTextEdit`` of about four lines that wraps visually and auto-grows to
a cap, recomputed from the layout's ``documentSizeChanged`` and from
``resizeEvent`` (a width change re-wraps without emitting the signal). ``setTabChangesFocus(True)`` keeps
keyboard navigation working. Return and keypad Enter do not insert a newline
and instead trigger the default Apply (as in the other fields); pasted newlines
collapse to spaces, because the value is shown and exported as one line
elsewhere. ``summary_text()`` and the other readers move from ``.text()`` to
``toPlainText()``.

D7 — Sizing
-----------

No fixed size. The dialog sizes from ``availableGeometry`` through
``screen_fit.py`` and its body scrolls when it does not fit. The brief's
820 px is a ceiling, not a target; today's fixed 500 × 600 also goes.

D8 — Open Project
-----------------

The dialog is restyled, not rebuilt: it keeps the project list model and proxy
(:ref:`adr_0021_project_list_model_and_proxy`), the sortable columns (name, last
modified, created) and the search field. Rows get padding and no grid and the
current row is highlighted with the accent. "New project" stays at the
footer's left and Cancel and Open sit at its right. Because
``project_list_panel.py`` is shared with other dialogs, the restyle is done by
the stylesheet and does not change shared behavior.

D9 — Other dialogs
------------------

Dialogs not on the canvas follow :ref:`adr_0026_visual_system` D8.

Consequences
============

- Two rows of chrome become one, without losing scope, counter, clear,
  stepping or chapter navigation.
- Chapter and section stepping gain shortcuts and the cross-boundary
  behavior; the old stop-at-the-end behavior is gone.
- ``token_details_sidebar.py`` (854 lines, 18 ``setStyleSheet`` calls) is
  restyled, not rewritten, since the renderers stay.
- ``annotation_modal.py`` changes a widget type; every reader of the
  root-definition widget and its tests change.
- Tests that use ``chapter_combo``, ``section_combo`` and
  ``search_scope_combo`` (``test_search.py``, ``test_undo_navigation.py``,
  ``test_highlight_layers.py``) are rewritten.
- The Open Project dialog stays sortable by every column.

Implementation notes
====================

- The Context sentence that ``full_translation_window.py`` reads the
  root-definition widget is wrong. That file's ``build_modern_english_edit`` is
  the Modern English pane. The root-definition widget change touched
  ``annotation_form_state.py``, ``annotation_modal.py``, ``summary_text()`` and
  their tests only.
- The root-definition field (``WrappedLineEdit``) is at least 4 and at most 8
  lines tall (``MAX_LINES``); beyond 8 lines it scrolls.
- ``SectionNavigator`` keeps ``chapter_changed`` and ``section_changed`` and adds
  a ``location_changed`` signal so the breadcrumb refreshes after silent
  navigation.
- The "..." menu in the details dock body, under the word, repeats token-level actions, so it is
  disabled for an idiom, which has no single token.
- The Review "TODO toggle" is the existing ``todo_check`` ``QCheckBox`` styled
  by the stylesheet's indicator images, not a new switch widget.

Alternatives considered
=======================

- **Drop the scope selector.** Rejected: it is current functionality.
- **A fixed 820 px Annotate dialog.** Rejected: does not fit a 720 px display.
- **Keep the combos hidden behind the menu buttons.** Rejected: two sources
  of truth for navigation state.

Amendment (2026-12-08): Junicode replaces DOE
=============================================

DOE's GPL licence does not allow the app to bundle and redistribute it, so
the Old English face is now Junicode (SIL Open Font License 1.1, family
"Junicode", ``assets/Junicode-Regular.ttf``, licence in
``assets/licenses/Junicode-OFL.txt``). Junicode was checked against every Old
English character in the translator's corpus (ash, eth, thorn, wynn,
precomposed macron vowels, dotted c and g, combining marks) and covers all of
them. ``DOE.ttf`` and its licence file are removed. The decisions above are
kept as written for the record; wherever they say DOE, read Junicode.

Amendment (2026-12-08): OE edit-mode guard
==========================================

Disabled controls cannot explain themselves, and Cmd+[ and Cmd+] still reached
the section navigator during an Old English edit, so loading the section
deleted the editing card and lost the edit. Edit mode no longer disables the
search field or the details dock's Edit annotation and ``...`` controls
(``TokenDetailsSidebar.set_actions_locked`` is removed). They stay enabled and
are guarded by ``EditModeGuard`` (``oeapp/ui/edit_mode_guard.py``), whose
``blocked(what)`` is called by the breadcrumb segments and arrows, every Go
menu action and shortcut, Find, focus in the search field and every search it
would run (typing, Enter, previous match, scope change), match navigation
(``n``, ``Shift+N``, Ctrl+G, through ``SearchController``; ``n`` typed in the
editor is ordinary text and unaffected), and the dock's actions. Entering edit mode focuses the editor, so a search box that had focus
cannot keep searching. A block flashes
the editing card's outline (``EditOutlineFlash``, painted from the theme
accent, no style sheet, ADR 0026 D3), shows "Finish editing the sentence
first", and counts. The third consecutive block opens
``EditModeNoticeDialog``, which names Save and Cancel; the count resets when
edit mode ends, when a guarded action succeeds, and after the notice. The
notice opens on the next event-loop turn so closing it does not count as a new
attempt. Double-click and right-click inside the editor are ordinary editing
and give no feedback. Not guarded: File > Open,
project switching and other whole-project loads (guarded since the 2026-12-10
note at the end). ``load_section`` now releases
the edit count of cards it deletes.

Amendment (2026-12-08): full-width header, bottom action row, Highlight pill
=============================================================================

The design shows the header spanning the whole window with the card stack and
the details dock both beneath it. The 56 px ``MainToolbar`` (D1) now lives in
a window-level top ``QToolBar`` (object name ``main_header``, not movable,
not floatable, no context menu so it cannot be hidden) instead of the top of
the central column, so the right-hand dock starts below it. The header's
objects, the edit-mode guard wiring, search focus and shortcuts, and the dock's
detach, re-attach, close and View-menu reopen behaviour are unchanged. The
header's minimum width now counts toward the window minimum, and the 1280 px
fit test checks the header against the full window width.

In D4 the primary **Edit annotation...** button and the ``...`` button are no
longer under the word header. They sit in a row pinned to the bottom of the
dock, below the scrolling content (dictionary sense and in-context sense), for
tokens and idioms alike, and are hidden in the empty state. Signals and the
edit guard are unchanged.

The sentence card's **Highlight** menu button now uses the same ``pill``
variant as the **Mark as** pill (``QToolButton[variant="pill"]`` shares the
``QPushButton[variant="pill"]`` rules), so the two match in both themes.

Later the same day, six more changes landed under this amendment.

Card outline. While a card is edited (its Old English editor in edit mode or
the cursor in its Modern English box) the whole card gets a 2 px outline in
the new ``Palette.card_active_outline`` role (dark ``#867863``, light
``#6b5237``: the original ``#9c7d4d`` and ``#8a5418`` with their HSL saturation
cut to 0.45 of the original, after 0.7 (``#907a59``, ``#795329``) still read as
the text-box outline; deliberately not the strong accent that the focused text
box keeps). ``CardActiveOutline`` paints it as an overlay at paint time, so the
theme switch needs no style sheet and the edit-guard flash, raised above it,
stays visible.

Elevation. The window is the base, cards use the ``card`` surface and the
details panel uses the ``toolbar`` (side-panel) surface (superseded: see the
2026-12-09 note below, the panel now uses ``card``). Before this, neither
rule painted (the sidebar lacked a styled background and cards had no rule),
so both showed the window color. Verse cards keep the ADR 0027 D9 ``toolbar``
surface, which is now a step darker than a prose card in the dark theme; in
the light theme the side panel (``#efebe3``) is darker than the window
(``#f6f3ec``), as in the palette spec. Review follow-up: verse cards now use
the ``card`` surface like prose cards, which supersedes the ``toolbar`` color
that ADR 0027 D9 chose for them. That color sank verse cards below the light
window, against the intent that cards sit a step above it; D9's other
decisions (a stylesheet property, no baked color) stand.

Details sidebar. It follows the design: a "Selected word" header with the
location at the right ("Line 4 · Lines 1-5" for verse, "¶2 S5" for prose),
the word in the Old English face with the part of speech in the accent color,
muted labels over primary values, a teal confidence bar, then "Root
definition" and "Sense here" sections (an unset value reads *Not set*), and the
pinned Edit annotation button at full width beside the ``...`` menu. Headings
get their caps and letter spacing from the font, not a style sheet.

Header widths. The search field is capped at 460 px (about 60 % of the 774 px
it took at 1280 px), and the breadcrumb budgets rise from 80 and 96 px to 220
and 180 px, the most the 1280 px fit tests allow with long titles.
Superseded in rounds 5 and 6: the header order is breadcrumb, search right
beside it, a stretch, then Full translation at the far right; the search field
is a fixed 430 x 34 px (330 in round 5, widened 30 % on user feedback), centred in the 56 px toolbar. The fixed elision budgets
(``PROJECT_MAX_WIDTH`` 260 and ``SEGMENT_MAX_WIDTH`` 220, earlier 220 and 180
and 80 and 96) are gone. Round 5 claimed the window minimum stayed within 1280
px; that was false, because with long titles the toolbar's minimum reached 1286
px and the guarding tests were always true. The breadcrumb is now width-aware:
its size hint is the natural width of the full titles, its minimum size hint is
one letter and an ellipsis per segment (independent of title length), and each
resize shares the room it really has between the three titles, shorter ones
keeping their text and the longest eliding first. The measured window minimum
is 807 px (the toolbar's own minimum is 799 px) whatever the titles, well under
1280 px, and the search box keeps its 430 px.

Modern English box. It had a fixed 100 px cap that no longer fit the Inter
face and the inset box's padding, so a five-line translation scrolled.
``AutoHeightTextEdit`` follows the wrapped text from a two-line floor and has
no upper cap, like the Old English editor, so the whole translation shows.

Token table. It is named ``token_table`` and styled by theme rules (input and
card row surfaces, muted divider-underlined header, hover and selection like
the other lists). The header's uppercase and spacing come from the model's
font role, because a style sheet resets a font set on the view.

Header toolbar. The ``main_header`` toolbar's view action is hidden so the dock
title bar's popup cannot list it, and the window shows it again after
restoring saved state and on Reset Layout, so it can never stay hidden.

Round 5, Annotate dialog. The title is just the word in the details panel's
Old English face (``oe_word_font``, shared with the sidebar; accessible name
"Token cyning"); the "POS:" line is gone. The stray "Confidence" label at the
dialog's top-left corner was the label-width probe, a ``QLabel`` parented to the
dialog that stayed visible until its deferred delete ran; it is now unparented.
The GRAMMAR, MEANING and REVIEW headings are the first row of their forms. Round
5 claimed this aligned them with the form labels; it did not, they were already
level with them. The real mismatch was the token title, which sat at the dialog
margin while the body's own layout margin pushed the labels and headings 9 px
further right. Round 6 removes the body's inner margin and then aligns by ink,
measured from rendered pixels in the tests: a heading's bottom border made Qt
indent its text by half an "x" (``setIndent(0)``), the flat Clear all button
loses its left padding in the style sheet, and a large title (the token word and
the idiom header) is pulled left by its first glyph's side bearing. Title,
headings, form labels (token and idiom mode, both themes, 1280x720) and Clear
all then share one left ink edge within 1 px. Save as preset sits right of Clear
all in the same row, so only Clear all can share the edge. In round 6 the idiom header also uses the word font, and a
remembered-annotation dialog shows no word at all (the window title carries it).
The details sidebar shows the part of speech without its shortcut letter
("Noun", not "Noun (N)").

Round 5, card header. "Edit" and "Add Note" are icon buttons (pen, note) drawn
as SVG by ``HeaderIconTinter``: muted at rest, accent while the mouse is over
the button, faint when disabled, redrawn on a theme change. Round 5 used
``QPushButton`` and the icon's Active mode, which Qt applies only for keyboard
focus, so the hover tint never showed and a focused button stayed accent. They
are now flat ``QToolButton`` (variant ``icon``) and the tinter follows
Enter/Leave events itself, so hover tints and focus does not. Icons are
rendered at the screen's device pixel ratio. Accessible names and tooltips
stay, with the shortcut appended ("Edit Old English (⌘E)"); the enabled states
and edit-mode swap are unchanged. The header has no token-table toggle (only a
marker), so it gets no icon. The in-app help describes the icons.

Round 6, one highlighted token. Exactly one token (or idiom) is highlighted
app-wide. Cancelling an annotation dialog ends the selection that opened it
(highlight, Add Note state and details sidebar); applying keeps it, as a click
does. Clicking or focusing anything inside another card clears every other
card's token selection (``SelectionTracker.card_activated``), and the sidebar
is emptied when the card now being worked in has nothing selected. Before, only
selecting a token in another card cleared the old one, so a token selected by
double-click and cancelled stayed lit while the user worked elsewhere; card
selection (ADR 0027) had made clicks anywhere in a card count as working there
without any such clearing.

Card padding is 20 px left and right, 16 top and 18 bottom, set by
``CardActiveOutline`` on the card's layout, clear of its 2 px outline.

Related
=======

- :ref:`adr_0018_details_dock_widget`, :ref:`adr_0019_dialog_list_proxy_models`,
  :ref:`adr_0021_project_list_model_and_proxy`,
  :ref:`adr_0022_reveal_first_search_match`.
- :ref:`adr_0026_visual_system`, :ref:`adr_0027_sentence_card`.

Side panel surface (2026-12-09). The details panel uses the ``card`` surface in
both themes. In the light theme the palette's side-panel tone (``#efebe3``)
sat darker than the window (``#f6f3ec``), against the "lighter than the window"
elevation rule; the ``toolbar`` color is unchanged for the header and toolbars.

Annotate dialog padding (2026-12-09). The body box has 12 px of padding on all
four sides (``AnnotationModal.CONTENT_PADDING``). The title (left and right) and
the footer row (left and right) use the same inset, so the title, headings,
labels and Clear all still share one left ink edge, now 12 px inside the box
instead of flush against it.

Section heading colour (2026-12-09). The Annotate dialog's GRAMMAR, MEANING and
REVIEW headings use the ``accent`` role (amber) instead of secondary text, so
the sections are easy to tell apart. The divider line under them is unchanged.

Selection after the annotation dialog (2026-12-09). Every way of closing the
dialog (Apply, Cancel, the window's close control) ends the token or idiom
selection, its highlight and the details panel, so no token stays highlighted
after the dialog is gone. This supersedes the earlier rule that Apply kept the
selection.

Native word selection (2026-12-09). A double-click also selects the word in the
text editor itself, painted in the selection color. Clearing a card's token
selection now collapses that too (outside Old English edit mode, where the
selection is the user's own), so annotating several tokens no longer leaves
amber words behind in other cards.

Card polish (2026-12-09). Note markers in the Old English text are small accent
badges (``on_accent`` text on ``accent``, bold), re-rendered on a theme change
because the colors are part of the text. The "Mark as" and Highlight pills share
one fixed height (``HighlightControl.PILL_HEIGHT``). The card outline also
shows while the read-only Old English text has the cursor (a click in it), and
stays when focus only moves to the annotation dialog.

Note badge shape (2026-12-09). A text background fills the whole line height, so
the note marker is drawn instead: the gap is reserved in transparent
superscript text and a small rounded badge in the ``positive`` color is painted
over it (``OldEnglishTextEdit.paint_note_badges``). A marker that wraps across
two lines is left as plain space. This replaces the amber badge of the previous
note, which also read as the selected-token color.

Note badge color and face (2026-12-09). The badge is the design's orange
(``OldEnglishTextEdit.NOTE_BADGE_FILL``, ``#f6a106``, the same in both themes)
with dark brown numbers, and the number is set in the bold sans-serif UI face at
about 0.6 of the text size, not in the Old English face; the gap in the text is
reserved in that same font. This replaces the teal ``positive`` badge of the
previous note, whose small serif digits were hard to read.


Note pill (2026-12-09, supersedes the earlier note-badge notes). A note marker is
a pill 16 px high, at least 16 px wide, with 3 px of padding and a bold Inter
number at 11 px, in the palette's ``accent`` and ``on_accent`` (so the orange
tried earlier is not used). It follows the design brief: 2 px after its word,
its center about 0.7 em above the baseline, and no taller line. In the text the
room is reserved as transparent text in the pill's own font (so a copy still
holds the plain number and tokens are untouched) and the pill is painted over
it (``NoteBadge``, ``oeapp/ui/note_badge.py``); the full translation window
uses the same gap and pill. In the notes list under a card each note has the
same pill before its text, painted by the label, so the number is no longer
part of the note text. Not done: hover tooltips and click-to-scroll on the pills
in the text.

Note spans and note highlight (2026-12-09). A note span is always two Shift+clicks
of its own. The first drops any selection (a token open in the details panel
included), empties the panel and anchors the span on the clicked token; the
second, anywhere inside any token, ends it and the whole span is the note's
basis. A third Shift+click starts a new span; a plain or Cmd/Ctrl click abandons
a pending one. Before, a token left selected by a plain click became the span's
start, so the second click often produced a one-token span. Clicking a note in
the notes list highlights its tokens with the span tint, also for a one-token
note, instead of the outline ring that marks the token open in the details
panel.

Menu bar layout (2026-12-09, supersedes ADR 0027 D6's separate Sentence menu).
The menu bar is File, Edit, View, Go, Tools, Help (the macOS application menu
is unchanged). File holds New Project..., Open Project..., Delete Project...,
Save, Import... and an Export submenu with Project file..., Old English...,
Translation... and DOCX... (which keeps Ctrl+Shift+E), then Preferences or
Settings as before. Edit holds Undo, Redo, Find, Edit Project..., Append OE
text..., and at its end every former Sentence menu action in the same order,
with the same shortcuts and enabled states (``SentenceMenu`` now adds them to
the Edit menu). View holds Word Details, Full Translation (Ctrl+Shift+F), View
Logs, Clear Highlighting and Reset Layout. The Project, Sentence and Window
menus are gone.

Edit-mode guard: whole-project loads, Undo, annotating other cards and
accessibility (2026-12-10, extends the 2026-12-08 OE edit-mode guard). The
paths that amendment left out are now guarded with ``EditModeGuard.blocked``,
with the same flash, status line and third-attempt notice: File > New
Project..., Open Project..., Delete Project... and Import..., Edit > Append OE
text... and Tools > Restore.... Each is refused at its entry point, before any
dialog, backup or file chooser opens, so the user does no work that is then
thrown away. Project switching goes through Open Project (and New Project from
its dialog), so it is covered there. Save, the sentence's Cancel and Escape are
not guarded. A double-click or Enter on a word in any card other than the one
being edited, and the token table's ``A``, now refuse through the guard the way
that card's right-click actions already did, so no Annotate dialog opens
(``SentenceCardController.open_annotation_modal``); inside the editing card
nothing changes. Ruling: while a card is in edit mode, the application undo
stack is off limits. Cmd+Z and Cmd+Shift+Z in the focused editor stay plain
text undo and redo (the editable ``QTextEdit`` claims them through
``ShortcutOverride``), and Edit > Undo and Redo chosen with the editor focused
are forwarded to the editor; from anywhere else (a translation box, the menu
with focus elsewhere) they are refused through the guard (``EditMenu._undo`` and
``_redo``) — why: a stack step can reload the whole project (``needs_full_reload``)
and delete the editing card, and telling safe steps from reloading ones in
advance needs the command, which the menu does not inspect — cost if wrong: a
user typing a translation in another card during an Old English edit cannot
undo that translation until they Save or Cancel the edit. Ruling: Delete
Project... is refused whichever project the user would pick — why: the dialog
can delete the open project and then opens Open or New Project itself, and
refusing at the menu costs no backup and no half-made choice — cost if wrong:
deleting some other project waits until the edit is saved or cancelled.
Accessibility: ``QToolButton[variant="icon"]`` and ``QPushButton[variant="ghost"]``
(the header's pen, note and ``⋯`` buttons) draw a 1 px ``$accent`` border on
``:focus`` in both themes, in the border they already reserve; the breadcrumb's
project label has the full project name as its accessible name, and its
segment buttons are named "Chapter: <full title>" and "Section: <full title>",
all kept current on every refresh and rename.
