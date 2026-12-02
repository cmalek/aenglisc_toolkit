"""
Service functions commit their own writes (ADR 0023 D5).

These tests pass today because model ``save()``/``create()`` still commit.
They exist to go red in Task 5, when models stop committing, if a service
function missed its boundary ``session.commit()``. Each test calls one service
function, asserts the unit of work is closed, and reads the row back through
an independent session so only committed data is seen.
"""
# ruff: noqa: S101

from __future__ import annotations

from oeapp.models import RememberedAnnotation
from oeapp.models.annotation_preset import AnnotationPreset
from oeapp.services.annotation_preset_service import AnnotationPresetService
from oeapp.services.remembered_annotation_service import RememberedAnnotationService

from tests.conftest import create_test_project
from tests.support.unit_of_work import assert_unit_of_work_closed


def test_remember_token_annotation_commits(db_session, fresh_session):
    """remember_token_annotation persists the remembered entry."""
    project = create_test_project(db_session, name="Boundary Remember", text="sæ")
    token = min(project.sentences[0].tokens, key=lambda t: t.order_index)
    entry = RememberedAnnotationService().remember_token_annotation(token, None)
    assert_unit_of_work_closed(db_session)
    assert fresh_session.get(RememberedAnnotation, entry.id) is not None


def test_save_entry_commits(db_session, fresh_session):
    """save_entry persists the remembered entry."""
    entry = RememberedAnnotationService().save_entry(
        "sæ", None, {"modern_english_meaning": "sea"}
    )
    assert_unit_of_work_closed(db_session)
    stored = fresh_session.get(RememberedAnnotation, entry.id)
    assert stored is not None


def test_create_preset_commits(db_session, fresh_session):
    """create_preset persists the preset."""
    preset = AnnotationPresetService.create_preset("P1", "N", {"gender": "m"})
    assert_unit_of_work_closed(db_session)
    stored = fresh_session.get(AnnotationPreset, preset.id)
    assert stored is not None
    assert stored.name == "P1"


def test_update_preset_commits(db_session, fresh_session):
    """update_preset persists the change."""
    preset = AnnotationPresetService.create_preset("P2", "N", {"gender": "m"})
    AnnotationPresetService.update_preset(preset.id, "P2b", {"gender": "f"})
    assert_unit_of_work_closed(db_session)
    stored = fresh_session.get(AnnotationPreset, preset.id)
    assert stored is not None
    assert stored.name == "P2b"
    assert stored.gender == "f"


def test_delete_preset_commits(db_session, fresh_session):
    """delete_preset persists the deletion."""
    preset = AnnotationPresetService.create_preset("P3", "N", {})
    preset_id = preset.id
    assert AnnotationPresetService.delete_preset(preset_id) is True
    assert_unit_of_work_closed(db_session)
    assert fresh_session.get(AnnotationPreset, preset_id) is None
