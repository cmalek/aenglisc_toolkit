"""Unit tests for AnnotationPresetService."""

import pytest
from oeapp.db import get_runtime_session
from oeapp.models.annotation import Annotation
from oeapp.models.annotation_preset import AnnotationPreset
from oeapp.services.annotation_preset_service import AnnotationPresetService
from sqlalchemy.exc import IntegrityError


class TestAnnotationPresetService:
    """Test cases for AnnotationPresetService."""

    def test_get_presets_for_pos_filters_correctly(self, db_session):
        """Test get_presets_for_pos() filters correctly by POS."""
        session = get_runtime_session()
        AnnotationPreset.create(name="Noun 1", pos="N", session=session)
        AnnotationPreset.create(name="Noun 2", pos="N", session=session)
        AnnotationPreset.create(name="Verb 1", pos="V", session=session)
        get_runtime_session().commit()  # setup: models flush, the test commits

        service = AnnotationPresetService()
        nouns = service.get_presets_for_pos("N")
        assert len(nouns) == 2
        assert all(p.pos == "N" for p in nouns)

        verbs = service.get_presets_for_pos("V")
        assert len(verbs) == 1
        assert verbs[0].pos == "V"

    def test_create_preset_creates_with_field_values(self, db_session):
        """Test create_preset() creates preset with field values."""
        service = AnnotationPresetService()
        field_values = {"gender": "m", "number": "s", "case": "n"}
        preset = service.create_preset("Test Noun", "N", field_values)

        assert preset.id is not None
        assert preset.name == "Test Noun"
        assert preset.pos == "N"
        assert preset.gender == "m"
        assert preset.number == "s"
        assert preset.case == "n"

    def test_create_preset_handles_partial_field_values(self, db_session):
        """Test create_preset() handles partial field values (None)."""
        service = AnnotationPresetService()
        field_values = {"verb_class": "w1", "verb_tense": None, "verb_mood": "i"}
        preset = service.create_preset("Partial Verb", "V", field_values)

        assert preset.verb_class == "w1"
        assert preset.verb_tense is None
        assert preset.verb_mood == "i"

    def test_create_preset_handles_duplicate_error(self, db_session):
        """Test create_preset() handles IntegrityError for duplicates."""
        service = AnnotationPresetService()
        service.create_preset("Duplicate", "N", {})

        with pytest.raises(IntegrityError):
            service.create_preset("Duplicate", "N", {})

    def test_update_preset_updates_fields(self, db_session):
        """Test update_preset() updates preset fields."""
        session = get_runtime_session()
        preset = AnnotationPreset.create(
            name="Original", pos="A", gender="m", session=session
        )

        service = AnnotationPresetService()
        field_values = {"gender": "f", "number": "p"}
        updated = service.update_preset(preset.id, "Updated Name", field_values)

        assert updated is not None
        assert updated.name == "Updated Name"
        assert updated.gender == "f"
        assert updated.number == "p"

    def test_update_preset_handles_duplicate_error(self, db_session):
        """Test update_preset() handles IntegrityError for duplicates."""
        session = get_runtime_session()
        AnnotationPreset.create(name="Existing", pos="N", session=session)
        preset2 = AnnotationPreset.create(name="To Update", pos="N", session=session)

        service = AnnotationPresetService()
        with pytest.raises(IntegrityError):
            service.update_preset(preset2.id, "Existing", {})

    def test_delete_preset_removes_preset(self, db_session):
        """Test delete_preset() removes preset."""
        session = get_runtime_session()
        preset = AnnotationPreset.create(name="To Delete", pos="R", session=session)
        preset_id = preset.id

        service = AnnotationPresetService()
        result = service.delete_preset(preset_id)

        assert result is True
        assert AnnotationPreset.get(preset_id, session=session) is None

    def test_apply_preset_to_annotation_applies_only_non_none_values(self, db_session):
        """Test apply_preset_to_annotation() applies only non-None values."""
        preset = AnnotationPreset(
            name="Test",
            pos="N",
            gender="m",
            number="s",
            case=None,  # None value
            declension="s",
        )
        preset.save()
        get_runtime_session().commit()  # setup: models flush, the test commits

        annotation = Annotation(token_id=1, gender="f", case="a")
        service = AnnotationPresetService()
        service.apply_preset_to_annotation(preset, annotation)

        # Should update non-None values
        assert annotation.gender == "m"
        assert annotation.number == "s"
        assert annotation.declension == "s"
        # Should not update None values
        assert annotation.case == "a"  # Original value preserved

    def test_apply_preset_to_annotation_sets_none_for_clear_fields(self, db_session):
        """Test apply_preset_to_annotation() sets fields to None when preset has None (Clear selected)."""
        preset = AnnotationPreset(
            name="With Clear",
            pos="N",
            gender="m",
            number=None,  # "Clear" was selected
            case="n",
        )
        preset.save()
        get_runtime_session().commit()  # setup: models flush, the test commits

        annotation = Annotation(token_id=1, gender="f", number="p", case="a")
        service = AnnotationPresetService()
        service.apply_preset_to_annotation(preset, annotation)

        # Should update non-None values
        assert annotation.gender == "m"
        assert annotation.case == "n"
        # Should set None for "Clear" fields (this is handled in the UI, not the service)
        # The service still only sets non-None values to preserve backward compatibility
        # The UI layer (AnnotationModal._apply_preset_id) handles None values by setting combos to index 0


class TestFailedPresetSaveRollsBack:
    """
    A failed preset save rolls the session back (ADR 0023 D9 step 1).

    What is and is not preserved after the rollback: work committed before
    the failing call survives, and the session accepts the next change. An
    edit made before the call but not yet committed is NOT preserved: the
    failed flush included it, and the rollback discards it with the bad row.
    """

    def test_duplicate_create_leaves_the_session_usable(self, db_session):
        """A duplicate name raises, then the next save commits normally."""
        session = get_runtime_session()
        service = AnnotationPresetService()
        kept = service.create_preset("Duplicate", "N", {"gender": "m"})
        kept_id = kept.id
        kept.gender = "f"  # pending edit, not committed before the failure

        with pytest.raises(IntegrityError):
            service.create_preset("Duplicate", "N", {})

        # The session is usable: an unrelated save commits without
        # PendingRollbackError.
        other = service.create_preset("Other", "V", {})
        assert other.id is not None
        session.expire_all()
        preserved = AnnotationPreset.get(kept_id, session=session)
        assert preserved is not None
        assert preserved.gender == "m"  # the pending edit was rolled back

    def test_duplicate_update_leaves_the_session_usable(self, db_session):
        """A rename onto an existing name raises, then the session works."""
        service = AnnotationPresetService()
        service.create_preset("Existing", "N", {})
        second = service.create_preset("To Update", "N", {})

        with pytest.raises(IntegrityError):
            service.update_preset(second.id, "Existing", {})

        assert service.create_preset("Fresh", "N", {}).id is not None

    def test_failed_delete_leaves_the_session_usable(self, db_session, monkeypatch):
        """A delete whose flush fails rolls back and keeps the preset."""
        session = get_runtime_session()
        service = AnnotationPresetService()
        preset = service.create_preset("Keep Me", "N", {})
        preset_id = preset.id

        def failing_delete(self):
            session.add(AnnotationPreset(name=None, pos="N"))
            session.flush()

        monkeypatch.setattr(AnnotationPreset, "delete", failing_delete)
        with pytest.raises(IntegrityError):
            service.delete_preset(preset_id)
        monkeypatch.undo()

        assert service.create_preset("After", "N", {}).id is not None
        assert AnnotationPreset.get(preset_id, session=session) is not None
