# Troubleshooting

## Common Issues and Solutions

### Database Issues

**Problem**: A message says "Ænglisc Toolkit is already running", or the database is reported as locked

- **Solution**: The app allows one copy per database. The message names the copy that holds the lock, with its process ID. Close that copy and start the app again. If it is stuck, end it from Activity Monitor on macOS or Task Manager on Windows. A copy that crashed is recovered automatically, except after a restart of your computer: the lock can then name a process number that now belongs to another program.
- If the process named in the message is not Ænglisc Toolkit, or the message says it could not tell which copy holds the lock and no other copy is running, delete the lock file whose path the message shows (only that file, not its folder), then start the app again.

**Problem**: A message says "Ænglisc Toolkit cannot start" because it cannot lock its database

- **Solution**: The app could not create its lock file in the folder named in the message. It will not run without the lock, so that two copies can never damage your data.
    - **macOS**: In Finder, select the folder, choose **File > Get Info**, and under Sharing & Permissions give your account Read & Write access.
    - **Windows**: Right-click the folder, choose **Properties > Security**, and make sure your account can write to it. Check that antivirus software or a device-management policy is not blocking it.
    - **Linux**: Check that `$XDG_RUNTIME_DIR` is set (normally `/run/user/<your user id>`) and that you own the folder.
- Keep your data folder on a local disk. A database on a network drive is not supported, and the lock cannot protect it there.

**Problem**: Data not saving

- **Solution**: Check that autosave is working (changes save automatically after 500ms). Try using File → Save (Ctrl+S) to force an immediate save.

**Problem**: A **Change not saved** message appears

- **Solution**: The change was not made, and the screen now shows exactly what is saved. See [When a Change Is Not Saved](when-a-change-is-not-saved.html) for what to do next and how to copy an error report.

**Problem**: Can't open project file

- **Solution**: Ensure the project file (.db) isn't corrupted. Check file permissions.

**Problem**: "Database Version Mismatch" at startup, or "Can't determine app version to use with db revision ..."

- **Solution**: Your database was last used by a newer version of the application than the one you are running. Your data has not been changed. Install the application version named in the message (or any newer release), then start the app again. If the message cannot name a version, install the newest release from the project's GitHub Releases page. The same check stops you from restoring a backup made by a newer version.

### Annotation Issues

**Problem**: Annotation modal not opening

- **Solution**: Ensure a token is selected in the token table. Press **A** when a token row is highlighted.

**Problem**: Annotation fields not appearing

- **Solution**: Select a Part of Speech first. Fields are dynamically generated based on POS selection.

**Problem**: Previous annotation values not restoring

- **Solution**: The system remembers values per POS type. If you change POS, previous values for that POS type should restore. Try selecting the same POS again.

### Export Issues

**Problem**: DOCX export fails

- **Solution**: Ensure `python-docx` is installed. Check file permissions on the save location. Try a different save location.

**Problem**: Annotations not appearing in export

- **Solution**: Ensure annotations are actually applied (not just entered in modal). Check that you clicked Apply or pressed Enter.

**Problem**: Formatting looks wrong in Word

- **Solution**: Open the exported file in Word. Word may need to apply styles. The document uses standard Word styles that should render correctly.

### UI Issues

**Problem**: Keyboard shortcuts not working

- **Solution**: Ensure the correct widget has focus. Some shortcuts only work when specific widgets are focused:

    - J/K: Work globally
    - A: Works when token table is focused
    - Arrow keys: Work when token table is focused

**Problem**: Can't navigate between sentences

- **Solution**: Ensure a sentence card or token table has focus. Try clicking on a token table first.

**Problem**: Translation field not focusing

- **Solution**: Press **T** when a sentence card is active. Ensure the sentence has a translation field.

### Performance Issues

**Problem**: Application is slow

- **Solution**: Large projects may be slow. Consider:

    - Reducing the number of sentences loaded at once (future feature)
    - Checking database file size
    - Ensuring autosave delay isn't too short

**Problem**: Memory usage high

- **Solution**: The application loads all sentences into memory. For very large texts, consider splitting into multiple projects.

### Log Viewer

Open it with **View → View Logs**. The window is called Application Logs. It shows the application log, newest entries first. The order is fixed, so the column headers cannot be clicked to sort.

- **Filter** narrows the list to entries that contain your text. Capitalization does not matter. It checks the event name, the extra fields and the logger name.
- **Level** shows entries at that level or above, and its menu reads "Debug and above", "Info and above" and so on up to "Error and above". The default is "Info and above", so debug messages are hidden until you choose "Debug and above". Entries with no level (some library messages) are always shown.
- **Live** keeps adding new entries at the top as they are logged. Turn it off to freeze the list while you read; the status bar then says **Paused**.
- **Local time** switches the timestamps between UTC and your computer's time zone. It does not change the order.
- **Export...** saves the selected rows, or every row that matches your filter when none is selected, in the order shown.

The Message column shows the event name, then its details as `key=value` pairs. An error with a traceback, or a stack, shows only its first and last lines and a **View traceback** (or **View stack**) link. Click the link, double-click the row, or press **Enter** on the row to open the full text in a Log entry window. It has **Copy** and **Close** buttons.

To copy rows, select them and press **Cmd+C** (**Ctrl+C** on Windows and Linux). They are copied as the same text that Export... saves.

## Getting Help

### Check Documentation

1. Press **F1** to open the help dialog
2. Browse topics in the help system
3. Refer to the keyboard shortcuts guide

### Common Workflows

**Starting a new project:**

1. File → New Project
2. Paste Old English text
3. Click Create
4. Sentences are automatically tokenized

**Annotating a token:**

1. Use arrow keys to select a token
2. Press **Enter** (or **A** in the token table)
3. Select POS (use keyboard shortcuts: N, V, A, etc.)
4. Fill in fields
5. Press **Enter** to apply

**Navigating:**

- **J** = Next sentence
- **K** = Previous sentence
- **→** = Next token
- **←** = Previous token

**Undoing changes:**

- **Ctrl+Z** or **Alt+Backspace** = Undo
- **Ctrl+Y**, **Ctrl+Shift+Z** or **Alt+Shift+Backspace** = Redo

## Reporting Issues

If you encounter bugs or issues:

1. Note the exact steps to reproduce
2. Check if the issue persists after restarting
3. Check the database file for corruption
4. Report with:

   - Steps to reproduce
   - Expected behavior
   - Actual behavior
   - System information (OS, Python version)

## Tips for Success

1. **Save regularly**: Although autosave is enabled, use Ctrl+S for important milestones
2. **Use keyboard shortcuts**: Much faster than mouse clicking
3. **Work incrementally**: Don't try to annotate everything perfectly on first pass
4. **Use confidence level**: Indicate your level of certainty with the confidence slider rather than guessing
5. **Review exports**: Regularly export and review DOCX files to catch annotation errors

## Undo Support

> **Undo support:** Many in-editor operations are undoable with `Ctrl+Z` or `Alt+Backspace` (and redo with `Ctrl+Y`, `Ctrl+Shift+Z`, or `Alt+Shift+Backspace`), but project-level destructive actions are not always undoable. When in doubt, create a backup or JSON export first.

## Back to Start Here

- [Start Here](start-here.html)
