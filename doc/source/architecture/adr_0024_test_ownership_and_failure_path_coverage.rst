.. _adr_0024_test_ownership_and_failure_path_coverage:

=============================================================================
ADR 0024: One owner test module per production module; failure paths proven
=============================================================================

:Status: Accepted
:Date: 2026-12-02
:Accepted: 2026-12-02 (maintainer answers to O1-O5 and agreement with D2;
   see "Resolved questions")
:Revised: 2026-12-02 (after an independent adversarial review: the first draft
   misread the coverage report and declared three modules closed that are
   not; scope, targets, ownership moves and the boot-test design corrected);
   2026-12-02 (after the plan review: D4 token branches that cannot be reached
   through the public API; D4 note_dialog trigger; D5 QSettings isolation)

Context
=======

Audit finding F10 (resolve order 12 of 12 in the 2026-09-13 audit; Trello card
"12 — F10. Coverage meets 80% while high-CC failure paths and test ownership
stay fragmented") asks for a test-suite suitability sweep. The card also
carries three merged findings from the 2026-11-14 audit (its F13, F14 and
F15). The card's evidence dates from September and November. This ADR records
what the tree shows on 2026-12-02, which differs from the card in several
places.

Measured with ``coverage run --source=oeapp -m pytest`` (offscreen, line
coverage, no ``--branch``): 1901 passed, 1 skipped; 87% total (16030
statements, 2012 missed), not the card's 81%. ``pytest-cov`` is not
installed; ``coverage`` is. ``[tool.coverage.report]`` sets
``skip_covered = true``. Per-module figures below come from ``coverage report
--no-skip-covered`` and ``coverage json``, not from a filtered report.

Gaps the card names that are still open:

- ``models/token.py`` 79% (68 missed): ``Token.tokenize`` lines 821, 836-847,
  869 (hyphenated-word and leftover branches); the replace-opcode reuse logic
  at 483-486 and 502-525; note and idiom re-anchoring at 625-626, 634-648,
  656-663, 682-710 and 752-756. These are branches, not ``except``/``raise``.
- ``models/project.py`` 97%: 987-990 is the
  ``except Exception: logger.exception("project.touch_on_change.error")``
  in ``touch_project_on_change`` (not a bare ``except``); also 305-307, 606,
  664, 857, 978-980.
- ``commands/annotation.py`` 90%: ``except`` at 328, 368, 383 (rollback
  paths); also 83-84, 126, 210-213, 267.
- ``ui/application.py`` 51%: ``create_application``, lines 77-128. The name is
  ``create_application``; ``begin_session`` is already tested in-process.
- ``services/import_export.py`` 91%, ``services/backup.py`` 94%,
  ``services/pdf_engine.py`` 70%, ``services/migration.py`` 68%.
- ``ui/dialogs/note_dialog.py`` 77%. ``_on_save_clicked`` has one shared
  ``except Exception`` (line 322, ``raise`` at 325) wrapping both the
  undo-stack and the direct paths; it rolls back only ``if self.session is
  None``. ``_on_delete_clicked`` has a separate ``except`` (354, ``raise``
  356) that rolls back unconditionally. Both are uncovered.

Gaps the card names that are not what it says:

- ``ui/dialogs/delete_project.py`` is 93%. Its remaining misses (204-209,
  289-290) are a layout-clearing loop, not the destructive path;
  ``test_failed_delete_shows_the_shared_message_and_keeps_the_dialog_open``
  exists.
- Failure-path suites the card does not know about already exist:
  ``test_migration_flow.py`` (rollback, restore, crashing rollback),
  ``test_backup.py`` (failed snapshot, failed sidecar, corrupt restore),
  ``test_application_startup.py`` (lock, migrate, refused launch, one child
  process test), ``test_change_failure.py``.

Uncovered ``except``/``raise`` sites, counted with ``ast`` (``ExceptHandler``
and ``Raise`` nodes whose lines intersect the missed lines): 120 across
``oeapp/``. Per card-named module: ``import_export.py`` 14, ``migration.py``
7, ``backup.py`` 5, ``pdf_engine.py`` 6, ``note_dialog.py`` 4,
``commands/annotation.py`` 3, ``project.py`` 1. The other 80 sit mostly in
``main_window.py`` (14), ``oe_text_edit.py`` (8), ``export_pdf.py`` (6),
``log_viewer.py`` (5), ``annotation_preset_management.py`` (4),
``sentence.py`` (4), ``mixins.py`` (4) and about 20 other files.

Facts about those sites that shape the design:

- ``migration.py`` ``get_min_version_for_migration`` is called at runtime on
  project import (``import_export.py`` around lines 310 and 331), so the read
  side is product code. Only ``revision_version.py`` and ``migration.py``
  call ``update``; that write side is repo-metadata tooling guarded under
  pytest by ``_guard_repo_metadata_write_under_pytest``. The ``except
  KeyError`` at line 164 wraps a ``dict.get`` and cannot fire.
- Both product callers of ``NoteDialog`` (``NotesPanel``, ``SentenceCard``)
  pass a ``parent`` carrying ``main_window.app_context``. The dialog reads the
  undo stack only ``if parent is not None and hasattr(parent,
  "main_window")``. Existing ``test_note_dialog.py`` tests build it with
  ``session=db_session`` and no parent, which is the only user of the direct
  branches (269-281, 302-325).
- ``create_application`` calls ``begin_session`` (takes a real lock),
  constructs ``QSystemTrayIcon`` and ``MainWindow`` (opens the runtime
  database) and schedules ``window._show_startup_dialog`` with
  ``QTimer.singleShot(0, ...)``. That slot opens a modal dialog once an event
  loop runs.

Ownership, from the tree:

- 123 ``tests/test_*.py`` files; 65 have no same-named production module
  (stem compared with ``oeapp`` module basenames). Many are legitimate
  behaviour or seam suites (``test_atomicity``, ``test_refusals``,
  ``test_models_never_commit``, ``test_qt_proxy_assumptions``).
- Four regression-style files total about 430 lines:
  ``test_annotation_shift_bug.py`` (212), ``test_user_repro_clicks.py`` (43),
  ``test_selection_edges.py`` (37), ``test_token_selection_robustness.py``
  (139). ``test_annotation_shift_bug.py`` drives ``sentence.update(...)`` and
  asserts on ``Token.list`` and annotation retention: the behaviour pinned is
  ``Token.update_from_sentence``. The other three drive ``SentenceCard``.
  ``test_cursor_behavior.py`` (44) imports no ``oeapp`` code.
- Hierarchy tests: ``test_hierarchy_commands.py`` (215),
  ``test_hierarchy_models.py`` (91), ``test_hierarchy_model_methods.py``
  (155), ``test_sentence_card_hierarchy.py`` (346, a ``SentenceCard`` UI
  suite). ``test_paragraph_commands.py`` also exists.
- ``test_sentence_card.py`` is 888 lines; ``test_sentence_card_selection.py``
  is 155 and defines ``MockSentenceCard``.
- Four of the five ``tokenize`` tests at ``test_token.py:352-371`` are exact
  duplicates of ``test_token_create.py:14-38`` (simple sentence, empty,
  whitespace-only, Old English characters). The fifth,
  ``test_tokenize_with_punctuation``, is a weaker subset (``in`` where the
  other uses ``==``). In ``test_token_create.py`` the tests at 78-89
  (standalone hyphen, hyphen with spaces) duplicate each other.
- ``test_annotation_copy_paste.py`` (12 tests): the audit's own example pair
  is ``test_paste_annotation_is_redoable`` (245) against
  ``test_paste_annotation_success_and_undo`` (213).
- Some test files import each other: ``test_migration_heading_role.py`` and
  ``test_refusals.py`` import ``tests.test_headings``; ``test_migration_flow.py``
  imports ``tests.test_migration_backup_restore``.

Decision
========

D1 — Re-baseline; scope is the card-named modules, measured
-----------------------------------------------------------

Scope is the open gaps listed in Context for the modules the card names. The
card's line numbers are not used; targets are regenerated from coverage data
(D4). Items the tree shows closed (``delete_project`` destructive path,
migration rollback, backup failure, startup lock and migrate) are not
re-tested. Re-baselining happens at the start of each plan task, because the
tree moves.

The other 80 uncovered ``except``/``raise`` sites are not tested here; they
belong to the follow-up Trello card ``7LLk4ZA5`` (O5).

D2 — Ownership rule
-------------------

A test belongs to the module whose behaviour its assertions pin. This is
usually the module that defines the symbol the test calls; when a test calls
a wrapper to reach behaviour that lives in a collaborator, it belongs to the
collaborator.

1. The owner file is ``tests/test_<module>.py`` for ``oeapp/**/<module>.py``.
2. An owner may split by a public method family when it exceeds about 500
   lines, named ``test_<module>_<family>.py``. ``test_token_create.py`` and
   ``test_token_update.py`` already follow this; ``tokenize`` and the rest of
   ``Token`` live in ``test_token.py``. ``test_sentence_card_hierarchy.py`` and
   ``test_sentence_card_selection.py`` are the ``SentenceCard`` facets.
3. ``chapter``, ``section`` and ``paragraph`` models share
   ``test_hierarchy_models.py``. ``oeapp.commands.hierarchy`` keeps
   ``test_hierarchy_commands.py``. Command suites keep their own files
   (``test_paragraph_commands.py``).
4. A file named for one bug, reproduction or report (``*_bug``, ``*_repro*``,
   ``*_robustness``) is not an owner and is retired. Its cases move to the
   owner.
5. A suite named for a behaviour or a cross-module seam is allowed
   (``test_atomicity``, ``test_change_failure``, ``test_refusals``,
   ``test_models_never_commit``) provided it does not restate an owner's cases.
6. The rule governs new tests, files this card touches, and the four
   artifact-named files. It does not rename the other legitimate
   behaviour-named files; 65 of 123 files do not match a module name.
7. The rule is documented in the ``tests/conftest.py`` module docstring. No
   lint rule enforces it.

Moves (destinations named here, confirmed by the plan from imports and call
targets before each move):

- ``test_annotation_shift_bug.py`` to ``test_token_update.py``
  (``Token.update_from_sentence`` behaviour).
- ``test_user_repro_clicks.py``, ``test_selection_edges.py`` and
  ``test_token_selection_robustness.py`` to
  ``test_sentence_card_selection.py`` (about 370 lines after, under the split
  threshold).
- ``test_hierarchy_model_methods.py`` into ``test_hierarchy_models.py``.
- ``test_token_create.py`` ``TestTokenize`` to ``test_token.py``.
- ``test_cursor_behavior.py`` is deleted (O3), after the plan confirms
  nothing imports it.

A move or merge never renames a file another test imports from without
updating the importers; the plan greps ``from tests.`` first. Before merging
into a destination the plan lists fixture and helper names in both files to
prevent shadowing.

D3 — Duplicate and subset tests
-------------------------------

- Tests that differ only in literals become one ``pytest.mark.parametrize``.
  This is a review guideline in the ``tests/conftest.py`` docstring.
- ``tokenize``: the four exact duplicates exist once, in ``test_token.py``,
  parametrized; the weaker punctuation test is dropped only because the
  ``==`` version subsumes it. The two hyphen tests in ``test_token_create.py``
  are merged.
- Copy-only annotation tests are screened against paste-and-undo.
  Candidates: ``test_copy_annotation_success`` (55),
  ``test_copy_annotation_copies_none_values`` (91),
  ``test_copy_annotation_stores_annotation_json`` (131), and the redo/undo
  pair at 213 and 245. A candidate is dropped only when every assertion it
  makes is made by the test it overlaps; otherwise it is parametrized into
  it. The plan records the assertion comparison for each.
- Coverage-subset is a screening signal, not proof. Executed-line supersets
  (D6) are necessary and not sufficient: for each parametrized merge the
  number of collected cases is unchanged (``pytest --collect-only`` before
  and after, counting cases).

D4 — Failure paths: a test per site that fails when the site is removed
------------------------------------------------------------------------

Targets are generated, not hand-listed. The plan's first task runs the
``ast``/``coverage json`` script and records, per in-scope module, every
``ExceptHandler`` and ``Raise`` node whose lines intersect the missed lines.
In scope (40 sites at the 2026-12-02 baseline): ``import_export.py`` 14,
``migration.py`` 7, ``pdf_engine.py`` 6, ``backup.py`` 5, ``note_dialog.py``
4, ``commands/annotation.py`` 3, ``project.py`` 1.

Plus the ``Token`` branch sites named in Context (tokenize hyphen and
leftover branches, replace-opcode reuse, note and idiom re-anchoring), which
are branches rather than handlers; each branch is a target. Two findings
from probing the code change what "target" can mean here:

- ``notes.start_token`` and ``notes.end_token`` are foreign keys with
  ``ondelete="CASCADE"`` and the engine runs with ``foreign_keys=ON``, so a
  note whose boundary token is deleted by ``update_from_sentence`` is removed
  by the database before ``_update_notes_for_token_changes`` sees it. The
  re-anchoring and replacement branches (``token.py`` 632-648) are therefore
  unreachable through the public API; ``difflib`` matched blocks are monotone,
  so the range-swap branch (656-663) is unreachable too. These are recorded as
  dead-defensive and exempted. ``_find_replacement_tokens_for_note``
  (682-710) is a pure helper and is tested by a direct call.
- ``difflib.SequenceMatcher`` recurses into every gap, so an equal-length
  ``replace`` window never contains a surface common to both sides. The
  exact-surface anchor and similarity-reuse branches (``token.py`` 483-486,
  502-525) are reached only through ``SequenceMatcher`` autojunk: a new-side
  token list of 200 or more entries that contains a popular token. Tests for
  them construct such a sentence.

Rules:

- One target per ``ExceptHandler`` or ``Raise`` node (not per line range): a
  multi-branch range is several targets.
- A handler that cannot fire (for example ``migration.py`` ``except
  KeyError`` around ``dict.get``) is recorded as dead with its reason and
  exempted; a follow-up removes it. Dead handlers are not given a test.
- ``note_dialog.py``: the save ``except`` (322-325) and the delete ``except``
  (354-356) are separate targets. ``_on_save_clicked`` asserts that a session
  exists before its ``try``, so ``session=None`` is reachable only with a
  parent whose ``main_window.app_context`` supplies one. The rollback branch
  (``self.session is None``) is therefore tested with such a parent and
  ``dialog.undo_stack`` set to ``None`` to take the direct path. The no-rollback
  branch (injected session) is tested with the parent-less construction the
  existing tests use. One test cannot reach both. The delete target also
  asserts the rollback through a spy on the session, because "the note is still
  present" holds with or without a rollback.
- ``pdf_engine.py`` platform branches (``platform.system()`` and
  ``machine()``) are tested by faking the ``platform`` module at the process
  boundary. Unsupported-platform and missing-bundle ``raise`` sites are tested
  for all branches the code contains.
- A test may fake external boundaries (filesystem errors, ``subprocess``,
  ``platform``, the clock, ``QMessageBox``). It may not replace a function of
  the unit under test.
- Assertions are on behaviour: exception type, rolled-back database state,
  user-visible dialog calls, emitted signals. They reference ADR 0023's
  failure-message constants where those exist and do not copy message text.

D5 — ``create_application`` boot test
-------------------------------------

One test runs ``create_application()`` offscreen in a child process, because
a second ``QApplication`` cannot exist in the test process. It follows
``test_refused_launch_in_a_child_process_leaves_the_data_dir_untouched``:
isolated interpreter, minimal environment, and no access to the real user
state. The child sets:

- ``QT_QPA_PLATFORM=offscreen``, and a QSettings redirect applied in the child
  before ``create_application()``: ``QSettings.setDefaultFormat(IniFormat)``
  and ``QSettings.setPath(IniFormat, UserScope, <temp>)``, as
  ``tests/conftest.py`` does. Pointing ``HOME`` at a temp directory does not
  isolate QSettings on macOS (preferences go through ``cfprefsd``; a probe
  wrote to the real ``~/Library/Preferences``). The child boot writes
  ``app/current_version``, ``backup/last_backup_time`` and
  ``migration/last_working_version``, which would overwrite the maintainer's
  real preferences;
- no ``PYTHONPATH`` (``-I`` ignores it); the child inserts the repository root
  into ``sys.path`` as the existing child test does;
- ``AENGLISC_TOOLKIT_DB_PATH`` and ``AENGLISC_TOOLKIT_DATA_PATH`` in a temp
  directory, and a lock path in that directory (the in-process test patches
  ``lock_path_for``; the child applies the same patch).

The child replaces ``MainWindow._show_startup_dialog`` with a recorder before
calling ``create_application()``, then calls ``processEvents()`` once (no event
loop, so nothing blocks). ``create_application()`` returns only the
``QApplication``; the child finds the window through ``app.topLevelWidgets()``.
The parent asserts on the child's output: exit code 0; a ``QApplication``
returned; application name and version set; a visible ``MainWindow``; the
recorder called once; the ``QSettings`` file name lies under the temp
directory. A probe on 2026-12-02 ran such a child in about 1.5 seconds with
``QSystemTrayIcon.showMessage`` working offscreen, so no Qt stub is expected.
Coverage of the child is not collected; the evidence is the mutants (D6).

``main.py`` lines 14-18 (``setproctitle`` fallback) and 27-28 (``__main__``
guard), get no test. ``types.py`` (two statements of type alias) is added to
``[tool.coverage.run] omit`` (O4).

D6 — Evidence for "done"
------------------------

- Baseline and final runs use the same command (``coverage run
  --source=oeapp -m pytest``, line coverage). Per production module touched
  by a move, merge or drop, the executed-line set from ``coverage json`` is a
  superset of the baseline. This guards against lost coverage; it does not
  prove assertions are preserved, which D3 handles per test.
- Collected-case counts before and after, per merged file.
- For each D4 target, one manual mutant: neutralise the branch, observe a
  test fail, restore, observe green. The plan records target, mutant, failing
  test. Each mutant is applied to a production file that has no other edit in
  this card; the restore is ``git checkout -- <file>`` followed by
  ``git diff --exit-code -- <file>``. A mutant is never left in place when a
  task ends.
- Full suite: no new failure after each task and after the last edit. After
  moves, the suite is run twice to compare pass counts; order dependence is
  not otherwise tested.
- ``ruff`` and ``mypy`` on touched files, ``make napoleon-gate`` when
  non-test Python was edited, ``graphify update .`` after edits.

D7 — Explicit exclusions
------------------------

- No coverage threshold, ratchet or CI gate (the audit's F16).
- No new dependency: no ``pytest-cov``, ``pytest-randomly``, mutation tool or
  ``pytest-xdist``. A random-order plugin is added only if a flake is shown.
- ``MigrationMetadataService.update`` and ``FieldMappingService`` (repo
  metadata tooling) are not tested (O2).
- No production behaviour change. The only non-test edit is the ``omit``
  entry in ``pyproject.toml`` (O4). A defect a test exposes is filed and fixed
  under its own card unless it blocks the test. Removal of dead handlers is a
  follow-up.
- No wholesale rename of test files and no ``tests/`` tree mirroring
  ``oeapp/``.

Consequences
============

- A contributor fixing tokenization has one file to open. Bug fixes land as
  cases in the owner.
- Test count falls; collected cases for merged parametrized groups do not,
  and executed lines of the touched modules do not.
- Total coverage rises as a side effect. It is not the goal and not a done
  condition.
- The artifact-named files disappear. ``git log --follow`` works for the file
  that survives a merge; the merged-in file's history restarts at the move
  commit.
- Failure-path tests couple to behaviour, not to message text.
- The D5 test costs a child process per run; the plan measures it rather than
  assuming a figure.
- 80 uncovered ``except``/``raise`` sites outside the card's modules stay
  uncovered until a follow-up card.
- ``NoteDialog``'s direct branches stay in the product and are exercised only
  through the parent-less construction the existing tests use.

Alternatives considered
=======================

- **Gap tests only, no reorganisation.** Cheapest. Rejected: the card's F15
  evidence says fixes keep adding files because ownership is unclear.
- **Mirror ``oeapp/`` as a ``tests/`` tree.** Rejected: it moves 123 files,
  breaks imports and fixtures, and the card scopes out renaming every file.
- **Test all 120 uncovered sites.** Rejected here: it is a different size of
  card, and most of the 80 are outside what the card names.
- **Coverage floor in CI.** Rejected: the card forbids a coverage number as
  done, and a floor rewards assertion-free tests.
- **``pytest-randomly`` now.** Rejected: no flake shown.
- **Delete ``NoteDialog``'s no-undo-stack branches here.** Deferred: a
  product change.

Resolved questions
==================

Answered by the maintainer on 2026-12-02.

O1. ``NoteDialog`` direct (no undo stack) branches are tested through the
parent-less construction (and, for the rollback branch, a parent carrying
``app_context``; see D4); no product change here. A separate card may delete
them if the product never reaches them.

O2. Repo-metadata tooling in ``migration.py`` is left untested.

O3. ``test_cursor_behavior.py`` is deleted. It tests Qt, not ``oeapp``. The
plan confirms no other test imports from it.

O4. ``types.py`` is omitted from coverage through ``[tool.coverage.run]
omit`` in ``pyproject.toml``. This is the one non-test file this card edits;
it is configuration, so the Python quality gate does not apply to it.

O5. The other 80 uncovered ``except``/``raise`` sites go to a follow-up Trello
card (created 2026-12-02 in Backlog). The plan keeps no backlog table beyond a
pointer to that card.

Related
=======

- :ref:`adr_0023_transaction_ownership` — failure-message and rollback
  contract that D4 tests exercise.
- Audit findings F10 (2026-09-13) and F13, F14, F15 (2026-11-14), Trello card
  ``i84WdtPM``.
