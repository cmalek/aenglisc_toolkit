"""Unit tests for MainWindow."""

import json
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from oeapp.commands import Command, push_command
from oeapp.db import get_runtime_session
from oeapp.models import AnnotationJson
from oeapp.models.note import Note
from oeapp.state import AppContext
from oeapp.ui.dock_title_bar import DockTitleBar
from oeapp.ui.main_window import MainWindow, Messages
from oeapp.ui.screen_fit import ScreenFit
from PySide6.QtCore import QByteArray, QPoint, QRect, QSettings, QSize, Qt
from PySide6.QtGui import QAction, QCloseEvent, QColor, QKeySequence
from PySide6.QtWidgets import QDockWidget, QLabel, QStatusBar, QWidget

from oeapp.ui.theming import DARK_PALETTE, LIGHT_PALETTE, apply_theme
from tests.conftest import create_test_project, create_test_sentence
from tests.support.pixels import _dominant_text_color, _pixel


class _OkCommand(Command):
    """Command whose ``execute`` and ``undo`` always succeed."""

    def execute(self) -> bool:
        """Succeed."""
        return True

    def undo(self) -> bool:
        """Succeed."""
        return True

    def menu_text(self) -> str:
        """Describe the command."""
        return "Ok"


@pytest.fixture
def mock_services():
    """Fixture to mock MigrationService and BackupService."""
    with (
        patch("oeapp.ui.main_window.MigrationService") as mock_mig,
        patch("oeapp.ui.main_window.BackupService") as mock_back,
    ):
        mock_mig_instance = mock_mig.return_value
        mock_mig_instance.migrate.return_value = MagicMock(
            migration_version="abc",
            app_version="1.0.0",
        )
        yield mock_mig, mock_back


@pytest.fixture
def main_window(qapp, db_session, mock_services):
    """Fixture to create a MainWindow instance with mocked services."""
    window = MainWindow(app_context=AppContext(session=db_session))
    yield window
    window.close()
    window.deleteLater()
    qapp.processEvents()


class TestMainWindowInitialization:
    """Test cases for MainWindow initialization and basic layout."""

    def test_initialization(self, main_window):
        """Test MainWindow initializes with correct basic properties."""
        assert main_window.windowTitle() == "Ænglisc Toolkit"
        assert main_window.centralWidget() is not None
        assert main_window.token_details_sidebar is not None
        assert main_window.content_layout is not None
        assert isinstance(main_window.statusBar(), QStatusBar)

    def test_show_empty_state(self, main_window):
        """Test that the empty state is shown on startup."""
        welcome_label = None
        for i in range(main_window.content_layout.count()):
            widget = main_window.content_layout.itemAt(i).widget()
            if isinstance(widget, QLabel) and "Welcome" in widget.text():
                welcome_label = widget
                break

        assert welcome_label is not None
        assert not welcome_label.isHidden()

    def test_export_old_english_persists_then_writes(
        self, main_window, db_session, tmp_path, monkeypatch
    ):
        """Export should autosave dirty sentences before writing OE text."""
        session = get_runtime_session()
        from oeapp.models.sentence import Sentence

        from tests.conftest import create_test_project, create_test_sentence

        project = create_test_project(db_session, name="Save First")
        sentence = create_test_sentence(db_session, project.id, "Hwæt.")
        main_window.app_context.current_project_id = project.id
        main_window.load_project(project)
        sentence.text_oe = "UNSAVED"
        db_session.flush()  # dirty in session; autosave/project.save must commit

        out = tmp_path / "Save_First-oe.txt"
        monkeypatch.setattr(
            "oeapp.ui.main_window.QFileDialog.getSaveFileName",
            lambda *_args, **_kwargs: (str(out), "Text Files (*.txt)"),
        )
        monkeypatch.setattr(main_window.messages, "show_warning", MagicMock())
        monkeypatch.setattr(main_window.messages, "show_information", MagicMock())
        monkeypatch.setattr(main_window.messages, "show_error", MagicMock())

        assert main_window.action_service.export_old_english_text() is True
        assert out.exists()
        assert "UNSAVED" in out.read_text(encoding="utf-8")
        db_session.expire_all()
        assert Sentence.get(sentence.id, session=session).text_oe == "UNSAVED"

    def test_export_old_english_cancel_writes_nothing(
        self, main_window, db_session, tmp_path, monkeypatch
    ):
        """Cancelling the OE export dialog should write no file."""
        from tests.conftest import create_test_project, create_test_sentence

        project = create_test_project(db_session, name="Cancel OE")
        create_test_sentence(db_session, project.id, "Hwæt.")
        main_window.app_context.current_project_id = project.id
        monkeypatch.setattr(
            "oeapp.ui.main_window.QFileDialog.getSaveFileName",
            lambda *_args, **_kwargs: ("", ""),
        )
        assert main_window.action_service.export_old_english_text() is False
        assert list(tmp_path.iterdir()) == []

    def test_export_old_english_no_sentences_warns_and_writes_nothing(
        self, main_window, db_session, tmp_path, monkeypatch
    ):
        """An empty project must warn and write no file, not an empty one."""
        from tests.conftest import create_test_project

        project = create_test_project(db_session, name="Empty OE", text="")
        main_window.app_context.current_project_id = project.id
        monkeypatch.setattr(
            "oeapp.ui.main_window.QFileDialog.getSaveFileName",
            lambda *_args, **_kwargs: (str(tmp_path / "out.txt"), "Text Files (*.txt)"),
        )
        warn = MagicMock()
        monkeypatch.setattr(main_window.messages, "show_warning", warn)
        menu = main_window.main_menu.project_menu
        menu.export_old_english_action.setEnabled(True)
        monkeypatch.setattr(
            menu,
            "update_reading_export_enabled",
            lambda _project: None,
        )

        assert main_window.action_service.export_old_english_text() is False
        assert list(tmp_path.iterdir()) == []
        warn.assert_called_once()

    def test_export_translation_persists_then_writes(
        self, main_window, db_session, tmp_path, monkeypatch
    ):
        """Export should autosave dirty translation text before writing."""
        from tests.conftest import create_test_project, create_test_sentence

        project = create_test_project(db_session, name="Translate Save")
        sentence = create_test_sentence(db_session, project.id, "Hwæt.")
        main_window.app_context.current_project_id = project.id
        main_window.load_project(project)
        sentence.text_modern = "Listen."
        db_session.flush()

        out = tmp_path / "Translate_Save-translation.txt"
        monkeypatch.setattr(
            "oeapp.ui.main_window.QFileDialog.getSaveFileName",
            lambda *_args, **_kwargs: (str(out), "Text Files (*.txt)"),
        )
        monkeypatch.setattr(main_window.messages, "show_warning", MagicMock())
        monkeypatch.setattr(main_window.messages, "show_information", MagicMock())
        monkeypatch.setattr(main_window.messages, "show_error", MagicMock())

        assert main_window.action_service.export_translation_text() is True
        assert out.exists()
        assert "Listen." in out.read_text(encoding="utf-8")

    def test_export_translation_cancel_writes_nothing(
        self, main_window, db_session, tmp_path, monkeypatch
    ):
        """Cancelling the Translation export dialog should write no file."""
        from tests.conftest import create_test_project, create_test_sentence

        project = create_test_project(db_session, name="Cancel Translation")
        sentence = create_test_sentence(db_session, project.id, "Hwæt.")
        sentence.text_modern = "Listen."
        db_session.commit()
        main_window.app_context.current_project_id = project.id
        monkeypatch.setattr(
            "oeapp.ui.main_window.QFileDialog.getSaveFileName",
            lambda *_args, **_kwargs: ("", ""),
        )
        assert main_window.action_service.export_translation_text() is False
        assert list(tmp_path.iterdir()) == []

    def test_export_translation_no_translation_warns_and_writes_nothing(
        self, main_window, db_session, tmp_path, monkeypatch
    ):
        """No Modern English text anywhere must warn and write no file."""
        from tests.conftest import create_test_project, create_test_sentence

        project = create_test_project(db_session, name="No Translation")
        create_test_sentence(db_session, project.id, "Hwæt.")
        main_window.app_context.current_project_id = project.id
        monkeypatch.setattr(
            "oeapp.ui.main_window.QFileDialog.getSaveFileName",
            lambda *_args, **_kwargs: (str(tmp_path / "out.txt"), "Text Files (*.txt)"),
        )
        warn = MagicMock()
        monkeypatch.setattr(main_window.messages, "show_warning", warn)
        menu = main_window.main_menu.project_menu
        menu.export_translation_action.setEnabled(True)
        monkeypatch.setattr(
            menu,
            "update_reading_export_enabled",
            lambda _project: None,
        )

        assert main_window.action_service.export_translation_text() is False
        assert list(tmp_path.iterdir()) == []
        warn.assert_called_once()

    def test_autosave_refreshes_translation_export_enablement(
        self, main_window, db_session
    ):
        """A plain autosave (not an export call) should refresh menu enablement."""
        from tests.conftest import create_test_project, create_test_sentence

        project = create_test_project(db_session, name="Autosave Enablement")
        sentence = create_test_sentence(db_session, project.id, "Hwæt.")
        main_window.app_context.current_project_id = project.id
        main_window.load_project(project)

        project_menu = main_window.main_menu.project_menu
        assert not project_menu.export_translation_action.isEnabled()

        sentence.text_modern = "Lo."
        db_session.flush()
        main_window.action_service.autosave()

        assert project_menu.export_translation_action.isEnabled()

    def test_export_project_json_enablement_uses_current_project_not_target(
        self, main_window, db_session, tmp_path, monkeypatch
    ):
        """
        Exporting another project (e.g. from Delete Project) must not
        disable/enable menu actions based on that other project's state.
        """
        current = create_test_project(db_session, name="Current")
        create_test_sentence(db_session, current.id, "Se cyning.")
        other = create_test_project(db_session, name="Other", text="")
        main_window.app_context.current_project_id = current.id
        main_window.load_project(current)

        project_menu = main_window.main_menu.project_menu
        assert project_menu.export_old_english_action.isEnabled()

        export_path = tmp_path / "other.json"
        monkeypatch.setattr(
            "oeapp.ui.main_window.QFileDialog.getSaveFileName",
            lambda *_args, **_kwargs: (str(export_path), "JSON Files (*.json)"),
        )
        monkeypatch.setattr(
            "oeapp.services.import_export.MigrationService.db_migration_version",
            lambda _self: "test",
        )
        monkeypatch.setattr(main_window.messages, "show_warning", MagicMock())
        monkeypatch.setattr(main_window.messages, "show_information", MagicMock())
        monkeypatch.setattr(main_window.messages, "show_error", MagicMock())

        assert main_window.action_service.export_project_json(other.id) is True

        # The current project still has sentences; enablement must reflect
        # it, not the (empty) export target.
        assert project_menu.export_old_english_action.isEnabled()

    def test_reload_project_refreshes_reading_export_enablement(
        self, main_window, db_session
    ):
        """`reload_project` (used by Append OE text) must refresh enablement."""
        project = create_test_project(db_session, name="Reload Enablement", text="")
        main_window.app_context.current_project_id = project.id
        main_window.load_project(project)

        project_menu = main_window.main_menu.project_menu
        assert not project_menu.export_old_english_action.isEnabled()

        create_test_sentence(db_session, project.id, "Hwæt.")
        db_session.commit()

        main_window.reload_project()

        assert project_menu.export_old_english_action.isEnabled()


class TestMainWindowActions:
    """Test cases for MainWindowActions logic."""

    def test_export_callback_uses_current_project(
        self, main_window, db_session, tmp_path, monkeypatch
    ):
        """Export triggered by the menu writes the active project JSON."""
        project = create_test_project(db_session, name="Active Project")
        create_test_sentence(db_session, project.id, "Se cyning.")
        main_window.app_context.current_project_id = project.id
        export_path = tmp_path / "active-project.json"
        monkeypatch.setattr(
            "oeapp.ui.main_window.QFileDialog.getSaveFileName",
            lambda *_args: (str(export_path), "JSON Files (*.json)"),
        )
        monkeypatch.setattr(
            "oeapp.services.import_export.MigrationService.db_migration_version",
            lambda _self: "test",
        )
        monkeypatch.setattr(main_window.messages, "show_warning", MagicMock())
        monkeypatch.setattr(main_window.messages, "show_information", MagicMock())
        monkeypatch.setattr(main_window.messages, "show_error", MagicMock())

        assert main_window.action_service.export_project_json(False) is True  # noqa: FBT003
        export_data = json.loads(export_path.read_text(encoding="utf-8"))
        assert export_data["project"]["name"] == "Active Project"

    def test_autosave_saves_without_note_fk_walk(self, main_window, db_session):
        """Autosave persists the project; Note validates owns 0/False coerce."""
        project = create_test_project(db_session)
        sentence = create_test_sentence(db_session, project.id, "Se cyning")
        note = Note(
            sentence_id=sentence.id,
            start_token=0,
            end_token=False,
            note_text_md="Sentence note",
            note_type="sentence",
        )
        note.save()
        assert note.start_token is None
        assert note.end_token is None

        main_window.app_context.current_project_id = project.id
        main_window.action_service.autosave()

        db_session.refresh(note)
        assert note.start_token is None
        assert note.end_token is None
        assert main_window.statusBar().currentMessage() == "Saved"

    def test_copy_annotation_state(self, main_window):
        """Test that copy_annotation updates AppContext copied annotation."""
        actions = main_window.action_service
        mock_token = MagicMock()
        mock_token.annotation = MagicMock(
            pos="N",
            gender="m",
            number="s",
            case="n",
            modern_english_meaning="king",
            root="cyning",
        )
        mock_token.annotation.to_json.return_value = {
            "pos": "N",
            "gender": "m",
            "number": "s",
            "case": "n",
            "modern_english_meaning": "king",
            "root": "cyning",
        }

        mock_card = MagicMock()
        mock_card.oe_text_edit = MagicMock()
        mock_card.oe_text_edit.current_token_index.return_value = 0
        mock_card.oe_text_edit.get_token.return_value = mock_token

        main_window.project_ui.set_selected_sentence_card(mock_card)

        assert actions.copy_annotation() is True
        assert main_window.app_context.copied_annotation is not None
        assert main_window.app_context.copied_annotation.pos == "N"
        assert (
            main_window.app_context.copied_annotation.modern_english_meaning == "king"
        )

    @patch("oeapp.state.push_command", return_value=True)
    @patch("oeapp.ui.main_window.AnnotateTokenCommand")
    def test_paste_annotation_state(self, mock_command, mock_push, main_window):
        """Test that paste_annotation uses copied app-context state."""
        actions = main_window.action_service
        copied_data = AnnotationJson(pos="V", root="gangan")
        main_window.app_context.copied_annotation = copied_data

        mock_token = MagicMock()
        mock_token.id = 123
        mock_token.annotation = None

        mock_card = MagicMock()
        mock_card.oe_text_edit = MagicMock()
        mock_card.oe_text_edit.selector = MagicMock()
        mock_card.oe_text_edit.selector.current_token_index.return_value = 0
        mock_card.oe_text_edit.get_token.return_value = mock_token
        mock_card.sentence = MagicMock()

        main_window.project_ui.set_selected_sentence_card(mock_card)
        main_window.app_context.session = MagicMock()

        with patch.object(main_window.token_details_sidebar, "render_token"):
            assert actions.paste_annotation() is True

        mock_command.assert_called_once()
        mock_push.assert_called_once_with(
            main_window.app_context.undo_stack, mock_command.return_value
        )
        assert mock_command.call_args.kwargs["after"] == copied_data.model_dump(
            exclude={"created_at", "updated_at"}
        )

    def test_status_bar_messages(self, main_window):
        """Test that Messages helper updates the status bar."""
        messages = main_window.messages
        messages.show_message("Test Message", duration=1000)
        assert main_window.statusBar().currentMessage() == "Test Message"

    def test_ensure_visible_scrolls_to_show_full_card(self, main_window):
        """ensure_visible should scroll so a fitting card is fully visible."""
        scroll_area = MagicMock()
        scrollbar = MagicMock()
        content_widget = QWidget()
        card_widget = MagicMock()

        scroll_area.widget.return_value = content_widget
        scroll_area.viewport.return_value.height.return_value = 400
        scroll_area.verticalScrollBar.return_value = scrollbar
        scrollbar.value.return_value = 0
        scrollbar.minimum.return_value = 0
        scrollbar.maximum.return_value = 1000

        card_widget.mapTo.return_value = QPoint(0, 350)
        card_widget.height.return_value = 120

        main_window.main_column = scroll_area
        main_window.ensure_visible(card_widget)

        scrollbar.setValue.assert_called_once_with(342)

    def test_autosave_noops_without_current_project(self, main_window):
        """Autosave should safely no-op when no project is active."""
        main_window.app_context.current_project_id = None
        with (
            patch("oeapp.ui.main_window.Project.get") as mock_project_get,
            patch.object(main_window.messages, "show_message") as mock_show_message,
        ):
            main_window.action_service.autosave()

        mock_project_get.assert_not_called()
        mock_show_message.assert_not_called()

    def test_on_sentence_added_defers_focus_to_new_card(self, main_window):
        """Adding a sentence should focus the new card OE editor after reload."""
        project_ui = main_window.project_ui
        main_window.app_context.current_project_id = 1

        project = MagicMock()
        existing_card = MagicMock()
        existing_card.sentence.id = 10
        new_card = MagicMock()
        new_card.sentence.id = 99

        with (
            patch("oeapp.ui.project_workspace.Project.get", return_value=project),
            patch.object(
                project_ui,
                "_reload_after_structure_change",
                return_value=True,
            ),
            patch.object(project_ui, "find_sentence_card", return_value=new_card),
            patch.object(main_window, "reload_main_window"),
            patch.object(main_window, "ensure_visible") as mock_ensure_visible,
            patch("oeapp.ui.project_workspace.QTimer.singleShot") as mock_single_shot,
        ):
            project_ui._on_sentence_added(99)

            mock_single_shot.assert_called_once()
            scheduled_delay, scheduled_callback = mock_single_shot.call_args.args
            assert scheduled_delay == 0

            scheduled_callback()
            mock_ensure_visible.assert_called_once_with(new_card)
            new_card.enter_edit_mode.assert_called_once_with()
            new_card.flash_added.assert_called_once_with()

    def test_on_structure_changed_scrolls_without_edit_mode_or_flash(self, main_window):
        """A hierarchy change should scroll to the card but not edit/flash it."""
        project_ui = main_window.project_ui
        main_window.app_context.current_project_id = 1

        project = MagicMock()
        target_card = MagicMock()
        target_card.sentence.id = 42

        with (
            patch("oeapp.ui.project_workspace.Project.get", return_value=project),
            patch.object(
                project_ui,
                "_reload_after_structure_change",
                return_value=True,
            ),
            patch.object(project_ui, "find_sentence_card", return_value=target_card),
            patch.object(main_window, "reload_main_window"),
            patch.object(main_window, "ensure_visible") as mock_ensure_visible,
            patch("oeapp.ui.project_workspace.QTimer.singleShot") as mock_single_shot,
        ):
            project_ui._on_structure_changed(42)

            reload = project_ui._reload_after_structure_change
            reload.assert_called_once_with(clear_search=True, sentence_id=42)
            mock_single_shot.assert_called_once()
            scheduled_delay, scheduled_callback = mock_single_shot.call_args.args
            assert scheduled_delay == 0

            scheduled_callback()
            mock_ensure_visible.assert_called_once_with(target_card)
            target_card.enter_edit_mode.assert_not_called()
            target_card.flash_added.assert_not_called()

    def test_load_opens_the_changed_sentences_section(self, main_window):
        """A reload that names a sentence opens that section, not the first."""
        project_ui = main_window.project_ui
        project = MagicMock()
        project.id = 3
        chapter = MagicMock()
        chapter.id = 1
        chapter.display_title = "Chapter 1"
        project.chapters = [chapter]

        with (
            patch.object(project_ui, "_chapter_and_section_ids", return_value=(4, 9)),
            patch.object(project_ui, "_open_at", return_value=True) as open_at,
            patch.object(project_ui, "_open_first_section") as open_first,
            patch.object(main_window, "_clear_search_without_focus_restore"),
        ):
            project_ui.load(project, sentence_id=15)

        open_at.assert_called_once_with(4, 9)
        open_first.assert_not_called()
        assert main_window.app_context.current_project_id == 3

    def test_reload_after_structure_change_preserves_undo_history(self, main_window):
        """Structural reload keeps the same undo stack and its history."""
        project_ui = main_window.project_ui
        main_window.app_context.current_project_id = 1
        stack = main_window.app_context.undo_stack
        push_command(stack, _OkCommand())

        project = MagicMock()

        with (
            patch("oeapp.ui.project_workspace.Project.get", return_value=project),
            patch.object(project_ui, "load"),
            patch.object(main_window, "reload_main_window"),
        ):
            assert project_ui._reload_after_structure_change(
                clear_search=False,
                message="Sentences merged",
            )

        assert main_window.app_context.undo_stack is stack
        assert stack.canUndo() is True

    def test_project_ui_selected_card_is_local_to_workspace(self, main_window):
        """Selected sentence card should be workspace-local, not app context."""
        project_ui = main_window.project_ui
        mock_card = MagicMock()

        project_ui.set_selected_sentence_card(mock_card)

        assert project_ui.get_selected_sentence_card() is mock_card
        assert main_window.action_service._selected_sentence_card() is mock_card

        project_ui.clear_selected_sentence_card()

        assert project_ui.get_selected_sentence_card() is None


class TestMainWindowHelp:
    """Test help-center wiring on the main window."""

    @patch("oeapp.ui.main_window.HelpCenterDialog")
    def test_show_help_opens_help_center_dialog(self, mock_help_dialog, main_window):
        """show_help should instantiate and show the QtHelp dialog."""
        main_window.show_help(topic="Keybindings")

        mock_help_dialog.assert_called_once_with(
            topic="Keybindings", parent=main_window
        )
        mock_help_dialog.return_value.show.assert_called_once()

    @patch("oeapp.ui.main_window.HelpCenterDialog")
    def test_show_help_reuses_existing_visible_dialog(
        self, mock_help_dialog, main_window
    ):
        """show_help should reuse and focus existing non-modal dialog."""
        existing_dialog = MagicMock()
        existing_dialog.isVisible.return_value = True
        main_window._help_dialog = existing_dialog

        main_window.show_help(topic="Keybindings")

        mock_help_dialog.assert_not_called()
        existing_dialog.show_topic.assert_called_once_with("Keybindings")
        existing_dialog.raise_.assert_called_once()
        existing_dialog.activateWindow.assert_called_once()


class TestMainWindowStartupDialogs:
    """Test cases for startup dialog logic."""

    @patch("oeapp.ui.main_window.Project.first")
    @patch("oeapp.ui.main_window.OpenProjectDialog")
    @patch("oeapp.ui.main_window.NewProjectDialog")
    def test_show_startup_dialog_with_projects(
        self, mock_new_dlg, mock_open_dlg, mock_project_first, main_window
    ):
        """Test that OpenProjectDialog is shown if projects exist."""
        mock_project_first.return_value = MagicMock()

        main_window._show_startup_dialog()

        mock_open_dlg.assert_called_once_with(main_window)
        mock_open_dlg.return_value.execute.assert_called_once()
        mock_new_dlg.assert_not_called()

    @patch("oeapp.ui.main_window.Project.first")
    @patch("oeapp.ui.main_window.OpenProjectDialog")
    @patch("oeapp.ui.main_window.NewProjectDialog")
    def test_show_startup_dialog_no_projects(
        self, mock_new_dlg, mock_open_dlg, mock_project_first, main_window
    ):
        """Test that NewProjectDialog is shown if no projects exist."""
        mock_project_first.return_value = None

        main_window._show_startup_dialog()

        mock_new_dlg.assert_called_once_with(main_window)
        mock_new_dlg.return_value.execute.assert_called_once()
        mock_open_dlg.assert_not_called()


class TestMainWindowOptimizeHooks:
    """Test startup and shutdown optimize hooks."""

    def test_startup_runs_pragma_optimize(self, qapp, db_session, mock_services):
        """MainWindow should run PRAGMA optimize after migration handling."""
        with patch("oeapp.ui.main_window.run_pragma_optimize") as mock_optimize:
            window = MainWindow(app_context=AppContext(session=db_session))
            assert mock_optimize.call_count == 1
        window.close()
        window.deleteLater()
        qapp.processEvents()

    def test_close_event_swallows_optimize_errors(
        self, qapp, db_session, mock_services
    ):
        """Close should not fail even if optimize unexpectedly raises."""
        with patch(
            "oeapp.ui.main_window.run_pragma_optimize",
            side_effect=[True, RuntimeError("boom")],
        ):
            window = MainWindow(app_context=AppContext(session=db_session))
            event = QCloseEvent()
            window.closeEvent(event)
        window.deleteLater()
        qapp.processEvents()


class TestMessagesSeverity:
    """Test cases for error/warning message severity."""

    def test_show_error_uses_critical_severity(
        self, db_session, mock_main_window, qapp
    ):
        """show_error renders with the critical icon, not the warning icon."""
        messages = Messages(mock_main_window)

        with (
            patch("oeapp.ui.main_window.QMessageBox.critical") as mock_critical,
            patch("oeapp.ui.main_window.QMessageBox.warning") as mock_warning,
        ):
            messages.show_error("disk on fire")

        mock_critical.assert_called_once()
        mock_warning.assert_not_called()


class TestEmptyStateStyling:
    """Test cases for the welcome/empty-state label styling."""

    def test_welcome_label_stylesheet_uses_valid_palette_function(self):
        """The empty-state stylesheet uses palette(), not the misspelled pallete()."""
        import oeapp.ui.main_window as main_window_module

        source = Path(main_window_module.__file__).read_text(encoding="utf-8")

        assert "pallete(" not in source


class TestNavigationButtonAffordances:
    """Test cases for chapter/section navigation button discoverability."""

    def test_navigation_buttons_have_tooltips_and_accessible_names(self, main_window):
        """Every glyph-only nav button exposes a tooltip and an accessible name."""
        expected = {
            "chapter_prev_button": "Previous chapter",
            "chapter_next_button": "Next chapter",
            "section_prev_button": "Previous section",
            "section_next_button": "Next section",
        }

        for attribute, label in expected.items():
            button = getattr(main_window, attribute)
            assert button.toolTip() == label
            assert button.accessibleName() == label


LAPTOP = ScreenFit(QRect(0, 25, 1440, 875))


@contextmanager
def _laptop_screen():
    # The offscreen screen is 800 wide, too small for content plus a dock.
    with (
        patch.object(ScreenFit, "for_launch_screen", return_value=LAPTOP),
        patch.object(ScreenFit, "for_widget", return_value=LAPTOP),
    ):
        yield


class TestDetailsDock:
    """The token details sidebar lives in a hideable, floatable dock."""

    def test_dock_identity(self, main_window):
        dock = main_window.token_details_dock
        assert dock.objectName() == "token_details_dock"
        assert dock.windowTitle() == ""
        assert dock.toggleViewAction().text() == "Word Details"
        assert main_window.dockWidgetArea(dock) == Qt.DockWidgetArea.RightDockWidgetArea
        assert dock.features() == (
            QDockWidget.DockWidgetFeature.DockWidgetClosable
            | QDockWidget.DockWidgetFeature.DockWidgetMovable
            | QDockWidget.DockWidgetFeature.DockWidgetFloatable
        )
        assert dock.allowedAreas() == (
            Qt.DockWidgetArea.LeftDockWidgetArea | Qt.DockWidgetArea.RightDockWidgetArea
        )
        assert dock.testAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow)

    def test_dock_uses_title_bar(self, main_window):
        assert isinstance(main_window.token_details_dock.titleBarWidget(), DockTitleBar)

    def test_dock_holds_the_sidebar(self, main_window):
        assert main_window.token_details_dock.widget() is (
            main_window.token_details_sidebar
        )
        assert main_window.token_details_sidebar.objectName() == "sidebar"

    def test_no_splitter(self, main_window):
        assert not hasattr(main_window, "main_splitter")

    def test_sidebar_is_not_fixed_width(self, main_window):
        sidebar = main_window.token_details_sidebar
        assert sidebar.minimumWidth() != sidebar.maximumWidth()

    def test_dock_starts_at_default_width(self, main_window, qapp):
        with _laptop_screen():
            main_window.apply_default_layout()
            main_window.show()
            qapp.processEvents()
        assert main_window.token_details_dock.width() == MainWindow.SIDEBAR_WIDTH

    def test_toggle_view_action_hides_and_shows(self, main_window, qapp):
        with _laptop_screen():
            main_window.show()
            qapp.processEvents()
        dock = main_window.token_details_dock
        dock.toggleViewAction().trigger()
        assert not dock.isVisible()
        dock.toggleViewAction().trigger()
        assert dock.isVisible()

    def test_ctrl_shift_d_is_unique(self, main_window):
        matches = [
            action
            for action in main_window.findChildren(QAction)
            if action.shortcut() == QKeySequence("Ctrl+Shift+D")
        ]
        assert len(matches) == 1

    def test_hint_shown_once_when_dock_hidden(self, main_window, qapp):
        with _laptop_screen():
            main_window.show()
            qapp.processEvents()
        main_window.token_details_dock.hide()
        with patch.object(main_window.messages, "show_message") as show:
            main_window.token_details_sidebar.rendered.emit()
            main_window.token_details_sidebar.rendered.emit()
        assert show.call_count == 1
        assert show.call_args.args[0] == MainWindow.HIDDEN_HINT
        assert main_window.token_details_dock.isHidden()

    def test_no_hint_when_dock_visible(self, main_window, qapp):
        with _laptop_screen():
            main_window.show()
            qapp.processEvents()
        with patch.object(main_window.messages, "show_message") as show:
            main_window.token_details_sidebar.rendered.emit()
        show.assert_not_called()

    def test_hint_flag_is_per_window(self, main_window, db_session, mock_services):
        main_window.token_details_dock.setHidden(True)
        with patch.object(main_window.messages, "show_message"):
            main_window.token_details_sidebar.rendered.emit()
        other = MainWindow(app_context=AppContext(session=db_session))
        try:
            other.token_details_dock.setHidden(True)
            with patch.object(other.messages, "show_message") as show:
                other.token_details_sidebar.rendered.emit()
            assert show.call_count == 1
        finally:
            other.close()
            other.deleteLater()

    def test_showing_dock_keeps_minimum_within_screen(
        self, db_session, mock_services, qapp
    ):
        narrow = ScreenFit(QRect(0, 0, 700, 600))
        windows = []
        try:
            with (
                patch.object(ScreenFit, "for_launch_screen", return_value=narrow),
                patch.object(ScreenFit, "for_widget", return_value=narrow),
            ):
                first = MainWindow(app_context=AppContext(session=db_session))
                windows.append(first)
                first.show()
                qapp.processEvents()
                first.token_details_dock.hide()
                first.closeEvent(QCloseEvent())
                window = MainWindow(app_context=AppContext(session=db_session))
                windows.append(window)
                window.show()
                qapp.processEvents()
                assert window.token_details_dock.isHidden()
                window.token_details_dock.show()
                qapp.processEvents()
                assert window.minimumSize().width() <= 700
                window.window_state.reset()
                qapp.processEvents()
                assert window.minimumSize().width() <= 700
                assert window.token_details_dock.isVisible()
        finally:
            for w in windows:
                w.close()
                w.deleteLater()
            qapp.processEvents()

    def test_dock_floats_and_redocks(self, main_window):
        dock = main_window.token_details_dock
        dock.setFloating(True)
        assert dock.isFloating()
        dock.setFloating(False)
        assert not dock.isFloating()

    def test_default_layout_redocks_floating_hidden_dock(self, main_window, qapp):
        dock = main_window.token_details_dock
        with _laptop_screen():
            main_window.show()
            qapp.processEvents()
            dock.setFloating(True)
            dock.hide()
            main_window.apply_default_layout()
            qapp.processEvents()
        assert not dock.isFloating()
        assert dock.isVisible()
        assert dock.width() == MainWindow.SIDEBAR_WIDTH

    def test_minimum_follows_dock(self, db_session, mock_services, qapp):
        # With room to spare no minimum is set: Qt's own follows the dock.
        windows = []
        try:
            for screen, check in (
                (ScreenFit(QRect(0, 0, 3000, 2000)), lambda w: w == QSize(0, 0)),
                (ScreenFit(QRect(0, 0, 400, 300)), lambda w: w.width() <= 400),
            ):
                with (
                    patch.object(ScreenFit, "for_launch_screen", return_value=screen),
                    patch.object(ScreenFit, "for_widget", return_value=screen),
                ):
                    window = MainWindow(app_context=AppContext(session=db_session))
                windows.append(window)
                assert check(window.minimumSize())
        finally:
            for window in windows:
                window.close()
                window.deleteLater()
            qapp.processEvents()


class TestWindowStatePersistence:
    """The main window saves its layout on close and restores it on launch."""

    def test_close_event_saves_layout(self, main_window):
        main_window.closeEvent(QCloseEvent())

        settings = QSettings()
        assert settings.contains("window/geometry")
        assert settings.contains("window/state")
        assert not settings.contains("window/splitter")

    def test_second_window_restores_hidden_dock(self, qapp, db_session, mock_services):
        large = ScreenFit(QRect(0, 0, 3000, 2000))
        with patch.object(ScreenFit, "for_widget", return_value=large):
            first = MainWindow(app_context=AppContext(session=db_session))
            first.show()
            qapp.processEvents()
            first.token_details_dock.hide()
            first.closeEvent(QCloseEvent())
            second = MainWindow(app_context=AppContext(session=db_session))
        try:
            assert second.token_details_dock.isHidden()
        finally:
            for window in (first, second):
                window.close()
                window.deleteLater()
            qapp.processEvents()

    def test_stale_splitter_key_is_removed_on_close(self, main_window):
        QSettings().setValue("window/splitter", QByteArray(b"x"))
        main_window.closeEvent(QCloseEvent())
        assert not QSettings().contains("window/splitter")

    def test_legacy_preferences_open_with_default_dock(
        self, qapp, db_session, mock_services
    ):
        QSettings().setValue("window/splitter", QByteArray(b"x"))
        with _laptop_screen():
            window = MainWindow(app_context=AppContext(session=db_session))
            window.show()
            qapp.processEvents()
        try:
            assert window.token_details_dock.isVisible()
            assert not window.token_details_dock.isFloating()
        finally:
            window.close()
            window.deleteLater()
            qapp.processEvents()

    def test_second_window_restores_saved_size(self, qapp, db_session, mock_services):
        large = ScreenFit(QRect(0, 0, 3000, 2000))
        with patch.object(ScreenFit, "for_widget", return_value=large):
            first = MainWindow(app_context=AppContext(session=db_session))
            first.resize(900, 560)  # default height is 720
            first.closeEvent(QCloseEvent())
            second = MainWindow(app_context=AppContext(session=db_session))
        try:
            # Height only: Qt clamps a restored width to the real screen
            # (800 px offscreen) and the window's own minimum then wins.
            assert second.height() == 560
        finally:
            for window in (first, second):
                window.close()
                window.deleteLater()
            qapp.processEvents()

    def test_default_size_fits_small_screen(self, qapp, db_session, mock_services):
        small = ScreenFit(QRect(0, 0, 1280, 720))
        with (
            patch.object(ScreenFit, "for_launch_screen", return_value=small),
            patch.object(ScreenFit, "for_widget", return_value=small),
        ):
            window = MainWindow(app_context=AppContext(session=db_session))
        try:
            assert QRect(0, 0, 1280, 720).contains(window.frameGeometry())
            assert window.width() <= 1152
        finally:
            window.close()
            window.deleteLater()
            qapp.processEvents()

    def test_apply_default_layout_is_idempotent(self, main_window):
        main_window.apply_default_layout()
        first = main_window.geometry()
        main_window.apply_default_layout()

        assert main_window.geometry() == first

    def test_close_event_saves_before_backup_timer_stops(self, main_window):
        calls = []
        timer = MagicMock()
        timer.stop.side_effect = lambda: calls.append("stop")
        main_window.backup_timer = timer
        with patch.object(
            main_window.window_state, "save", side_effect=lambda: calls.append("save")
        ):
            main_window.closeEvent(QCloseEvent())

        assert calls == ["save", "stop"]


class TestThemeRefreshReachesStaleSites:
    """
    Regression tests for D5's "no visibly stale panel" acceptance criterion.

    The former reddish helper was not the only value baked from the palette at
    construction time: verse card backgrounds, paragraph separators, and
    active per-card highlighting commands all compute a concrete color from
    the palette once and never update on their own. A live theme switch must
    re-render all of them, not just the help dialog.
    """

    def test_refresh_theme_dependent_widgets_rerenders_open_project(
        self, main_window, qapp
    ):
        """
        The theme refresh hook must re-render loaded sentence cards and
        paragraph separators, not just call the help dialog's refresh.

        Against the pre-fix code, ``refresh_theme_dependent_widgets`` never
        touches the project at all, so ``set_tokens``/``refresh_theme`` are
        never called and the separator's stylesheet is never recomputed.
        """
        main_window.app_context.current_project_id = 1

        mock_card = MagicMock()
        mock_card.sentence.id = 1
        main_window.project_ui.sentence_cards = [mock_card]

        separator = QWidget()
        style_spy = MagicMock(wraps=separator.setStyleSheet)
        separator.setStyleSheet = style_spy
        main_window.project_ui.paragraph_separators = [separator]

        main_window.refresh_theme_dependent_widgets()

        mock_card.set_tokens.assert_called_once()
        mock_card.refresh_theme.assert_called_once()
        style_spy.assert_not_called()  # separators follow the template


def _tol_close(a, b, tol=40):
    return all(abs(x - y) <= tol for x, y in zip(a.getRgb()[:3], b.getRgb()[:3]))


def _welcome_label(main_window):
    for i in range(main_window.content_layout.count()):
        widget = main_window.content_layout.itemAt(i).widget()
        if isinstance(widget, QLabel) and "Welcome" in widget.text():
            return widget
    raise AssertionError("no welcome label")


class TestMainWindowChromeStyling:
    """Main window chrome is styled by the QSS template, not inline sheets."""

    def test_widgets_carry_no_inline_stylesheet(self, main_window):
        """No chrome widget keeps an inline stylesheet."""
        main_window.show()
        assert main_window.search_counter_label.styleSheet() == ""
        assert main_window.search_counter_label.objectName() == "search_counter"
        for name in ("main_toolbar", "navigation_toolbar"):
            toolbar = main_window.findChild(QWidget, name)
            assert toolbar is not None
            assert toolbar.styleSheet() == ""
        assert main_window.token_details_sidebar.styleSheet() == ""
        welcome = _welcome_label(main_window)
        assert welcome.styleSheet() == ""
        assert welcome.property("role") == "welcome"
        assert not hasattr(MainWindow, "SIDEBAR_STYLE")

    def test_search_counter_follows_theme_accent(self, main_window):
        """Counter color is the palette accent, dark then light."""
        main_window.show()
        label = main_window.search_counter_label
        assert not _tol_close(
            QColor(DARK_PALETTE.accent), QColor(LIGHT_PALETTE.accent)
        )
        apply_theme("dark")
        assert _tol_close(_dominant_text_color(label), QColor(DARK_PALETTE.accent))
        apply_theme("light")
        assert _tol_close(_dominant_text_color(label), QColor(LIGHT_PALETTE.accent))
        assert label.font().bold()

    def test_welcome_follows_theme_body(self, main_window):
        """Welcome text uses the body text color in both themes."""
        main_window.show()
        label = _welcome_label(main_window)
        assert not _tol_close(
            QColor(DARK_PALETTE.text_body), QColor(LIGHT_PALETTE.text_body)
        )
        apply_theme("dark")
        assert _tol_close(_dominant_text_color(label), QColor(DARK_PALETTE.text_body))
        apply_theme("light")
        assert _tol_close(_dominant_text_color(label), QColor(LIGHT_PALETTE.text_body))

    def test_toolbar_borders_follow_theme(self, main_window):
        """Bottom borders: 1px divider (search), 3px accent (navigation)."""
        main_window.show()
        search = main_window.findChild(QWidget, "main_toolbar")
        nav = main_window.findChild(QWidget, "navigation_toolbar")
        assert not _tol_close(
            QColor(DARK_PALETTE.accent), QColor(LIGHT_PALETTE.accent)
        )
        assert not _tol_close(
            QColor(DARK_PALETTE.divider), QColor(LIGHT_PALETTE.divider)
        )
        for name, pal in (("dark", DARK_PALETTE), ("light", LIGHT_PALETTE)):
            apply_theme(name)
            assert _tol_close(
                _pixel(search, search.width() // 2, search.height() - 1),
                QColor(pal.divider),
            )
            assert _tol_close(
                _pixel(nav, nav.width() // 2, nav.height() - 1), QColor(pal.accent)
            )
            assert _tol_close(
                _pixel(nav, nav.width() // 2, nav.height() - 3), QColor(pal.accent)
            )

    def test_sidebar_background_is_card(self, main_window):
        """Sidebar background is the card color."""
        main_window.show()
        sidebar = main_window.token_details_sidebar
        for name, pal in (("dark", DARK_PALETTE), ("light", LIGHT_PALETTE)):
            apply_theme(name)
            assert _tol_close(_pixel(sidebar, 2, 2), QColor(pal.card))


class TestParagraphSeparatorTheming:
    """Paragraph separators are named widgets styled by the template."""

    def test_separator_is_named_and_unstyled(self, main_window, qapp):
        """Separators carry an object name and no inline stylesheet."""
        main_window.project_ui._add_paragraph_separator()
        seps = main_window.project_ui.paragraph_separators
        assert seps
        for sep in seps:
            assert sep.objectName() == "paragraph_separator"
            assert sep.styleSheet() == ""

    def test_separator_paints_theme_chip_and_follows_switch(self, main_window, qapp):
        """Background is the chip color, with divider borders, per theme."""
        main_window.project_ui._add_paragraph_separator()
        sep = main_window.project_ui.paragraph_separators[0]
        holder = [sep]  # keep the wrapper alive
        try:
            sep.setParent(None)
            sep.resize(200, 20)
            sep.show()
            apply_theme("dark")
            img = sep.grab().toImage()
            assert img.pixelColor(100, 10) == QColor(DARK_PALETTE.chip)
            assert img.pixelColor(100, 0) == QColor(DARK_PALETTE.divider)
            apply_theme("light")
            img = sep.grab().toImage()
            assert img.pixelColor(100, 10) == QColor(LIGHT_PALETTE.chip)
            assert img.pixelColor(100, 0) == QColor(LIGHT_PALETTE.divider)
        finally:
            apply_theme("dark")
            sep.hide()
            assert holder
