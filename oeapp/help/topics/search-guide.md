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
- Press **N** for next match. If the match is not already on screen, the app scrolls it into view, even in another chapter or section.
- Press **Shift+N** for previous match.
- The current match is orange with an underline. The other matches stay yellow, so you can tell which one **N** will move on from.
- The counter shows your current position as `position / results`, for example `3 / 6`. It counts the places **N** stops, not every word. A Modern English box with two matches is one result.
- When **N** or **Shift+N** wraps from the last result to the first (or the reverse), a short message in the status bar says so.
- If a match is too tall for your window to show completely, the app shows its top and says so in the status bar.

When you press Enter, Ctrl+G, N or Shift+N and the match is in another chapter or section, the app loads that location and moves focus to the matched context (typing alone only shows the match):

- OE token/root match: focuses the matched token
- ModE match: focuses the sentence's ModE textbox
- Notes match: focuses the sentence card

The amber ring that marks your selected word is separate from the orange Current Match, and both can appear on one word.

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
