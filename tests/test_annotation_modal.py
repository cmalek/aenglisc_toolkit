"""Unit tests for AnnotationModal and related POS field classes."""

import weakref
from unittest.mock import MagicMock, patch

import pytest
from oeapp.db import get_runtime_session
from oeapp.models import Annotation, Idiom
from oeapp.models.annotation_preset import AnnotationPreset
from oeapp.models.remembered_annotation import RememberedAnnotation
from oeapp.state import AppContext
from oeapp.ui.annotation_form_state import AnnotationFormState
from oeapp.ui.dialogs.annotation_modal import (
    CLEAR_SENTINEL,
    AdjectiveFields,
    AdverbFields,
    AnnotationModal,
    AnnotationPosFormManager,
    ArticleFields,
    ConjunctionFields,
    InterjectionFields,
    NoneFields,
    NounFields,
    PartOfSpeechFieldsBase,
    PrepositionFields,
    PronounFields,
    VerbFields,
)
from oeapp.ui.main_window import MainWindow
from oeapp.ui.pos_field_catalog import PosFieldCatalog
from oeapp.ui.screen_fit import ScreenFit
from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QFormLayout,
    QGroupBox,
    QLabel,
    QMenu,
    QPushButton,
    QToolButton,
    QVBoxLayout,
    QWidget,
)
from sqlalchemy.exc import SQLAlchemyError

from tests.conftest import create_test_project, create_test_sentence


def _menu_texts(menu):
    """The texts of ``menu``'s actions, separators left out."""
    return [a.text() for a in menu.actions() if not a.isSeparator()]


def _menu_action(menu, text):
    """The one action of ``menu`` whose text is ``text``."""
    matches = [a for a in menu.actions() if a.text() == text]
    assert len(matches) == 1, (text, _menu_texts(menu))
    return matches[0]


class TestPartOfSpeechFieldsBase:
    """Test cases for PartOfSpeechFieldsBase."""

    @pytest.fixture
    def parent_widget(self):
        return QWidget()

    @pytest.fixture
    def layout(self, parent_widget):
        return QFormLayout(parent_widget)

    @pytest.fixture
    def fields_base(self, layout, parent_widget):
        class ConcreteFields(PartOfSpeechFieldsBase):
            PART_OF_SPEECH = "Test"

            def build(self):
                self.add_combo("gender", "Gender", self.GENDER_MAP)
                self.add_combo("number", "Number", self.NUMBER_MAP)

        return ConcreteFields(layout, parent_widget)

    def test_add_combo(self, fields_base):
        fields_base.build()
        assert "gender" in fields_base.fields
        assert "gender" in fields_base.lookup_map
        assert fields_base.fields["gender"].count() == len(fields_base.GENDER_MAP)

    def test_add_field(self, fields_base):
        from PySide6.QtWidgets import QComboBox

        combo = QComboBox()
        fields_base.add_field("test_attr", "Test Label", combo)
        assert "test_attr" in fields_base.fields
        assert fields_base.layout.rowCount() == 1

    def test_clear(self, fields_base):
        fields_base.build()
        fields_base.clear()
        assert not fields_base.fields
        assert not fields_base.lookup_map
        assert not fields_base.code_to_index_map
        assert not fields_base.index_to_code_map

    def test_reset(self, fields_base):
        fields_base.build()
        fields_base.fields["gender"].setCurrentIndex(1)
        fields_base.reset()
        assert fields_base.fields["gender"].currentIndex() == 0

    def test_load_from_indices(self, fields_base):
        fields_base.build()
        fields_base.load_from_indices({"gender": 1, "number": 2})
        assert fields_base.fields["gender"].currentIndex() == 1
        assert fields_base.fields["number"].currentIndex() == 2

    def test_load_from_preset(self, fields_base, db_session):
        fields_base.build()
        preset = AnnotationPreset(
            name="Test", pos="N", gender="m", number=CLEAR_SENTINEL
        )
        preset.save()
        get_runtime_session().commit()  # setup: models flush, the test commits
        fields_base.load_from_preset(preset)
        assert fields_base.fields["gender"].currentIndex() == 1  # m
        assert (
            fields_base.fields["number"].currentIndex() == 0
        )  # CLEAR_SENTINEL sets to 0

    def test_load_from_annotation(self, fields_base):
        fields_base.build()
        ann = Annotation(gender="f")
        fields_base.load_from_annotation(ann)
        # index 0 is empty, 1 is m, 2 is f
        assert fields_base.fields["gender"].currentIndex() == 2

    def test_extract_indices(self, fields_base):
        fields_base.build()
        fields_base.fields["gender"].setCurrentIndex(1)
        indices = fields_base.extract_indices()
        assert indices["gender"] == 1

    def test_extract_values(self, fields_base):
        fields_base.build()
        fields_base.fields["gender"].setCurrentIndex(1)  # Masculine (m)
        values = fields_base.extract_values()
        assert values["gender"] == "m"

    def test_update_annotation(self, fields_base):
        fields_base.build()
        fields_base.fields["gender"].setCurrentIndex(1)  # m
        ann = Annotation()
        fields_base.update_annotation(ann)
        assert ann.gender == "m"

    def test_update_annotation_invalid_attr(self, fields_base):
        fields_base.fields["invalid_attr"] = MagicMock()
        fields_base.index_to_code_map["invalid_attr"] = {0: "val"}
        ann = Annotation()
        with pytest.raises(AttributeError, match="Invalid Annotation attribute"):
            fields_base.update_annotation(ann)


class TestPartOfSpeechSubclasses:
    """Test cases for specific POS field subclasses."""

    @pytest.mark.parametrize(
        "cls, expected_field_maps",
        [
            (
                NounFields,
                {
                    "gender": PartOfSpeechFieldsBase.GENDER_MAP,
                    "number": PartOfSpeechFieldsBase.NUMBER_MAP,
                    "case": PartOfSpeechFieldsBase.CASE_MAP,
                    "declension": PartOfSpeechFieldsBase.DECLENSION_MAP,
                },
            ),
            (
                VerbFields,
                {
                    "verb_class": PartOfSpeechFieldsBase.VERB_CLASS_MAP,
                    "verb_tense": PartOfSpeechFieldsBase.VERB_TENSE_MAP,
                    "verb_mood": PartOfSpeechFieldsBase.VERB_MOOD_MAP,
                    "verb_person": PartOfSpeechFieldsBase.VERB_PERSON_MAP,
                    "number": PartOfSpeechFieldsBase.NUMBER_MAP,
                    "verb_aspect": PartOfSpeechFieldsBase.VERB_ASPECT_MAP,
                    "verb_form": PartOfSpeechFieldsBase.VERB_FORM_MAP,
                    "verb_direct_object_case": PartOfSpeechFieldsBase.VERB_DIRECT_OBJECT_CASE_MAP,
                    "verb_requires_infinitive": VerbFields.VERB_BOOLEAN_MAP,
                    "verb_impersonal": VerbFields.VERB_BOOLEAN_MAP,
                    "verb_transitivity": PartOfSpeechFieldsBase.VERB_TRANSITIVITY_MAP,
                },
            ),
            (
                PronounFields,
                {
                    "pronoun_type": PartOfSpeechFieldsBase.PRONOUN_TYPE_MAP,
                    "gender": PartOfSpeechFieldsBase.GENDER_MAP,
                    "pronoun_number": PartOfSpeechFieldsBase.PRONOUN_NUMBER_MAP,
                    "case": PartOfSpeechFieldsBase.CASE_MAP,
                },
            ),
            (
                PrepositionFields,
                {
                    "prep_case": PartOfSpeechFieldsBase.PREPOSITION_CASE_MAP,
                },
            ),
            (
                AdjectiveFields,
                {
                    "adjective_degree": PartOfSpeechFieldsBase.ADJECTIVE_DEGREE_MAP,
                    "adjective_inflection": PartOfSpeechFieldsBase.ADJECTIVE_INFLECTION_MAP,
                    "gender": PartOfSpeechFieldsBase.GENDER_MAP,
                    "number": PartOfSpeechFieldsBase.NUMBER_MAP,
                    "case": PartOfSpeechFieldsBase.CASE_MAP,
                },
            ),
            (
                ArticleFields,
                {
                    "article_type": PartOfSpeechFieldsBase.ARTICLE_TYPE_MAP,
                    "gender": PartOfSpeechFieldsBase.GENDER_MAP,
                    "number": PartOfSpeechFieldsBase.NUMBER_MAP,
                    "case": PartOfSpeechFieldsBase.CASE_MAP,
                },
            ),
            (
                AdverbFields,
                {
                    "adverb_degree": PartOfSpeechFieldsBase.ADVERB_DEGREE_MAP,
                },
            ),
            (
                ConjunctionFields,
                {
                    "conjunction_type": PartOfSpeechFieldsBase.CONJUNCTION_TYPE_MAP,
                },
            ),
            (InterjectionFields, {}),
            (NoneFields, {}),
        ],
    )
    def test_subclass_build_and_items(self, cls, expected_field_maps):
        parent = QWidget()
        layout = QFormLayout(parent)
        fields = cls(layout, parent)
        fields.build()

        # Verify all expected fields exist
        assert len(fields.fields) == len(expected_field_maps)

        for field_name, expected_map in expected_field_maps.items():
            assert field_name in fields.fields
            combo = fields.fields[field_name]

            # Verify combo items match the lookup map
            expected_items = list(expected_map.values())
            actual_items = [combo.itemText(i) for i in range(combo.count())]
            assert actual_items == expected_items


class TestPartOfSpeechFormManager:
    """Test cases for PartOfSpeechFormManager."""

    @pytest.fixture
    def manager(self):
        parent = QWidget()
        layout = QVBoxLayout(parent)
        return AnnotationPosFormManager(layout, parent)

    def test_select_pos(self, manager):
        manager.select("N")
        assert isinstance(manager.current, NounFields)
        assert manager.container_layout.count() > 0

    def test_select_none(self, manager):
        manager.select(None)
        assert isinstance(manager.current, NoneFields)
        # N/A has no fields, but it should still have its layout in the container
        assert manager.container_layout.count() > 0

    def test_select_invalid(self, manager):
        with pytest.raises(ValueError, match="Invalid Part of Speech"):
            manager.select("INVALID")

    def test_select_rebuild(self, manager):
        manager.select("N")
        assert manager.container_layout.count() > 0

        # Test that switching POS clears the layout and creates a new one
        prev_fields = manager.current
        manager.select("V")
        assert manager.container_layout.count() > 0
        assert manager.current is not prev_fields

    def test_reset(self, manager):
        manager.select("N")
        manager.current.fields["gender"].setCurrentIndex(1)
        manager.reset()
        assert manager.current.fields["gender"].currentIndex() == 0

    def test_load_from_indices(self, manager):
        manager.select("N")
        manager.load_from_indices({"gender": 1})
        assert manager.current.fields["gender"].currentIndex() == 1

    def test_load_from_preset(self, manager, db_session):
        manager.select("N")
        preset = AnnotationPreset(name="Test", pos="N", gender="m")
        preset.save()
        get_runtime_session().commit()  # setup: models flush, the test commits
        manager.load_from_preset(preset)
        assert manager.current.fields["gender"].currentIndex() == 1

    def test_load_from_annotation(self, manager):
        manager.select("N")
        ann = Annotation(gender="f")
        manager.load_from_annotation(ann)
        assert manager.current.fields["gender"].currentIndex() == 2

    def test_extract_indices(self, manager):
        manager.select("N")
        manager.current.fields["gender"].setCurrentIndex(1)
        indices = manager.extract_indices()
        assert indices["gender"] == 1

    def test_extract_values_delegation(self, manager):
        manager.select("N")
        manager.current.fields["gender"].setCurrentIndex(1)
        values = manager.extract_values()
        assert values["gender"] == "m"

    def test_update_annotation(self, manager):
        manager.select("N")
        manager.current.fields["gender"].setCurrentIndex(1)
        ann = Annotation()
        manager.update_annotation(ann)
        assert ann.gender == "m"

    def test_verb_pp_autosets_requires_infinitive(self, manager):
        """Switching verb class to pp should auto-set requires infinitive."""
        manager.select("V")
        verb_class = manager.current.fields["verb_class"]
        requires_inf = manager.current.fields["verb_requires_infinitive"]

        verb_class.setCurrentIndex(
            manager.current.code_to_index_map["verb_class"]["pp"]
        )
        assert manager.current.extract_values()["verb_requires_infinitive"] is True

        requires_inf.setCurrentIndex(
            manager.current.code_to_index_map["verb_requires_infinitive"][False]
        )
        assert manager.current.extract_values()["verb_requires_infinitive"] is False


class TestModalBuildsFromCatalog:
    """The modal field groups are driven by the POS field catalog."""

    @pytest.mark.parametrize(
        "cls",
        [
            NounFields,
            VerbFields,
            PronounFields,
            PrepositionFields,
            AdjectiveFields,
            ArticleFields,
            AdverbFields,
            ConjunctionFields,
            InterjectionFields,
            NoneFields,
        ],
    )
    def test_built_fields_match_catalog(self, qapp, cls):
        parent = QWidget()
        fields_obj = cls(QFormLayout(parent), parent)
        fields_obj.build()
        expected = [f.attr for f in PosFieldCatalog.fields(cls.POS_CODE)]
        assert list(fields_obj.fields) == expected

    def test_preterite_present_class_sets_requires_infinitive(self, qapp):
        parent = QWidget()
        fields_obj = VerbFields(QFormLayout(parent), parent)
        fields_obj.build()
        class_combo = fields_obj.fields["verb_class"]
        class_combo.setCurrentIndex(fields_obj.code_to_index_map["verb_class"]["pp"])
        assert fields_obj.extract_values()["verb_requires_infinitive"] is True


class TestPOSFieldModelMapping:
    """Test that all POS fields map to valid Annotation model attributes."""

    @pytest.mark.parametrize(
        "cls",
        [
            NounFields,
            VerbFields,
            PronounFields,
            PrepositionFields,
            AdjectiveFields,
            ArticleFields,
            AdverbFields,
            ConjunctionFields,
            InterjectionFields,
            NoneFields,
        ],
    )
    def test_fields_map_to_model_attributes(self, cls):
        parent = QWidget()
        layout = QFormLayout(parent)
        fields_obj = cls(layout, parent)
        fields_obj.build()

        valid_attributes = {column.name for column in Annotation.__table__.columns}

        for attr in fields_obj.fields:
            assert attr in valid_attributes, (
                f"POS class {cls.__name__} has invalid attribute mapping: {attr}"
            )

    @pytest.mark.parametrize(
        "cls, attr, expected_map",
        [
            (
                PronounFields,
                "pronoun_number",
                PartOfSpeechFieldsBase.PRONOUN_NUMBER_MAP,
            ),
        ],
    )
    def test_special_field_maps(self, cls, attr, expected_map):
        """Test that fields requiring special maps (like PRONOUN_NUMBER_MAP) use them."""
        parent = QWidget()
        layout = QFormLayout(parent)
        fields_obj = cls(layout, parent)
        fields_obj.build()

        assert attr in fields_obj.lookup_map
        assert fields_obj.lookup_map[attr] == expected_map


class TestAnnotationFormState:
    """Test cases for AnnotationFormState."""

    def test_from_annotation_remembered_omits_confidence_and_sense(self):
        """Remembered targets should not carry confidence or sense in form state."""
        from oeapp.models.remembered_annotation import RememberedAnnotation

        remembered = RememberedAnnotation(
            token_text="sæ",
            pos="N",
            modern_english_meaning="sea",
            root="sæ",
        )
        state = AnnotationFormState.from_annotation(remembered, remembered=True)

        assert state.pos == "N"
        assert state.confidence == 100
        assert state.modern_english_meaning == "sea"
        assert state.sense is None
        assert state.root == "sæ"
        assert not state.include_confidence
        assert not state.include_sense

    def test_apply_to_remembered_skips_confidence_and_sense(self):
        """Remembered save should not write confidence or sense attributes."""
        from oeapp.models.remembered_annotation import RememberedAnnotation

        remembered = RememberedAnnotation(token_text="sæ")
        state = AnnotationFormState(
            pos="N",
            confidence=42,
            sense="discarded",
            modern_english_meaning="sea",
            root="sæ",
            include_confidence=False,
            include_sense=False,
        )
        state.apply_to(remembered)

        assert remembered.pos == "N"
        assert remembered.modern_english_meaning == "sea"
        assert remembered.root == "sæ"
        assert not hasattr(remembered, "sense")


class TestAnnotationModal:
    """Test cases for AnnotationModal."""

    @pytest.fixture
    def token(self, db_session):
        """Create a test token."""
        project = create_test_project(db_session, name="Test Project")
        sentence = create_test_sentence(
            db_session, project_id=project.id, text="Se cyning"
        )
        return sentence.tokens[1]  # "cyning"

    def test_init_without_annotation(self, qtbot, token):
        """Test initialization without an existing annotation."""
        modal = AnnotationModal(token=token)
        qtbot.addWidget(modal)

        assert modal.token == token
        assert modal.pos_combo.currentIndex() == 0

    def test_init_with_annotation(self, qtbot, token, db_session):
        """Test initialization with an existing annotation."""
        annotation = db_session.get(Annotation, token.id)
        annotation.pos = "N"
        annotation.gender = "m"
        annotation.save()
        get_runtime_session().commit()  # setup: models flush, the test commits

        modal = AnnotationModal(token=token, annotation=annotation)
        qtbot.addWidget(modal)

        assert modal.pos_combo.currentText() == "Noun (N)"
        manager = modal.part_of_speech_manager
        assert manager.current.fields["gender"].currentText() == "Masculine (m)"

    def test_pos_selection_changes_fields(self, qtbot, token):
        """Test that changing POS updates the dynamic fields."""
        modal = AnnotationModal(token=token)
        qtbot.addWidget(modal)

        # Initially NoneFields
        assert isinstance(modal.part_of_speech_manager.current, NoneFields)

        # Select Noun
        modal.pos_combo.setCurrentText("Noun (N)")
        assert isinstance(modal.part_of_speech_manager.current, NounFields)
        assert "gender" in modal.part_of_speech_manager.current.fields

    def test_apply_saves_to_db(self, qtbot, token, db_session):
        """Test that clicking Apply saves values to the database."""
        modal = AnnotationModal(token=token)
        qtbot.addWidget(modal)

        modal.pos_combo.setCurrentText("Noun (N)")
        modal.part_of_speech_manager.current.fields["gender"].setCurrentIndex(
            2
        )  # Feminine (f)
        modal.confidence_slider.setValue(90)

        with qtbot.waitSignal(modal.annotation_applied, timeout=1000):
            qtbot.mouseClick(modal.apply_button, Qt.LeftButton)

        modal.annotation.save()
        get_runtime_session().commit()  # setup: models flush, the test commits
        db_session.expire_all()
        ann = db_session.get(Annotation, token.id)
        assert ann.pos == "N"
        assert ann.gender == "f"
        assert ann.confidence == 90

    def test_clear_all(self, qtbot, token):
        """Test that Clear All button resets the form."""
        modal = AnnotationModal(token=token)
        qtbot.addWidget(modal)

        modal.pos_combo.setCurrentText("Noun (N)")
        modal.modern_english_edit.setPlainText("test")

        qtbot.mouseClick(modal.clear_button, Qt.LeftButton)

        assert modal.pos_combo.currentIndex() == 0
        assert modal.modern_english_edit.toPlainText() == ""

    def test_idiom_init(self, qtbot, token, db_session):
        """Test initialization with an idiom."""
        sentence = token.sentence
        tokens = list(sentence.tokens)
        idiom = Idiom(
            sentence_id=sentence.id,
            start_token_id=tokens[0].id,
            end_token_id=tokens[-1].id,
        )
        idiom.save()
        db_session.commit()

        class DummyParent(QWidget):
            def __init__(self, tokens):
                super().__init__()
                self.oe_text_edit = MagicMock()
                self.oe_text_edit.tokens = tokens

        modal = AnnotationModal(idiom=idiom, parent=DummyParent(tokens))
        qtbot.addWidget(modal)
        assert modal.idiom == idiom

    def test_presets_apply(self, qtbot, token, db_session):
        """Test applying a preset."""
        preset = AnnotationPreset(
            name="Test Preset",
            pos="N",
            gender="m",
        )
        preset.save()
        db_session.commit()

        modal = AnnotationModal(token=token)
        qtbot.addWidget(modal)

        modal.pos_combo.setCurrentText("Noun (N)")

        # Wait for presets to load
        qtbot.waitUntil(
            lambda: "Test Preset" in _menu_texts(modal.preset_menu), timeout=2000
        )
        _menu_action(modal.preset_menu, "Test Preset").trigger()

        assert (
            modal.part_of_speech_manager.current.fields["gender"].currentText()
            == "Masculine (m)"
        )

    def test_metadata_fields_load(self, qtbot, token, db_session):
        """Test that metadata fields are loaded correctly from annotation."""
        ann = db_session.get(Annotation, token.id)
        ann.confidence = 42
        ann.modern_english_meaning = "test meaning"
        ann.sense = "contextual use"
        ann.root = "test root"
        ann.pos = "N"  # POS must be set for load() to proceed past the first check
        ann.save()
        get_runtime_session().commit()  # setup: models flush, the test commits

        modal = AnnotationModal(token=token, annotation=ann)
        qtbot.addWidget(modal)

        assert modal.confidence_slider.value() == 42
        assert modal.confidence_label.text() == "42%"
        assert modal.modern_english_edit.toPlainText() == "test meaning"
        assert modal.sense_edit.text() == "contextual use"
        assert modal.root_edit.text() == "test root"

    def test_metadata_fields_save(self, qtbot, token, db_session):
        """Test that metadata fields are saved correctly to annotation."""
        modal = AnnotationModal(token=token)
        qtbot.addWidget(modal)

        modal.confidence_slider.setValue(85)
        modal.modern_english_edit.setPlainText("  saved meaning  ")
        modal.sense_edit.setText("  contextual use  ")
        modal.root_edit.setText("  saved root  ")

        qtbot.mouseClick(modal.apply_button, Qt.LeftButton)

        ann = modal.annotation
        assert ann.confidence == 85
        assert ann.modern_english_meaning == "saved meaning"  # trimmed
        assert ann.sense == "contextual use"  # trimmed
        assert ann.root == "saved root"  # trimmed

    def test_metadata_fields_clear(self, qtbot, token):
        """Test that Clear All button resets metadata fields."""
        modal = AnnotationModal(token=token)
        qtbot.addWidget(modal)

        modal.confidence_slider.setValue(10)
        modal.modern_english_edit.setPlainText("something")
        modal.sense_edit.setText("instance")
        modal.root_edit.setText("something else")
        modal.todo_check.setChecked(True)

        qtbot.mouseClick(modal.clear_button, Qt.LeftButton)

        assert modal.confidence_slider.value() == 100
        assert modal.modern_english_edit.toPlainText() == ""
        assert modal.sense_edit.text() == ""
        assert modal.root_edit.text() == ""
        assert modal.todo_check.isChecked() == False

    def test_from_modal_round_trip_metadata(self, qtbot, token):
        """Modal widgets should round-trip through form state."""
        modal = AnnotationModal(token=token)
        qtbot.addWidget(modal)

        modal.confidence_slider.setValue(65)
        modal.modern_english_edit.setPlainText("meaning")
        modal.sense_edit.setText("sense")
        modal.root_edit.setText("root")
        modal.todo_check.setChecked(True)

        state = AnnotationFormState.from_modal(modal)
        modal.modern_english_edit.clear()
        modal.sense_edit.clear()
        modal.root_edit.clear()
        state.apply_metadata_to_modal(modal)

        assert modal.confidence_slider.value() == 65
        assert modal.modern_english_edit.toPlainText() == "meaning"
        assert modal.sense_edit.text() == "sense"
        assert modal.root_edit.text() == "root"
        assert modal.todo_check.isChecked()

    def test_confidence_label_updates_on_slider_move(self, qtbot, token):
        """Test that the confidence label updates when slider value changes."""
        modal = AnnotationModal(token=token)
        qtbot.addWidget(modal)

        modal.confidence_slider.setValue(75)
        assert modal.confidence_label.text() == "75%"

        modal.confidence_slider.setValue(0)
        assert modal.confidence_label.text() == "0%"

    def test_main_window_injected_from_parent(self, qtbot, token):
        """Annotation modal should inherit main_window from parent collaborators."""
        parent = QWidget()
        parent.main_window = MagicMock(name="main_window")  # type: ignore[attr-defined]

        modal = AnnotationModal(token=token, parent=parent)
        qtbot.addWidget(modal)

        assert modal.main_window is parent.main_window

    def test_save_as_preset_uses_injected_main_window_parent(
        self, qtbot, token, monkeypatch
    ):
        """Save as Preset should parent the management dialog on injected main window."""
        main_window = QWidget()
        parent = QWidget()
        parent.main_window = main_window  # type: ignore[attr-defined]

        modal = AnnotationModal(token=token, parent=parent)
        qtbot.addWidget(modal)
        modal.pos_combo.setCurrentText("Noun (N)")

        captured: dict[str, object] = {}

        class FakePresetDialog:
            def __init__(self, **kwargs):
                captured.update(kwargs)

            def exec(self):
                return 0

        monkeypatch.setattr(
            "oeapp.ui.dialogs.annotation_preset_management.AnnotationPresetManagementDialog",
            FakePresetDialog,
        )

        modal._on_save_as_preset()

        assert captured["parent"] is main_window
        assert captured["save_mode"] is True

    def test_modal_keeps_the_tokens_own_annotation(self, qtbot, token, db_session):
        """Opening a token uses that token's annotation."""
        own = token.annotation
        if own is None:
            own = Annotation(token_id=token.id, pos="N", gender="m")
            db_session.add(own)
            db_session.commit()
            db_session.refresh(token)
            own = token.annotation
        assert own is not None
        own.pos = "N"
        own.gender = "m"
        own.save()
        get_runtime_session().commit()  # setup: models flush, the test commits

        modal = AnnotationModal(token=token, annotation=own)
        qtbot.addWidget(modal)

        assert modal.annotation is own
        assert modal.pos_combo.currentText() == "Noun (N)"

    def test_modal_keeps_a_different_annotation(self, qtbot, token, db_session):
        """An explicit annotation is the one the form edits."""
        own = token.annotation
        if own is None:
            own = Annotation(token_id=token.id, pos="N")
            db_session.add(own)
            db_session.commit()
            db_session.refresh(token)
            own = token.annotation
        assert own is not None
        own.pos = "N"
        own.save()
        get_runtime_session().commit()  # setup: models flush, the test commits

        other = Annotation(pos="V", modern_english_meaning="DIVERGENT")
        modal = AnnotationModal(token=token, annotation=other)
        qtbot.addWidget(modal)

        assert modal.annotation is other
        assert modal.pos_combo.currentText() == "Verb (V)"
        assert modal.modern_english_edit.toPlainText() == "DIVERGENT"

    def test_modal_uses_the_token_when_no_annotation_is_passed(
        self, qtbot, token, db_session
    ):
        """A missing argument falls back to the token's annotation."""
        own = token.annotation
        if own is None:
            own = Annotation(token_id=token.id, pos="N")
            db_session.add(own)
            db_session.commit()
            db_session.refresh(token)
            own = token.annotation
        assert own is not None
        modal = AnnotationModal(token=token, annotation=None)
        qtbot.addWidget(modal)
        assert modal.annotation is own


class TestAnnotationModalLifecycle:
    """Test cases for the lifecycle and repeated opening of AnnotationModal."""

    @pytest.fixture
    def token(self, db_session):
        """Create a test token."""
        project = create_test_project(db_session, name="Lifecycle Project")
        sentence = create_test_sentence(
            db_session, project_id=project.id, text="Se cyning ricsode"
        )
        return sentence.tokens  # "Se", "cyning", "ricsode"

    def test_wa_delete_on_close_is_set(self, qtbot, token):
        """Verify that WA_DeleteOnClose is set to ensure cleanup."""
        modal = AnnotationModal(token=token[0])
        qtbot.addWidget(modal)
        assert modal.testAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)

    def test_repeated_opening_on_same_token(self, qtbot, token):
        """Test that fields are correctly loaded when opening multiple times on same token."""
        # First opening
        modal1 = AnnotationModal(token=token[1])
        qtbot.addWidget(modal1)
        modal1.show()
        modal1.pos_combo.setCurrentText("Noun (N)")

        # Capture weak references to fields
        gender_combo1 = modal1.part_of_speech_manager.current.fields["gender"]
        weak_gender1 = weakref.ref(gender_combo1)

        assert isinstance(modal1.part_of_speech_manager.current, NounFields)
        assert not gender_combo1.isWindow()

        # Cancel the modal
        modal1.reject()

        # Second opening
        modal2 = AnnotationModal(token=token[1])
        qtbot.addWidget(modal2)
        modal2.show()
        modal2.pos_combo.setCurrentText("Noun (N)")

        gender_combo2 = modal2.part_of_speech_manager.current.fields["gender"]

        assert gender_combo2 is not gender_combo1

        # Verify old fields are not top-level windows
        old_gender = weak_gender1()
        if old_gender is not None:
            assert not old_gender.isWindow()

        assert not gender_combo2.isWindow()
        assert gender_combo2.window() == modal2.window()
        modal2.accept()

    def test_opening_on_different_tokens(self, qtbot, token):
        """Test that fields correctly appear when switching between different tokens."""
        # Open on token 1 (cyning - Noun)
        modal1 = AnnotationModal(token=token[1])
        qtbot.addWidget(modal1)
        modal1.pos_combo.setCurrentText("Noun (N)")
        assert isinstance(modal1.part_of_speech_manager.current, NounFields)
        modal1.accept()

        # Open on token 2 (ricsode - Verb)
        modal2 = AnnotationModal(token=token[2])
        qtbot.addWidget(modal2)
        modal2.pos_combo.setCurrentText("Verb (V)")
        assert isinstance(modal2.part_of_speech_manager.current, VerbFields)
        modal2.accept()

    def test_no_extra_top_level_windows(self, qtbot, token):
        """Verify that no extra top-level windows are created (floating fields)."""
        initial_windows = [w for w in QApplication.topLevelWidgets() if w.isVisible()]

        modal = AnnotationModal(token=token[1])
        qtbot.addWidget(modal)
        modal.show()

        # Select a POS to trigger dynamic field creation
        modal.pos_combo.setCurrentText("Noun (N)")

        # We should only see the modal as a new visible top-level window
        current_windows = [w for w in QApplication.topLevelWidgets() if w.isVisible()]
        # Filter out potential internal Qt windows or the main window if it exists
        new_windows = [w for w in current_windows if w not in initial_windows]

        assert len(new_windows) == 1, (
            f"Expected 1 new window (the modal), found {len(new_windows)}: {new_windows}"
        )
        assert new_windows[0] == modal

        modal.reject()


class TestAnnotationModalVisualSystem:
    """Task 19: status label and token links use roles, not inline sheets."""

    def test_modal_has_no_pos_line_widget(self, qtbot, db_session):
        sentence = create_test_sentence(
            db_session,
            project_id=create_test_project(db_session, name="P", text="Se cyning").id,
            text="Se cyning",
        )
        modal = AnnotationModal(token=sentence.tokens[1])
        qtbot.addWidget(modal)
        modal.show()
        assert not hasattr(modal, "status_label")
        texts = [label.text() for label in modal.findChildren(QLabel)]
        assert not any(text.startswith(("POS:", "Token:")) for text in texts)
        assert modal.status_text == "POS: Not set"  # kept for the failure summary

    def test_idiom_token_buttons_use_link_role(self, qtbot, db_session):
        from PySide6.QtWidgets import QPushButton

        project = create_test_project(db_session, name="P2", text="Se cyning")
        tokens = list(project.sentences[0].tokens)
        idiom = Idiom(
            sentence_id=tokens[0].sentence_id,
            start_token_id=tokens[0].id,
            end_token_id=tokens[-1].id,
        )
        idiom.save()
        db_session.commit()

        class DummyParent(QWidget):
            def __init__(self, toks):
                super().__init__()
                self.oe_text_edit = MagicMock()
                self.oe_text_edit.tokens = toks

        parent = DummyParent(tokens)
        modal = AnnotationModal(idiom=idiom, parent=parent)
        qtbot.addWidget(parent)
        buttons = [
            b for b in modal.findChildren(QPushButton) if b.property("role") == "link"
        ]
        assert len(buttons) == len(tokens)
        assert all(b.styleSheet() == "" for b in buttons)


class TestAnnotationModalLayout:
    """Task 14: Grammar, Meaning, Review sections in a scrolling dialog."""

    @pytest.fixture
    def token(self, db_session):
        """Create a test token."""
        project = create_test_project(db_session, name="Layout Project")
        sentence = create_test_sentence(
            db_session, project_id=project.id, text="Se cyning"
        )
        return sentence.tokens[1]

    @pytest.fixture
    def modal_factory(self, qtbot, token):
        """Build annotation modals for ``token``, registered with qtbot."""

        def make(**kwargs):
            dialog = AnnotationModal(token=token, **kwargs)
            qtbot.addWidget(dialog)
            return dialog

        return make

    @pytest.fixture
    def modal(self, modal_factory):
        """An annotation modal for ``token``."""
        return modal_factory()

    @staticmethod
    def _footer_buttons(modal):
        layout = modal.footer_layout
        return [
            layout.itemAt(i).widget()
            for i in range(layout.count())
            if isinstance(layout.itemAt(i).widget(), QPushButton)
        ]

    @staticmethod
    def _shortcut(modal, key):
        matches = [
            s for s in modal.findChildren(QShortcut) if s.key().toString() == key
        ]
        assert len(matches) == 1, key
        return matches[0]

    def test_sections_are_grammar_meaning_review_without_group_boxes(self, modal):
        headings = modal.findChildren(QLabel, "section_heading")
        assert [label.text() for label in headings] == ["Grammar", "Meaning", "Review"]
        assert modal.findChildren(QGroupBox) == []
        body = modal.body_scroll.widget()
        assert all(body.isAncestorOf(label) for label in headings)
        assert modal.body_scroll.widgetResizable()
        assert (
            modal.body_scroll.horizontalScrollBarPolicy()
            == Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        assert body.isAncestorOf(modal.pos_combo)
        assert body.isAncestorOf(modal.fields_group)
        assert not body.isAncestorOf(modal.apply_button)

    def test_grammar_form_is_one_column_with_pinned_spacing(self, modal):
        modal._select_pos_by_key("V")
        form = modal.fields_group.layout().itemAt(0).layout()
        assert isinstance(form, QFormLayout)
        assert form.rowCount() > 0
        assert (form.horizontalSpacing(), form.verticalSpacing()) == (12, 8)
        assert (
            form.fieldGrowthPolicy()
            == QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow
        )
        assert form.rowWrapPolicy() == QFormLayout.RowWrapPolicy.DontWrapRows
        assert form.labelAlignment() == (
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        )
        assert all(
            form.itemAt(i, QFormLayout.ItemRole.LabelRole).widget().minimumWidth()
            >= AnnotationPosFormManager.LABEL_COLUMN_WIDTH
            == 88
            for i in range(form.rowCount())
        )

    def test_meaning_rows_order_and_labels(self, modal):
        form = modal.meaning_form
        rows = [
            (
                form.itemAt(i, QFormLayout.ItemRole.LabelRole).widget().text(),
                form.itemAt(i, QFormLayout.ItemRole.FieldRole).widget(),
            )
            for i in range(1, form.rowCount())  # row 0 is the Meaning heading
        ]
        assert rows == [
            ("Root", modal.root_edit),
            ("Root definition", modal.modern_english_edit),
            ("Sense in this instance", modal.sense_edit),
        ]
        assert modal.sense_edit.placeholderText() == "e.g., ruler in this passage"
        assert modal.root_edit.placeholderText() == "e.g., bēon, hēof"

    def test_review_has_slider_and_todo_toggle_bound_to_same_field(self, modal):
        body = modal.body_scroll.widget()
        for widget in (
            modal.confidence_slider,
            modal.confidence_label,
            modal.todo_check,
        ):
            assert body.isAncestorOf(widget)
        assert modal.todo_check.text() == "TODO (needs review)"
        assert AnnotationFormState.from_modal(modal).todo is False
        modal.todo_check.setChecked(True)
        assert AnnotationFormState.from_modal(modal).todo is True
        modal.confidence_slider.setValue(30)
        assert AnnotationFormState.from_modal(modal).confidence == 30

    def test_footer_buttons_order_and_variants(self, modal):
        buttons = self._footer_buttons(modal)
        assert [b.text() for b in buttons] == [
            "Clear all",
            "Save as preset",
            "Cancel",
            "Apply",
        ]
        assert buttons == [
            modal.clear_button,
            modal.save_as_preset_button,
            modal.cancel_button,
            modal.apply_button,
        ]
        assert modal.apply_button.property("variant") == "primary"
        assert modal.apply_button.isDefault()
        assert modal.cancel_button.property("variant") == "secondary"
        assert modal.clear_button.property("variant") == "danger-text"
        assert all(b.styleSheet() == "" for b in buttons)

    def test_fits_a_1280x720_screen_and_scrolls_instead_of_growing(
        self, modal_factory, monkeypatch
    ):
        monkeypatch.setattr(
            ScreenFit,
            "for_widget",
            classmethod(lambda cls, w: ScreenFit(QRect(0, 0, 1280, 700))),
        )
        modal = modal_factory()
        modal._select_pos_by_key("V")
        modal.show()
        QApplication.processEvents()
        assert modal.height() <= 630
        assert modal.body_scroll.verticalScrollBar().maximum() > 0
        footer_bottom = modal.apply_button.mapTo(
            modal, modal.apply_button.rect().bottomLeft()
        ).y()
        assert modal.apply_button.isVisible()
        assert footer_bottom <= modal.height()

    def test_width_never_exceeds_ceiling_on_a_wide_screen(
        self, modal_factory, monkeypatch
    ):
        monkeypatch.setattr(AnnotationModal, "DIALOG_PREFERRED", QSize(3000, 760))
        monkeypatch.setattr(
            ScreenFit,
            "for_widget",
            classmethod(lambda cls, w: ScreenFit(QRect(0, 0, 5120, 2880))),
        )
        modal = modal_factory()
        modal.show()
        QApplication.processEvents()
        assert AnnotationModal.DIALOG_CEILING_WIDTH == 820
        assert modal.width() <= 820

    def test_remember_mode_still_disables_confidence_todo_sense_and_presets(
        self, qtbot, db_session
    ):
        from oeapp.models.remembered_annotation import RememberedAnnotation

        del db_session
        modal = AnnotationModal(
            remembered_annotation=RememberedAnnotation(token_text="sæ")
        )
        qtbot.addWidget(modal)
        modal._select_pos_by_key("N")
        for widget in (
            modal.confidence_slider,
            modal.confidence_label,
            modal.todo_check,
            modal.sense_edit,
            modal.apply_preset_button,
            modal.save_as_preset_button,
        ):
            assert not widget.isEnabled(), widget
        assert modal.findChildren(QLabel, "section_heading")

    def test_idiom_header_status_summary_shortcuts_ctrl_s_and_pos_keys_still_work(
        self, qtbot, token, db_session
    ):
        tokens = list(token.sentence.tokens)
        idiom = Idiom(
            sentence_id=token.sentence_id,
            start_token_id=tokens[0].id,
            end_token_id=tokens[-1].id,
        )
        idiom.save()
        db_session.commit()

        class DummyParent(QWidget):
            def __init__(self, toks):
                super().__init__()
                self.oe_text_edit = MagicMock()
                self.oe_text_edit.tokens = toks

        parent = DummyParent(tokens)
        qtbot.addWidget(parent)
        modal = AnnotationModal(idiom=idiom, parent=parent)
        links = [
            b for b in modal.findChildren(QPushButton) if b.property("role") == "link"
        ]
        assert [b.text() for b in links] == [t.surface for t in tokens]

        self._shortcut(modal, "V").activated.emit()
        assert isinstance(modal.part_of_speech_manager.current, VerbFields)
        assert modal.status_text.startswith("POS: Verb")
        assert modal.summary_text().splitlines()[0] == modal.status_text
        for key in ("Enter", "Esc"):
            self._shortcut(modal, key)
        with qtbot.waitSignal(modal.annotation_applied, timeout=1000):
            self._shortcut(modal, "Ctrl+S").activated.emit()
        assert modal.annotation.pos == "V"

    def test_clear_all_resets_and_root_definition_is_cleared(self, modal):
        modal._select_pos_by_key("N")
        modal.root_edit.setText("cyning")
        modal.modern_english_edit.setPlainText("king, ruler")
        modal.sense_edit.setText("the ruler here")
        modal.todo_check.setChecked(True)
        modal.confidence_slider.setValue(20)

        modal.clear_button.click()

        assert modal.pos_combo.currentIndex() == 0
        assert modal.root_edit.text() == ""
        assert modal.modern_english_edit.toPlainText() == ""
        assert modal.sense_edit.text() == ""
        assert not modal.todo_check.isChecked()
        assert modal.confidence_slider.value() == 100

    @staticmethod
    def _first_field_left(modal, form):
        # Skip a leading spanning row (the section heading).
        row = next(
            i
            for i in range(form.rowCount())
            if form.itemAt(i, QFormLayout.ItemRole.LabelRole) is not None
        )
        field = form.itemAt(row, QFormLayout.ItemRole.FieldRole)
        widget = field.widget()
        if widget is None:
            widget = field.layout().itemAt(0).widget()
        return widget.mapTo(modal, widget.rect().topLeft()).x()

    @pytest.mark.parametrize("pos_key", ["V", "E"])
    def test_every_form_shares_one_label_column(self, modal, pos_key):
        modal._select_pos_by_key(pos_key)
        modal.show()
        QApplication.processEvents()
        grammar = modal.fields_group.layout().itemAt(0).layout()
        edges = {
            name: self._first_field_left(modal, form)
            for name, form in (
                ("grammar", modal.grammar_form),
                ("pos form", grammar),
                ("meaning", modal.meaning_form),
                ("review", modal.review_form),
            )
        }
        assert len(set(edges.values())) == 1, edges
        assert (
            modal.part_of_speech_manager.label_width
            >= AnnotationPosFormManager.LABEL_COLUMN_WIDTH
        )

    def test_tab_order_runs_through_grammar_fields_before_meaning(self, modal):
        modal._select_pos_by_key("V")
        combos = list(modal.part_of_speech_manager.current.fields.values())
        chain = [modal.pos_combo]
        widget = modal.pos_combo.nextInFocusChain()
        while widget is not modal.pos_combo:
            if widget.focusPolicy() & Qt.FocusPolicy.TabFocus:
                chain.append(widget)
            widget = widget.nextInFocusChain()
        assert modal.body_scroll not in chain
        expected = [
            modal.pos_combo,
            modal.apply_preset_button,
            *combos,
            modal.root_edit,
            modal.modern_english_edit,
            modal.sense_edit,
            modal.confidence_slider,
            modal.todo_check,
            modal.clear_button,
            modal.save_as_preset_button,
            modal.cancel_button,
            modal.apply_button,
        ]
        assert [w for w in chain if w in expected] == expected


class TestApplyPresetMenu:
    """Task 15: the "Apply preset" menu button and its Manage presets entry."""

    @pytest.fixture
    def token(self, db_session):
        """Create a test token."""
        project = create_test_project(db_session, name="Preset Menu Project")
        sentence = create_test_sentence(
            db_session, project_id=project.id, text="Se cyning"
        )
        return sentence.tokens[1]

    @pytest.fixture
    def main_window(self):
        """A stand-in main window the modal finds through its parent."""
        return QWidget()

    @pytest.fixture
    def parent(self, qtbot, main_window):
        """The modal's parent, carrying ``main_window``; it owns the modal."""
        widget = QWidget()
        widget.main_window = main_window  # type: ignore[attr-defined]
        qtbot.addWidget(widget)
        return widget

    @pytest.fixture
    def modal(self, token, parent):
        """An annotation modal whose parent carries ``main_window``."""
        return AnnotationModal(token=token, parent=parent)

    @pytest.fixture
    def remembered_modal(self, qtbot, db_session):
        """An annotation modal in Remember mode."""
        del db_session
        dialog = AnnotationModal(
            remembered_annotation=RememberedAnnotation(token_text="sæ")
        )
        qtbot.addWidget(dialog)
        return dialog

    @staticmethod
    def _save_preset(db_session, **kwargs):
        preset = AnnotationPreset(**kwargs)
        preset.save()
        db_session.commit()
        return preset

    def test_button_is_an_instant_popup_tool_button_with_a_menu(self, modal):
        button = modal.apply_preset_button
        assert isinstance(button, QToolButton)
        assert button.text() == "Apply preset \u25be"
        assert button.popupMode() == QToolButton.ToolButtonPopupMode.InstantPopup
        assert isinstance(modal.preset_menu, QMenu)
        assert button.menu() is modal.preset_menu
        assert button.focusPolicy() & Qt.FocusPolicy.TabFocus
        assert button.styleSheet() == ""
        assert not hasattr(modal, "preset_combo")

    def test_menu_lists_only_presets_for_the_chosen_pos_then_manage_last(
        self, qtbot, modal, db_session
    ):
        self._save_preset(db_session, name="Noun A", pos="N", gender="m")
        self._save_preset(db_session, name="Verb A", pos="V")
        modal._select_pos_by_key("N")
        qtbot.waitUntil(lambda: "Noun A" in _menu_texts(modal.preset_menu))
        assert _menu_texts(modal.preset_menu) == ["Noun A", "Manage presets\u2026"]
        assert "Verb A" not in _menu_texts(modal.preset_menu)
        actions = modal.preset_menu.actions()
        assert actions[-2].isSeparator()
        assert actions[-1].text() == "Manage presets\u2026"

    def test_choosing_a_preset_applies_it(self, qtbot, modal, db_session):
        self._save_preset(db_session, name="Masc noun", pos="N", gender="m")
        modal._select_pos_by_key("N")
        qtbot.waitUntil(lambda: "Masc noun" in _menu_texts(modal.preset_menu))
        gender = modal.part_of_speech_manager.current.fields["gender"]
        assert gender.currentText() != "Masculine (m)"

        _menu_action(modal.preset_menu, "Masc noun").trigger()

        assert gender.currentText() == "Masculine (m)"
        assert modal.status_text.startswith("POS: Noun")

    def test_pos_without_presets_shows_only_manage_presets(self, modal, db_session):
        self._save_preset(db_session, name="Noun A", pos="N")
        modal._select_pos_by_key("R")
        assert _menu_texts(modal.preset_menu) == ["Manage presets\u2026"]
        assert modal.apply_preset_button.isEnabled()

    def test_button_disabled_without_pos_and_in_remember_mode(
        self, modal, remembered_modal, db_session
    ):
        self._save_preset(db_session, name="Noun A", pos="N")
        assert not modal.apply_preset_button.isEnabled()
        modal._select_pos_by_key("N")
        assert modal.apply_preset_button.isEnabled()
        modal._select_pos_by_key("N")
        modal.pos_combo.setCurrentIndex(0)
        assert not modal.apply_preset_button.isEnabled()

        remembered_modal._select_pos_by_key("N")
        remembered_modal._update_preset_menu()
        assert not remembered_modal.apply_preset_button.isEnabled()
        assert not remembered_modal.save_as_preset_button.isEnabled()

    def test_save_as_preset_disabled_until_pos_chosen_and_enabled_after(self, modal):
        assert not modal.save_as_preset_button.isEnabled()
        for key in ("N", "V", "A", "R", "D"):
            modal._select_pos_by_key(key)
            assert modal.save_as_preset_button.isEnabled(), key
        modal._select_pos_by_key("C")
        assert not modal.save_as_preset_button.isEnabled()
        modal.pos_combo.setCurrentIndex(0)
        assert not modal.save_as_preset_button.isEnabled()

    def test_manage_presets_opens_dialog_with_main_window_parent_and_refreshes_menu(
        self, modal, main_window, db_session, monkeypatch
    ):
        modal._select_pos_by_key("N")
        assert _menu_texts(modal.preset_menu) == ["Manage presets\u2026"]
        captured: dict[str, object] = {}
        save_preset = self._save_preset

        class FakePresetDialog:
            def __init__(self, **kwargs):
                captured.update(kwargs)

            def exec(self):
                save_preset(db_session, name="Made in dialog", pos="N")
                return 0

        monkeypatch.setattr(
            "oeapp.ui.dialogs.annotation_preset_management."
            "AnnotationPresetManagementDialog",
            FakePresetDialog,
        )

        _menu_action(modal.preset_menu, "Manage presets\u2026").trigger()

        assert captured["parent"] is main_window
        assert "save_mode" not in captured
        assert _menu_texts(modal.preset_menu) == [
            "Made in dialog",
            "Manage presets\u2026",
        ]

    def test_database_error_disables_the_button(self, modal, monkeypatch):
        modal._select_pos_by_key("N")
        assert modal.apply_preset_button.isEnabled()

        def fail(pos):
            raise SQLAlchemyError(pos)

        monkeypatch.setattr(modal.preset_service, "get_presets_for_pos", fail)
        modal._update_preset_menu()
        assert not modal.apply_preset_button.isEnabled()

    def test_switching_pos_rebuilds_the_menu(self, modal, db_session):
        self._save_preset(db_session, name="Noun A", pos="N")
        self._save_preset(db_session, name="Verb A", pos="V")
        modal._select_pos_by_key("N")
        assert _menu_texts(modal.preset_menu) == ["Noun A", "Manage presets\u2026"]
        modal._select_pos_by_key("V")
        assert _menu_texts(modal.preset_menu) == ["Verb A", "Manage presets\u2026"]

    def test_tools_menu_pos_presets_action_still_exists(self, qapp, db_session):
        with (
            patch("oeapp.ui.main_window.MigrationService") as mock_mig,
            patch("oeapp.ui.main_window.BackupService"),
        ):
            mock_mig.return_value.migrate.return_value = MagicMock(
                migration_version="abc", app_version="1.0.0"
            )
            window = MainWindow(app_context=AppContext(session=db_session))
        try:
            tools = window.main_menu.tools_menu.tools_menu
            texts = [a.text() for a in tools.actions()]
            assert "POS &Presets..." in texts
        finally:
            window.close()
            window.deleteLater()
            qapp.processEvents()


class TestAnnotateDialogRound5:
    """Header, stray widgets and heading alignment of the Annotate dialog."""

    @pytest.fixture
    def modal(self, qtbot, db_session):
        project = create_test_project(db_session, name="P", text="Se cyning")
        modal = AnnotationModal(token=project.sentences[0].tokens[1])
        qtbot.addWidget(modal)
        modal.show()
        QApplication.processEvents()
        return modal

    def test_token_is_just_the_word_in_the_details_panel_font(self, modal):
        from oeapp.ui.theming import OE_FAMILY, oe_word_font

        label = modal.findChild(QLabel, "annotate_token")
        assert label.text() == "cyning"
        assert label.accessibleName() == "Token cyning"
        assert label.font().family() == OE_FAMILY
        assert label.font().pixelSize() == oe_word_font().pixelSize() == 32
        assert label.font().weight() == oe_word_font().weight()

    def test_sidebar_word_uses_the_same_helper(self, qapp):
        from oeapp.ui.theming import oe_word_font
        from oeapp.ui.token_details_sidebar import TokenDetailsSidebar

        sidebar = TokenDetailsSidebar()
        sidebar.word_header("x")
        word = sidebar.findChild(QLabel, "details_word")
        assert word.font().family() == oe_word_font().family()
        assert word.font().pixelSize() == oe_word_font().pixelSize()

    def test_every_visible_label_is_laid_out_in_header_or_body(self, modal):
        body = modal.body_scroll.widget()
        header = modal.findChild(QLabel, "annotate_token")
        confidence = [w for w in modal.findChildren(QLabel) if w.text() == "Confidence"]
        assert len(confidence) == 1
        assert body.isAncestorOf(confidence[0])
        for label in modal.findChildren(QLabel):
            if label.isVisible() and label is not header:
                assert body.isAncestorOf(label), label.text()
        for other in modal.findChildren(QLabel):
            if other is not header and other.isVisible():
                top = other.mapTo(modal, other.rect().topLeft()).y()
                assert top >= header.geometry().bottom(), other.text()

    def test_section_headings_start_where_the_form_labels_start(self, modal):
        modal._select_pos_by_key("A")
        QApplication.processEvents()
        headings = modal.findChildren(QLabel, "section_heading")
        assert [h.text() for h in headings] == ["Grammar", "Meaning", "Review"]
        for heading, form in zip(
            headings,
            (modal.grammar_form, modal.meaning_form, modal.review_form),
            strict=True,
        ):
            label = form.itemAt(1, QFormLayout.ItemRole.LabelRole).widget()
            assert (
                heading.mapTo(modal, heading.rect().topLeft()).x()
                == label.mapTo(modal, label.rect().topLeft()).x()
            )

    def test_token_title_starts_at_the_same_x_as_labels_and_headings(self, modal):
        modal._select_pos_by_key("A")
        QApplication.processEvents()
        header = modal.findChild(QLabel, "annotate_token")
        # The body is inset by the content padding; the title's own padding
        # (net of the ink shift) makes up the same distance.
        left = header.mapTo(modal, header.rect().topLeft()).x()
        pad = modal.CONTENT_PADDING
        labels = []
        for form in (modal.grammar_form, modal.meaning_form, modal.review_form):
            for row in range(form.rowCount()):
                for role in (
                    QFormLayout.ItemRole.LabelRole,
                    QFormLayout.ItemRole.SpanningRole,
                ):
                    item = form.itemAt(row, role)
                    if item is not None and isinstance(item.widget(), QLabel):
                        labels.append(item.widget())
        assert labels
        for label in labels:
            x = label.mapTo(modal, label.rect().topLeft()).x()
            assert x == left + pad, label.text()

    def test_idiom_header_uses_the_word_font_and_remember_mode_has_no_title(
        self, qtbot, db_session
    ):
        from oeapp.ui.theming import oe_word_font
        from PySide6.QtWidgets import QPushButton

        project = create_test_project(db_session, name="P3", text="Se cyning")
        tokens = list(project.sentences[0].tokens)
        idiom = Idiom(
            sentence_id=tokens[0].sentence_id,
            start_token_id=tokens[0].id,
            end_token_id=tokens[-1].id,
        )
        idiom.save()
        db_session.commit()

        class DummyParent(QWidget):
            def __init__(self, toks):
                super().__init__()
                self.oe_text_edit = MagicMock()
                self.oe_text_edit.tokens = toks

        parent = DummyParent(tokens)
        qtbot.addWidget(parent)
        modal = AnnotationModal(idiom=idiom, parent=parent)
        label = next(w for w in modal.findChildren(QLabel) if w.text() == "Idiom: ")
        links = [
            b for b in modal.findChildren(QPushButton) if b.property("role") == "link"
        ]
        for widget in (label, *links):
            assert widget.font().family() == oe_word_font().family()
            assert widget.font().pixelSize() == oe_word_font().pixelSize()
        assert all(b.font().underline() for b in links)

        remembered = AnnotationModal(
            remembered_annotation=RememberedAnnotation(token_text="sæ")
        )
        qtbot.addWidget(remembered)
        assert remembered.findChild(QLabel, "annotate_token") is None
        assert "sæ" in remembered.windowTitle()


def _ink_left(modal, widget, *, skip_bottom=0):
    """X (in dialog coordinates) of the leftmost non-background pixel of ``widget``."""
    image = modal.grab().toImage()
    top_left = widget.mapTo(modal, widget.rect().topLeft())
    bg = image.pixelColor(top_left.x(), top_left.y())
    for x in range(widget.width()):
        for y in range(widget.height() - skip_bottom):
            c = image.pixelColor(top_left.x() + x, top_left.y() + y)
            diff = abs(c.red() - bg.red()) + abs(c.green() - bg.green())
            if diff + abs(c.blue() - bg.blue()) > 60:
                return top_left.x() + x
    raise AssertionError("no ink")


def _aligned_items(modal):
    """Every item that must share the dialog's one left ink edge."""
    items = []
    header = modal.findChild(QLabel, "annotate_token")
    if header is not None:
        items.append(("title", header, 0))
    for heading in modal.findChildren(QLabel, "section_heading"):
        items.append((heading.text(), heading, 5))  # skip the divider line
    for form in (modal.grammar_form, modal.meaning_form, modal.review_form):
        for row in range(form.rowCount()):
            item = form.itemAt(row, QFormLayout.ItemRole.LabelRole)
            if item is not None and isinstance(item.widget(), QLabel):
                items.append((item.widget().text(), item.widget(), 0))
    items.append(("Clear all", modal.clear_button, 0))
    return items


@pytest.mark.parametrize("theme_name", ["dark", "light"])
class TestAnnotateInkAlignment:
    """Title, headings, labels and Clear all share one left ink edge."""

    @pytest.fixture
    def fitted(self, theme_name, db_session):
        from oeapp.ui.theming import apply_theme

        apply_theme(theme_name)
        yield
        apply_theme("dark")

    def _check(self, modal):
        modal._select_pos_by_key("N")
        QApplication.processEvents()
        edges = {
            name: _ink_left(modal, widget, skip_bottom=skip)
            for name, widget, skip in _aligned_items(modal)
        }
        label = edges["Sense in this instance"]
        for name, edge in edges.items():
            assert abs(edge - label) <= 1, (name, edge, label)

    def test_token_mode(self, fitted, qtbot, db_session):
        project = create_test_project(db_session, name="Pi", text="Se cyning")
        modal = AnnotationModal(token=project.sentences[0].tokens[1])
        qtbot.addWidget(modal)
        modal.show()
        self._check(modal)

    def test_token_mode_at_1280_by_720(self, fitted, qtbot, db_session):
        from oeapp.ui.screen_fit import ScreenFit

        project = create_test_project(db_session, name="Pj", text="Se cyning")
        modal = AnnotationModal(token=project.sentences[0].tokens[1])
        qtbot.addWidget(modal)
        modal.resize(ScreenFit.for_widget(modal).dialog_size(modal.DIALOG_PREFERRED))
        modal.show()
        self._check(modal)

    def test_idiom_mode(self, fitted, qtbot, db_session):
        project = create_test_project(db_session, name="Pk", text="Se cyning")
        tokens = list(project.sentences[0].tokens)
        idiom = Idiom(
            sentence_id=tokens[0].sentence_id,
            start_token_id=tokens[0].id,
            end_token_id=tokens[-1].id,
        )
        idiom.save()
        db_session.commit()

        class DummyParent(QWidget):
            def __init__(self, toks):
                super().__init__()
                self.oe_text_edit = MagicMock()
                self.oe_text_edit.tokens = toks

        parent = DummyParent(tokens)
        qtbot.addWidget(parent)
        modal = AnnotationModal(idiom=idiom, parent=parent)
        modal.show()
        modal._select_pos_by_key("N")
        QApplication.processEvents()
        idiom_label = next(
            w for w in modal.findChildren(QLabel) if w.text() == "Idiom: "
        )
        edges = {
            name: _ink_left(modal, widget, skip_bottom=skip)
            for name, widget, skip in _aligned_items(modal)
        }
        edges["Idiom:"] = _ink_left(modal, idiom_label)
        label = edges["Sense in this instance"]
        for name, edge in edges.items():
            assert abs(edge - label) <= 1, (name, edge, label)


class TestAlignInkNeverClips:
    """The ink shift stays within the glyph's true left side bearing."""

    @pytest.mark.parametrize("letter", list("WJibhnm"))
    def test_shift_does_not_exceed_the_true_bearing(self, qtbot, letter):
        from oeapp.ui.theming import oe_word_font
        from PySide6.QtGui import QFontMetricsF

        label = QLabel(letter)
        qtbot.addWidget(label)
        label.setFont(oe_word_font())
        assert "Junicode" in label.font().family()
        AnnotationModal._align_ink(label)
        shift = -label.contentsMargins().left()
        true_bearing = QFontMetricsF(label.font()).leftBearing(letter)
        # A negative bearing (J under FreeType) cannot be shifted into: stay at 0.
        assert 0 <= shift <= max(true_bearing, 0)


class TestAnnotateContentPadding:
    """Text is inset from the body box on every side, not flush against it."""

    def test_body_text_is_inset_from_the_box_edges(self, qtbot, db_session):
        project = create_test_project(db_session, name="Pad", text="Se cyning")
        modal = AnnotationModal(token=project.sentences[0].tokens[1])
        qtbot.addWidget(modal)
        modal.show()
        modal._select_pos_by_key("N")
        QApplication.processEvents()
        pad = modal.CONTENT_PADDING
        viewport = modal.body_scroll.viewport()
        box = viewport.mapTo(modal, viewport.rect().topLeft())
        title = modal.findChild(QLabel, "annotate_token")
        ink = _ink_left(modal, title)
        assert ink - box.x() >= pad - 1  # title inset from the box's left edge
        body = modal.body_scroll.widget().layout().contentsMargins()
        assert (body.left(), body.top(), body.right(), body.bottom()) == (pad,) * 4
        assert title.contentsMargins().right() == pad
        footer = modal.footer_layout.contentsMargins()
        assert (footer.left(), footer.right()) == (pad, pad)


@pytest.mark.parametrize("theme_name", ["dark", "light"])
def test_section_headings_use_the_accent_colour(theme_name, qtbot, db_session):
    from oeapp.ui.theming import DARK_PALETTE, LIGHT_PALETTE, apply_theme

    apply_theme(theme_name)
    try:
        project = create_test_project(db_session, name="Acc", text="Se cyning")
        modal = AnnotationModal(token=project.sentences[0].tokens[1])
        qtbot.addWidget(modal)
        modal.show()
        accent = (DARK_PALETTE if theme_name == "dark" else LIGHT_PALETTE).accent
        headings = modal.findChildren(QLabel, "section_heading")
        assert [h.text() for h in headings] == ["Grammar", "Meaning", "Review"]
        for heading in headings:
            assert heading.palette().color(heading.foregroundRole()).name() == accent
    finally:
        apply_theme("dark")
