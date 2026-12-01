# Search Guide

Use the search bar at the top of the main window to find Old English terms, modern English translations, and note text.

## Search Modes

Use the scope dropdown to choose what is searched:

- **OE Text**: Searches normalized Old English word surface forms and normalized annotation roots.
- **ModE text**: Searches only the Modern English translation text (no OE normalization).
- **Notes**: Combines normalized OE matching with note-text matching.
- **All**: Combines normalized OE matching, ModE text matching, and note-text matching.

## OE Normalization Rules

For OE-aware scopes, your query is normalized before matching:

- lowercase
- remove combining-mark diacritics
- remove internal hyphens/dashes
- normalize `ð` to `þ`
- preserve OE letters like `æ` and `þ`

Matching is partial (substring), so a query like `cyn` can match `cyning`.

## Navigating Matches

- Typing a query shows the first match: the app loads its chapter or section if needed and scrolls it into view. Your cursor stays in the search box, so you can keep typing.
- Press **Enter** to focus the current match.
- Press **Ctrl+G** (**Command+G** on macOS) to focus the first match.
- Press **N** for next match.
- Press **Shift+N** for previous match.
- The counter shows your current position as `current / total`.

When you press Enter, Ctrl+G, N or Shift+N and the match is in another chapter or section, the app loads that location and moves focus to the matched context (typing alone only shows the match):

- OE token/root match: focuses the matched token
- ModE match: focuses the sentence's ModE textbox
- Notes match: focuses the sentence card

## Exiting Search Mode

You can exit search mode by:

- Clicking **Clear**
- Pressing **Esc** while search is active

After **Clear** or **Esc**, focus returns to the Modern English textbox of the sentence you were in when search began.

If you instead delete all the text in the search box, the view returns to where the search began, but your cursor stays in the search box.

## Related Topics

- [Start Here](start-here.html)
- [Notes Guide](notes-guide.html)
- [Keybindings](keybindings.html)
