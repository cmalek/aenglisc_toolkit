import time
from datetime import UTC, datetime

from oeapp.db import get_runtime_session
from oeapp.models import Note, Project, Sentence, Token
from structlog.testing import capture_logs


def test_project_updated_at_on_sentence_create(db_session):
    """Test that creating a sentence updates the project's updated_at."""
    session = get_runtime_session()
    project = Project.create(
        text="Initial text.", name="Test Project Create Sentence", session=session
    )
    db_session.commit()
    initial_updated_at = project.updated_at

    # Wait a bit to ensure timestamp will be different
    time.sleep(0.1)

    Sentence.create(
        project_id=project.id, display_order=2, text_oe="New sentence.", session=session
    )
    db_session.commit()

    db_session.refresh(project)
    assert project.updated_at > initial_updated_at


def test_project_updated_at_on_sentence_update(db_session):
    """Test that updating a sentence updates the project's updated_at."""
    session = get_runtime_session()
    project = Project.create(
        text="Initial text.", name="Test Project Update Sentence", session=session
    )
    db_session.commit()
    sentence = project.sentences[0]
    initial_updated_at = project.updated_at

    time.sleep(0.1)

    sentence.text_oe = "Updated text."
    sentence.save()

    db_session.refresh(project)
    assert project.updated_at > initial_updated_at


def test_project_updated_at_on_sentence_delete(db_session):
    """Test that deleting a sentence updates the project's updated_at."""
    session = get_runtime_session()
    project = Project.create(
        text="Sentence 1. Sentence 2.",
        name="Test Project Delete Sentence",
        session=session,
    )
    db_session.commit()
    sentence_to_delete = project.sentences[1]
    initial_updated_at = project.updated_at

    time.sleep(0.1)

    sentence_to_delete.delete()

    db_session.refresh(project)
    assert project.updated_at > initial_updated_at


def test_project_updated_at_on_token_update(db_session):
    """Test that updating a token updates the project's updated_at."""
    session = get_runtime_session()
    project = Project.create(
        text="Se cyning.", name="Test Project Update Token", session=session
    )
    db_session.commit()
    sentence = project.sentences[0]
    token = sentence.tokens[0]
    initial_updated_at = project.updated_at

    time.sleep(0.1)

    token.surface = "Changed"
    token.save()

    db_session.refresh(project)
    assert project.updated_at > initial_updated_at


def test_project_updated_at_on_annotation_update(db_session):
    """Test that updating an annotation updates the project's updated_at."""
    session = get_runtime_session()
    project = Project.create(
        text="Se cyning.", name="Test Project Update Annotation", session=session
    )
    db_session.commit()
    sentence = project.sentences[0]
    token = sentence.tokens[0]
    annotation = token.annotation
    initial_updated_at = project.updated_at

    time.sleep(0.1)

    annotation.pos = "V"
    annotation.save()

    db_session.refresh(project)
    assert project.updated_at > initial_updated_at


def test_project_updated_at_on_note_create(db_session):
    """Test that creating a note updates the project's updated_at."""
    session = get_runtime_session()
    project = Project.create(
        text="Se cyning.", name="Test Project Create Note", session=session
    )
    db_session.commit()
    sentence = project.sentences[0]
    initial_updated_at = project.updated_at

    time.sleep(0.1)

    note = Note(sentence_id=sentence.id, note_text_md="Test note")
    note.save()

    db_session.refresh(project)
    assert project.updated_at > initial_updated_at


def test_project_updated_at_on_note_delete(db_session):
    """Test that deleting a note updates the project's updated_at."""
    session = get_runtime_session()
    project = Project.create(
        text="Se cyning.", name="Test Project Delete Note", session=session
    )
    db_session.commit()
    sentence = project.sentences[0]
    note = Note(sentence_id=sentence.id, note_text_md="Test note")
    note.save()
    db_session.commit()

    db_session.refresh(project)
    initial_updated_at = project.updated_at

    time.sleep(0.1)

    note.delete()

    db_session.refresh(project)
    assert project.updated_at > initial_updated_at


def test_timestamps_are_utc(db_session):
    """Test that timestamps are close to UTC now."""
    session = get_runtime_session()
    project = Project.create(text="Test", name="Test Timestamps UTC", session=session)
    db_session.commit()
    now_utc = datetime.now(UTC).replace(tzinfo=None)

    # Should be within a small delta of now_utc
    assert abs((project.updated_at - now_utc).total_seconds()) < 5
    assert abs((project.created_at - now_utc).total_seconds()) < 5


def test_touch_skips_an_object_whose_project_cannot_be_resolved_and_logs(
    db_session, monkeypatch
):
    """One unresolvable object is logged and skipped; other projects still touch."""
    session = get_runtime_session()
    broken = Project.create(text="Se cyning.", name="Touch Broken", session=session)
    healthy = Project.create(text="Se cyning.", name="Touch Healthy", session=session)
    db_session.commit()
    old = datetime(2000, 1, 1)  # noqa: DTZ001
    broken.updated_at = old
    healthy.updated_at = old
    db_session.commit()

    broken_token = broken.sentences[0].tokens[0]
    healthy_sentence = healthy.sentences[0]
    broken_token.surface = "Changed"
    healthy_sentence.text_oe = "Updated text."

    def _unresolvable(_self):
        msg = "sentence unavailable"
        raise RuntimeError(msg)

    monkeypatch.setattr(Token, "sentence", property(_unresolvable))

    with capture_logs() as logs:
        db_session.flush()

    errors = [e for e in logs if e["event"] == "project.touch_on_change.error"]
    assert len(errors) == 1
    assert errors[0]["log_level"] == "error"
    assert healthy.updated_at > old
    assert broken.updated_at == old
