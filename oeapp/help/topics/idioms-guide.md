# Idioms Guide

## What Idioms Are

In Ænglisc Toolkit, an idiom is a multi-word span that you treat as one annotation unit.

- The idiom keeps its own annotation record (separate from single-word annotations).
- Idiom words are shown in italics in the Old English text, so you can see where the phrase begins and ends.
- Idioms are useful when meaning or grammatical function is carried by the phrase as a whole, not by one word alone.

## How to Make Idioms

1. In the Old English text area (not edit mode), start idiom range selection with **Cmd/Ctrl+Click** on a word.
2. Extend the idiom range with additional **Cmd/Ctrl+Click** actions until the full span is selected.
3. Press **Enter** (or double-click a word in the span) to open the annotation modal for that span.
4. Set Part of Speech and other fields for the idiom.
5. Click **Apply** (or press **Enter**) to save.

Notes:

- Idioms are made only this way, with **Cmd/Ctrl+Click**. Idioms always show in italics; **Highlight ▾** has no idiom choice.
- If the selected range already matches an existing idiom, pressing **Enter** opens that idiom for editing.
- Clicking a word that belongs to a saved idiom selects the whole idiom span.
- With a saved idiom selected, the **Word details** dock shows the idiom's words; click **Edit annotation…** at the bottom of the panel to open the same idiom modal. The **⋯** menu stays disabled for an idiom: its remember and propagate actions apply to single words.

## How to Access Underlying Words After an Idiom Exists

### From the Idiom Annotation Modal

At the top of the idiom modal, the idiom words are shown as clickable word labels. Click any word label to open that word's annotation modal directly.

### From the Token Table and Sidebar

- Open the token table and select a word row to inspect word-level details in the sidebar.
- This is useful for checking word morphology even when the phrase is also captured as an idiom.

## Advice for Choosing Part of Speech for an Idiom

Use POS for the role of the full phrase in context, not just the head word.

Practical approach:

1. Identify what the whole expression is doing in the sentence (noun-like, adverb-like, conjunction-like, etc.).
2. Choose the POS that best matches that phrase-level function.
3. If the expression is ambiguous, lower **Confidence** and mark **TODO** for later review.
4. Keep word-level annotations for internal morphology; use idiom annotation for phrase-level behavior.

## Undo Support

> **Undo support:** Many in-editor operations are undoable with `Ctrl+Z` or `Alt+Backspace` (and redo with `Ctrl+Y`, `Ctrl+Shift+Z`, or `Alt+Shift+Backspace`), but project-level destructive actions are not always undoable. When in doubt, create a backup or JSON export first.

## Back to Start Here

- [Start Here](start-here.html)
