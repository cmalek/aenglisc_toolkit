# Automatic Backups

## Overview

The Ænglisc Toolkit automatically creates backups of your project database to protect your work. Backups are created in the background without any action required from you.

## How Automatic Backups Work

### Automatic Creation

- Backups are created automatically at regular intervals
- The system checks every 5 minutes if a backup is needed
- No manual action is required - backups happen in the background
- You'll see a brief "Backup created" message when a backup is made
- The status bar says "Backing up…" while a backup is running, and you can keep working. It waits if an export or another backup is already using the database. Unsaved edits are not written into the backup.

### Default Settings

- **Back up every**: 12 hours (720 minutes)
- **Backups to keep**: 5 most recent backups
- You can change these by opening the [settings](settings.html)

Older backups are automatically deleted to save space once the maximum number of backups from the settings has been reached.

### Backup Location

Backups are stored in a `backups` folder next to your project database file. Use **Show backups folder** in Preferences to open it. Each backup consists of two files:

- **Database file** (`.db`): A complete copy of your project database
- **Metadata file** (`.json`): Information about the backup, including:

    - When the backup was created
    - Which projects are included
    - Application version
    - Database size

## Configuring Backup Settings

You can customize backup behavior in Preferences:

1. Open Preferences: on macOS, choose **Preferences...** in the application menu (`Ctrl+,`); on Windows and Linux, choose **File** -> **Settings...**
2. Adjust the following settings:

   - **Back up every**: How often to create backups, 30 to 1440 minutes or 1 to 24 hours. Use the unit menu to switch between minutes and hours.
   - **Backups to keep**: How many recent backups to retain, 1 to 25

3. Click **Save**

If an older version saved a value outside these limits, it keeps working until you change it; Preferences shows a line such as "Currently 50; the limit is 25."

### Recommended Settings

- **Frequent work**: Set interval to 30 to 120 minutes
- **Occasional work**: Default 720 minutes (12 hours) is usually sufficient
- **Backups to keep**: 5 to 10 backups provides good protection without using too much disk space

## When Backups Are Created

Backups are created automatically:

- **On schedule**: Based on your configured interval
- **Before database migrations**: When the application updates its database structure
- **Before restore operations**: When restoring from a previous backup

## Backup Files

Each backup is named with a timestamp:

- Format: `default_YYYY-MM-DD_HH-MM-SS-ffffff.db` (the last part is microseconds;
  a `-N` suffix is added if two backups would share a name)
- Example: `default_2024-01-15_14-30-00-123456.db`
- The corresponding metadata file has the same name with `.json` extension

## Restoring from a Backup

If you need to restore your project from a backup:

1. The application restores the pre-migration backup automatically if a database migration fails; if that restore also fails, the application names the backup file to restore by hand
2. Use **Tools > Restore...** to pick a backup and restore it; the application exits afterwards and must be started again
3. Backup files can be found in the `backups` folder if you need to access them directly

## Important Notes

- **Backups are local**: Backups are stored on your computer, not in the cloud
- **Disk space**: Each backup is a full copy of your database, so they can use significant disk space
- **Automatic cleanup**: Old backups beyond your retention limit are automatically deleted
- **No interruption**: Backups don't interrupt your work - they happen in the background

## Troubleshooting

**Problem**: Backups not being created

- **Solution**: Check that you have write permissions in the backups folder
- Ensure sufficient disk space is available
- Check Preferences to verify backup settings are configured

**Problem**: Too many backups using disk space

- **Solution**: Reduce the "Backups to keep" setting in Preferences
- Manually delete old backup files from the backups folder if needed

**Problem**: Want more frequent backups

- **Solution**: Reduce the "Back up every" setting in Preferences
- Minimum interval is 30 minutes

**Problem**: Why is Hours greyed out?

- **Solution**: Hours is available only when the interval is a whole number of hours. Set the interval in minutes, or change it to a multiple of 60

## Best Practices

1. **Keep default settings** unless you have specific needs
2. **Monitor disk space** if you have very large projects
3. **Don't disable backups** - they're your safety net
4. **Check backup folder periodically** to ensure backups are being created
5. **Keep backups when upgrading** - the system creates backups before migrations automatically

## Undo Support

> **Undo support:** Many in-editor operations are undoable with `Ctrl+Z` or `Alt+Backspace` (and redo with `Ctrl+Y`, `Ctrl+Shift+Z`, or `Alt+Shift+Backspace`), but project-level destructive actions are not always undoable. When in doubt, create a backup or JSON export first.

## Back to Start Here

- [Start Here](start-here.html)
- [When a Change Is Not Saved](when-a-change-is-not-saved.html)
