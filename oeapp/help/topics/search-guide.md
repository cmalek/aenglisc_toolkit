# Search Guide

Use the search bar at the top of the main window to find Old English terms, modern English translations, and note text.

## Search Modes

The search box has a **scope chip** at its left end. It shows the current scope, for example **OE Text ▾**. Click it and choose a scope from the menu (the current one is checked). Changing the scope runs the search again right away.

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
- While your cursor is in the search box, press **Shift+Enter** for the previous match. Like **Shift+N**, it wraps from the first result to the last and says so in the status bar. With no results it does nothing.
- The current match is orange with an underline. The other matches stay yellow, so you can tell which one **N** will move on from.
- The counter inside the search box, at its right end, shows your current position as `position / results`, for example `3 / 6`. It counts the places **N** stops, not every word. A Modern English box with two matches is one result.
- When **N** or **Shift+N** wraps from the last result to the first (or the reverse), a short message in the status bar says so.
- If a match is too tall for your window to show completely, the app shows its top and says so in the status bar.

When you press Enter, Shift+Enter, Ctrl+G, N or Shift+N and the match is in another chapter or section, the app loads that location and moves focus to the matched context (typing alone only shows the match):

- OE token/root match: focuses the matched token
- ModE match: focuses the sentence's ModE textbox
- Notes match: focuses the sentence card

The amber ring that marks your selected word is separate from the orange Current Match, and both can appear on one word.

## Exiting Search Mode

You can exit search mode by:

- Clicking **Clear** at the right end of the search box
- Pressing **Esc** while search is active, or while your cursor is in the search box

After **Clear** or **Esc**, focus returns to the Modern English textbox of the sentence you were in when search began.

If you instead delete all the text in the search box, the view returns to where the search began, but your cursor stays in the search box.

## Searching While Editing

Search is paused while a sentence is in Old English edit mode, so an unsaved edit is never lost. The search box is not greyed out: clicking it or pressing Cmd+F (Ctrl+F on Windows) flashes the sentence being edited and returns you to it. Click **Save** (or press Cmd+Return (Ctrl+Return on Windows)) or **Cancel** (or press **Escape**) on the sentence first. See Leaving Edit Mode in [Keybindings](keybindings.html).

## Related Topics

- [Start Here](start-here.html)
- [Notes Guide](notes-guide.html)
- [Keybindings](keybindings.html)
