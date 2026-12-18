"""
Shared pytest fixtures and test helpers for Ænglisc Toolkit tests.

Test ownership (adr_0024 D2): a test lives in ``test_<module>.py`` for the
module whose behaviour its assertions pin; split large owners into
``test_<module>_<family>.py``; mirror the source hierarchy (cohort). No
``*_bug``/``*_repro*``/``*_robustness`` files. Behaviour/seam suites are
allowed if they restate no owner's assertions. The rule governs new tests and
touched files. D3: tests differing only in literals are parametrized.
"""

import os
import sys

# Set QT_QPA_PLATFORM to offscreen for headless environments (like tests)
# This must be done BEFORE any PySide6 modules are imported
if "QT_QPA_PLATFORM" not in os.environ:
    os.environ["QT_QPA_PLATFORM"] = "offscreen"

import tempfile
from pathlib import Path
from collections.abc import Iterator
from typing import Any, Final
from unittest.mock import MagicMock, patch

import structlog.testing

# Set a temporary database path for tests before any other imports
# This prevents oeapp.db from trying to create a directory in the user's home
if "AENGLISC_TOOLKIT_DB_PATH" not in os.environ:
    _temp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    _temp_db.close()
    os.environ["AENGLISC_TOOLKIT_DB_PATH"] = _temp_db.name

# Set a temporary app data path for tests
if "AENGLISC_TOOLKIT_DATA_PATH" not in os.environ:
    import tempfile

    os.environ["AENGLISC_TOOLKIT_DATA_PATH"] = tempfile.mkdtemp()

# Redirect QSettings away from the real ~/Library/Preferences plist. Must run
# before any QSettings() is constructed. IniFormat is the default so the
# NativeFormat (plist) backend is never used.
from PySide6.QtCore import QCoreApplication, QSettings

_TEST_SETTINGS_DIR = tempfile.mkdtemp(prefix="oeapp-qsettings-")
QSettings.setDefaultFormat(QSettings.Format.IniFormat)
for _scope in (QSettings.Scope.UserScope, QSettings.Scope.SystemScope):
    QSettings.setPath(QSettings.Format.IniFormat, _scope, _TEST_SETTINGS_DIR)
QCoreApplication.setOrganizationName("oeapp-tests")
QCoreApplication.setApplicationName("oeapp-tests")

from oeapp.services.logs import configure_logging

configure_logging()

import pytest
from oeapp.db import clear_runtime_session, get_runtime_session, set_runtime_session
from oeapp.models import *
from oeapp.state import AppContext
from oeapp.ui.sentence_selection import SentenceSelection
from PySide6.QtGui import QUndoStack
from PySide6.QtWidgets import QDockWidget, QMenuBar, QWidget

# CRITICAL: Create QApplication BEFORE any Qt imports to prevent segmentation faults
# This must happen at module import time, before any test modules are imported
# Qt requires QApplication to exist before any Qt widgets can be used
try:
    from PySide6.QtWidgets import QApplication

    # Ensure QApplication exists before any test imports
    # This prevents segfaults when test modules import Qt widgets during collection
    if QApplication.instance() is None:
        # Create QApplication with minimal args to avoid requiring display
        # Use sys.argv if available, otherwise empty list
        import sys

        app_args = sys.argv if hasattr(sys, "argv") else []
        _ = QApplication(app_args)
except (ImportError, RuntimeError):
    # If Qt is not available or can't be initialized, that's okay
    # Some tests mock Qt, so we can't require it here
    pass

from oeapp.db import Base, create_engine_with_path
from oeapp.models.project import Project
from oeapp.models.sentence import Sentence
from oeapp.models.token import Token
from oeapp.services.migration import MigrationService
from oeapp.ui.edit_mode_guard import EditModeGuard
from oeapp.ui.section_navigator import SectionNavigator
from oeapp.ui.token_actions import TokenActionMenu
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker
from tests.support.unit_of_work import (
    assert_unit_of_work_closed,
    track_unit_of_work,
)


@pytest.fixture(scope="session")
def qapp():
    """Create QApplication instance for testing PySide6 widgets."""
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


@pytest.fixture(autouse=True, scope="session")
def isolate_qsettings():
    """
    Redirect ``QSettings`` to a temporary directory for the whole test session.

    The test process never calls ``create_application()``, so it never sets
    an organization/application name. That currently makes ``QSettings()``
    land in a generic, unrelated preferences file rather than the
    maintainer's real ``com.chris-malek.AEnglisc Toolkit`` preferences -- but
    that safety is accidental, not structural. Any test (or code under test)
    that calls ``QCoreApplication.setOrganizationName``/``setApplicationName``
    would immediately start reading/writing the maintainer's live settings.

    Forcing ``IniFormat`` and pointing it at a temp directory makes the
    isolation explicit and independent of what name the application happens
    to be running under. ``NativeFormat`` is deliberately not used here: on
    macOS it is backed by CFPreferences, which ignores ``QSettings.setPath``
    entirely, so it could not be redirected this way.

    Returns:
        None

    """
    from PySide6.QtCore import QSettings

    # Reuse the module-level dir so this and ``isolated_qsettings`` agree.
    tmp_dir = _TEST_SETTINGS_DIR
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, tmp_dir)
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.SystemScope, tmp_dir)


@pytest.fixture(autouse=True)
def isolated_qsettings():
    """Give every test an empty, temp-dir-backed QSettings store."""
    settings = QSettings()
    assert settings.fileName().startswith(_TEST_SETTINGS_DIR), (
        f"QSettings resolves outside the test dir: {settings.fileName()}"
    )
    settings.clear()
    settings.sync()
    yield
    QSettings().clear()


@pytest.fixture(autouse=True, scope="session")
def isolate_theme_assets(tmp_path_factory):
    """
    Point the theme singleton's SVG assets at a pytest temp directory.

    ``theme()`` otherwise writes its generated SVGs under the real per-user
    cache directory. ``default_assets_dir`` itself is left untouched, so its
    own tests still exercise the real function.
    """
    from oeapp.ui import theming

    assets = tmp_path_factory.mktemp("theme-assets")
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(theming, "default_assets_dir", lambda: assets)
        yield assets


@pytest.fixture(autouse=True)
def reset_theme_after_test():
    """Restore the dark palette so theme state never leaks between tests."""
    yield
    from oeapp.ui import theming

    if theming._THEME is not None and theming.theme()._setting != "dark":
        theming.apply_theme("dark")


@pytest.fixture(autouse=True)
def disable_autosave_by_default(request, monkeypatch):
    """
    Disable autosave triggers unless a test explicitly opts in.

    Opt-in tests should use ``@pytest.mark.enable_autosave``.
    """
    if request.node.get_closest_marker("enable_autosave"):
        return

    from oeapp.services.autosave import AutosaveService

    def _disabled_trigger(self):
        self.cancel()

    monkeypatch.setattr(AutosaveService, "trigger", _disabled_trigger)


@pytest.fixture(autouse=True)
def never_block_on_the_quit_prompt(monkeypatch):
    """
    Answer the close-time "changes could not be saved" prompt with Quit.

    A window closed at teardown whose save fails must not block the suite on a
    real modal box. Quit is the pre-ADR 0023 D10 behaviour; tests of the
    prompt itself patch it again.
    """
    monkeypatch.setattr(
        "oeapp.ui.main_window.confirm_quit_with_unsaved", lambda _parent: True
    )


@pytest.fixture
def db_session():
    """Create a temporary database and session for testing."""
    temp_db = tempfile.NamedTemporaryFile(mode="w", delete=False, suffix=".db")
    temp_db.close()
    db_path = Path(temp_db.name)

    engine = create_engine_with_path(db_path)
    Base.metadata.create_all(engine)
    SessionFactory = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = SessionFactory()
    set_runtime_session(session)
    session.info["db_path"] = db_path
    track_unit_of_work(session)

    yield session

    try:
        from PySide6.QtWidgets import QApplication, QWidget

        app = QApplication.instance()
        if app is not None:
            for widget in app.topLevelWidgets():
                if not isinstance(widget, QWidget):
                    continue  # a stale wrapper (e.g. a QWidgetItem) after a failed test
                try:
                    widget.close()
                    widget.deleteLater()
                except RuntimeError:
                    continue
            app.processEvents()
    except RuntimeError:
        pass

    session.close()
    engine.dispose()
    os.unlink(temp_db.name)
    clear_runtime_session(close=False)


@pytest.fixture
def fresh_session(db_session):
    """Yield a Session on its own connection to the same file database."""
    engine = create_engine_with_path(db_session.info["db_path"])
    session = sessionmaker(autocommit=False, autoflush=False, bind=engine)()
    yield session
    session.close()
    engine.dispose()


@pytest.fixture
def sample_project(db_session):
    """Create a sample project with default text."""
    session = get_runtime_session()
    return Project.create(
        text="Se cyning", name=f"Sample Project {id(db_session)}", session=session
    )


@pytest.fixture
def sample_sentence(db_session, sample_project):
    """Get the first sentence of the sample project."""
    session = get_runtime_session()
    if sample_project.sentences:
        return sample_project.sentences[0]
    return Sentence.create(
        project_id=sample_project.id,
        display_order=1,
        text_oe="Se cyning",
        session=session,
    )


@pytest.fixture
def mock_main_window(db_session):
    """Create a mock main window with session."""
    main_window = MockMainWindow(db_session)
    return main_window


@pytest.fixture
def command_setup(db_session):
    """Set up test database and base objects."""
    session = get_runtime_session()
    # Create test project and sentence
    project = Project(name="Test Project")
    project.save()
    project_id = project.id

    sentence = Sentence.create(
        project_id=project_id, display_order=1, text_oe="Se cyning", session=session
    )
    sentence.text_modern = "The king"
    sentence.save()

    tokens = Token.list(sentence.id, session=session)
    token_id = tokens[0].id

    # Use an undo stack with a small limit for tests
    undo_stack = QUndoStack()
    undo_stack.setUndoLimit(10)
    return {
        "session": db_session,
        "project_id": project_id,
        "sentence_id": sentence.id,
        "token_id": token_id,
        "undo_stack": undo_stack,
    }


@pytest.fixture
def project_and_sentence(db_session):
    """Create a test project and sentence."""
    session = get_runtime_session()
    # Create project
    project = Project(name="Test Project")
    db_session.add(project)
    db_session.flush()

    # Create sentence
    sentence = Sentence.create(
        project_id=project.id, display_order=1, text_oe="Se cyning", session=session
    )

    return project.id, sentence.id


# Test helper classes


class MockMainWindow(QWidget):
    """Mock main window that inherits from QWidget."""

    def __init__(self, session):
        super().__init__()
        self.show_information = MagicMock()
        self.show_warning = MagicMock()
        self.show_error = MagicMock()
        self.app_context = AppContext(session=session)
        self.app_context.set_main_window(self)
        self.app_context.current_project_id = None

        self.token_details_dock = QDockWidget("Word Details", self)
        self.menuBar = MagicMock()
        self.menuBar.return_value = QMenuBar()

        self.token_details_sidebar = MagicMock()
        self.breadcrumb = MagicMock()
        self.navigator = SectionNavigator(self)
        self.sentence_cards = []
        self.clear_selected_tokens = MagicMock()
        self.project_ui = _MockProjectUI()
        # The real guard over this window's cards, as MainWindow builds it.
        self.edit_guard = EditModeGuard(
            lambda: self.sentence_cards, MagicMock(), MagicMock(), "Finish editing"
        )

        self.messages = MagicMock()
        self.messages.show_information = MagicMock()
        self.messages.show_warning = MagicMock()
        self.messages.show_error = MagicMock()
        self.messages.show_information = MagicMock()

        self.backup_service = MagicMock()
        self.action_service = MagicMock()
        self.token_actions = TokenActionMenu(
            self.action_service, lambda: self.app_context.current_project_id
        )
        self.focus_search_input = MagicMock()
        self.search_controller = MagicMock()
        self.backup_service = MagicMock()
        self.save_project = MagicMock()
        self.export_project_docx = MagicMock()
        self.new_project = MagicMock()
        self.open_project = MagicMock()
        self.delete_project = MagicMock()
        self.append_text = MagicMock()
        self.backup_now = MagicMock()
        self.restore_backup = MagicMock()
        self.discard_unsaved_work = MagicMock()
        self.view_backups = MagicMock()
        self.show_settings = MagicMock()
        self.show_help = MagicMock()
        self.show_restore_dialog = MagicMock()
        self.show_backups_dialog = MagicMock()
        self.import_project_json = MagicMock()
        self.export_project_json = MagicMock()
        self.show_settings_dialog = MagicMock()
        self.load_project = MagicMock()
        self.reload_project = MagicMock()
        self.refresh_project = MagicMock()
        self.setWindowTitle = MagicMock()


class _MockProjectUI:
    """Minimal workspace selection holder for tests."""

    def __init__(self) -> None:
        self.selection = SentenceSelection()

    def get_selected_sentence_card(self):
        """Return selected sentence card for action tests."""
        return self.selection.current


@pytest.fixture
def mock_services():
    """Mock MigrationService and BackupService."""
    with (
        patch("oeapp.ui.main_window.MigrationService") as mock_mig,
        patch("oeapp.ui.main_window.BackupService") as mock_back,
    ):
        mock_mig.return_value.migrate.return_value = MagicMock(
            migration_version="abc", app_version="1.0.0"
        )
        yield mock_mig, mock_back


@pytest.fixture
def loaded_window(qapp, db_session, mock_services):
    """Show a MainWindow with a three-sentence project loaded."""
    from oeapp.ui.main_window import MainWindow  # noqa: PLC0415

    session = get_runtime_session()
    project = Project.create(
        text="Se cyning cōm. Hē wæs gōd. Þā ēode hē.",
        name=f"Loaded Window {id(db_session)}",
        session=session,
    )
    session.commit()
    window = MainWindow(app_context=AppContext(session=db_session))
    window.app_context.current_project_id = project.id
    window.load_project(project)
    window.show()
    window.activateWindow()
    qapp.processEvents()
    yield window
    window.close()
    window.deleteLater()
    qapp.processEvents()


# Test helper functions (not fixtures, but available for import)


def create_test_project(
    session, name=None, text="", source=None, translator=None, notes=None
):
    """
    Helper to create a project with defaults.

    Args:
        session: SQLAlchemy session
        name: Project name (if None, generates unique name)
        text: Old English text (defaults to empty to avoid creating sentences)
        source: Bibliographic source
        translator: Translator name
        notes: Project notes

    Returns:
        Created Project instance

    """
    if name is None:
        name = f"Test Project {id(session)}"

    # If text is empty, Project.create won't create any chapters/sections/paragraphs
    # We need to ensure they exist even for empty projects
    project = Project.create(
        text=text,
        name=name,
        source=source,
        translator=translator,
        notes=notes,
        session=session,
    )

    if not text:
        from oeapp.models.chapter import Chapter
        from oeapp.models.paragraph import Paragraph
        from oeapp.models.section import Section

        chapter = Chapter(project_id=project.id, number=1)
        session.add(chapter)
        session.flush()
        section = Section(chapter_id=chapter.id, number=1)
        session.add(section)
        session.flush()
        paragraph = Paragraph(section_id=section.id, order=1)
        session.add(paragraph)
        session.flush()

    # Models flush and never commit (ADR 0023); the helper commits so the rows
    # survive a rollback and are visible to a second session.
    session.commit()
    return project


def create_test_sentence(
    session, project_id=None, text="Se cyning", display_order=1, paragraph_id=None
):
    """
    Helper to create a sentence with defaults.

    Args:
        session: SQLAlchemy session
        project_id: Project ID (if None, creates a new project)
        text: Old English text
        display_order: Display order (will be incremented if conflict exists)
        paragraph_id: Paragraph ID

    Returns:
        Created Sentence instance

    """
    # If project_id not specified, create a new project
    if project_id is None:
        project = create_test_project(session, name=f"Test Project {id(session)}")
        project_id = project.id

    # Check if a sentence with this display_order already exists
    existing = session.scalar(
        select(Sentence).where(
            Sentence.project_id == project_id, Sentence.display_order == display_order
        )
    )
    if existing is not None:
        # Find the next available display_order
        all_sentences = Sentence.list(project_id, session=session)
        if all_sentences:
            display_order = max(s.display_order for s in all_sentences) + 1
        else:
            display_order = 1

    # Ensure we have a paragraph if not provided
    if paragraph_id is None:
        from oeapp.models.chapter import Chapter
        from oeapp.models.paragraph import Paragraph
        from oeapp.models.section import Section

        project = session.get(Project, project_id)
        if not project.chapters:
            chapter = Chapter(project_id=project_id, number=1)
            session.add(chapter)
            session.flush()
            section = Section(chapter_id=chapter.id, number=1)
            session.add(section)
            session.flush()
            paragraph = Paragraph(section_id=section.id, order=1)
            session.add(paragraph)
            session.flush()
            paragraph_id = paragraph.id
        else:
            paragraph_id = project.chapters[0].sections[0].paragraphs[0].id

    sentence = Sentence.create(
        project_id=project_id,
        display_order=display_order,
        text_oe=text,
        paragraph_id=paragraph_id,
        session=session,
    )
    # Models flush and never commit (ADR 0023); see create_test_project.
    session.commit()
    return sentence


def create_test_token(
    session, sentence_id, surface="cyning", order_index=0, lemma=None
):
    """
    Helper to create a token with defaults.

    Args:
        session: SQLAlchemy session
        sentence_id: Sentence ID
        surface: Token surface form
        order_index: Order index in sentence
        lemma: Optional lemma

    Returns:
        Created Token instance

    """
    token = Token(
        sentence_id=sentence_id,
        order_index=order_index,
        surface=surface,
        lemma=lemma,
    )
    token.save()
    return token


@pytest.fixture
def mock_migration_services():
    """Create mocked migration services for tests that need ProjectImporter."""
    mock_backup = MagicMock()
    mock_engine = MagicMock()
    mock_metadata = MagicMock()

    migration_service = MigrationService(
        backup_service=mock_backup,
        engine=mock_engine,
        migration_metadata_service=mock_metadata,
    )

    return migration_service, mock_metadata


#: Test modules whose tests must leave no flushed-but-uncommitted work.
UOW_GUARDED_MODULES: Final[frozenset[str]] = frozenset(
    {
        "test_annotation_commands",
        "test_full_translation_rows",
        "test_note_numbering",
        "test_chapter_table_builder",
        "test_position_map",
        "test_chapter_text_edit",
        "test_chapter_stack",
        "test_full_translation_parity",
        "test_search_hits",
        "test_commands",
        "test_edit_mode_guard",
        "test_single_token_highlight",
        "test_refusals",
        "test_hierarchy_commands",
        "test_paragraph_commands",
        "test_sentence_commands",
        "test_stack_maintenance",
        "test_undo_command",
        "test_wyrdcraeft_ingest",
        "test_import_export",
        "test_service_boundaries",
        "test_atomicity",
        "test_edit_project_dialog",
        "test_project_info_dialog",
        "test_delete_project_dialog",
        "test_note_dialog",
        "test_remembered_annotations_dialog",
        "test_annotation_integration",
        "test_append_text_dialog",
        "test_backup",
        "test_backups_view_dialog",
        "test_edit_menu",
        "test_highlight_layers",
        "test_highlighting",
        "test_import_project_dialog",
        "test_main_window",
        "test_migration_failure_dialog",
        "test_new_project_dialog",
        "test_remembered_annotation_table_model",
        "test_restore_dialog",
        "test_sentence_card",
        "test_session_task",
        "test_settings_dialog",
        "test_state",
        "test_translation_undo_keys",
        "test_typed_run",
        "test_go_menu",
        "test_search_field",
        "test_autosave",
        "test_unknown_revision_dialog",
        "test_project_list_panel",
        "test_open_project_dialog",
        "test_idioms",
        "test_full_translation_window",
        "test_export_reading_text",
        "test_export_pdf",
        "test_export_docx",
        "test_annotation_propagation",
        "test_remembered_annotations",
        "test_annotation_preset_service",
        "test_annotation_apply_service",
        "test_headings",
        "test_notes_panel",
        "test_sentence_card_hierarchy",
        "test_annotation_preset_management_dialog",
        "test_annotation_modal",
        "test_change_failure",
        "test_save_truthfulness",
        "test_dialog_theme_inheritance",
        "test_dim_theme_windows",
        "test_undo_navigation",
        "test_wrapped_line_edit",
        "test_application_capture_build",
    }
)

#: Modules that use commands/services/dialogs but flush by design, with reasons.
UOW_EXEMPT_REASONS: Final[dict[str, str]] = {
    "test_command_unit_of_work": (
        "deliberately breaks commit/rollback to test the wrapper's failure handling"
    ),
}

#: Names of the exempt modules.
UOW_EXEMPT_MODULES: Final[frozenset[str]] = frozenset(UOW_EXEMPT_REASONS)


@pytest.fixture(autouse=True)
def _assert_unit_of_work_closed_at_teardown(request):
    """Fail a guarded module's test that leaves flushed work uncommitted."""
    module = request.module.__name__.rsplit(".", 1)[-1]
    if module not in UOW_GUARDED_MODULES or "db_session" not in request.fixturenames:
        yield
        return
    # Request db_session here so it is torn down after this fixture.
    session = request.getfixturevalue("db_session")
    yield
    try:
        assert_unit_of_work_closed(session)
    except AssertionError as exc:
        msg = (
            f"{module}::{request.node.name} left flushed changes uncommitted "
            "(ADR 0023 D6): add a boundary commit in production code or "
            "commit in the test's setup helper"
        )
        raise AssertionError(msg) from exc


@pytest.fixture
def make_card(db_session, mock_main_window, qtbot):
    """Return a factory building a SentenceCard outside a workspace."""
    from oeapp.ui.sentence_card import SentenceCard

    def _make(text="Se cyning cōm. Hē wæs gōd.", index=0, selection=None):
        project = create_test_project(db_session, text=text)
        card = SentenceCard(
            project.sentences[index],
            undo_stack=QUndoStack(),
            main_window=mock_main_window,
            selection=selection,
        )
        qtbot.addWidget(card)
        return card

    return _make


@pytest.fixture
def make_verse_card(db_session, mock_main_window, qtbot):
    """Return a factory building a SentenceCard for a five-line verse sentence."""
    from oeapp.ui.sentence_card import SentenceCard

    def _make(text="l1\nl2\nl3\nl4\nl5"):
        project = create_test_project(db_session, text="Se cyning cōm.")
        sentence = project.sentences[0]
        sentence.text_oe = text
        sentence.verse_line_start = 1
        sentence.verse_line_end = 5
        card = SentenceCard(
            sentence, undo_stack=QUndoStack(), main_window=mock_main_window
        )
        qtbot.addWidget(card)
        return card

    return _make


@pytest.fixture
def make_card_with_notes(make_card, db_session):
    """Return a factory building a SentenceCard whose sentence has two notes."""
    from oeapp.models.note import Note

    def _make(text="Se cyning cōm. Hē wæs gōd."):
        card = make_card(text=text)
        sentence = card.sentence
        token = sentence.tokens[0]
        for body in ("First note", "Second note"):
            Note(
                sentence_id=sentence.id,
                start_token=token.id,
                end_token=token.id,
                note_text_md=body,
            ).save()
        get_runtime_session().commit()  # setup: models flush, the test commits
        card.notes_panel.update_notes()
        return card

    return _make


@pytest.fixture
def highlight_card(db_session, qapp, qtbot, mock_main_window):
    """A rendered sentence card: Se (0-2), cyning (3-9), fēoll (10-15)."""
    from oeapp.ui.sentence_card import SentenceCard

    project = create_test_project(db_session, name="Layers", text="Se cyning fēoll.")
    card = SentenceCard(
        project.sentences[0],
        undo_stack=QUndoStack(),
        main_window=mock_main_window,
        parent=None,
    )
    qtbot.addWidget(card)
    card.oe_text_edit.render_readonly_text()
    return card


@pytest.fixture
def card(highlight_card):
    """Alias of :func:`highlight_card`."""
    return highlight_card


@pytest.fixture
def annotate_tokens(db_session):
    """Return a helper creating annotations: ``(card, {index: {field: value}})``."""
    from oeapp.models.annotation import Annotation

    def _annotate(card, fields_by_index):
        tokens = card.oe_text_edit.tokens
        for index, fields in fields_by_index.items():
            token = tokens[index]
            token.annotation = Annotation(token_id=token.id, **fields)
        db_session.commit()
        annotations = {t.id: t.annotation for t in tokens if t.id}
        card.oe_text_edit.annotations = annotations
        card.sentence_highlighter.annotations = annotations

    return _annotate


@pytest.fixture
def use_theme():
    """Return a function switching the app theme (the only test-side switch)."""
    from oeapp.ui.theming import apply_theme

    def _use(name):
        apply_theme(name)

    return _use


@pytest.fixture
def events() -> Iterator[list[Any]]:
    """
    Collect structlog events emitted during a test.

    Yields:
        The live list of event dicts (``event``, ``log_level`` and the bound
        key/values).

    """
    with structlog.testing.capture_logs() as captured:
        yield captured
