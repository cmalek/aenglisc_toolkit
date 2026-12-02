"""Comprehensive unit tests for Token model."""

from datetime import UTC, datetime

import pytest
from oeapp.db import get_runtime_session
from oeapp.models.annotation import Annotation
from oeapp.models.token import Token
from sqlalchemy.exc import IntegrityError

from tests.conftest import create_test_project, create_test_sentence


class TestToken:
    """Test cases for Token model."""

    def test_create_model(self, db_session):
        """Test model creation."""
        session = get_runtime_session()
        project = create_test_project(db_session)
        sentence = create_test_sentence(db_session, project.id, "Se cyning")
        # Use existing token created by Sentence.create
        tokens = Token.list(sentence.id, session=session)
        token = tokens[0]

        assert token.id is not None
        assert token.sentence_id == sentence.id
        assert token.surface in ["Se", "cyning"]  # Could be either
        assert isinstance(token.created_at, datetime)

    def test_get_returns_existing(self, db_session):
        """Test get() returns existing token."""
        session = get_runtime_session()
        project = create_test_project(db_session)
        sentence = create_test_sentence(db_session, project.id, "Se cyning")
        tokens = Token.list(sentence.id, session=session)
        token_id = tokens[0].id

        retrieved = Token.get(token_id, session=session)
        assert retrieved is not None
        assert retrieved.id == token_id
        assert retrieved.surface == tokens[0].surface

    def test_get_returns_none_for_nonexistent(self, db_session):
        """Test get() returns None for nonexistent token."""
        session = get_runtime_session()
        result = Token.get(99999, session=session)
        assert result is None

    def test_list_returns_tokens_for_sentence(self, db_session):
        """Test list() returns tokens for sentence ordered by order_index."""
        session = get_runtime_session()
        project = create_test_project(db_session)
        sentence = create_test_sentence(db_session, project.id, "Se cyning wæs")

        tokens = Token.list(sentence.id, session=session)
        assert len(tokens) >= 3
        assert all(t.sentence_id == sentence.id for t in tokens)
        # Check ordering
        for i in range(len(tokens) - 1):
            assert tokens[i].order_index < tokens[i + 1].order_index

    def test_list_returns_empty_when_no_tokens(self, db_session):
        """Test list() returns empty list when no tokens exist."""
        session = get_runtime_session()
        project = create_test_project(db_session)
        sentence = create_test_sentence(db_session, project.id, "")
        # Empty sentence should have no tokens
        tokens = Token.list(sentence.id, session=session)
        assert tokens == []

    def test_create_from_sentence_creates_tokens(self, db_session):
        """Test create_from_sentence() creates tokens from text."""
        session = get_runtime_session()
        project = create_test_project(db_session)
        sentence = create_test_sentence(db_session, project.id, "Se cyning")

        # Clear existing tokens
        existing = Token.list(sentence.id, session=session)
        for token in existing:
            token.delete()
        db_session.commit()

        tokens = Token.create_from_sentence(sentence.id, "Se cyning", session=session)

        assert len(tokens) == 2
        assert tokens[0].surface == "Se"
        assert tokens[0].order_index == 0
        assert tokens[1].surface == "cyning"
        assert tokens[1].order_index == 1

    def test_create_from_sentence_creates_annotations(self, db_session):
        """Test create_from_sentence() creates empty annotations."""
        session = get_runtime_session()
        project = create_test_project(db_session)
        sentence = create_test_sentence(db_session, project.id, "Se cyning")

        # Clear existing tokens
        existing = Token.list(sentence.id, session=session)
        for token in existing:
            token.delete()
        db_session.commit()

        tokens = Token.create_from_sentence(sentence.id, "Se cyning", session=session)

        # Check that annotations were created
        for token in tokens:
            assert token.id is not None
            annotation = Annotation.get(token.id, session=session)
            assert annotation is not None

    def test_to_json_serializes_token(self, db_session):
        """Test to_json() serializes token data."""
        session = get_runtime_session()
        project = create_test_project(db_session)
        sentence = create_test_sentence(db_session, project.id, "Se cyning")
        tokens = Token.list(sentence.id, session=session)
        token = tokens[0]

        data = token.to_json()
        assert data["order_index"] == token.order_index
        assert data["surface"] == token.surface
        assert data["surface_normalized"] == token.surface_normalized
        assert data["lemma"] == token.lemma
        assert "created_at" in data
        assert "updated_at" in data

    def test_to_json_sets_annotation_null_for_untouched_default_annotation(
        self, db_session
    ):
        """Untouched auto-created annotation should serialize as null."""
        session = get_runtime_session()
        project = create_test_project(db_session)
        sentence = create_test_sentence(db_session, project.id, "Se cyning")
        token = Token.list(sentence.id, session=session)[0]

        data = token.to_json()
        assert "annotation" in data
        assert data["annotation"] is None

    def test_to_json_includes_annotation(self, db_session):
        """Test to_json() includes annotation if present."""
        session = get_runtime_session()
        project = create_test_project(db_session)
        sentence = create_test_sentence(db_session, project.id, "Se cyning")
        tokens = Token.list(sentence.id, session=session)
        token = tokens[0]

        # Add annotation
        annotation = Annotation.get(token.id, session=session)
        if annotation:
            annotation.pos = "N"
            annotation.gender = "m"
            annotation.save()

        data = token.to_json()
        assert "annotation" in data
        assert data["annotation"]["pos"] == "N"
        assert data["annotation"]["gender"] == "m"

    def test_to_json_excludes_annotation_when_none(self, db_session):
        """Test to_json() excludes annotation when None."""
        session = get_runtime_session()
        project = create_test_project(db_session)
        sentence = create_test_sentence(db_session, project.id, "Se cyning")
        tokens = Token.list(sentence.id, session=session)
        token = tokens[0]

        # Ensure no annotation
        annotation = Annotation.get(token.id, session=session)
        if annotation:
            annotation.delete()

        data = token.to_json()
        # Annotation key should not be present or should be None
        if "annotation" in data:
            assert data["annotation"] is None

    def test_from_json_creates_token(self, db_session):
        """Test from_json() creates token from data."""
        session = get_runtime_session()
        project = create_test_project(db_session)
        sentence = create_test_sentence(db_session, project.id, "Se cyning")

        token_data = {
            "order_index": 2,
            "surface": "wæs",
            "lemma": "wesan",
            "created_at": "2024-01-15T10:30:45+00:00",
            "updated_at": "2024-01-15T10:30:45+00:00",
        }
        token = Token.from_json(sentence.id, token_data, session=session)

        assert token.sentence_id == sentence.id
        assert token.order_index == 2
        assert token.surface == "wæs"
        assert token.surface_normalized == "wæs"
        assert token.lemma == "wesan"

    def test_from_json_creates_annotation(self, db_session):
        """Test from_json() creates annotation if present in data."""
        session = get_runtime_session()
        project = create_test_project(db_session)
        sentence = create_test_sentence(db_session, project.id, "Se cyning")

        token_data = {
            "order_index": 2,
            "surface": "wæs",
            "annotation": {
                "pos": "V",
                "verb_tense": "p",
            },
        }
        token = Token.from_json(sentence.id, token_data, session=session)

        annotation = Annotation.get(token.id, session=session)
        assert annotation is not None
        assert annotation.pos == "V"
        assert annotation.verb_tense == "p"

    def test_from_json_handles_missing_annotation(self, db_session):
        """Test from_json() handles missing annotation in data."""
        session = get_runtime_session()
        project = create_test_project(db_session)
        sentence = create_test_sentence(db_session, project.id, "Se cyning")

        token_data = {
            "order_index": 2,
            "surface": "wæs",
        }
        token = Token.from_json(sentence.id, token_data, session=session)

        # Should still create token
        assert token.surface == "wæs"

    def test_delete_removes_token(self, db_session):
        """Test deleting token removes it."""
        session = get_runtime_session()
        project = create_test_project(db_session)
        sentence = create_test_sentence(db_session, project.id, "Se cyning")
        tokens = Token.list(sentence.id, session=session)
        token_id = tokens[0].id

        # Delete token directly
        token = Token.get(token_id, session=session)
        token.delete()

        assert Token.get(token_id, session=session) is None

    def test_delete_cascades_to_annotation(self, db_session):
        """Test deleting token cascades to annotation."""
        session = get_runtime_session()
        project = create_test_project(db_session)
        sentence = create_test_sentence(db_session, project.id, "Se cyning")
        tokens = Token.list(sentence.id, session=session)
        token = tokens[0]

        # Ensure annotation exists
        annotation = Annotation.get(token.id, session=session)
        assert annotation is not None

        token.delete()

        # Annotation should be deleted via cascade
        annotation_after = Annotation.get(token.id, session=session)
        assert annotation_after is None

    def test_unique_constraint_prevents_duplicate_order(self, db_session):
        """Test unique constraint prevents duplicate order_index per sentence."""
        project = create_test_project(db_session)
        sentence = create_test_sentence(db_session, project.id, "")

        # Try to create token with duplicate order_index
        token1 = Token(sentence_id=sentence.id, order_index=0, surface="first")
        token1.save()

        with pytest.raises(IntegrityError):
            token2 = Token(sentence_id=sentence.id, order_index=0, surface="second")
            token2.save()

    def test_created_at_set_on_creation(self, db_session):
        """Test created_at is set on creation."""
        project = create_test_project(db_session)
        sentence = create_test_sentence(db_session, project.id, "Se cyning")

        before = datetime.now(UTC).replace(tzinfo=None)
        token = Token(sentence_id=sentence.id, order_index=10, surface="test")
        token.save()
        after = datetime.now(UTC).replace(tzinfo=None)

        assert before <= token.created_at <= after

    def test_updated_at_updates_on_change(self, db_session):
        """Test updated_at updates when token is modified."""
        session = get_runtime_session()
        project = create_test_project(db_session)
        sentence = create_test_sentence(db_session, project.id, "Se cyning")
        tokens = Token.list(sentence.id, session=session)
        token = tokens[0]
        original_updated = token.updated_at

        import time

        time.sleep(0.01)

        token.surface = "updated"
        token.save()
        db_session.refresh(token)

        assert token.updated_at > original_updated

    def test_surface_normalized_updates_with_surface(self, db_session):
        """Token should keep surface_normalized in sync with surface."""
        session = get_runtime_session()
        project = create_test_project(db_session)
        sentence = create_test_sentence(db_session, project.id, "Hēah-þing")
        token = Token.list(sentence.id, session=session)[0]

        token.surface = "Hēah-ðing"
        token.save()
        db_session.refresh(token)

        assert token.surface_normalized == "heahþing"

    def test_relationship_with_sentence(self, db_session):
        """Test token has relationship with sentence."""
        session = get_runtime_session()
        project = create_test_project(db_session)
        sentence = create_test_sentence(db_session, project.id, "Se cyning")
        tokens = Token.list(sentence.id, session=session)
        token = tokens[0]

        assert token.sentence.id == sentence.id
        assert token.sentence.text_oe == "Se cyning"

    def test_relationship_with_annotation(self, db_session):
        """Test token has relationship with annotation."""
        session = get_runtime_session()
        project = create_test_project(db_session)
        sentence = create_test_sentence(db_session, project.id, "Se cyning")
        tokens = Token.list(sentence.id, session=session)
        token = tokens[0]

        # Annotation should exist (created by create_from_sentence)
        assert token.annotation is not None
        assert token.annotation.token_id == token.id


class TestTokenize:
    """Test cases for Token.tokenize() static method."""

    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            pytest.param("Se cyning", ["Se", "cyning"], id="simple_sentence"),
            pytest.param(
                "Se cyning wæs.",
                ["Se", "cyning", "wæs"],
                id="trailing_punctuation_filtered",
            ),
            pytest.param("", [], id="empty_string"),
            pytest.param("   ", [], id="whitespace_only"),
            pytest.param("þā ðæt", ["þā", "ðæt"], id="old_english_characters"),
            pytest.param("Se    cyning", ["Se", "cyning"], id="multiple_spaces"),
            pytest.param(
                "Se cyning.", ["Se", "cyning"], id="punctuation_attached_to_word"
            ),
            pytest.param(
                "Hwæt! Se cyning wæs gōd.",
                ["Hwæt", "!", "Se", "cyning", "wæs", "gōd"],
                id="mid_sentence_punctuation_kept",
            ),
            pytest.param(
                'Þā cwæð hē: "Hwæt sceal iċ singan?" ',
                ["Þā", "cwæð", "hē", "Hwæt", "sceal", "iċ", "singan"],
                id="quotes_stripped",
            ),
            pytest.param("ġe-wāt", ["ġe-wāt"], id="hyphenated_ge_wat"),
            pytest.param("be-bode", ["be-bode"], id="hyphenated_be_bode"),
            pytest.param("be-ġȳman", ["be-ġȳman"], id="hyphenated_be_gyman"),
            pytest.param(
                "ġe-wāt,", ["ġe-wāt"], id="hyphenated_word_with_trailing_comma"
            ),
            pytest.param(
                "ġe-wāt be-bode",
                ["ġe-wāt", "be-bode"],
                id="multiple_hyphenated_words",
            ),
            pytest.param(
                "Se cyning wæs", ["Se", "cyning", "wæs"], id="no_hyphenated_words"
            ),
            pytest.param(
                "ġe-wāt cyning", ["ġe-wāt", "cyning"], id="hyphenated_word_at_start"
            ),
            pytest.param(
                "Se cyning ġe-wāt",
                ["Se", "cyning", "ġe-wāt"],
                id="hyphenated_word_at_end",
            ),
            pytest.param("ġe–wāt", ["ġe–wāt"], id="en_dash"),
            pytest.param("ġe—wāt", ["ġe—wāt"], id="em_dash"),
            pytest.param(
                "Se ġe-wāt cyning",
                ["Se", "ġe-wāt", "cyning"],
                id="hyphenated_word_in_middle",
            ),
            pytest.param(
                "ġe-wāt, be-bode.",
                ["ġe-wāt", "be-bode"],
                id="multiple_hyphenated_words_with_punctuation",
            ),
        ],
    )
    def test_tokenize_cases(self, text, expected):
        """Token.tokenize splits Old English text into word tokens."""
        assert Token.tokenize(text) == expected

    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            pytest.param('."', [], id="quote-only"),
            pytest.param("x,ge-myndig", ["x", "ge-myndig"], id="comma-before"),
            pytest.param(".ge-myndig", [".", "ge-myndig"], id="period-before"),
            pytest.param('"ge-myndig', ["ge-myndig"], id="quote-before"),
            pytest.param('."ge-myndig', ["ge-myndig"], id="quote-combo-before"),
            pytest.param('ge-myndig."', ["ge-myndig"], id="period-quote-after"),
        ],
    )
    def test_tokenize_punctuation_around_hyphenated_words(self, text, expected):
        """Punctuation attached to a hyphenated word is dropped or kept apart."""
        assert Token.tokenize(text) == expected

    @pytest.mark.parametrize(
        "text",
        [
            pytest.param("word - word", id="single_spaces"),
            pytest.param("word  -  word", id="multiple_spaces"),
        ],
    )
    def test_tokenize_standalone_hyphen_is_dropped(self, text):
        """A hyphen surrounded by spaces is not part of any token."""
        assert Token.tokenize(text) == ["word", "word"]
