# When a Change Is Not Saved

## What the Message Means

Now and then a change cannot be saved: an edit, an annotation, a note, a structure change such as merging two sentences, or an Undo or Redo. When that happens you see a **Change not saved** message.

The change was not made. Nothing from it was kept, and the rest of your work is unchanged.

## The Screen Shows Your Saved Work

Before the message appears, the app rebuilds the project view from what is saved. What you see behind the message is exactly what is saved, so you can trust it.

- If you were editing Old English text, edit mode is closed and the card shows the saved text.
- If you were typing a translation, the card shows the saved translation.
- After a failed Undo or Redo, your work is as it was before you pressed Undo or Redo, and the screen shows exactly that.
- If the message came from a window that is still open (a note, the project details, or remembered annotations), your text is still in that window. Nothing was changed, and you can try again or cancel.

Please try the change again. If it keeps happening, close the project and open it again.

## If Saving Fails

The app saves your work as you go. If a save fails, you see **Change not saved** with the words "Your changes could not be saved." The screen is rebuilt from what is saved, so changes made since the last good save are no longer shown. Please make them again.

When you close the window, the app saves any work that is not saved yet. If that save fails, it asks before closing: "Your changes could not be saved. If you quit now they will be lost."

- **Keep Working** (the default) keeps the window open and shows what is saved, so you can make the changes again.
- **Quit Without Saving** closes the window. The changes that could not be saved are lost.

If the app is still finishing a background task, such as a backup or an export, the window waits and closes by itself when the task is done.

## Where Your Typed Text Is

If you typed text for the change that was not saved, click **Show Details** in the message. The text is there so you can copy it and type or paste it in again.

The text under Show Details is your own project text. Do not paste it into a bug report or a GitHub issue.

## Copy Error Report

The **Copy Error Report** button puts a short report on the clipboard, ready to paste into a GitHub issue. The message stays open, and the button changes to **Copied**.

The report holds:

- the **Error ID** (eight letters and digits), also shown in the message, and the time
- the app version, the database version, and the versions of your operating system and the libraries the app uses
- what you were doing, for example "Add note"
- id numbers of the open project, chapter and section, and of the rows the change touched
- the last few actions you took, by name
- the kind of error and where in the app's code it happened, with your home folder shown as `~`
- the name of the log file and the Error ID to search for in it

The report is designed to leave out your project name, your Old English and Modern English text, your notes and annotations, and the text under Show Details. Please read it before you post it, and remove anything you do not want to share.

## Sending the Log

If the maintainer asks for more detail, open **Window → View Logs**. The log shows the same Error ID next to the full error.

The log is not filtered like the report. It can contain project names and sentence text. Send it only if you are happy to share that.

## Restoring a Backup

**Tools → Restore...** puts back an older copy of the whole database from a backup. It is not the fix for one change that was not saved: it replaces all of your current work with the older copy, so everything you did since that backup is lost. Use it only when your project as a whole is damaged. See [Automatic Backups](automatic-backups.html) for more.
