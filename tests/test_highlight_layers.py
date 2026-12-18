import gc
from types import SimpleNamespace

import pytest
from oeapp.models.annotation import Annotation
from oeapp.ui.search_scope import SearchScope
from oeapp.ui.full_translation.chapter_text_edit import ChapterTextEdit
from oeapp.ui.highlight_layers import (
    CURRENT_SEARCH_STYLE,
    SEARCH_STYLE,
    SELECTION_STYLE,
    SPAN_STYLE,
    HighlightEntry,
    HighlightLayer,
    HighlightLayers,
    HighlightStyle,
)
from oeapp.ui.highlight_categories import HighlightMode
from oeapp.ui.highlighting import POSHighlighterCommand, SearchHighlighter
from oeapp.ui.mixins import AnnotationLookupsMixin
from oeapp.ui.oe_text_edit import OldEnglishTextEdit
from oeapp.ui.search_controller import normalized_oe_query
from oeapp.ui.sentence_card import SentenceCard
from oeapp.ui.theming import DARK_PALETTE, LIGHT_PALETTE, apply_theme, theme
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtGui import QColor, QTextCharFormat, QTextCursor, QTextFormat, QUndoStack
from PySide6.QtWidgets import QLineEdit
from PySide6.QtWidgets import QTextEdit as PlainTextEdit

from tests.conftest import create_test_project


def selection_ranges(selections):
    """Return ``(start, end)`` for each ExtraSelection."""
    return [(s.cursor.selectionStart(), s.cursor.selectionEnd()) for s in selections]


@pytest.fixture
def token_ids(card):
    return [t.id for t in card.oe_text_edit.tokens]


class TestHighlightLayers:
    def test_entry_resolves_to_token_range_and_colour(self, card, token_ids):
        layers = HighlightLayers(card.oe_text_edit)
        style = HighlightStyle("constant", "SEARCH_COLOR")
        layers.set_layer(
            HighlightLayer.SPAN, [HighlightEntry(token_ids[1], token_ids[1], style)]
        )

        selections = layers.compose()

        assert selection_ranges(selections) == [(3, 9)]
        assert (
            selections[0].format.background().color() == AnnotationLookupsMixin.SEARCH_COLOR
        )

    def test_range_entry_spans_first_to_last_token(self, card, token_ids):
        layers = HighlightLayers(card.oe_text_edit)
        layers.set_layer(
            HighlightLayer.MODE,
            [HighlightEntry(token_ids[0], token_ids[1], HighlightStyle("accent"))],
        )

        assert selection_ranges(layers.compose()) == [(0, 9)]

    def test_colour_map_style_uses_the_map_value(self, card, token_ids):
        layers = HighlightLayers(card.oe_text_edit)
        layers.set_layer(
            HighlightLayer.MODE,
            [HighlightEntry(token_ids[1], token_ids[1], HighlightStyle("pos", "N"))],
        )

        expected = DARK_PALETTE.tint(DARK_PALETTE.category_color("pos", "N"))
        assert layers.compose()[0].format.background().color() == expected

    def test_missing_token_id_is_skipped(self, card, token_ids):
        """Review focus 1: a stale token id must not raise."""
        layers = HighlightLayers(card.oe_text_edit)
        layers.set_layer(
            HighlightLayer.SPAN,
            [
                HighlightEntry(999_999, 999_999, HighlightStyle("constant", "SEARCH_COLOR")),
                HighlightEntry(token_ids[0], token_ids[0], HighlightStyle("constant", "SEARCH_COLOR")),
            ],
        )

        assert selection_ranges(layers.compose()) == [(0, 2)]

    def test_paint_order_is_mode_then_span_then_search(self, card, token_ids):
        layers = HighlightLayers(card.oe_text_edit)
        # Set in reverse order to prove order comes from the enum, not call order.
        layers.set_layer(
            HighlightLayer.SEARCH, [HighlightEntry(token_ids[1], token_ids[1], SEARCH_STYLE)]
        )
        layers.set_layer(
            HighlightLayer.SPAN,
            [HighlightEntry(token_ids[1], token_ids[1], HighlightStyle("constant", "SEARCH_COLOR"))],
        )
        layers.set_layer(
            HighlightLayer.MODE,
            [HighlightEntry(token_ids[1], token_ids[1], HighlightStyle("pos", "N"))],
        )

        colours = [s.format.background().color() for s in layers.compose()]

        assert colours[1] == AnnotationLookupsMixin.SEARCH_COLOR
        assert colours[2] == AnnotationLookupsMixin.SEARCH_COLOR

    def test_compose_is_empty_while_editable(self, card, token_ids, monkeypatch):
        layers = HighlightLayers(card.oe_text_edit)
        layers.set_layer(
            HighlightLayer.SPAN,
            [HighlightEntry(token_ids[0], token_ids[0], HighlightStyle("constant", "SEARCH_COLOR"))],
        )
        monkeypatch.setattr(
            type(card.oe_text_edit), "in_edit_mode", property(lambda self: True)
        )

        assert layers.compose() == []

    def test_search_pattern_matches_case_insensitively(self, card):
        layers = HighlightLayers(card.oe_text_edit)
        layers.set_search_pattern("ING")

        assert selection_ranges(layers.compose()) == [(6, 9)]
        assert layers.match_count(HighlightLayer.SEARCH) == 1

    def test_pattern_and_token_entries_replace_each_other(self, card, token_ids):
        layers = HighlightLayers(card.oe_text_edit)
        layers.set_search_pattern("ing")
        layers.set_layer(
            HighlightLayer.SEARCH, [HighlightEntry(token_ids[0], token_ids[0], SEARCH_STYLE)]
        )
        assert selection_ranges(layers.compose()) == [(0, 2)]

        layers.set_search_pattern("ing")
        assert selection_ranges(layers.compose()) == [(6, 9)]

    def test_search_ranges_are_cached_until_invalidated(self, card):
        layers = HighlightLayers(card.oe_text_edit)
        layers.set_search_pattern("ing")
        assert selection_ranges(layers.compose()) == [(6, 9)]

        card.oe_text_edit.document().setPlainText("ing ing ing")
        assert selection_ranges(layers.compose()) == [(6, 9)]  # stale on purpose

        layers.invalidate_search_cache()
        assert selection_ranges(layers.compose()) == [(0, 3), (4, 7), (8, 11)]

    def test_clear_layer_removes_pattern_too(self, card):
        layers = HighlightLayers(card.oe_text_edit)
        layers.set_search_pattern("ing")
        layers.clear_layer(HighlightLayer.SEARCH)

        assert layers.compose() == []


class TestEditorLayerApi:
    def test_capability_flag(self):
        assert OldEnglishTextEdit.uses_highlight_layers is True
        assert ChapterTextEdit.uses_highlight_layers is True

    def test_set_layer_writes_composed_selections(self, card, token_ids):
        edit = card.oe_text_edit
        edit.set_layer(
            HighlightLayer.SPAN,
            [HighlightEntry(token_ids[1], token_ids[1], HighlightStyle("constant", "SEARCH_COLOR"))],
        )

        assert selection_ranges(edit.extraSelections()) == [(3, 9)]

    def test_clear_layer_removes_only_that_layer(self, card, token_ids):
        edit = card.oe_text_edit
        edit.set_layer(
            HighlightLayer.SPAN,
            [HighlightEntry(token_ids[1], token_ids[1], HighlightStyle("constant", "SEARCH_COLOR"))],
        )
        edit.set_layer(
            HighlightLayer.SEARCH, [HighlightEntry(token_ids[0], token_ids[0], SEARCH_STYLE)]
        )

        edit.clear_layer(HighlightLayer.SPAN)

        assert selection_ranges(edit.extraSelections()) == [(0, 2)]

    def test_set_search_pattern_writes_selections(self, card):
        edit = card.oe_text_edit
        edit.set_search_pattern("ing")

        assert selection_ranges(edit.extraSelections()) == [(6, 9)]

        edit.set_search_pattern(None)
        assert edit.extraSelections() == []


def annotate_pos(card, db_session, pos_by_index):
    """Give tokens a POS annotation and tell the sentence highlighter."""
    tokens = card.oe_text_edit.tokens
    for index, pos in pos_by_index.items():
        tokens[index].annotation = Annotation(token_id=tokens[index].id, pos=pos)
    db_session.commit()
    card.sentence_highlighter.annotations = {
        t.id: t.annotation for t in tokens if t.id
    }


def backgrounds(edit):
    return [s.format.background().color() for s in edit.extraSelections()]


class TestLayerCoexistence:
    @pytest.fixture
    def highlighter(self, card, db_session):
        annotate_pos(card, db_session, {0: "D", 1: "N"})
        return card.sentence_highlighter

    def test_search_and_mode_coexist(self, card, highlighter):
        """The card's required test: search plus mode."""
        edit = card.oe_text_edit
        highlighter.set_mode(HighlightMode.POS)
        assert len(edit.extraSelections()) == 2

        SearchHighlighter.highlight_text(edit, "fēoll")

        assert selection_ranges(edit.extraSelections())[-1] == (10, 15)
        assert len(edit.extraSelections()) == 3
        assert backgrounds(edit)[-1] == AnnotationLookupsMixin.SEARCH_COLOR

        highlighter.set_mode(HighlightMode.NONE)
        assert selection_ranges(edit.extraSelections()) == [(10, 15)]

    def test_search_and_span_coexist(self, card):
        edit = card.oe_text_edit
        edit.span_highlighter.highlight(0, 1)  # a range: native fill, no ring
        SearchHighlighter.highlight_text(edit, "fēoll")
        assert len(edit.extraSelections()) == 3

        edit.span_highlighter.unhighlight()

        assert selection_ranges(edit.extraSelections()) == [(10, 15)]

    def test_mode_unhighlight_keeps_search_and_span(self, card, highlighter):
        """Regression for the setExtraSelections([]) wipe in unhighlight."""
        edit = card.oe_text_edit
        highlighter.set_mode(HighlightMode.POS)
        edit.span_highlighter.highlight(0, 1)
        SearchHighlighter.highlight_text(edit, "fēoll")

        card.sentence_highlighter.unhighlight()

        assert selection_ranges(edit.extraSelections()) == [(0, 2), (3, 9), (10, 15)]

    def test_switching_mode_replaces_mode_layer(self, card, highlighter):
        edit = card.oe_text_edit
        highlighter.set_mode(HighlightMode.POS)  # two tokens
        assert len(edit.extraSelections()) == 2

        highlighter.set_mode(HighlightMode.NONE)  # no mode layer

        assert edit.extraSelections() == []

    def test_mode_change_preserves_selected_span(self, card, highlighter):
        edit = card.oe_text_edit
        edit.span_highlighter.highlight(1, 2)

        highlighter.set_mode(HighlightMode.POS)

        assert (10, 15) in selection_ranges(edit.extraSelections())

    def test_stacking_order_mode_span_search(self, card, highlighter):
        edit = card.oe_text_edit
        highlighter.set_mode(HighlightMode.POS)
        edit.span_highlighter.highlight(1, 2)
        SearchHighlighter.highlight_text(edit, "ing")

        colours = backgrounds(edit)

        palette = theme().current()
        assert colours[-2] == palette.tint(QColor(palette.accent))
        assert colours[-1] == AnnotationLookupsMixin.SEARCH_COLOR

    def test_repeated_mode_highlight_does_not_accumulate(self, card, highlighter):
        """Review focus 3."""
        edit = card.oe_text_edit
        highlighter.set_mode(HighlightMode.POS)
        before = len(edit.extraSelections())

        card.sentence_highlighter.highlight()
        card.sentence_highlighter.highlight()

        assert len(edit.extraSelections()) == before

    def test_idiom_span_uses_span_alpha(self, card):
        edit = card.oe_text_edit
        edit.span_highlighter.highlight(0, 1, color_name="idiom")
        span_colours = backgrounds(edit)
        assert [c.alpha() for c in span_colours] == [theme().current().tint(QColor(theme().current().accent)).alpha()] * 2
        assert not any(s.format.fontItalic() for s in edit.extraSelections())


class TestSearchLayerEntryPoints:
    def test_empty_pattern_clears_and_returns_zero(self, card):
        """Review focus 2."""
        edit = card.oe_text_edit
        assert SearchHighlighter.highlight_text(edit, "ing") == 1

        assert SearchHighlighter.highlight_text(edit, "") == 0
        assert edit.extraSelections() == []

    def test_token_ids_search_skips_unknown_ids(self, card, token_ids):
        edit = card.oe_text_edit

        count = SearchHighlighter.highlight_token_ids(
            edit, {token_ids[0], token_ids[2], 999_999}
        )

        assert count == 2
        assert selection_ranges(edit.extraSelections()) == [(0, 2), (10, 15)]

    def test_clear_highlight_clears_search_layer(self, card):
        edit = card.oe_text_edit
        SearchHighlighter.highlight_text(edit, "ing")

        SearchHighlighter.clear_highlight(edit)

        assert edit.extraSelections() == []

    def test_plain_text_edit_keeps_direct_path(self, qapp):
        plain = PlainTextEdit()
        plain.setPlainText("one two one")

        assert SearchHighlighter.highlight_text(plain, "one") == 2
        assert all(
            s.format.property(SearchHighlighter.SEARCH_HIGHLIGHT_PROPERTY)
            for s in plain.extraSelections()
        )
        SearchHighlighter.clear_highlight(plain)
        assert plain.extraSelections() == []


class TestEditModeAndRerender:
    @pytest.fixture
    def search_ui(self, mock_main_window):
        mock_main_window.search_input = QLineEdit("cyning")
        mock_main_window.search_scope = SearchScope.OE_TEXT
        return mock_main_window

    def test_normalized_oe_query_depends_on_scope(self):
        assert normalized_oe_query("Cyning", SearchScope.OE_TEXT) == "cyning"
        assert normalized_oe_query("Cyning", SearchScope.MODERN_ENGLISH_TEXT) is None

    def test_entering_edit_mode_clears_all_layers(self, card, search_ui):
        edit = card.oe_text_edit
        edit.span_highlighter.highlight(0)
        SearchHighlighter.highlight_text(edit, "cyning")
        assert edit.extraSelections()

        edit.in_edit_mode = True

        assert edit.extraSelections() == []
        # Review focus 4: nothing is composed while editable, and nothing crashes.
        edit.set_search_pattern("cyning")
        edit.span_highlighter.highlight(1)
        assert edit.extraSelections() == []

    def test_leaving_edit_mode_reapplies_search(self, card, search_ui):
        edit = card.oe_text_edit
        edit.in_edit_mode = True
        edit.in_edit_mode = False

        card.edit_mode_finished.emit()

        assert (3, 9) in selection_ranges(edit.extraSelections())

    def test_reapply_search_without_search_ui_is_a_no_op(self, card):
        assert card.reapply_search() == 0

    def test_reapply_search_with_empty_query_is_a_no_op(self, card, search_ui):
        # The card's deferred first render may already have applied "cyning".
        card.oe_text_edit.clear_layer(HighlightLayer.SEARCH)
        search_ui.search_input.setText("")
        assert card.reapply_search() == 0
        assert card.oe_text_edit.extraSelections() == []

    def test_rerender_keeps_span_and_search_layers(self, card, search_ui):
        edit = card.oe_text_edit
        edit.span_highlighter.highlight(0, 1)
        SearchHighlighter.highlight_text(edit, "fēoll")

        edit.render_readonly_text()

        assert selection_ranges(edit.extraSelections()) == [(0, 2), (3, 9), (10, 15)]

    def test_composing_with_no_token_positions_is_empty(self, card, search_ui):
        """Review focus 5: layers whose tokens are all gone compose to nothing."""
        edit = card.oe_text_edit
        edit.span_highlighter.highlight(0)
        SearchHighlighter.highlight_token_ids(edit, {edit.tokens[1].id})
        assert edit.extraSelections()

        edit.token_to_position.clear()  # what a render of a token-less sentence leaves
        edit.recompose_highlights()

        assert edit.extraSelections() == []

    def test_save_with_retokenize_reresolves_search_at_new_offsets(
        self, card, search_ui
    ):
        """Saving a split re-runs the search against the new tokens."""
        edit = card.oe_text_edit
        search_ui.search_input.setText("cyn")
        search_ui.search_scope = SearchScope.OE_TEXT
        card.highlight_search("cyn", SearchScope.OE_TEXT, normalized_oe_query("cyn", SearchScope.OE_TEXT), None)
        assert selection_ranges(edit.extraSelections()) == [(3, 9)]

        card._on_edit_oe_clicked()
        assert edit.extraSelections() == []
        edit.setPlainText("Se cyn ing")
        card._on_save_oe_clicked()

        assert not edit.in_edit_mode
        assert selection_ranges(edit.extraSelections()) == [(3, 6)]

    def test_cancel_edit_restores_search_at_original_offsets(self, card, search_ui):
        edit = card.oe_text_edit
        search_ui.search_scope = SearchScope.OE_TEXT
        card.highlight_search("cyning", SearchScope.OE_TEXT, "cyning", None)
        assert selection_ranges(edit.extraSelections()) == [(3, 9)]

        card._on_edit_oe_clicked()
        edit.setPlainText("Se cyn ing")
        card._on_cancel_edit_clicked()

        assert not edit.in_edit_mode
        assert selection_ranges(edit.extraSelections()) == [(3, 9)]


class TestThemeSwitch:
    def test_destroyed_cards_do_not_leak_theme_connections(
        self, db_session, qapp, mock_main_window
    ):
        """Twenty cards destroyed: a later theme switch neither raises nor calls them."""
        project = create_test_project(db_session, name="Many", text="Se cyning.")
        calls = []
        original = SentenceCard.on_theme_changed
        SentenceCard.on_theme_changed = lambda self, palette: calls.append(self)
        try:
            cards = [
                SentenceCard(
                    project.sentences[0],
                    undo_stack=QUndoStack(),
                    main_window=mock_main_window,
                    parent=None,
                )
                for _ in range(20)
            ]
            qapp.processEvents()  # let each card's deferred initial render run
            apply_theme("light")
            assert sum(c in cards for c in calls) == 20
            calls.clear()
            created = list(cards)
            for c in cards:
                c.deleteLater()
            del cards, c
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            gc.collect()
            apply_theme("dark")
            assert not any(c in created for c in calls)
        finally:
            SentenceCard.on_theme_changed = original
            apply_theme("dark")

    def test_card_recolors_on_theme_signal(self, card, token_ids):
        """Without calling the hook: Theme.changed alone recomposes the card."""
        apply_theme("dark")
        edit = card.oe_text_edit
        edit.set_layer(
            HighlightLayer.MODE,
            [HighlightEntry(token_ids[1], token_ids[1], HighlightStyle("pos", "N"))],
        )
        dark_selections = edit.extraSelections()  # hold: Qt frees formats
        dark = dark_selections[0].format.background().color()
        apply_theme("light")
        try:
            selections = edit.extraSelections()
            assert selections[0].format.background().color() != dark
        finally:
            apply_theme("dark")

    def test_on_theme_changed_recolours_mode_layer(self, card, token_ids):
        edit = card.oe_text_edit
        edit.set_layer(
            HighlightLayer.MODE,
            [HighlightEntry(token_ids[1], token_ids[1], HighlightStyle("pos", "N"))],
        )
        apply_theme("light")
        card.on_theme_changed(theme().current())

        selections = edit.extraSelections()  # hold the list: Qt frees formats
        assert selections[0].format.background().color() == LIGHT_PALETTE.tint(
            LIGHT_PALETTE.category_color("pos", "N")
        )

    def test_active_mode_is_redrawn_in_new_palette_after_theme_change(
        self, card, db_session, use_theme
    ):
        annotate_pos(card, db_session, {1: "N"})
        edit = card.oe_text_edit
        card.sentence_highlighter.set_mode(HighlightMode.POS)
        try:
            use_theme("light")
            assert edit.highlight_layers.match_count(HighlightLayer.MODE) == 1
            selections = edit.extraSelections()  # hold the list: Qt frees formats
            assert selections[0].format.background().color() == LIGHT_PALETTE.tint(
                LIGHT_PALETTE.category_color("pos", "N")
            )
        finally:
            use_theme("dark")

    def test_search_text_is_dark_and_mode_text_is_default(self, card, token_ids):
        edit = card.oe_text_edit
        edit.span_highlighter.highlight(0, 1)
        SearchHighlighter.highlight_text(edit, "fēoll")
        selections = edit.extraSelections()
        has_foreground = QTextFormat.Property.ForegroundBrush
        assert not selections[0].format.hasProperty(has_foreground)
        assert selections[-1].format.foreground().color() == QColor("#111111")

    def test_on_theme_changed_without_active_command_does_not_crash(self, card):
        card.on_theme_changed(theme().current())


class TestSearchBeforeFirstRender:
    @pytest.fixture
    def fresh_card(self, db_session, qapp, qtbot, mock_main_window):
        """A card; tests clear its position map to mimic the pre-render state."""
        project = create_test_project(db_session, name="Fresh", text="Se cyning fēoll.")
        card = SentenceCard(
            project.sentences[0],
            undo_stack=QUndoStack(),
            main_window=mock_main_window,
            parent=None,
        )
        qtbot.addWidget(card)
        return card

    def test_token_id_search_survives_first_render(self, fresh_card):
        edit = fresh_card.oe_text_edit
        ids = {edit.tokens[1].id}

        edit.token_to_position.clear()  # as before the first render
        SearchHighlighter.highlight_token_ids(edit, ids)
        edit.render_readonly_text()

        assert selection_ranges(edit.extraSelections()) == [(3, 9)]

    def test_first_render_applies_the_active_search(self, fresh_card, mock_main_window):
        mock_main_window.search_input = QLineEdit("cyning")
        mock_main_window.search_scope = SearchScope.OE_TEXT
        edit = fresh_card.oe_text_edit
        edit.token_to_position.clear()

        edit.initial_render()

        assert selection_ranges(edit.extraSelections()) == [(3, 9)]


class TestCurrentMatchStyle:
    @staticmethod
    def _dark(dark):
        apply_theme("dark" if dark else "light")
        expected = DARK_PALETTE if dark else LIGHT_PALETTE
        assert theme().current() is expected

    @staticmethod
    def _last_format(edit):
        # Hold the list: a temporary one frees its formats immediately.
        selections = edit.extraSelections()
        return QTextCharFormat(selections[-1].format)

    def test_current_token_replaces_its_yellow_entry_and_paints_last(self, card):
        edit = card.oe_text_edit
        a, b = edit.tokens[0].id, edit.tokens[1].id
        count = SearchHighlighter.highlight_token_ids(edit, {a, b}, current_token_id=b)
        selections = edit.extraSelections()
        assert count == 2
        assert len(selections) == 2
        assert selection_ranges(selections)[-1] == (3, 9)
        last, first = selections[-1].format, selections[0].format
        assert last.background().color() == AnnotationLookupsMixin.CURRENT_SEARCH_COLOR
        assert last.fontUnderline()
        assert first.background().color() == AnnotationLookupsMixin.SEARCH_COLOR
        assert not first.fontUnderline()

    def test_match_count_is_unchanged_by_marking_a_current_token(self, card):
        edit = card.oe_text_edit
        ids = {edit.tokens[0].id, edit.tokens[1].id}
        plain = SearchHighlighter.highlight_token_ids(edit, ids)
        marked = SearchHighlighter.highlight_token_ids(
            edit, ids, current_token_id=edit.tokens[0].id
        )
        assert plain == marked == 2

    def test_current_match_format_is_identical_in_dark_and_light(
        self, card
    ):
        edit = card.oe_text_edit
        seen = []
        for dark in (True, False):
            self._dark(dark)
            SearchHighlighter.highlight_token_ids(
                edit, {edit.tokens[1].id}, current_token_id=edit.tokens[1].id
            )
            fmt = self._last_format(edit)
            seen.append(
                (
                    fmt.background().color(),
                    fmt.foreground().color(),
                    fmt.fontUnderline(),
                )
            )
        assert seen[0] == seen[1]
        assert seen[0][1] == AnnotationLookupsMixin.SEARCH_TEXT_COLOR

    def test_ordinary_match_foreground_is_dark_text_in_dark_theme(
        self, card
    ):
        edit = card.oe_text_edit
        self._dark(True)
        SearchHighlighter.highlight_token_ids(edit, {edit.tokens[1].id})
        fmt = self._last_format(edit)
        assert fmt.foreground().color() == AnnotationLookupsMixin.SEARCH_TEXT_COLOR

    def test_live_theme_switch_keeps_current_match_orange_and_underlined(
        self, card
    ):
        edit = card.oe_text_edit
        self._dark(False)
        SearchHighlighter.highlight_token_ids(
            edit, {edit.tokens[1].id}, current_token_id=edit.tokens[1].id
        )
        self._dark(True)
        card.on_theme_changed(theme().current())
        fmt = self._last_format(edit)
        assert fmt.fontUnderline()
        assert fmt.background().color() == AnnotationLookupsMixin.CURRENT_SEARCH_COLOR

    def test_highlight_token_ids_without_current_is_unchanged(self, card):
        edit = card.oe_text_edit
        SearchHighlighter.highlight_token_ids(edit, {edit.tokens[1].id})
        selections = edit.extraSelections()
        assert len(selections) == 1
        assert not selections[0].format.fontUnderline()
        assert (
            selections[0].format.background().color()
            == AnnotationLookupsMixin.SEARCH_COLOR
        )


def test_category_style_resolves_to_tint_of_current_palette(card, qapp):
    token_id = card.oe_text_edit.tokens[0].id
    layers = card.oe_text_edit.highlight_layers
    apply_theme("dark")
    layers.set_layer(
        HighlightLayer.MODE,
        [HighlightEntry(token_id, token_id, HighlightStyle("pos", "N"))],
    )
    selections = layers.compose()
    bg = selections[0].format.background().color()
    assert bg == DARK_PALETTE.tint(DARK_PALETTE.category_color("pos", "N"))
    apply_theme("light")
    selections = layers.compose()
    bg = selections[0].format.background().color()
    assert bg == LIGHT_PALETTE.tint(LIGHT_PALETTE.category_color("pos", "N"))


def test_accent_style_resolves_to_tint_of_palette_accent(card, qapp):
    token_id = card.oe_text_edit.tokens[0].id
    layers = card.oe_text_edit.highlight_layers
    apply_theme("light")
    layers.set_layer(
        HighlightLayer.MODE,
        [HighlightEntry(token_id, token_id, HighlightStyle("accent"))],
    )
    selections = layers.compose()
    bg = selections[0].format.background().color()
    assert bg == LIGHT_PALETTE.tint(QColor(LIGHT_PALETTE.accent))


def test_mode_text_keeps_default_color_and_search_text_is_dark(card, qapp):
    apply_theme("dark")
    layers = card.oe_text_edit.highlight_layers
    mode = HighlightLayers._foreground(layers, HighlightStyle("case", "n"))
    search = HighlightLayers._foreground(layers, SEARCH_STYLE)
    assert mode is None
    assert search == QColor("#111111")


def test_unknown_annotation_value_is_skipped_not_raised(card):
    token_id = card.oe_text_edit.tokens[0].id
    card.sentence_highlighter.annotations = {token_id: SimpleNamespace(pos="X")}
    POSHighlighterCommand(card.sentence_highlighter).highlight()  # no KeyError
    assert card.oe_text_edit.highlight_layers._entries[HighlightLayer.MODE] == []


def test_removed_constants_are_gone():
    for n in (
        "POS_COLORS",
        "CASE_COLORS",
        "NUMBER_COLORS",
        "IDIOM_HIGHLIGHT_COLOR",
        "color_map",
    ):
        assert not hasattr(AnnotationLookupsMixin, n)


def test_number_codes_p_and_pl_both_resolve():
    for key in ("s", "d", "pl", "p"):
        assert DARK_PALETTE.category_color("number", key).isValid()


@pytest.mark.parametrize("theme_name", ["dark", "light"])
def test_tint_uses_palette_alpha_and_default_text(highlight_card, theme_name, use_theme):
    use_theme(theme_name)
    palette = theme().current()
    edit = highlight_card.oe_text_edit
    ids = [t.id for t in edit.tokens]
    edit.set_layer(
        HighlightLayer.MODE, [HighlightEntry(ids[1], ids[1], HighlightStyle("pos", "N"))]
    )
    (selection,) = edit.extraSelections()
    assert selection.format.background().color() == palette.tint(
        palette.category_color("pos", "N")
    )
    assert selection.format.background().color().alpha() == palette.tint_alpha
    assert not selection.format.hasProperty(QTextFormat.Property.ForegroundBrush)


def test_low_confidence_and_ring_entries_have_no_fill(highlight_card):
    edit = highlight_card.oe_text_edit
    a, b, _ = [t.id for t in edit.tokens]
    edit.set_layer(
        HighlightLayer.MODE,
        [HighlightEntry(a, a, HighlightStyle("pos", "N"), low_confidence=True)],
    )
    edit.set_layer(HighlightLayer.SPAN, [HighlightEntry(b, b, SELECTION_STYLE)])
    assert edit.extraSelections() == []


def test_span_role_fills_with_accent_tint(highlight_card, use_theme):
    use_theme("light")
    palette = theme().current()
    edit = highlight_card.oe_text_edit
    a = edit.tokens[0].id
    edit.set_layer(HighlightLayer.SPAN, [HighlightEntry(a, a, SPAN_STYLE)])
    assert edit.extraSelections()[0].format.background().color() == palette.tint(
        QColor(palette.accent)
    )


def test_decoration_runs_exclude_search_and_flag_current_match(highlight_card):
    layers = highlight_card.oe_text_edit.highlight_layers
    a, b, c = [t.id for t in highlight_card.oe_text_edit.tokens]
    layers.set_layer(
        HighlightLayer.MODE,
        [HighlightEntry(a, a, HighlightStyle("pos", "N"), low_confidence=True)],
    )
    layers.set_layer(HighlightLayer.SPAN, [HighlightEntry(b, b, SELECTION_STYLE)])
    layers.set_layer(
        HighlightLayer.SEARCH,
        [
            HighlightEntry(b, b, CURRENT_SEARCH_STYLE),
            HighlightEntry(c, c, SEARCH_STYLE),
        ],
    )
    runs = layers.decoration_runs()
    assert [
        (r.start, r.end, r.low_confidence, r.over_current_match, r.label) for r in runs
    ] == [(0, 2, True, False, "Noun"), (3, 9, False, True, "")]


def test_card_editor_search_ranges_are_unchanged(card):
    edit = card.oe_text_edit
    text = edit.document().toPlainText()
    assert text
    expected = []
    cursor = QTextCursor(edit.document())
    while True:
        cursor = edit.document().find("e", cursor)
        if cursor.isNull():
            break
        expected.append((cursor.selectionStart(), cursor.selectionEnd()))
    assert edit.find_pattern_ranges("e") == expected
    edit.set_search_pattern("e")
    assert edit.highlight_layers._pattern_ranges() == expected


def test_range_selection_builds_a_styled_extra_selection(card):
    layers = card.oe_text_edit.highlight_layers
    selection = layers.range_selection(0, 2, HighlightStyle("constant", "SEARCH_COLOR"))
    assert (selection.cursor.selectionStart(), selection.cursor.selectionEnd()) == (
        0,
        2,
    )
    assert selection.format.background().color() == AnnotationLookupsMixin.SEARCH_COLOR
