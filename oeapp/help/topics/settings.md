# Settings

## Overview

Use Settings to control backup behavior and the application theme.

## Open Settings

- **macOS**: Application menu -> **Preferences...** (`Ctrl+,`)
- **Windows/Linux**: **File** -> **Settings...**

## Available Settings

### Backup Settings

- **Number of backups to keep**: rolling backup retention (1-100)
- **Backup interval (minutes)**: how often automatic backups are created (1-1440)

### Theme Setting

- **Theme**: choose `system`, `light` or `dark`
  - `system` follows your computer's light or dark appearance and changes with it. If the app cannot tell what your computer is using, it shows the dark theme.
  - `light` and `dark` always use that theme, whatever your computer is set to.

The theme applies as soon as you click **OK**, and windows that are already open change too. Themes saved by older versions are mapped to `light` or `dark` automatically, and a missing or unrecognised value becomes `system`.

## Notes

- Manual backup is always available from **Tools -> Backup Now**.
- Backup settings affect automatic backups; they do not remove existing export files.

## Undo Support

> **Undo support:** Settings changes are not part of the editor undo stack. `Ctrl+Z` does not revert settings. To revert, open Settings and change values back manually.

## Back to Start Here

- [Start Here](start-here.html)
- [When a Change Is Not Saved](when-a-change-is-not-saved.html)
