.. _adr_0023_transaction_ownership:

========================================================================
ADR 0023: Commands and services own the transaction; models never commit
========================================================================

:Status: Accepted
:Date: 2026-11-30
:Revised: 2026-11-30 (after an independent adversarial review)
:Accepted: 2026-12-01
:Amended: 2026-12-01 (D4 failure path and savepoint handling; D6; D8; ruling 2;
   D9 and D10 added and confirmed by the maintainer 2026-12-02;
   warning wording remains a draft); 2026-12-02 (D8 wording; D9 failed
   undo or redo reload)

Context
=======

Audit finding F2 (resolve order 7 of 24 in the 2026-11-14 audit; Trello card
"Audit 2026-11, 07/24") says ``commit=False`` is not honoured and no layer
clearly owns the transaction boundary. Two later findings list F2 as their
prerequisite: F1 (session injection) and F10 (rollback on failure). This ADR
records what the tree shows on 2026-11-30, which differs from the card in
several places.

What the tree shows (counted with ``ast``, not ``grep``):

- 37 functions take ``commit: bool = True``: 35 in ``oeapp/models`` and 2 on
  ``AnnotationPresetService``. A caller that says nothing commits.
- Outside ``tests/`` there are 83 ``commit=`` keyword sites: 66
  ``commit=False`` and 17 ``commit=commit`` forwards. ``tests/`` has 122
  keyword sites in 14 files, 3 of them ``commit=True``.
- Models contain 25 ``.commit()`` calls. 20 sit under ``if commit``. 5 are
  unconditional: ``Project.append_oe_text``, ``Sentence.renumber_sentences``,
  ``Sentence.restore_display_orders``,
  ``Sentence.recalculate_project_structure`` and
  ``Token.update_from_sentence``.
- ``Sentence.create(commit=False)`` calls ``Token.create_from_sentence``
  without forwarding ``commit``, so the tokens are committed inside a call
  that asked not to commit. The live callers that pass ``commit=False`` to it
  are ``WyrdcraeftIngestService`` and the heading creation in
  ``oeapp/models/headings.py``. ``Project.create``,
  ``Project.append_oe_text``, ``Paragraph.create`` and ``Idiom.create`` have
  no product caller; the real append path is ``append_to_project``.
- Commands call ``.commit()`` 28 times and ``.rollback()`` 4 times. About 20
  command call sites and about 10 UI call sites rely on a model's default
  commit. Indirect paths exist too: ``RememberedAnnotationService`` reaches
  ``RememberedAnnotation.upsert_fields``, which calls ``save()``, and
  ``AnnotationPresetService.delete_preset`` calls ``preset.delete()``. Neither
  passes ``commit``. A scan for the absence of a keyword cannot find these, so
  this ADR does not rely on a call-site list (see D6).
- Services commit in ``WyrdcraeftIngestService`` (2) and ``ProjectImporter``
  (1). The worker in ``oeapp/ui/session_task.py`` commits, then closes its
  session (:ref:`adr_0015_off_ui_thread` D2).
- ``SaveDeleteMixin.save`` ends in ``session.refresh(self)`` on every save.
- ``SessionLocal`` has ``autoflush=False``. The worker session is
  ``Session(bind=engine)`` and autoflushes. ``expire_on_commit`` is its
  default ``True`` on both. SQLAlchemy 2.1.6, SQLite 3.54.1.

Each deleted commit is load-bearing, not only for durability
------------------------------------------------------------

A first experiment removed ``session.refresh(self)`` and kept the commits. All
1798 tests passed. It tested the wrong change. A second experiment on
2026-11-30 turned every model ``session.commit()`` into ``session.flush()``
and dropped the refresh. It fails in two places, and the independent review
found the same failures:

- ``tests/test_stack_maintenance.py::test_merge_moves_the_annotation_locator_with_its_token``
  fails (``assert 2 == 1``). ``MergeSentenceCommand`` moves tokens to the
  current sentence, then calls ``Sentence.update``, whose commit expires every
  instance, then deletes the next sentence. Without that expiry the next
  sentence's ``tokens`` collection is stale, and the cascading delete removes
  the tokens that were just moved. The expiry is an accident of the commit.
- ``tests/test_annotation.py::TestAnnotation::test_create_with_all_fields``
  fails (``assert 3 == '3'``). ``verb_person=3`` is assigned to a string
  column. ``refresh`` and commit expiry hand back ``'3'``. A flushed instance
  keeps the int.

The review also reported that ``DeleteSentenceCommand`` raises
``InvalidRequestError: Instance has been deleted`` in
``recalculate_project_structure`` for the same reason. That one is not yet
reproduced here; the plan's discovery loop (Task 5) does so. The code already hand-places 12
``session.expire_all()`` calls outside ``db.py`` and ``session_task.py``, and
3 ``session.expire(obj, [relationship])`` calls in ``headings.py``, for the
same effect.

Flushed but uncommitted work is not safe
----------------------------------------

``_worker_engine`` calls ``_release_ui_lock`` before every background task.
That function snapshots ``session.new``, ``dirty`` and ``deleted``, rolls the
session back, and restores the snapshot in memory
(:ref:`adr_0015_off_ui_thread` D3). A row that was flushed is in none of those
sets, so the rollback discards it and nothing restores it, while the UI still
shows it. The triggers are frequent: the five-minute automatic backup, every
export, import, ingest and append. A model that flushes without anyone
committing therefore loses data at the next background task, not at session
close.

What the user sees when a change fails
--------------------------------------

Once a failed command rolls back, the screen can show work the database no
longer holds. A user who believes it is saved can quit, reopen the project, and
find it gone. The tree today:

- ``push_command`` returns ``False`` for a failed command, and the 16 UI call
  sites handle that differently. 7 show a message of their own. The rest show
  nothing.
- A command that raises is worse. On 2026-12-01 a probe pushed a
  ``QUndoCommand`` whose ``redo`` raised: the exception reached the caller as a
  ``RuntimeError``, and the stack was left with ``count() == 1`` and
  ``index() == 1``. ``UndoCommand.redo`` does not catch it, so a failed command
  stays on the undo stack. After a rollback, Undo would reverse something that
  was never applied.
- ``AutosaveService._save`` and ``save_now`` catch every exception and call
  ``print``. Nothing is shown. ``MainWindowActions.autosave`` shows "Saved" only
  after its write returns, but once ``save()`` stops committing (Task 4) the
  commit that can fail is in the same call, and a failure there is swallowed.
- ``MainWindow.closeEvent`` cancels a pending autosave rather than running it,
  and nothing warns the user about unsaved work.
- The app has no ``sys.excepthook``. An uncaught error is visible only in a
  terminal.

A SAVEPOINT avoids a bare rollback's side effect
------------------------------------------------

A bare ``session.rollback()`` discards the UI's pending edits, which is why
``_release_ui_lock`` has a copy and restore step. A SAVEPOINT scoped to one
command does not. On 2026-11-30 a probe on this stack (SQLAlchemy 2.1.6,
SQLite 3.54.1, pysqlite, a temporary file database) added a pending
``Project``, ran ``begin_nested()``, flushed a second ``Project`` and raised.
After the savepoint rolled back and the outer ``commit()`` ran, only the
pending ``Project`` was in the table. ``Session.begin()`` is not usable for
this: after any statement it raises ``InvalidRequestError: A transaction is
already begun on this Session``.

``begin_nested()`` also flushes. On 2026-12-01 a probe with ``autoflush=False``
added a pending ``Project``, called ``begin_nested()``, and found the session's
``new`` set empty: the pending edit had been flushed into the outer
transaction. A rolled-back savepoint therefore leaves the user's pending edits
flushed but uncommitted, the state ``_release_ui_lock`` discards. The wrapper
in D4 commits after it resolves the savepoint on both paths for this reason.

Decision
========

D1 — Ownership, and one invariant
---------------------------------

The transaction boundary belongs to the code that performs one user-visible
unit of work. Models never commit and never roll back. They ``add``,
``delete`` and ``flush`` on the session they use.

**Invariant:** no code path returns control to the Qt event loop, or to a
caller outside the unit of work, with flushed but uncommitted state. This is
what ``_release_ui_lock`` needs, and it is what every boundary below exists to
guarantee. Attribute edits made through the ORM and not yet flushed are not
covered; they are the unsaved-edit state that ADR 0015 D3 already preserves,
and autosave still commits them.

``Connection.commit()`` calls in ``db.py`` and ``migration.py`` are raw
connections for migrations and backups, not ORM sessions, and are out of
scope.

D2 — Delete the ``commit`` parameter
------------------------------------

All 37 ``commit`` parameters are deleted, with every ``commit=`` keyword at the
83 call sites outside tests and the 122 in tests. The 5 unconditional model
commits are deleted. The forwarding gap disappears because there is nothing to
forward. ``SaveDeleteMixin.delete`` becomes ``session.delete`` plus ``flush``,
and the overrides on ``Project``, ``Annotation``, ``Sentence``, ``Idiom`` and
``Note`` lose the parameter and keep their own bookkeeping.

The flag is not kept for a caller that "proves it needs it". No
``commit=False`` caller was found that does not commit afterwards.

D3 — ``save`` is add, flush, then ``expire``, not ``refresh``
-------------------------------------------------------------

``SaveDeleteMixin.save`` calls ``session.add(self)``, ``session.flush()`` and
``session.expire(self)``. It does not call ``session.refresh(self)``.

``expire`` gives the observable behaviour ``refresh`` gave: the next read of
the instance loads its columns and collections from the database, so a string
column comes back as ``'3'`` and a collection reflects flushed children. It
moves the SELECT to the first read, so a bulk import that never reads the
instance back no longer pays for it. On 2026-11-30, turning commits into
flushes and ``refresh`` into ``expire(self)`` made
``test_create_with_all_fields`` pass and left the merge test failing, which is
the failure D4 and the next paragraph address.

``expire(self)`` does not expire other instances, which a commit did. Where an
operation relied on a mid-command commit to refresh other objects, such as
``MergeSentenceCommand`` before it deletes ``next_sentence``, the command
calls ``session.expire(obj, [relationship])`` or ``session.expire_all()``
explicitly at that point. The plan's discovery loop finds every such place by
running the suite against the mutation above and lists them by name. A place
the suite does not exercise is not found; the plan adds a test for each
migrated site.

``Sentence.update`` keeps its own ``session.refresh(self)``; it rewrites the
token collection.

D4 — A command is a unit of work with a savepoint
-------------------------------------------------

``Command`` wraps every subclass's ``execute`` and ``undo`` when the subclass
is defined (``__init_subclass__``). The wrapper:

1. opens ``session.begin_nested()``;
2. runs the method;
3. on a ``True`` result, releases the savepoint and calls ``session.commit()``;
4. on a ``False`` result or an exception, rolls the savepoint back, then calls
   ``session.commit()`` for the outer transaction, and then returns ``False``
   or re-raises. The commit persists what ``begin_nested`` flushed at entry
   (the user's pending edits), exactly as a successful command's commit does,
   and leaves nothing flushed but uncommitted.

The wrapper resolves the savepoint only while ``session.get_nested_transaction()``
is that savepoint. A method can end it first: by calling ``session.commit()`` or
``session.rollback()``, or through a failed flush, which leaves the savepoint
inactive and makes the next ``commit()`` raise ``PendingRollbackError`` unless
the savepoint is rolled back. ``is_active`` is the wrong test: it is false after
a failed flush, exactly when the rollback is needed. If the final
``session.commit()`` raises, the wrapper calls ``session.rollback()`` and
re-raises (on the failure path, the original exception).

A wrapped call made while another wrapped call on the same session is running
(tracked by a depth counter in ``session.info``) runs the method and returns its
result with no savepoint and no commit. Only the outermost call owns the unit of
work. A command that is not a ``SessionMixin`` is not wrapped. D6 check 4
asserts that every concrete command in ``oeapp.commands`` is one and that its
``execute`` and ``undo`` carry the wrapper.

The wrapper is the only place that commits for a command. Commands stop
committing and stop calling ``session.rollback()`` themselves, so the 28 and 4
existing calls are removed or reduced to ``expire`` as D3 requires.

This puts F10's rollback for commands in this change (maintainer ruling 1).

The wrapper needs the session. It uses ``SessionMixin._get_session()``, which
every command already inherits. That is one new counted lookup in
``tests/test_runtime_session_freeze.py``, recorded in the same change. F1
replaces it with an injected session and does not need to know the wrapper
exists.

D5 — Services, UI handlers and workers
--------------------------------------

- A service entry point that performs a whole operation commits once at the
  end of the operation. That includes ``WyrdcraeftIngestService``,
  ``ProjectImporter``, ``RememberedAnnotationService`` and
  ``AnnotationPresetService`` (create, update and delete). Rollback of a
  failed service operation stays F10.
- A UI handler that writes a model through ``save()`` or ``delete()`` outside a
  command or a service commits explicitly after the write.
- A worker (:ref:`adr_0015_off_ui_thread`) commits, as it does today.

The complete list of these sites is not a thing to hand-maintain. D6 finds
them.

D6 — Enforcement
----------------

1. **Flush-without-commit invariant.** A test fixture installs SQLAlchemy
   ``after_flush``, ``after_commit`` and ``after_soft_rollback`` listeners on
   the test session. The first sets ``session.info["flushed_uncommitted"]``;
   the other two clear it, and ``after_soft_rollback`` clears it only for a
   rollback that is not a savepoint's, because a savepoint rollback leaves
   earlier flushed work uncommitted. An ``assert_unit_of_work_closed(session)`` helper
   asserts the flag is clear, and is called by every command and service test
   after the call under test and by an autouse teardown applied to the command,
   hierarchy, ingest, import, service-boundary and dialog test modules named in
   ``tests/conftest.py``. Tests that call ``Model.create`` directly end with
   flushed state by design and are exempt. A test fails if a module that
   imports ``oeapp.commands``, ``oeapp.services`` or ``oeapp.ui.dialogs`` is in
   neither the guarded nor the exempt set, so a new module makes a deliberate
   choice. This finds the forgotten-commit paths in D5 at test time, including
   indirect ones.
2. **Models never commit.** A static scan, in the style of
   ``tests/test_runtime_session_freeze.py``, fails when a module under
   ``oeapp/models`` (excluding ``alembic/``) contains an attribute call named
   ``commit``, ``rollback``, ``close``, ``reset``, ``invalidate``,
   ``expunge_all``, ``begin`` or ``begin_nested``, a string literal ``COMMIT``,
   a parameter named ``commit``, or an import from ``oeapp.services`` other
   than ``logs`` and ``glossary``. The attribute-name match is alias-proof for
   a session however it was obtained. ``getattr`` and ``functools.partial``
   are not matched, and the scan's docstring says so.
3. **Composed creates are atomic at the model layer.** The card's test,
   restated without the flag: drive the real paths that today pass
   ``commit=False`` (``WyrdcraeftIngestService.create_project`` and
   ``append_to_project``, and heading creation), inject a failure part-way,
   call ``session.rollback()``, and assert zero rows in every table. This fails
   today at the ``Sentence.create`` to ``Token.create_from_sentence`` hop.
4. **The command wrapper.** A command that returns ``False`` and one that
   raises each leave no rows and keep an unrelated pending edit. A command
   that succeeds is visible to a second ``Session`` on a separate connection.
   The test database is a temporary file, so a second connection is available.
   A flush that fails inside a command body, whether the error propagates or
   the body catches it and returns ``False``, is covered. With a clean
   session pysqlite makes the savepoint outermost, so the fresh connection
   alone cannot show a missed final commit; the flush-without-commit
   invariant does.
5. **Merge and delete sentence.** Regression tests for token survival after
   ``MergeSentenceCommand`` and for ``DeleteSentenceCommand``, which the first
   two experiments showed are the commands that depend on a model's commit.

D7 — Order, and what F10 still owns
-----------------------------------

F2 lands before F1 and F10. F2 changes which code commits, not which session
is used, so it does not depend on F1.

F2 must not ship without D4. Without the wrapper, removing model commits
leaves flushed fragments that either a later unrelated command commits (they
then belong to no undo step) or ``_release_ui_lock`` discards (data lost while
the UI still shows it). D4 closes both for commands. F10 keeps the ingest and
import service rollbacks and anything in D5 that fails mid-way.

D8 — No migration, no help text
-------------------------------

No SQLAlchemy model changes, so no Alembic migration. Apart from D9 and D10, the
only change a user sees is that a failed command no longer leaves fragments.
Three changelog lines record the user-visible changes: one for that fix, one
for D9 and one for D10. D9 and D10 add user-visible behaviour and their own
help topic. Success log lines that were gated on ``if commit`` (for
example ``sentence.created``, ``project.created``) are emitted at flush time
with unchanged wording, which now includes bulk import paths. A line can
describe a change that is later rolled back.

D9 — A failed change is reported, and the screen is rebuilt from the database
------------------------------------------------------------------------------

*Accepted 2026-12-02 (maintainer confirmed as written; the warning wording stays a draft).*

A change fails when a command returns ``False`` for a reason other than a
refusal (``RefusalMixin.refused`` keeps its own specific message), when its body
or the wrapper's commit raises, when a dialog's own write fails, or when an
autosave fails. In each case, in this order:

1. Nothing from that change remains in the database (D4). Any code that catches
   a failed commit itself calls ``session.rollback()`` first. A session whose
   commit failed raises ``PendingRollbackError`` on every later use (probed
   2026-12-01), so skipping the rollback breaks every later change.
2. The project view is rebuilt from the database with the existing
   ``MainWindow.reload_project``, synchronously and **before** the message
   appears, so the screen already matches the database when the user reads it.
   An open Typed Run is ended. A card in Old English edit mode is finished and
   its typed text goes into the warning's details. The rebuild is safe from
   inside a card's own handler: ``ProjectWorkspace._clear_content`` uses
   ``deleteLater``, and merge, delete and add sentence already reload from inside
   the card's slot (probed 2026-12-01). The reload is not deferred: a deferred
   one would let the next keystroke push a second failing command first.
3. The user sees one warning in plain words (below).
4. The failed command is not on the undo stack.

A dialog that is still open (note, edit project, remembered annotations) does
not trigger the reload. The user's text is still in the dialog and the screen
behind it shows saved state, so the dialog says "Your note could not be saved.
It is still in this window; nothing was changed." The reload would also delete
the card the dialog belongs to.

For 4, ``UndoCommand.redo`` and ``undo`` catch ``Exception``, record it as
``command.last_error``, and record the failure in the outcome dict. ``redo`` also
marks the command obsolete so Qt drops it (probed: otherwise a failed command
stays at ``count() == 1``, ``index() == 1``). The wrapper still re-raises (D4);
this layer turns the raise into a failed outcome.

For 2 and 3 there is one entry point, ``AppContext.push_command(command,
stack=None, *, sentence_id=None) -> bool``. It replaces ``push_command(stack,
command)`` at the 16 UI call sites, and reports through one reporter in
``oeapp.ui``. ``stack`` exists because most existing tests build a
``SentenceCard`` with a private undo stack. ``sentence_id`` says where to reopen
the view; without it the reporter uses the lowest loaded id among the command's
locators. The existing per-site failure messages are removed, so a failure
shows one box.

Wording, for a non-technical user, never naming the database, a rollback or an
exception:

- Edit or command: "That change could not be saved, so it was not made. What
  you see now is exactly what is saved. If you typed text for this change, it
  is under Show Details so you can copy it. Please try again. If it keeps
  happening, close the project and open it again."
- Autosave: "Your changes could not be saved. What you see now is exactly what
  is saved. Please try again."
- Undo: "That could not be undone. Your work is as it was before you pressed
  Undo." Redo reads the same with "redone". A failed undo or redo reloads the
  screen only when the command needs a full reload
  (``command.needs_full_reload``); otherwise it reports without reloading,
  because nothing changed on screen.

The warning does not point at Backups or Restore. A restore replaces the whole
database with an older copy, which is the wrong thing to suggest to someone who
has just lost one change. The help topic mentions it with that caution.

Text the user typed that was not saved goes in the warning's detailed text so
it can be copied. The screen shows what is saved, not what was typed. If the
rebuild itself fails, the warning still appears and the existing error handling
applies; this decision does not add a recovery path for an unreadable database.

Every failure gets an **Error ID** (eight hex digits). It is shown in the
warning, appears in the copied report, and is written to the log, so a pasted
report can be matched to the log lines around it.

The warning has a **Copy Error Report** button that puts a plain-text report on
the clipboard for pasting into a GitHub issue. Clicking it does not close the
warning; the button's text becomes "Copied". The report holds:

- the Error ID and the UTC time;
- the application version, the database schema revision, and the operating
  system, Python, Qt, SQLAlchemy and SQLite versions;
- what the user was doing (the command's class and its menu text, for example
  "Add note", or "Saving the project");
- the open project, chapter and section **ids**, and the ids of the rows the
  command acts on;
- the last five actions on the undo stack, by class and menu text;
- the exception chain, as qualified type names, with a message only for the
  SQLite driver's own errors, and the traceback with the home directory
  replaced by ``~``. A failure with no exception (a command that returned
  ``False``) says so;
- the log file's name (never its directory) and the Error ID to search for.

The report is designed to leave out the project name, sentence, note and
annotation text, the unsaved text from the warning's details, and SQL
statements and parameters. On 2026-12-01 a duplicate-key ``IntegrityError``
carried the row's value in ``str(error)`` and ``traceback.format_exception``,
and not in ``str(error.orig)`` or ``traceback.format_tb``. The leak is not
limited to SQLAlchemy: ``ValueError`` and ``KeyError`` echo their values too, so
stripping SQL is not enough. The report therefore uses an allowlist. Each
exception in the ``__cause__`` and ``__context__`` chain contributes its
qualified type name, and its message only when its module is ``sqlite3``. The
traceback is built from the frames (``traceback.format_tb``), never from
``format_exception``. The warning says the report should not contain project
text and asks the user to read it before posting. The unsaved text in the
details can be copied from the details box; the help topic tells users not to
paste it into an issue.

Building the report never prevents the warning. Each field falls back to
"unknown" if reading it fails (the schema revision reads the database, which can
be locked at exactly this moment), and the warning and the reload happen
regardless.

The log gets a matching ``change.failed`` record at ``error`` level with the
same Error ID and fields, plus the recent actions and the full exception with
its traceback. That record keeps what the report removes, because the
maintainer needs the SQL error to diagnose it. The log files already carry
project names and sentence text in other records, so a user who sends logs sends
that text; the help topic says so.

D10 — Saving and quitting tell the truth
----------------------------------------

*Accepted 2026-12-02 (maintainer confirmed as written; the warning wording stays a draft).*

- ``AutosaveService`` emits ``failed`` (carrying the exception) instead of
  calling ``print``, and ``save_now()`` returns whether it succeeded.
- On a failed autosave the receiver calls ``session.rollback()``, reports with
  D9 and the autosave wording, and reloads the screen. The service then clears
  its failed state, because the screen now matches the database. A permanent
  "Not saved" label would be false after the reload, so there is none.
  ``cancel()`` also clears the failed state.
- "Saved" and "Project saved" are shown only after the commit succeeded.
- ``MainWindow.closeEvent`` keeps ``window_state.save()`` first, then, only when
  there is unsaved work, runs ``save_now()`` instead of cancelling the autosave.
  Unsaved work means a pending or failed autosave, or ``session.new``,
  ``dirty`` or ``deleted`` on the runtime session.
- If a background database task is running (``ui_db_busy()``), the window does
  not save and does not report a failure for plain contention. It ignores the
  close, says it is finishing a background task, and closes when the task is
  idle (the pattern ``session_task._wait_until_db_idle`` uses).
- If the close-time save fails, the session is rolled back and the user is asked
  "Your changes could not be saved. If you quit now they will be lost." with
  "Keep Working" as the default. Keep Working reloads the screen from the
  database and leaves the window open with its autosave service and backup
  timer intact. Only after the user chooses to quit does the existing teardown
  (cancel reveal, stop the backup timer, drop the autosave service, optimize)
  run.

Maintainer rulings
==================

1. **F10's command rollback is folded into F2.** The wrapper in D4 cannot
   commit without also deciding what a failure does. A rollback on failure
   does not change undo or redo, so the card's scope-out for F2 stands. F10
   keeps the ingest and import service rollbacks.
2. **No wrapper-level fallback for expiry (corrected 2026-12-01).** The ruling
   as first recorded proposed calling ``session.expire_all()`` in the D4
   wrapper if more than about ten sites needed an explicit expiry. That
   fallback does nothing: the wrapper's final ``commit()`` already expires every
   instance because ``expire_on_commit`` is ``True``, and it cannot touch a
   stale read in the middle of a command. A mid-command stale read always
   needs its own explicit expiry. If the discovery loop finds more than about
   ten such sites, the work stops and goes back to the maintainer.

Consequences
============

- A composed create is atomic at the model layer, and a failed command leaves
  nothing behind, without discarding the user's pending edits. Those edits are
  committed by the failed command's wrapper, as a successful command's commit
  already commits them today.
- A caller that forgets to commit loses data silently: the change shows in the
  UI and is discarded at the next background task or at close. D6 check 1
  covers every path the suite runs. A path no test runs is not covered.
- Every deleted commit was also an ``expire_all``. D3 replaces what the suite
  reveals. A caller that depended on it and has no test shows a stale list in
  the UI, not an exception.
- Tests that call ``Model.create`` and rely on the default commit to survive a
  rollback or a second session need an explicit ``session.commit()``. The plan
  expects to find them by running the suite.
- ``Command`` gains an ``__init_subclass__`` wrapper. It is one new place a
  reader must know about, and a command that overrides ``execute`` in a way
  the wrapper does not see (a mixin that defines it later) is not wrapped. D6
  check 4 uses ``Command.__subclasses__()`` to assert none is missed.
- A failure report can be matched to the log by its Error ID, and the log record
  carries the actions that led up to it as well as the records already written
  around it.
- A failed change now has a visible, consistent outcome. The user is told, the
  screen matches the database, and the undo history matches both. Typed text
  that was not saved is no longer on screen; D9 keeps a copy in the warning's
  details. A user who dismisses the warning without reading it still sees the
  saved state, not the failed one.
- A user cannot quit with unsaved work without being asked (D10). That is new
  behaviour for a window that today closes immediately.
- A flushed row is visible to later queries in the same command because the
  session still flushes before it commits. ``autoflush=False`` on the UI
  session means a query does not flush for you; the code already flushes
  explicitly and keeps doing so.
- The 12 hand-placed ``expire_all()`` calls stay, and become the documented
  pattern rather than a workaround.

Alternatives considered
=======================

- **Keep the flag and forward it everywhere.** Fixes the two known chains and
  leaves 37 signatures whose default is the unsafe value. Rejected.
- **Keep the flag but default it to** ``False``. Every caller that relies on
  the default silently stops persisting. Rejected.
- **Commit in** ``UndoCommand.redo`` **and** ``undo``. The adapter would need
  the session, and commands are also run directly by tests. The
  ``__init_subclass__`` wrapper has neither problem.
- **Hand-place a commit at the end of each of about 18 commands.** Five
  commands have no commit at all today, and ``AnnotateTokenCommand.undo``
  commits only in one branch, so a hand-placed rule is the forgotten-commit
  risk again. The wrapper makes the commit structural.
- **A unit-of-work object that owns session, commit and rollback.**
  ``Session.begin()`` is not a drop-in (see Context). The wrapper is a unit of
  work for commands without a new object everyone must carry. Revisit if F1
  wants an injected object.
- **A bare** ``session.rollback()`` **on failure.** Discards pending UI edits.
  This is the reason ``_release_ui_lock`` copies and restores them. Rejected in
  favour of the savepoint.
- **Drop** ``refresh`` **with no replacement.** The first experiment's result
  would have been read as proof of safety. Two tests fail without
  ``expire(self)`` and the expiry sites in D3.
- **Keep** ``session.refresh(self)`` **in** ``save``. Same behaviour, one
  SELECT per save whether or not anyone reads the instance. Rejected for
  ``expire``.
- **A production check in** ``_release_ui_lock`` **for flushed state.** Would
  catch a forgotten commit in the field. Deferred: it needs the listeners from
  D6 installed in production. Revisit if a forgotten commit is found after
  release.

Related
=======

- Trello card "Audit 2026-11, 07/24" (F2, this decision).
- Trello card https://trello.com/c/15Ev6qSy (F1, session injection), which
  follows this.
- Audit F10 (rollback on failure), partly absorbed by D4.
- :ref:`adr_0011_runtime_session_freeze` and
  :ref:`adr_0012_explicit_runtime_session`: this ADR adds one counted lookup
  in the command wrapper and changes no other session use.
- :ref:`adr_0015_off_ui_thread` D3 (``_release_ui_lock``), the reason flushed
  but uncommitted state is unsafe.
