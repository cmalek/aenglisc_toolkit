.. _adr_0028_inline_highlighting:

=====================================================================
ADR 0028: Inline highlighting and a painted token decoration layer
=====================================================================

:Status: Accepted
:Date: 2026-12-06

Context
=======

Highlighting is per card. Each card has a "Highlighting:" combo, and picking
categories opens a modal dialog (``SentenceFilterDialog`` and its
part-of-speech, case and number subclasses in ``dialogs/sentence_filters.py``,
imported by ``highlighting.py``). Closing the dialog resets the mode to None.
Highlighting mode is not persisted anywhere; it lives in the per-card combo.
:ref:`adr_0004_highlight_layers` made ``HighlightLayers`` the single owner of
the merged highlight state: declarative, token-anchored entries in three
layers (``MODE``, ``SPAN``, ``SEARCH``) resolved by ``compose()`` into
``QTextEdit.ExtraSelection`` objects, so state survives a document rebuild
and a theme switch. Its rule, repeated in CONTEXT.md, is that the search layer
always shows above the others.

A ``HighlightEntry`` carries only token ids and a ``HighlightStyle``
(``source``, ``key``, ``underline``, ``foreground``). It has no confidence,
no category kind, and no way to tell a selected token from a selected idiom or
note span, though all three live in the ``SPAN`` layer. Case highlighting
covers only D, N, R, A and E; number highlighting covers D, N, R, A and V
(``CaseHighlighterCommand``, ``NumberHighlighterCommand``). ``NUMBER_COLORS``
has keys s, d, pl and p while ``NUMBER_MAP`` has s and p. The code has no
"low confidence" rule: confidence is a 0 to 100 slider and may be ``None``.

The redesign wants a token to show a translucent category tint plus a 3 px
solid underline; a selection ring in amber on top of the tint; a dashed
outline and dashed underline, with no fill, for low-confidence annotations;
and nothing at all for an unannotated token. Qt text formats cannot set
underline thickness or draw an outline box. A spike confirmed that painting
on the viewport after ``super().paintEvent()`` draws over the glyphs, and that
painting before it draws beneath them (the viewport background is filled
before ``paintEvent``). The current pastels converge to grey at tint
strength; the brief supplies new, more saturated hues.

Decision
========

D1 — Highlight ▾ on the selected card replaces the combo and the dialogs
------------------------------------------------------------------------

Modes: None, Part of speech, Case, Number. The base ``SentenceFilterDialog``
and its three subclasses are deleted, along with ``IdiomHighlighterCommand``
and the idiom mode color (:ref:`adr_0027_sentence_card`). Selecting None, or
the Clear highlighting command of D3, is what resets a mode; closing a dialog
no longer does.

D2 — Inline legend
------------------

While a mode is active, a legend sits directly under the Old English: one
toggle chip per category (swatch and name), an **All** and a **None** chip,
and a "Low confidence" key at the right end. A toggled-off chip has a hollow
swatch and dimmed label. The legend wraps, which needs a small flow layout
(Qt has none). Legend categories come from the existing catalogs and offer
only categories that can occur in that mode: Case lists the five cases
(nominative, accusative, genitive, dative, instrumental) the case
highlighter reads; Number lists singular, dual and plural; part of speech
lists the catalog's categories. A plan task reconciles each catalog with the
brief's palette (ten part-of-speech categories, five cases, three numbers),
including ``p`` versus ``pl``, before colors are assigned.

D3 — Persistence
----------------

A card keeps its tint and underline after it is deselected; only the legend
collapses and returns on reselect. Mode and toggled-off categories are
remembered for the session in a workspace-level store keyed by sentence id,
so they survive card rebuilds on navigation and structure changes, and are
not saved with the project. The View menu gets **Clear highlighting**, which
resets the store and every loaded card.

D4 — Low confidence
-------------------

An annotation with confidence below **50** is low confidence; ``None`` is
treated as not low. A low-confidence token loses its fill and gets a dashed
outline and dashed underline in its category color. The rule applies in every
active mode (confidence belongs to the annotation, not the mode); in None
mode nothing is drawn, so there is no category color to dash. Dashed lines
carry the same "looks wrong" risk that :ref:`adr_0025_current_match_and_aligned_reveal` found for a
wavy underline, so the plan includes a visual check and the legend key names
the meaning.

D5 — Painted decoration layer
-----------------------------

``HighlightStyle`` is reshaped to ``(kind, name)``, where ``kind`` is
``pos``, ``case``, ``number``, ``accent`` or ``constant`` and ``name`` is the
stored annotation code, so the ``Palette`` resolves the color for the active
theme. ``HighlightEntry`` and ``HighlightStyle`` also gain a role (tint, ring,
span) and a low-confidence flag, and ``compose()`` fills them. The tint stays native:
``compose()`` keeps emitting ``ExtraSelection`` backgrounds with the brief's
alpha (``80`` dark, ``4d`` light) from the ``Palette`` of
:ref:`adr_0026_visual_system`, with the default text color. A new
``TokenDecorations`` collaborator owned by ``OldEnglishTextEdit`` paints on the
viewport **after** ``super().paintEvent``: the 3 px underline, the dashed
outline and underline, and the amber selection ring. It reads the same layer
entries. Rectangles come from the block layout: ``QTextLine.cursorToX(pos)[0]``
per line (it returns a tuple), added to the line's ``y()`` and the layout
position, clipped to each line's ``textStart``/``textLength`` so a wrapped token
draws as two pieces, computed only after layout and cached per paint. It
repaints on layer change, scroll, resize and a theme change. A token with no
annotation is not drawn at all. Tints may instead be painted before
``super()`` if the ``ExtraSelection`` tint proves insufficient; that is a
fallback, not the plan.

D6 — Precedence with search
---------------------------

:ref:`adr_0004_highlight_layers`'s rule stands: the search layer shows above
the others. Decorations are thin lines and outlines, never fills, so they
cannot hide a search fill. The current search match keeps
:ref:`adr_0025_current_match_and_aligned_reveal`'s orange underline. The amber ring and the orange
underline must be distinguishable in both themes; the plan defines the colors
and a test asserts both are drawn when they coincide.

Consequences
============

- Four modal dialogs and a combo per card go; highlighting is one control and
  one legend.
- A custom paint path exists and must be tested at the layer level (rect
  computation, wrapping, scroll, theme switch) as well as visually.
- ``HighlightEntry``'s shape changes, so the layer tests change.
- The ten categories are still told apart by hue and the legend; a tooltip
  with the category name on hover is added for accessibility.
- The brief's contrast figures are untested; the plan includes a contrast
  check of translucent tint plus default text for each category in both
  themes.
- The decorations are inert in the full translation window until
  :ref:`adr_0030_full_translation_table`, because that window's editor subclasses
  ``OldEnglishTextEdit`` but keeps its own position map.

Alternatives considered
=======================

- **Native formatting only.** Rejected: 1 px underline, no dashed box, and no
  ring over a tint.
- **Paint the tint too.** Viable (painting before ``super()`` lands beneath
  the glyphs) and kept as a fallback. Not chosen because ``ExtraSelection``
  already composes tints with layers and search.

Related
=======

- :ref:`adr_0004_highlight_layers`, :ref:`adr_0025_current_match_and_aligned_reveal`.
- :ref:`adr_0026_visual_system`, :ref:`adr_0027_sentence_card`.

Implementation notes
====================

Written after the plan was carried out. Where the build departs from the
Decision above, the departure is stated here; the Decision text is left as it
was agreed.

- **Tint alpha (D5).** The tint alpha is ``0x70`` in the dark theme and
  ``0x4D`` in the light theme (``tint_alpha`` on the ``Palette`` in
  ``oeapp/ui/theming.py``), not ``80`` dark as written in D5.
- **No Idiom mode (D1).** The Idiom highlight mode and its color were removed
  by the sentence card work (:ref:`adr_0027_sentence_card`); there is no
  Idiom choice in Highlight ▾.
- **Selected low-confidence token (D4).** A low-confidence token that is also
  the selected word shows the amber ring instead of its dashed outline; the
  dashed underline in the category color remains.
- **Session scope (D3).** Edit OE ends the highlight on that sentence, and
  Esc does not clear highlighting; View > Clear Highlighting and None are the
  only resets.
