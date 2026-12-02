"""Unit tests for Token.update_from_sentence and related methods."""

from types import SimpleNamespace

from oeapp.db import get_runtime_session
from oeapp.models.idiom import Idiom
from oeapp.models.note import Note
from oeapp.models.token import Token
from sqlalchemy import select

from tests.conftest import create_test_project, create_test_sentence


class TestUpdateFromSentence:
    """Test cases for Token.update_from_sentence."""

    def test_no_changes(self, db_session, project_and_sentence):
        """Test updating with no changes to tokens."""
        session = get_runtime_session()
        _, sentence_id = project_and_sentence

        # Delete existing tokens from the fixture-created sentence
        existing_tokens = Token.list(sentence_id, session=session)
        for token in existing_tokens:
            token.delete()
        db_session.commit()

        # Create tokens manually
        token1 = Token(sentence_id=sentence_id, order_index=0, surface="Se")
        token1.save()
        token2 = Token(sentence_id=sentence_id, order_index=1, surface="cyning")
        token2.save()

        # Update with same text
        Token.update_from_sentence("Se cyning", sentence_id, session=session)

        tokens = Token.list(sentence_id, session=session)
        assert len(tokens) == 2
        assert tokens[0].surface == "Se"
        assert tokens[0].order_index == 0
        assert tokens[1].surface == "cyning"
        assert tokens[1].order_index == 1

    def test_add_new_tokens(self, db_session, project_and_sentence):
        """Test adding new tokens to sentence."""
        session = get_runtime_session()
        _, sentence_id = project_and_sentence

        # Delete existing tokens from the fixture-created sentence
        existing_tokens = Token.list(sentence_id, session=session)
        for token in existing_tokens:
            token.delete()
        db_session.commit()

        # Create tokens manually
        token1 = Token(sentence_id=sentence_id, order_index=0, surface="Se")
        token1.save()
        token2 = Token(sentence_id=sentence_id, order_index=1, surface="cyning")
        token2.save()

        # Add a new token
        Token.update_from_sentence("Se cyning wæs", sentence_id, session=session)

        tokens = Token.list(sentence_id, session=session)
        assert len(tokens) == 3
        assert tokens[0].surface == "Se"
        assert tokens[1].surface == "cyning"
        assert tokens[2].surface == "wæs"
        # Verify sequential numbering
        for i, token in enumerate(tokens):
            assert token.order_index == i

    def test_remove_tokens(self, db_session, project_and_sentence):
        """Test removing tokens from sentence."""
        session = get_runtime_session()
        _, sentence_id = project_and_sentence

        # Delete existing tokens from the fixture-created sentence
        existing_tokens = Token.list(sentence_id, session=session)
        for token in existing_tokens:
            token.delete()
        db_session.commit()

        # Create tokens manually
        token1 = Token(sentence_id=sentence_id, order_index=0, surface="Se")
        token1.save()
        token2 = Token(sentence_id=sentence_id, order_index=1, surface="cyning")
        token2.save()
        token3 = Token(sentence_id=sentence_id, order_index=2, surface="wæs")
        token3.save()

        # Remove a token
        Token.update_from_sentence("Se cyning", sentence_id, session=session)

        tokens = Token.list(sentence_id, session=session)
        assert len(tokens) == 2
        assert tokens[0].surface == "Se"
        assert tokens[1].surface == "cyning"
        # Verify sequential numbering
        for i, token in enumerate(tokens):
            assert token.order_index == i

    def test_reorder_tokens(self, db_session, project_and_sentence):
        """Test reordering tokens."""
        session = get_runtime_session()
        _, sentence_id = project_and_sentence

        # Delete existing tokens from the fixture-created sentence
        existing_tokens = Token.list(sentence_id, session=session)
        for token in existing_tokens:
            token.delete()
        db_session.commit()

        # Create tokens manually
        token1 = Token(sentence_id=sentence_id, order_index=0, surface="Se")
        token1.save()
        token2 = Token(sentence_id=sentence_id, order_index=1, surface="cyning")
        token2.save()

        # Reorder tokens
        Token.update_from_sentence("cyning Se", sentence_id, session=session)

        tokens = Token.list(sentence_id, session=session)
        assert len(tokens) == 2
        assert tokens[0].surface == "cyning"
        assert tokens[0].order_index == 0
        assert tokens[1].surface == "Se"
        assert tokens[1].order_index == 1

    def test_render_token_surface(self, db_session, project_and_sentence):
        """
        Test render token surface form.

        When surface form changes at the same position, the token is preserved
        and its surface is updated. The algorithm matches by position first,
        then by surface for unmatched positions.
        """
        session = get_runtime_session()
        _, sentence_id = project_and_sentence

        # Delete existing tokens from the fixture-created sentence
        existing_tokens = Token.list(sentence_id, session=session)
        for token in existing_tokens:
            token.delete()
        db_session.commit()

        # Create tokens manually
        token1 = Token(sentence_id=sentence_id, order_index=0, surface="Se")
        token1.save()
        token2 = Token(sentence_id=sentence_id, order_index=1, surface="cyning")
        token2.save()
        original_token_id = token1.id

        # Update surface form - "Se" changes to "Þā" at same position
        Token.update_from_sentence("Þā cyning", sentence_id, session=session)

        tokens = Token.list(sentence_id, session=session)
        assert len(tokens) == 2
        # First token should be preserved (same position) with updated surface
        assert tokens[0].surface == "Þā"
        assert tokens[0].id == original_token_id  # Token preserved, surface updated
        # Second token should be preserved (same surface and position)
        assert tokens[1].surface == "cyning"
        assert tokens[1].id == token2.id

    def test_complex_reordering_with_duplicates(self, db_session, project_and_sentence):
        """Test complex reordering with duplicate tokens."""
        session = get_runtime_session()
        _, sentence_id = project_and_sentence

        # Delete existing tokens from the fixture-created sentence
        existing_tokens = Token.list(sentence_id, session=session)
        for token in existing_tokens:
            token.delete()
        db_session.commit()

        # Create tokens with duplicates manually
        token1 = Token(sentence_id=sentence_id, order_index=0, surface="þā")
        db_session.add(token1)
        db_session.flush()
        token2 = Token(sentence_id=sentence_id, order_index=1, surface="cyning")
        db_session.add(token2)
        db_session.flush()
        token3 = Token(sentence_id=sentence_id, order_index=2, surface="þā")
        db_session.add(token3)
        db_session.flush()
        token4 = Token(sentence_id=sentence_id, order_index=3, surface="wæs")
        db_session.add(token4)
        db_session.flush()

        # Reorder and change
        Token.update_from_sentence("þā wæs cyning þā", sentence_id, session=session)

        tokens = Token.list(sentence_id, session=session)
        assert len(tokens) == 4
        assert tokens[0].surface == "þā"
        assert tokens[1].surface == "wæs"
        assert tokens[2].surface == "cyning"
        assert tokens[3].surface == "þā"
        # Verify sequential numbering
        for i, token in enumerate(tokens):
            assert token.order_index == i

    def test_preserve_annotations(self, db_session, project_and_sentence):
        """Test that token annotations are preserved when tokens are matched."""
        session = get_runtime_session()
        _, sentence_id = project_and_sentence

        # Delete existing tokens from the fixture-created sentence
        existing_tokens = Token.list(sentence_id, session=session)
        for token in existing_tokens:
            token.delete()
        db_session.commit()

        # Create tokens manually
        token1 = Token(sentence_id=sentence_id, order_index=0, surface="Se")
        token1.save()
        token2 = Token(sentence_id=sentence_id, order_index=1, surface="cyning")
        token2.save()
        original_token_id = token1.id

        # Add annotation
        from oeapp.models.annotation import Annotation

        annotation = Annotation(
            token_id=token1.id, pos="R", gender="m", number="s", case="n"
        )
        annotation.save()

        # Update sentence (reorder)
        Token.update_from_sentence("cyning Se", sentence_id, session=session)

        # Verify annotation still exists on the matched token
        tokens = Token.list(sentence_id, session=session)
        token_with_annotation = None
        for t in tokens:
            if t.id == original_token_id:
                token_with_annotation = t
                break

        assert token_with_annotation is not None
        annotation = db_session.get(Annotation, original_token_id)
        assert annotation is not None
        assert annotation.pos == "R"
        assert annotation.gender == "m"

    def test_sequential_numbering_after_insertion(
        self, db_session, project_and_sentence
    ):
        """Test that tokens are numbered sequentially after insertion."""
        session = get_runtime_session()
        _, sentence_id = project_and_sentence

        # Delete existing tokens from the fixture-created sentence
        existing_tokens = Token.list(sentence_id, session=session)
        for token in existing_tokens:
            token.delete()
        db_session.commit()

        # Create tokens manually
        token1 = Token(sentence_id=sentence_id, order_index=0, surface="Se")
        token1.save()
        token2 = Token(sentence_id=sentence_id, order_index=1, surface="cyning")
        token2.save()

        # Insert token in middle
        Token.update_from_sentence("Se wæs cyning", sentence_id, session=session)

        tokens = Token.list(sentence_id, session=session)
        assert len(tokens) == 3
        # Verify sequential numbering (0, 1, 2)
        for i, token in enumerate(tokens):
            assert token.order_index == i, (
                f"Token at index {i} has order_index {token.order_index}, expected {i}"
            )

    def test_sequential_numbering_after_deletion(
        self, db_session, project_and_sentence
    ):
        """Test that tokens are numbered sequentially after deletion."""
        session = get_runtime_session()
        _, sentence_id = project_and_sentence

        # Delete existing tokens from the fixture-created sentence
        existing_tokens = Token.list(sentence_id, session=session)
        for token in existing_tokens:
            token.delete()
        db_session.commit()

        # Create tokens manually
        token1 = Token(sentence_id=sentence_id, order_index=0, surface="Se")
        token1.save()
        token2 = Token(sentence_id=sentence_id, order_index=1, surface="cyning")
        token2.save()
        token3 = Token(sentence_id=sentence_id, order_index=2, surface="wæs")
        token3.save()

        # Delete middle token
        Token.update_from_sentence("Se wæs", sentence_id, session=session)

        tokens = Token.list(sentence_id, session=session)
        assert len(tokens) == 2
        # Verify sequential numbering (0, 1)
        for i, token in enumerate(tokens):
            assert token.order_index == i, (
                f"Token at index {i} has order_index {token.order_index}, expected {i}"
            )

    def test_sequential_numbering_after_reorder(self, db_session, project_and_sentence):
        """Test that tokens are numbered sequentially after reordering."""
        session = get_runtime_session()
        _, sentence_id = project_and_sentence

        # Delete existing tokens from the fixture-created sentence
        existing_tokens = Token.list(sentence_id, session=session)
        for token in existing_tokens:
            token.delete()
        db_session.commit()

        # Create tokens manually
        token1 = Token(sentence_id=sentence_id, order_index=0, surface="Se")
        token1.save()
        token2 = Token(sentence_id=sentence_id, order_index=1, surface="cyning")
        token2.save()
        token3 = Token(sentence_id=sentence_id, order_index=2, surface="wæs")
        token3.save()

        # Complete reorder
        Token.update_from_sentence("wæs Se cyning", sentence_id, session=session)

        tokens = Token.list(sentence_id, session=session)
        assert len(tokens) == 3
        # Verify sequential numbering
        for i, token in enumerate(tokens):
            assert token.order_index == i, (
                f"Token at index {i} has order_index {token.order_index}, expected {i}"
            )

    def test_no_gaps_in_numbering(self, db_session, project_and_sentence):
        """Test that there are no gaps in token numbering."""
        session = get_runtime_session()
        _, sentence_id = project_and_sentence

        # Delete existing tokens from the fixture-created sentence
        existing_tokens = Token.list(sentence_id, session=session)
        for token in existing_tokens:
            token.delete()
        db_session.commit()

        # Create tokens manually
        token1 = Token(sentence_id=sentence_id, order_index=0, surface="Se")
        token1.save()
        token2 = Token(sentence_id=sentence_id, order_index=1, surface="cyning")
        token2.save()
        token3 = Token(sentence_id=sentence_id, order_index=2, surface="wæs")
        token3.save()

        # Make various changes
        Token.update_from_sentence("Þā cyning", sentence_id, session=session)

        tokens = Token.list(sentence_id, session=session)
        order_indices = [token.order_index for token in tokens]
        order_indices.sort()

        # Should be sequential with no gaps
        assert order_indices == list(range(len(tokens)))

    def test_all_positions_filled(self, db_session, project_and_sentence):
        """Test that all positions are filled after update."""
        session = get_runtime_session()
        _, sentence_id = project_and_sentence

        # Delete existing tokens from the fixture-created sentence
        existing_tokens = Token.list(sentence_id, session=session)
        for token in existing_tokens:
            token.delete()
        db_session.commit()

        # Create tokens manually
        token1 = Token(sentence_id=sentence_id, order_index=0, surface="Se")
        token1.save()
        token2 = Token(sentence_id=sentence_id, order_index=1, surface="cyning")
        token2.save()

        Token.update_from_sentence("Se cyning wæs þā", sentence_id, session=session)

        tokens = Token.list(sentence_id, session=session)
        assert len(tokens) == 4

        # Check that we have tokens at positions 0, 1, 2, 3
        positions = {token.order_index for token in tokens}
        assert positions == {0, 1, 2, 3}

    def test_handles_empty_sentence(self, db_session, project_and_sentence):
        """Test updating to an empty sentence."""
        session = get_runtime_session()
        _, sentence_id = project_and_sentence

        # Delete existing tokens from the fixture-created sentence
        existing_tokens = Token.list(sentence_id, session=session)
        for token in existing_tokens:
            token.delete()
        db_session.commit()

        # Create tokens manually
        token1 = Token(sentence_id=sentence_id, order_index=0, surface="Se")
        token1.save()
        token2 = Token(sentence_id=sentence_id, order_index=1, surface="cyning")
        token2.save()

        Token.update_from_sentence("", sentence_id, session=session)

        tokens = Token.list(sentence_id, session=session)
        assert len(tokens) == 0

    def test_handles_single_token(self, db_session, project_and_sentence):
        """Test updating with a single token."""
        session = get_runtime_session()
        _, sentence_id = project_and_sentence

        # Delete existing tokens from the fixture-created sentence
        existing_tokens = Token.list(sentence_id, session=session)
        for token in existing_tokens:
            token.delete()
        db_session.commit()

        # Create tokens manually
        token1 = Token(sentence_id=sentence_id, order_index=0, surface="Se")
        token1.save()
        token2 = Token(sentence_id=sentence_id, order_index=1, surface="cyning")
        token2.save()

        Token.update_from_sentence("cyning", sentence_id, session=session)

        tokens = Token.list(sentence_id, session=session)
        assert len(tokens) == 1
        assert tokens[0].surface == "cyning"
        assert tokens[0].order_index == 0

    def test_multiple_updates_preserve_numbering(
        self, db_session, project_and_sentence
    ):
        """Test that multiple sequential updates maintain proper numbering."""
        session = get_runtime_session()
        _, sentence_id = project_and_sentence

        # Delete existing tokens from the fixture-created sentence
        existing_tokens = Token.list(sentence_id, session=session)
        for token in existing_tokens:
            token.delete()
        db_session.commit()

        # Create tokens manually
        token1 = Token(sentence_id=sentence_id, order_index=0, surface="Se")
        token1.save()
        token2 = Token(sentence_id=sentence_id, order_index=1, surface="cyning")
        token2.save()

        # First update
        Token.update_from_sentence("Se cyning wæs", sentence_id, session=session)
        tokens = Token.list(sentence_id, session=session)
        assert len(tokens) == 3
        for i, token in enumerate(tokens):
            assert token.order_index == i

        # Second update
        Token.update_from_sentence("Þā Se cyning", sentence_id, session=session)
        tokens = Token.list(sentence_id, session=session)
        assert len(tokens) == 3
        for i, token in enumerate(tokens):
            assert token.order_index == i

        # Third update
        Token.update_from_sentence("Se", sentence_id, session=session)
        tokens = Token.list(sentence_id, session=session)
        assert len(tokens) == 1
        assert tokens[0].order_index == 0

    def test_split_does_not_shift_following_token_annotation(
        self, db_session, project_and_sentence
    ):
        """
        Splitting one token must not shift annotations from following tokens.
        """
        session = get_runtime_session()
        _, sentence_id = project_and_sentence

        # Reset fixture tokens and create a controlled sequence
        existing_tokens = Token.list(sentence_id, session=session)
        for token in existing_tokens:
            token.delete()
        db_session.commit()

        token0 = Token(sentence_id=sentence_id, order_index=0, surface="godcundre")
        token0.save()
        token1 = Token(sentence_id=sentence_id, order_index=1, surface="ġife")
        token1.save()
        token2 = Token(sentence_id=sentence_id, order_index=2, surface="ġemǣred")
        token2.save()

        from oeapp.models.annotation import Annotation

        ann0 = Annotation(token_id=token0.id, pos="A")
        ann0.save()
        ann1 = Annotation(token_id=token1.id, pos="N")
        ann1.save()
        ann2 = Annotation(token_id=token2.id, pos="V")
        ann2.save()

        Token.update_from_sentence(
            "god cundre ġife ġemǣred", sentence_id, session=session
        )

        tokens = Token.list(sentence_id, session=session)
        surfaces = [t.surface for t in tokens]
        assert surfaces == ["god", "cundre", "ġife", "ġemǣred"]

        token_by_surface = {t.surface: t for t in tokens}
        # Following tokens keep their own annotation identities.
        assert token_by_surface["ġife"].id == token1.id
        assert token_by_surface["ġemǣred"].id == token2.id

        gi_ann = Annotation.get_by_token(token_by_surface["ġife"].id, session=session)
        ge_ann = Annotation.get_by_token(
            token_by_surface["ġemǣred"].id, session=session
        )
        assert gi_ann is not None and gi_ann.pos == "N"
        assert ge_ann is not None and ge_ann.pos == "V"

    def test_merge_deletes_old_token_annotations_without_orphans(
        self, db_session, project_and_sentence
    ):
        """
        Merging tokens removes annotations of deleted tokens from the DB.
        """
        session = get_runtime_session()
        from oeapp.models.annotation import Annotation

        _, sentence_id = project_and_sentence

        # Reset fixture tokens and create controlled token sequence.
        existing_tokens = Token.list(sentence_id, session=session)
        for token in existing_tokens:
            token.delete()
        db_session.commit()

        token0 = Token(sentence_id=sentence_id, order_index=0, surface="god")
        token0.save()
        token1 = Token(sentence_id=sentence_id, order_index=1, surface="cundre")
        token1.save()

        ann0 = Annotation(token_id=token0.id, pos="A")
        ann0.save()
        ann1 = Annotation(token_id=token1.id, pos="N")
        ann1.save()
        old_ann_ids = {ann0.id, ann1.id}
        old_token_ids = {token0.id, token1.id}

        # Merge two tokens into one.
        Token.update_from_sentence("godcundre", sentence_id, session=session)

        tokens = Token.list(sentence_id, session=session)
        assert len(tokens) == 1
        assert tokens[0].surface == "godcundre"

        # Old token-attached annotations must be removed.
        for old_ann_id in old_ann_ids:
            assert Annotation.get(old_ann_id, session=session) is None

        # No annotation row should point to a non-existent token.
        token_ids = {t.id for t in tokens if t.id}
        all_token_annotations = db_session.scalars(
            select(Annotation).where(Annotation.token_id.is_not(None))
        ).all()
        assert all(a.token_id in token_ids for a in all_token_annotations)

        # Sanity: old token IDs are gone.
        assert all(tid not in token_ids for tid in old_token_ids)


class TestAnnotationFollowsTokenIdentity:
    """Annotations stay on their words when a sentence is edited (regressions)."""

    def test_inserting_a_token_keeps_later_annotations_on_their_words(self, db_session):
        """
        Inserting a token mid-sentence leaves later annotations on their words.

        Regression: annotations were matched by index, so later annotations
        shifted onto the wrong words after an insertion.
        """
        session = get_runtime_session()
        project = create_test_project(db_session)
        # Original sentence: "Se cyning wæs"
        sentence = create_test_sentence(db_session, project.id, "Se cyning wæs")
        tokens = Token.list(sentence.id, session=session)
        assert len(tokens) == 3

        # Add annotations to each token
        for i, token in enumerate(tokens):
            annotation = token.annotation
            annotation.modern_english_meaning = f"meaning_{i}"
            annotation.save()

        # Original state:
        # 0: Se (meaning_0)
        # 1: cyning (meaning_1)
        # 2: wæs (meaning_2)

        # Insert "god" after "Se": "Se god cyning wæs"
        sentence.update("Se god cyning wæs")

        # Get updated tokens
        new_tokens = Token.list(sentence.id, session=session)
        assert len(new_tokens) == 4

        # Expected (what SHOULD happen):
        # 0: Se (meaning_0)
        # 1: god (empty)
        # 2: cyning (meaning_1)
        # 3: wæs (meaning_2)

        # BUG:
        # 0: Se (meaning_0) - matches at index 0
        # 1: god (meaning_1) - matches at index 1 (old "cyning")
        # 2: cyning (meaning_2) - matches at index 2 (old "wæs")
        # 3: wæs (new) - empty

        se_token = next(t for t in new_tokens if t.surface == "Se")
        god_token = next(t for t in new_tokens if t.surface == "god")
        cyning_token = next(t for t in new_tokens if t.surface == "cyning")
        waes_token = next(t for t in new_tokens if t.surface == "wæs")

        assert se_token.annotation.modern_english_meaning == "meaning_0"
        # This is where it currently fails (it will have meaning_1 instead of None/empty)
        assert (
            god_token.annotation.modern_english_meaning is None
            or god_token.annotation.modern_english_meaning == ""
        )
        assert cyning_token.annotation.modern_english_meaning == "meaning_1"
        assert waes_token.annotation.modern_english_meaning == "meaning_2"

    def test_deleting_a_token_keeps_later_annotations_on_their_words(self, db_session):
        """
        Deleting a token mid-sentence leaves later annotations on their words.

        Regression: annotations were matched by index, so later annotations
        shifted onto the wrong words after a deletion.
        """
        session = get_runtime_session()
        project = create_test_project(db_session)
        # Original sentence: "Se god cyning wæs"
        sentence = create_test_sentence(db_session, project.id, "Se god cyning wæs")
        tokens = Token.list(sentence.id, session=session)
        assert len(tokens) == 4

        # Add annotations to each token
        for i, token in enumerate(tokens):
            annotation = token.annotation
            annotation.modern_english_meaning = f"meaning_{i}"
            annotation.save()

        # Original state:
        # 0: Se (meaning_0)
        # 1: god (meaning_1)
        # 2: cyning (meaning_2)
        # 3: wæs (meaning_3)

        # Remove "god": "Se cyning wæs"
        sentence.update("Se cyning wæs")

        # Get updated tokens
        new_tokens = Token.list(sentence.id, session=session)
        assert len(new_tokens) == 3

        # Expected:
        # 0: Se (meaning_0)
        # 1: cyning (meaning_2)
        # 2: wæs (meaning_3)

        # BUG:
        # 0: Se (meaning_0) - matches at index 0
        # 1: cyning (meaning_1) - matches at index 1 (old "god")
        # 2: wæs (meaning_2) - matches at index 2 (old "cyning")

        se_token = next(t for t in new_tokens if t.surface == "Se")
        cyning_token = next(t for t in new_tokens if t.surface == "cyning")
        waes_token = next(t for t in new_tokens if t.surface == "wæs")

        assert se_token.annotation.modern_english_meaning == "meaning_0"
        assert cyning_token.annotation.modern_english_meaning == "meaning_2"
        assert waes_token.annotation.modern_english_meaning == "meaning_3"

    def test_fixing_one_typo_keeps_the_annotation(self, db_session):
        """
        Fixing one typo (1-to-1 replacement) preserves the annotation.

        Regression guard for the annotation-shift fix.
        """
        session = get_runtime_session()
        project = create_test_project(db_session)
        # Original sentence: "Se cyning wæs"
        sentence = create_test_sentence(db_session, project.id, "Se cyning wæs")
        tokens = Token.list(sentence.id, session=session)

        # Add annotation to "cyning"
        cyning_token = tokens[1]
        cyning_token.annotation.modern_english_meaning = "king"
        cyning_token.save()

        # Fix typo: "cyning" -> "kyning"
        sentence.update("Se kyning wæs")

        # Get updated tokens
        new_tokens = Token.list(sentence.id, session=session)
        kyning_token = next(t for t in new_tokens if t.surface == "kyning")

        # Annotation should be preserved
        assert kyning_token.annotation.modern_english_meaning == "king"

    def test_fixing_adjacent_typos_keeps_their_annotations(self, db_session):
        """
        Fixing adjacent typos (N-to-N replacement) preserves annotations.

        Regression guard for the annotation-shift fix.
        """
        session = get_runtime_session()
        project = create_test_project(db_session)
        # Original sentence: "Se cyning wæs"
        sentence = create_test_sentence(db_session, project.id, "Se cyning wæs")
        tokens = Token.list(sentence.id, session=session)

        # Add annotations
        tokens[1].annotation.modern_english_meaning = "king"
        tokens[2].annotation.modern_english_meaning = "was"
        tokens[1].save()
        tokens[2].save()

        # Fix typos: "cyning wæs" -> "kyning was"
        sentence.update("Se kyning was")

        # Get updated tokens
        new_tokens = Token.list(sentence.id, session=session)
        kyning_token = next(t for t in new_tokens if t.surface == "kyning")
        was_token = next(t for t in new_tokens if t.surface == "was")

        # Annotations should be preserved
        assert kyning_token.annotation.modern_english_meaning == "king"
        assert was_token.annotation.modern_english_meaning == "was"

    def test_duplicate_surfaces_keep_their_own_annotations(self, db_session):
        """
        Annotations stay with the correct instance of duplicate words.

        Regression guard for the annotation-shift fix: holds when tokens are
        inserted or deleted around repeated surfaces.
        """
        session = get_runtime_session()
        project = create_test_project(db_session)
        # Sentence: "ond he ond hie" (and he and they)
        sentence = create_test_sentence(db_session, project.id, "ond he ond hie")
        tokens = Token.list(sentence.id, session=session)
        assert len(tokens) == 4

        # Annotate the two "ond" tokens differently
        first_ond = tokens[0]
        second_ond = tokens[2]
        first_ond.annotation.modern_english_meaning = "AND_1"
        second_ond.annotation.modern_english_meaning = "AND_2"
        first_ond.save()
        second_ond.save()

        # Insert a word in the middle: "ond he þā ond hie"
        sentence.update("ond he þā ond hie")

        # Get updated tokens
        new_tokens = Token.list(sentence.id, session=session)
        assert len(new_tokens) == 5

        # Check that the "ond" tokens kept their specific annotations
        assert new_tokens[0].surface == "ond"
        assert new_tokens[0].annotation.modern_english_meaning == "AND_1"

        assert new_tokens[3].surface == "ond"
        assert new_tokens[3].annotation.modern_english_meaning == "AND_2"

        # Now delete the first "ond": "he þā ond hie"
        sentence.update("he þā ond hie")
        new_tokens_after_delete = Token.list(sentence.id, session=session)
        assert len(new_tokens_after_delete) == 4

        # The remaining "ond" should still be "AND_2"
        remaining_ond = next(t for t in new_tokens_after_delete if t.surface == "ond")
        assert remaining_ond.annotation.modern_english_meaning == "AND_2"


def _long_words() -> list[str]:
    """
    Build a 250-word sentence where ``x`` recurs every 40 words.

    ``difflib`` autojunk treats ``x`` as popular in a 200+ item list, so an
    edit around index 160 produces a ``replace`` opcode instead of ``equal``.

    Returns:
        The word list; ``x`` sits at indices 0, 40, ..., 240.

    """
    return ["x" if i % 40 == 0 else f"w{i}" for i in range(250)]


def _long_sentence(words: list[str]) -> str:
    """
    Join *words* into sentence text.

    Args:
        words: Words of the sentence.

    Returns:
        The words separated by single spaces.

    """
    return " ".join(words)


class TestReplaceWindowReuse:
    """
    Equal-length ``replace`` windows reuse tokens by exact surface or similarity.

    The old window at 160-162 is ``[x, w161, w162]``; every test moves ``x``
    one slot right (new 161), so it is an exact-surface anchor, and new slot
    160 becomes ``zzzz``.
    """

    def _annotated_sentence(self, db_session):
        """
        Create the long sentence and annotate the tokens at 160-162.

        Args:
            db_session: Test database session.

        Returns:
            ``(sentence_id, {index: token_id})`` for indices 160-162.

        """
        session = get_runtime_session()
        project = create_test_project(db_session)
        sentence = create_test_sentence(
            db_session, project.id, _long_sentence(_long_words())
        )
        tokens = Token.list(sentence.id, session=session)
        assert len(tokens) == 250
        ids = {}
        for idx in (160, 161, 162):
            token = tokens[idx]
            token.annotation.modern_english_meaning = f"m_{token.surface}"
            token.annotation.save()
            ids[idx] = token.id
        assert tokens[160].surface == "x"
        return sentence.id, ids

    def _update(self, sentence_id, new_162):
        """
        Apply the window edit ``[x, w161, w162] -> [zzzz, x, new_162]``.

        Args:
            sentence_id: Sentence to update.
            new_162: New surface at index 162.

        Returns:
            Tokens of the sentence after the update, in order.

        """
        session = get_runtime_session()
        words = _long_words()
        words[160:163] = ["zzzz", "x", new_162]
        Token.update_from_sentence(_long_sentence(words), sentence_id, session=session)
        tokens = Token.list(sentence_id, session=session)
        assert [t.surface for t in tokens] == words
        assert [t.order_index for t in tokens] == list(range(250))
        return tokens

    def test_exact_surface_in_a_replace_window_keeps_its_annotation_after_a_shift(
        self, db_session
    ):
        """The shifted ``x`` keeps its token and annotation; ``zzzz`` is new."""
        sentence_id, ids = self._annotated_sentence(db_session)
        tokens = self._update(sentence_id, "w162")

        assert tokens[161].id == ids[160]
        assert tokens[161].annotation.modern_english_meaning == "m_x"
        assert tokens[160].id not in ids.values()
        assert not tokens[160].annotation.modern_english_meaning
        # w161 was replaced positionally by nothing similar: its token is gone.
        assert ids[161] not in {t.id for t in tokens}

    def test_similar_surface_in_a_replace_window_reuses_the_token(self, db_session):
        """``w162`` -> ``w162a`` (ratio 0.89 >= 0.75) keeps the same token."""
        sentence_id, ids = self._annotated_sentence(db_session)
        tokens = self._update(sentence_id, "w162a")

        assert tokens[162].id == ids[162]
        assert tokens[162].annotation.modern_english_meaning == "m_w162"
        assert tokens[161].id == ids[160]
        assert tokens[161].annotation.modern_english_meaning == "m_x"

    def test_dissimilar_surface_in_a_replace_window_creates_a_new_token(
        self, db_session
    ):
        """``w162`` -> ``qqqq`` (ratio < 0.75) gets a new, unannotated token."""
        sentence_id, ids = self._annotated_sentence(db_session)
        tokens = self._update(sentence_id, "qqqq")

        assert tokens[162].id not in ids.values()
        assert not tokens[162].annotation.modern_english_meaning
        assert ids[162] not in {t.id for t in tokens}
        assert tokens[161].id == ids[160]
        assert tokens[161].annotation.modern_english_meaning == "m_x"


class TestNoteAndIdiomBoundaries:
    """
    Notes and idioms whose boundary tokens cannot be resolved.

    The replacement-boundary helper is a pure function of its inputs, so it is
    tested with plain stand-in objects.
    """

    def test_note_without_boundary_tokens_is_deleted(self, db_session):
        """
        A sentence note (NULL token FKs) is deleted by a retokenize.

        This pins current behaviour, which is a defect: sentence-level notes
        are lost on every ``update_from_sentence``, even with unchanged text.
        """
        session = get_runtime_session()
        project = create_test_project(db_session)
        sentence = create_test_sentence(db_session, project.id, "Se cyning")
        note = Note.create(
            sentence.id,
            note_text_md="whole sentence",
            note_type="sentence",
            session=session,
        )
        note_id = note.id
        token_ids = [t.id for t in Token.list(sentence.id, session=session)]

        Token.update_from_sentence("Se cyning", sentence.id, session=session)

        assert session.scalar(select(Note).where(Note.id == note_id)) is None
        assert [t.id for t in Token.list(sentence.id, session=session)] == token_ids

    def test_replacement_boundary_is_the_nearest_surviving_token(self):
        """Each old boundary maps to the new token closest to its old position."""
        old_tokens = [
            SimpleNamespace(id=1, order_index=0),
            SimpleNamespace(id=2, order_index=3),
            SimpleNamespace(id=3, order_index=7),
        ]
        note = SimpleNamespace(start_token=2, end_token=3)
        unsaved = SimpleNamespace(id=None)
        near_start = SimpleNamespace(id=10)
        middle = SimpleNamespace(id=11)
        near_end = SimpleNamespace(id=12)
        new_token_positions = {
            0: SimpleNamespace(id=13),
            2: near_start,
            3: unsaved,
            5: middle,
            8: near_end,
        }

        result = Token._find_replacement_tokens_for_note(
            note, old_tokens, new_token_positions
        )

        assert result[0] is near_start
        assert result[1] is near_end

    def test_replacement_boundary_is_none_when_an_old_token_is_missing(self):
        """An end token absent from the old tokens yields ``(None, None)``."""
        old_tokens = [SimpleNamespace(id=1, order_index=0)]
        note = SimpleNamespace(start_token=1, end_token=99)
        new_token_positions = {0: SimpleNamespace(id=1)}

        result = Token._find_replacement_tokens_for_note(
            note, old_tokens, new_token_positions
        )

        assert result == (None, None)

    def test_idiom_with_unknown_boundary_tokens_is_deleted_with_one_message(
        self, db_session
    ):
        """An idiom whose start token has no original order is deleted."""
        session = get_runtime_session()
        project = create_test_project(db_session)
        sentence = create_test_sentence(db_session, project.id, "Se cyning wæs")
        tokens = Token.list(sentence.id, session=session)
        idiom = Idiom.create(sentence.id, tokens[0].id, tokens[1].id, session=session)
        idiom_id = idiom.id
        original_orders = {t.id: t.order_index for t in tokens[1:]}

        messages = Token._update_idioms_for_token_changes(
            sentence.id,
            tokens,
            {t.id for t in tokens},
            original_orders,
            session=session,
        )
        session.flush()

        assert messages == [
            "Idiom annotation deleted because its boundary tokens were lost."
        ]
        assert len(messages) == 1
        assert session.scalar(select(Idiom).where(Idiom.id == idiom_id)) is None
