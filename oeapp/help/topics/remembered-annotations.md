# Remembered Annotations

Remembered annotations let you save a token annotation as a reusable template and then apply it to matching tokens later.

This is useful when the same Old English word appears many times with the same analysis and you do not want to re-enter the same annotation repeatedly.

## What Gets Remembered

Remembered annotations are **token-only**. They save the grammatical fields and shared metadata you would normally set on a token annotation, such as:

- part of speech
- inflectional details
- Modern English meaning
- root

They do **not** remember idiom annotations, and they do not store per-instance sense information.

## Matching

Remembered annotations match by partially normalized spelling.

- Capitalization is ignored, so `Hē` matches `hē`.
- Eth and thorn match, so `ðæt` matches `þæt`.
- Hyphens are ignored, and the dots on `ċ` and `ġ` are ignored, so `ġe-wāt` matches `gewāt`.
- Length marks still count, so `gē` does not match `ge`, and `gōd` does not match `god`.

The spelling shown in the remembered-annotation list stays as it was first saved. Remembering another casing updates that entry instead of adding a second one.

If one scope already has two entries with the same partially normalized spelling, neither is applied. Remember refuses to pick one, and names both spellings so you can delete one.

## Scopes

There are two remembered-annotation scopes:

- **Global**: available across all projects
- **Project**: available only inside the current project

If both a global and project remembered annotation exist for the same partially normalized spelling, the **project** one wins inside that project. Those two are not a conflict.

## The Remembered Annotations Window

**Tools -> Global Remembered Annotations...** opens a window titled **Global Remembered Annotations**. **Tools -> Project Remembered Annotations...** opens one titled **Project Remembered Annotations**. Both show the same layout for their own scope. A help line under the heading explains the scope. In the project window it reads: "All remembered annotations (Project and Global) are applied when you choose Tools → Apply Remembered Annotations."

The table has five columns:

- **Token**: the spelling the entry matches
- **POS**: the part of speech, shown as a coloured badge. The badge colours match the colours used to highlight tokens in the text.
- **Summary**: only the qualifiers, such as declension, gender, or case and number. The part of speech has its own column, so it is not repeated here.
- **Root**
- **Modern English**

### Filtering

The box at the top, "Filter by token, root or meaning...", narrows the list as you type. It looks at the **Token**, **Root** and **Modern English** columns only. It does not look at Summary or at the part-of-speech letter.

The filter is looser than the matching rules above. It ignores capitalization, and it folds diacritics and the letters `æ` and `þ`, so typing `aer` finds `ǣr` and typing `aethele` finds `æþele`. Length marks, hyphens, and the dots on `ċ` and `ġ` are ignored too. This only changes what you see in the list. Matching and applying still use the stricter rules.

The **Part of speech** menu next to the box limits the list to one part of speech. It combines with the text filter: an entry must pass both to be shown.

If the filter hides every entry, the window says "No entries match the filter." Clear the box to see the full list again.

### Sorting

Click a column header to sort by that column. Token sorts ascending by default. Click the header again to reverse the order. Token and Root sort in Old English alphabetical order.

### Keyboard

- Press **Enter** (or double-click a row) to edit the selected entry.
- Press **Up** or **Down** in the filter box to move the selection.
- Press **Esc** once to clear the filter, and press it again to close the window.

## Remembering an Annotation From Text

To save a token's current annotation as a remembered annotation:

1. In the Old English text area, right-click a token that already has an annotation.
2. Choose **Remember globally** to save it as a global remembered annotation.
3. Choose **Remember for project** to save it only for the current project.

These actions are only available when the token already has an annotation to copy from.

## Managing Remembered Annotations

Use the **Tools** menu to manage remembered annotations directly:

- **Tools -> Global Remembered Annotations...**
- **Tools -> Project Remembered Annotations...**

In the management window you can:

- create a new remembered annotation for a token spelling with **New**
- edit the selected remembered annotation with **Edit…**, or by pressing **Enter** or double-clicking the row
- delete the selected remembered annotation with **Delete**, which asks you to confirm first

**Edit…** and **Delete** are available only while a row is selected.

When creating a new entry manually, enter the token spelling it should match. The prompt asks for that spelling, not an exact copy of one token. Capitalization, eth and thorn, hyphens, and the dots on `ċ` and `ġ` count as the same spelling. Length marks do not. If that spelling is already remembered in the scope, the existing entry opens for editing and keeps the spelling already saved. If two entries already share that spelling, the dialog names both and does not save a third.

## Applying Remembered Annotations

To apply remembered annotations across the current project:

1. Open **Tools -> Apply Remembered Annotations**
2. The app finds tokens whose partially normalized spelling matches a remembered entry visible to the project
3. Matching tokens that are safe to auto-fill are updated in one batch
4. When the run finishes, a summary dialog titled **Apply Remembered Annotations** appears. It reports how many tokens were updated. When some tokens already had an annotation, it says how many were skipped. When remembered spellings conflict, it names those saved spellings and does not apply those entries. When nothing matched, it says so. The dialog reports counts. It does not list each token.

The app does not blindly overwrite existing filled-in annotations. Tokens that already contain meaningful annotation data are skipped.

## Undo Support

Applying remembered annotations is undoable as a single batch operation:

- use **Ctrl+Z** to undo the batch apply
- use redo if you want to restore it again

This makes it safe to try remembered annotations and roll back if the result is not what you wanted.

## Good Uses

Remembered annotations work best when:

- the same token spelling repeats often, including differences of case, eth/thorn, hyphenation, or consonant dots
- you want a project-specific override for one text
- you have established a stable annotation for a common form

They are less useful when the same spelling can legitimately take different analyses in different contexts. In those cases, review matches carefully before relying on batch application.

## Related Topics

- [Start Here](start-here.html)
- [Annotation Guide](annotation-guide.html)
- [Idioms Guide](idioms-guide.html)
