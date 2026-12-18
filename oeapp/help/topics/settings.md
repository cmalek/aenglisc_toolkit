# Settings

## Overview

Use Preferences to control the application theme and automatic backups. The dialog has an **Appearance** section and a **Backups** section, with **Cancel** and **Save** buttons at the bottom.

## Open Settings

- **macOS**: Application menu -> **Preferences...** (`Ctrl+,`)
- **Windows/Linux**: **File** -> **Settings...**

## Available Settings

### Appearance

- **Theme**: choose **Dark**, **Dim**, **Light** or **System** with the segmented control. These store the names `dark`, `dim`, `light` and `system`:
  - `dim` is a softer dark theme between Dark and Light.
  - `system` follows your computer's light or dark appearance and changes with it. If the app cannot tell what your computer is using, it shows the dark theme.
  - `light`, `dim` and `dark` always use that theme, whatever your computer is set to.
  - System chooses Dark or Light and never Dim.

The theme is previewed live as soon as you pick it, in every open window. Click **Save** to keep it. If you click **Cancel**, press `Esc` or close the dialog, the theme reverts to the one you had when you opened Preferences. Themes saved by older versions are mapped to `light` or `dark` automatically, and a missing or unrecognised value becomes `system`.

### Backups

- **Back up every**: how often automatic backups are created, from 30 to 1440 minutes or 1 to 24 hours. Use the unit menu beside the number to show the interval in minutes or hours.
- **Backups to keep**: how many backups are retained, 1 to 25. When the limit is reached, the oldest backup is deleted.
- **Show backups folder**: opens the folder that holds your backups.

The minimum interval is 30 minutes.

**Hours** in the unit menu is greyed out unless the interval is a whole number of hours. A line under the field says why, for example: "Hours is unavailable because 90 minutes is not a whole number of hours." Set the interval in minutes, or change it to a multiple of 60.

If an older version saved a value outside these limits, it keeps working until you change it. The dialog then says so under the field, for example: "Currently 50; the limit is 25."

Click **Save** to store your backup changes. **Cancel** discards them.

## Notes

- Manual backup is always available from **Tools -> Backup Now**.
- Backup settings affect automatic backups; they do not remove existing export files.

## Undo Support

> **Undo support:** Settings changes are not part of the editor undo stack. `Ctrl+Z` does not revert settings. To revert, open Settings and change values back manually.

## Back to Start Here

- [Start Here](start-here.html)
- [When a Change Is Not Saved](when-a-change-is-not-saved.html)
