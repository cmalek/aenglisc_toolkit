"""Unit tests for TokenDetailsSidebar."""

import pytest
from oeapp.models.annotation import Annotation
from oeapp.ui.theming import (
    DARK_PALETTE,
    LIGHT_PALETTE,
    apply_theme,
    contrast_ratio,
)
from oeapp.ui.token_details_sidebar import (
    BaseTokenDetailsSidebar,
    FullTranslationSidebar,
    NounRenderer,
    PronounRenderer,
    TokenDetailsSidebar,
    VerbRenderer,
)
from PySide6.QtCore import QEvent, QPoint
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QApplication,
    QLabel,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from tests.conftest import create_test_project, create_test_sentence
from tests.support.pixels import _dominant_text_color, _extreme_text_color


class TestTokenDetailsSidebar:
    """Test cases for TokenDetailsSidebar."""

    def test_token_details_sidebar_initializes(self, qapp):
        """Test TokenDetailsSidebar initializes correctly."""
        sidebar = TokenDetailsSidebar(parent=None)

        assert sidebar._current_token is None
        assert sidebar._current_sentence is None

    def test_token_details_sidebar_shows_empty_state(self, qapp):
        """Test TokenDetailsSidebar shows empty state initially."""
        sidebar = TokenDetailsSidebar(parent=None)

        # Should show empty state with "Word details" text
        # Check that content layout exists
        assert sidebar.content_layout is not None

    def test_token_details_sidebar_displays_token(self, db_session, qapp):
        """Test TokenDetailsSidebar displays token information."""
        project = create_test_project(db_session, name="Test", text="Se cyning")

        sentence = project.sentences[0]
        token = sentence.tokens[0]

        sidebar = TokenDetailsSidebar(parent=None)
        sidebar.render_token(token, sentence)

        assert sidebar._current_token == token
        assert sidebar._current_sentence == sentence

    def test_render_token_emits_rendered(self, db_session, qapp):
        """Rendering a token announces it, so the window can react."""
        project = create_test_project(db_session, name="Test", text="Se cyning")
        sentence = project.sentences[0]
        sidebar = TokenDetailsSidebar(parent=None)
        emitted = []
        sidebar.rendered.connect(lambda: emitted.append(True))

        sidebar.render_token(sentence.tokens[0], sentence)

        assert emitted == [True]

    def test_token_details_sidebar_updates_token(self, db_session, qapp):
        """Test TokenDetailsSidebar updates when token changes."""
        project = create_test_project(
            db_session, name="Test", text="Se cyning. Þæt scip."
        )
        db_session.refresh(project)

        sentences = list(project.sentences)
        if len(sentences) < 2:
            pytest.skip("Need at least 2 sentences for this test")

        sentence1 = sentences[0]
        token1 = sentence1.tokens[0]

        sidebar = TokenDetailsSidebar(parent=None)
        sidebar.render_token(token1, sentence1)

        assert sidebar._current_token == token1

        # Update to different token
        sentence2 = sentences[1]
        token2 = sentence2.tokens[0]
        sidebar.render_token(token2, sentence2)

        assert sidebar._current_token == token2
        assert sidebar._current_sentence == sentence2

    def test_token_details_sidebar_handles_token_with_annotation(
        self, db_session, qapp
    ):
        """Test TokenDetailsSidebar handles token with annotation."""
        project = create_test_project(db_session, name="Test", text="Se cyning")

        sentence = project.sentences[0]
        token = sentence.tokens[0]

        # Ensure token has annotation
        if token.annotation:
            annotation = token.annotation
        else:
            from oeapp.models.annotation import Annotation

            annotation = Annotation(token_id=token.id)
            annotation.save()

        annotation.pos = "R"
        annotation.pronoun_type = "d"
        annotation.save()

        sidebar = TokenDetailsSidebar(parent=None)
        sidebar.render_token(token, sentence)

        assert sidebar._current_token == token
        assert sidebar._current_token.annotation is not None

    def test_token_details_sidebar_handles_token_without_annotation(
        self, db_session, qapp
    ):
        """Test TokenDetailsSidebar handles token without annotation."""
        project = create_test_project(db_session, name="Test", text="Se cyning")

        sentence = project.sentences[0]
        token = sentence.tokens[0]

        # Remove annotation if it exists
        if token.annotation:
            token.annotation.delete()
            db_session.refresh(token)

        sidebar = TokenDetailsSidebar(parent=None)
        sidebar.render_token(token, sentence)

        assert sidebar._current_token == token
        # Should handle None annotation gracefully
        # The method should not crash even if annotation is None

    def test_modern_english_meaning_formatting(self, db_session, qapp):
        """Test definition and sense fields render as separate styled labels."""
        from oeapp.models.annotation import Annotation
        from PySide6.QtWidgets import QLabel

        project = create_test_project(db_session, name="Test", text="Se")

        sentence = project.sentences[0]
        token = sentence.tokens[0]

        # Ensure token has annotation with a modern meaning
        if token.annotation:
            annotation = token.annotation
        else:
            annotation = Annotation(token_id=token.id)
            annotation.save()

        annotation.pos = "N"  # Need POS for common fields to show
        annotation.modern_english_meaning = "the king; a ruler of a people"
        annotation.sense = "ruler in this line"
        annotation.save()

        sidebar = TokenDetailsSidebar(parent=None)
        sidebar.render_token(token, sentence)

        # Find the labels in the layout
        labels = []
        for i in range(sidebar.content_layout.count()):
            widget = sidebar.content_layout.itemAt(i).widget()
            if isinstance(widget, QLabel):
                labels.append(widget)

        # Look for the definition and sense labels and their values
        definition_label_found = False
        definition_value_found = False
        sense_label_found = False
        sense_value_found = False

        for i, label in enumerate(labels):
            if label.text() == "Root definition":
                definition_label_found = True
                # The value label should be the next QLabel
                if i + 1 < len(labels):
                    value_label = labels[i + 1]
                    if value_label.text() == "the king; a ruler of a people":
                        definition_value_found = True
                        assert value_label.wordWrap() is True
                        assert value_label.property("role") == "field-value"
            if label.text() == "Sense here":
                sense_label_found = True
                if i + 1 < len(labels):
                    value_label = labels[i + 1]
                    if value_label.text() == "ruler in this line":
                        sense_value_found = True
                        assert value_label.wordWrap() is True
                        assert value_label.property("role") == "note"

        assert definition_label_found is True
        assert definition_value_found is True
        assert sense_label_found is True
        assert sense_value_found is True

    def test_verb_direct_object_case_rendering(self, db_session, qapp):
        """Test that Verb Direct Object Case renders correctly."""
        from oeapp.models.annotation import Annotation

        project = create_test_project(db_session, name="Test", text="ricsode")
        sentence = project.sentences[0]
        token = sentence.tokens[0]

        # Ensure token is refreshed and has no existing annotation
        db_session.refresh(token)
        if token.annotation:
            token.annotation.delete()
            db_session.refresh(token)

        annotation = Annotation(token_id=token.id)
        annotation.pos = "V"
        annotation.verb_direct_object_case = "a"
        annotation.save()
        db_session.refresh(token)

        sidebar = TokenDetailsSidebar(parent=None)
        sidebar.render_token(token, sentence)

        # Find the "Direct Object Case" label and its value
        labels = []

        def collect_labels(layout):
            for i in range(layout.count()):
                item = layout.itemAt(i)
                if item.widget() and isinstance(item.widget(), QLabel):
                    labels.append(item.widget())
                elif item.layout():
                    collect_labels(item.layout())

        collect_labels(sidebar.content_layout)

        found = False
        for i, label in enumerate(labels):
            if label.text() == "Direct Object Case":
                found = True
                assert labels[i + 1].text() == "Accusative (a)"

        assert found is True

        # Test with "d"
        annotation.verb_direct_object_case = "d"
        annotation.save()
        db_session.refresh(token)
        sidebar.render_token(token, sentence)

        labels = []
        collect_labels(sidebar.content_layout)

        found = False
        for i, label in enumerate(labels):
            if label.text() == "Direct Object Case":
                found = True
                assert labels[i + 1].text() == "Dative (d)"

        assert found is True

        # Test with None
        annotation.verb_direct_object_case = None
        annotation.save()
        db_session.refresh(token)
        sidebar.render_token(token, sentence)

        labels = []
        for i in range(sidebar.content_layout.count()):
            item = sidebar.content_layout.itemAt(i)
            if item.layout():
                for j in range(item.layout().count()):
                    widget = item.layout().itemAt(j).widget()
                    if isinstance(widget, QLabel):
                        labels.append(widget)

        found = False
        for i, label in enumerate(labels):
            if label.text() == "Direct Object Case":
                found = True
                assert labels[i + 1].text() == "?"

        assert found is True

    def test_verb_metadata_fields_rendering(self, db_session, qapp):
        """Test verb metadata fields render correctly in sidebar."""
        from oeapp.models.annotation import Annotation

        project = create_test_project(db_session, name="Test", text="mæg")
        sentence = project.sentences[0]
        token = sentence.tokens[0]

        db_session.refresh(token)
        if token.annotation:
            token.annotation.delete()
            db_session.refresh(token)

        annotation = Annotation(token_id=token.id)
        annotation.pos = "V"
        annotation.verb_requires_infinitive = True
        annotation.verb_impersonal = True
        annotation.verb_transitivity = "intransitive"
        annotation.save()
        db_session.refresh(token)

        sidebar = TokenDetailsSidebar(parent=None)
        sidebar.render_token(token, sentence)

        labels = []

        def collect_labels(layout):
            for i in range(layout.count()):
                item = layout.itemAt(i)
                if item.widget() and isinstance(item.widget(), QLabel):
                    labels.append(item.widget())
                elif item.layout():
                    collect_labels(item.layout())

        collect_labels(sidebar.content_layout)
        values_by_label = {}
        for i, label in enumerate(labels[:-1]):
            if label.property("role") == "field-label":
                values_by_label[label.text()] = labels[i + 1].text()

        assert values_by_label["Requires Infinitive"] == "Yes"
        assert values_by_label["Impersonal"] == "Yes"
        assert values_by_label["Transitivity"] == "Intransitive"

    """Test cases for the lifecycle of TokenDetailsSidebar."""

    @pytest.fixture
    def token(self, db_session):
        """Create a test token."""
        project = create_test_project(db_session, name="Sidebar Project")
        sentence = create_test_sentence(
            db_session, project_id=project.id, text="Se cyning ricsode"
        )
        return sentence.tokens

    def test_no_floating_widgets_on_update(self, qtbot, token):
        """Verify that updating the sidebar doesn't leave floating widgets."""
        sidebar = TokenDetailsSidebar()
        qtbot.addWidget(sidebar)
        sidebar.show()

        # Initial windows
        initial_windows = set(QApplication.topLevelWidgets())

        # Render first token
        sidebar.render_token(token[1], token[1].sentence)
        QApplication.processEvents()

        # Should have added some labels, but they should not be top-level windows
        current_windows = set(QApplication.topLevelWidgets())
        new_windows = current_windows - initial_windows
        # Filter for visible windows
        visible_new_windows = [w for w in new_windows if w.isVisible()]
        assert not visible_new_windows, (
            f"Expected no new visible windows, found {visible_new_windows}"
        )

        # Render second token - this calls clear_sidebar()
        sidebar.render_token(token[2], token[2].sentence)
        QApplication.processEvents()

        current_windows = set(QApplication.topLevelWidgets())
        new_windows = current_windows - initial_windows
        visible_new_windows = [w for w in new_windows if w.isVisible()]

        # If the bug exists, clear_layout's setParent(None) might make them visible windows
        assert not visible_new_windows, (
            f"Expected no new visible windows after update, found {visible_new_windows}"
        )


def _label_texts(layout) -> list[str]:
    texts: list[str] = []
    for i in range(layout.count()):
        item = layout.itemAt(i)
        if item.widget() is not None and isinstance(item.widget(), QLabel):
            texts.append(item.widget().text())
        elif item.layout() is not None:
            texts.extend(_label_texts(item.layout()))
    return texts


def _render(renderer_cls, annotation) -> list[str]:
    host = QWidget()
    layout = QVBoxLayout(host)
    renderer_cls(annotation).render(layout)
    return _label_texts(layout)


class TestSidebarRendersFromCatalog:
    def test_verb_uses_canonical_class_label(self, qapp):
        annotation = Annotation(pos="V", verb_class="s1")
        texts = _render(VerbRenderer, annotation)
        assert "Class" in texts
        assert "Verb Class" not in texts
        assert texts[texts.index("Class") + 1] == "Strong Class 1 (s1)"

    def test_unset_field_renders_question_mark(self, qapp):
        texts = _render(VerbRenderer, Annotation(pos="V", verb_class="s1"))
        assert texts[texts.index("Aspect") + 1] == "?"

    def test_unknown_code_renders_question_mark_not_error(self, qapp):
        texts = _render(NounRenderer, Annotation(pos="N", declension="zz"))
        assert texts[texts.index("Declension") + 1] == "?"

    def test_label_form_declension_renders_question_mark(self, qapp):
        texts = _render(NounRenderer, Annotation(pos="N", declension="Strong (s)"))
        assert texts[texts.index("Declension") + 1] == "?"

    def test_pronoun_uses_canonical_type_label(self, qapp):
        texts = _render(PronounRenderer, Annotation(pos="R", pronoun_type="p"))
        assert "Type" in texts and "Pronoun Type" not in texts

    def test_boolean_flag_renders_yes_no(self, qapp):
        annotation = Annotation(
            pos="V", verb_requires_infinitive=True, verb_impersonal=False
        )
        texts = _render(VerbRenderer, annotation)
        assert texts[texts.index("Requires Infinitive") + 1] == "Yes"
        assert texts[texts.index("Impersonal") + 1] == "No"


def _dictionary_button(sidebar) -> QPushButton:
    """The Bosworth-Toller button (Edit annotation is a push button too)."""
    return next(
        b
        for b in sidebar.content_widget.findChildren(QPushButton)
        if b.toolTip() == "Open in Bosworth-Toller dictionary"
    )


class TestLongRootTooltip:
    """A clipped long root stays recoverable and the button stays visible."""

    ROOT = "x" * 80

    @pytest.mark.parametrize(
        "sidebar_cls", [TokenDetailsSidebar, FullTranslationSidebar]
    )
    def test_long_root_tooltip_and_button_visible(self, db_session, qapp, sidebar_cls):
        project = create_test_project(db_session, name="T", text="Se cyning")
        sentence = project.sentences[0]
        token = sentence.tokens[1]
        token.annotation.pos = "N"
        token.annotation.root = self.ROOT
        db_session.commit()

        sidebar = sidebar_cls(parent=None)
        sidebar.render_token(token, sentence)
        sidebar.resize(sidebar.minimumWidth(), 600)
        sidebar.show()
        qapp.processEvents()

        value = next(w for w in sidebar.findChildren(QLabel) if w.text() == self.ROOT)
        assert value.toolTip() == self.ROOT
        button = _dictionary_button(sidebar)
        viewport = sidebar.content_widget.parentWidget()
        # The action row sits below the scroll area, so it is bounded by the
        # sidebar; the dictionary button sits inside the scrolled content.
        edge = viewport if button is _dictionary_button(sidebar) else sidebar
        right_edge = button.mapTo(edge, button.rect().topRight()).x()
        assert button.isVisible()
        assert 0 <= right_edge < edge.width()


class TestSidebarMinimumWidth:
    """Narrowing the sidebar must never hide the Bosworth-Toller button."""

    LONG_ROOT = "gewrixlian" * 2 + "wrixli"  # 26 chars, far beyond any real root

    def _dict_button_inside_viewport(self, sidebar) -> bool:
        button = _dictionary_button(sidebar)
        viewport = sidebar.content_widget.parentWidget()
        right_edge = button.mapTo(viewport, button.rect().topRight()).x()
        return button.isVisible() and 0 <= right_edge < viewport.width()

    def test_dictionary_button_visible_at_minimum_width(self, db_session, qapp):
        project = create_test_project(db_session, name="T", text="Se cyning")
        sentence = project.sentences[0]
        token = sentence.tokens[1]
        token.annotation.pos = "N"
        token.annotation.root = self.LONG_ROOT
        db_session.commit()

        sidebar = TokenDetailsSidebar(parent=None)
        sidebar.render_token(token, sentence)
        sidebar.resize(sidebar.minimumWidth(), 600)
        sidebar.show()
        qapp.processEvents()

        assert self._dict_button_inside_viewport(sidebar)


@pytest.fixture
def sidebar_with_token(db_session, qtbot):
    """Sidebar rendering a noun that has no definition, so muted labels exist."""
    project = create_test_project(db_session, name="Muted", text="Se")
    sentence = project.sentences[0]
    token = sentence.tokens[0]
    annotation = token.annotation or Annotation(token_id=token.id)
    annotation.pos = "N"
    annotation.modern_english_meaning = None
    annotation.save()
    sidebar = TokenDetailsSidebar()
    qtbot.addWidget(sidebar)
    sidebar.render_token(token, sentence)
    sidebar.show()
    QApplication.processEvents()
    return sidebar


#: Roles styled with the palette's muted color (an unset field is muted).
_MUTED_ROLES = frozenset({"muted", "field-unset"})


def _muted_label(sidebar):
    return next(
        w for w in sidebar.findChildren(QLabel) if w.property("role") in _MUTED_ROLES
    )


_TOLERANCE = 40


def _close(a: QColor, b: QColor, tol: int = _TOLERANCE) -> bool:
    return (
        abs(a.red() - b.red()) <= tol
        and abs(a.green() - b.green()) <= tol
        and abs(a.blue() - b.blue()) <= tol
    )


def test_sidebar_has_no_inline_stylesheets(sidebar_with_token):
    widgets = sidebar_with_token.findChildren(QWidget)
    assert all(w.styleSheet() == "" for w in widgets)


def test_muted_role_renders_muted_color(sidebar_with_token, qapp):
    apply_theme("dark")
    label = _muted_label(sidebar_with_token)
    # Anti-aliased glyph edges blend with the background, so the dominant
    # pixel is compared within a small tolerance rather than exactly.
    assert _close(_dominant_text_color(label), QColor(DARK_PALETTE.muted))


def test_muted_colors_differ_beyond_tolerance():
    dark, light = QColor(DARK_PALETTE.muted), QColor(LIGHT_PALETTE.muted)
    diffs = (
        abs(dark.red() - light.red()),
        abs(dark.green() - light.green()),
        abs(dark.blue() - light.blue()),
    )
    assert max(diffs) > _TOLERANCE


def test_muted_label_rerenders_on_theme_switch(sidebar_with_token, qapp):
    apply_theme("dark")
    label = _muted_label(sidebar_with_token)
    apply_theme("light")
    QApplication.processEvents()
    assert _close(_dominant_text_color(label), QColor(LIGHT_PALETTE.muted))


@pytest.fixture
def header_sidebar(db_session, qtbot):
    """Sidebar showing a noun, so the header and the POS label both render."""
    project = create_test_project(db_session, name="Script", text="Se")
    sentence = project.sentences[0]
    token = sentence.tokens[0]
    annotation = token.annotation or Annotation(token_id=token.id)
    annotation.pos = "N"
    annotation.save()
    sidebar = TokenDetailsSidebar()
    qtbot.addWidget(sidebar)
    sidebar.render_token(token, sentence)
    sidebar.show()
    QApplication.processEvents()
    return sidebar, token, sentence


def _script_labels(sidebar):
    return [
        w
        for w in sidebar.findChildren(QLabel)
        if "<sup" in w.text() or "<sub" in w.text()
    ]


def _surface_background(sidebar, label) -> QColor:
    """Sample the sidebar pixel just right of a label's text."""
    spot = label.mapTo(sidebar, QPoint(label.width() - 1, label.height() // 2))
    return sidebar.grab().toImage().pixelColor(spot)


def _flush_deferred_deletes(qapp) -> None:
    """Run ``deleteLater`` calls so cleared sidebar labels leave the tree."""
    qapp.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)
    QApplication.processEvents()


def _word_labels(sidebar):
    return [w for w in sidebar.findChildren(QLabel, "details_word") if w.isVisible()]


def test_script_style_uses_active_theme_accent():
    """The propagation summary still marks POS with the active accent."""
    apply_theme("dark")
    assert f"color: {DARK_PALETTE.accent};" in BaseTokenDetailsSidebar.script_style()
    apply_theme("light")
    try:
        assert (
            f"color: {LIGHT_PALETTE.accent};" in BaseTokenDetailsSidebar.script_style()
        )
    finally:
        apply_theme("dark")


def test_no_label_carries_superscript_or_subscript_marks(header_sidebar):
    """ADR 0029 D4 removed the sup/sub summary from every sidebar label."""
    sidebar, _, _ = header_sidebar
    for theme_name in ("dark", "light"):
        apply_theme(theme_name)
        try:
            assert _script_labels(sidebar) == []
        finally:
            apply_theme("dark")


def test_header_rerenders_in_place_on_theme_switch(header_sidebar, qapp):
    """A theme switch rebuilds the header and repaints it in the new palette."""
    sidebar, token, _ = header_sidebar
    apply_theme("dark")
    _flush_deferred_deletes(qapp)
    (before,) = _word_labels(sidebar)
    assert _close(_dominant_text_color(before), QColor(DARK_PALETTE.text_primary))
    apply_theme("light")
    try:
        _flush_deferred_deletes(qapp)
        words = _word_labels(sidebar)
        assert [w.text() for w in words] == [token.surface]
        assert words[0].font().pixelSize() == 32
        # on_theme_changed rebuilt the details: a new label, not the old one.
        assert words[0] is not before
        assert _close(
            _dominant_text_color(words[0]), QColor(LIGHT_PALETTE.text_primary)
        )
    finally:
        apply_theme("dark")


def _role_label(sidebar, role: str) -> QLabel:
    """
    Return the visible label with ``role`` and the longest text.

    A lone ``?`` is mostly anti-aliased edge, too few pixels to sample.
    """
    return max(
        (
            w
            for w in sidebar.findChildren(QLabel)
            if w.property("role") == role and w.isVisible()
        ),
        key=lambda w: len(w.text()),
    )


@pytest.mark.parametrize(
    ("theme", "palette"), [("dark", DARK_PALETTE), ("light", LIGHT_PALETTE)]
)
@pytest.mark.parametrize(
    ("role", "field"),
    [
        ("field-label", "muted"),
        ("field-unset", "muted"),
        ("pos-label", "accent"),
    ],
)
def test_field_roles_render_palette_colors(
    header_sidebar, qapp, theme, palette, role, field
):
    """Each details role paints with its palette color in both themes."""
    sidebar, _, _ = header_sidebar
    apply_theme(theme)
    try:
        _flush_deferred_deletes(qapp)
        label = _role_label(sidebar, role)
        assert _close(_extreme_text_color(label), QColor(getattr(palette, field)))
    finally:
        apply_theme("dark")


@pytest.mark.parametrize(
    ("theme", "palette"), [("dark", DARK_PALETTE), ("light", LIGHT_PALETTE)]
)
def test_pos_label_contrast_on_rendered_background(header_sidebar, theme, palette):
    """The plain POS label replacing the marks meets AA on both themes."""
    sidebar, _, _ = header_sidebar
    apply_theme(theme)
    try:
        QApplication.processEvents()
        label = next(
            w
            for w in sidebar.findChildren(QLabel)
            if w.property("role") == "pos-label" and w.isVisible()
        )
        bg = _surface_background(sidebar, label)
        assert contrast_ratio(bg, QColor(palette.text_secondary)) >= 4.5
    finally:
        apply_theme("dark")


def test_theme_switch_with_deleted_token_falls_back_to_empty(
    sidebar_with_token, monkeypatch
):
    """A token deleted since it was shown must not break the theme slot."""
    from sqlalchemy.orm.exc import ObjectDeletedError

    sidebar = sidebar_with_token
    emitted = []
    sidebar.rendered.connect(lambda: emitted.append(1))

    def boom(*_args, **_kwargs):
        raise ObjectDeletedError(None)

    monkeypatch.setattr(sidebar, "_render_token", boom)
    try:
        apply_theme("light")
    finally:
        apply_theme("dark")
    assert sidebar._current_token is None
    assert "Word details" in _label_texts(sidebar.content_layout)
    assert emitted == []


def test_theme_switch_with_detached_token_falls_back_to_empty(
    sidebar_with_token, monkeypatch
):
    """A detached token must not raise out of the theme slot."""
    from sqlalchemy.orm.exc import DetachedInstanceError

    sidebar = sidebar_with_token

    def boom(*_args, **_kwargs):
        raise DetachedInstanceError

    monkeypatch.setattr(sidebar, "_render_token", boom)
    try:
        apply_theme("light")
    finally:
        apply_theme("dark")
    assert sidebar._current_token is None
    assert "Word details" in _label_texts(sidebar.content_layout)


# --- ADR 0029 D4: header, Edit annotation and the more menu -----------------


def _annotated(token, pos: str, **fields) -> None:
    annotation = token.annotation or Annotation(token_id=token.id)
    annotation.pos = pos
    for name, value in fields.items():
        setattr(annotation, name, value)
    annotation.save()


def _idiom_over(db_session, sentence, first: int, last: int):
    from oeapp.models.idiom import Idiom

    tokens = sorted(sentence.tokens, key=lambda t: t.order_index)
    idiom = Idiom(
        sentence_id=sentence.id,
        start_token_id=tokens[first].id,
        end_token_id=tokens[last].id,
    )
    idiom.save()
    Annotation(idiom_id=idiom.id, pos="B").save()
    db_session.commit()
    db_session.refresh(idiom)
    return idiom


def _token_actions():
    from unittest.mock import MagicMock

    from oeapp.ui.token_actions import TokenActionMenu

    return TokenActionMenu(MagicMock(), lambda: 1)


@pytest.fixture
def shown(db_session):
    """A two-word sentence whose first token is an annotated noun."""
    project = create_test_project(db_session, name="Header", text="Se cyning")
    sentence = project.sentences[0]
    token = sentence.tokens[1]
    _annotated(token, "N", root="cyning")
    db_session.commit()
    return token, sentence


@pytest.fixture
def sidebar(qtbot):
    """The main-window variant: actions shown, token actions attached."""
    widget = TokenDetailsSidebar()
    widget.set_token_actions(_token_actions())
    qtbot.addWidget(widget)
    widget.show()
    return widget


def test_header_is_doe_32px_with_no_sup_or_sub_markup(sidebar, shown):
    from oeapp.ui.theming import OE_FAMILY

    token, sentence = shown
    sidebar.render_token(token, sentence)
    label = sidebar.findChild(QLabel, "details_word")
    assert label is not None
    assert label.text() == "cyning"
    assert label.font().pixelSize() == 32
    assert "<sup" not in label.text() and "<sub" not in label.text()
    assert label.font().family() == OE_FAMILY
    assert label.wordWrap() is True


def test_verb_still_shows_tense_mood_person_rows(sidebar, db_session):
    project = create_test_project(db_session, name="Verb", text="ricsode")
    sentence = project.sentences[0]
    token = sentence.tokens[0]
    _annotated(token, "V", verb_tense="p", verb_mood="i", verb_person="3")
    db_session.commit()
    sidebar.render_token(token, sentence)
    texts = _label_texts(sidebar.content_layout)
    for row in ("Tense", "Mood", "Person"):
        assert row in texts
    assert texts[texts.index("Person") + 1] != "?"


def test_idiom_view_header_has_surface_and_edit_button(sidebar, shown, db_session):
    _, sentence = shown
    idiom = _idiom_over(db_session, sentence, 0, 1)
    sidebar.render_idiom(idiom, sentence)
    QApplication.processEvents()
    assert [w.text() for w in _word_labels(sidebar)] == ["Se cyning"]
    assert sidebar.edit_button.isVisible()
    assert sidebar.edit_button.text() == "Edit annotation…"
    assert sidebar.edit_button.objectName() == "details_edit"
    assert sidebar.edit_button.property("variant") == "primary"


def test_empty_state_and_reference_label_remain_and_buttons_hidden_when_empty(
    sidebar, shown
):
    token, sentence = shown
    assert "Word details" in _label_texts(sidebar.content_layout)
    assert not sidebar.edit_button.isVisible()
    assert not sidebar.more_button.isVisible()

    sidebar.render_token(token, sentence)
    texts = _label_texts(sidebar.content_layout)
    assert texts[0] == "Selected word"
    assert texts[1].startswith("¶")
    assert sidebar.edit_button.isVisible() and sidebar.more_button.isVisible()

    sidebar.show_empty()
    assert "Word details" in _label_texts(sidebar.content_layout)
    assert not sidebar.edit_button.isVisible()
    assert not sidebar.more_button.isVisible()


def _assert_row_pinned_at_bottom(sidebar) -> None:
    QApplication.processEvents()
    row = sidebar.action_row
    assert sidebar.content_layout.indexOf(row) == -1
    bottom_edge = sidebar.height() - sidebar.layout().contentsMargins().bottom()
    row_top = row.mapTo(sidebar, QPoint(0, 0)).y()
    assert row_top + row.height() == bottom_edge
    for label in sidebar.content_widget.findChildren(QLabel):
        if label.isVisible():
            assert label.mapTo(sidebar, QPoint(0, 0)).y() < row_top


def test_action_row_is_pinned_at_the_panel_bottom_for_a_token(sidebar, shown):
    token, sentence = shown
    sidebar.resize(sidebar.width(), 700)
    sidebar.render_token(token, sentence)
    sense = [t for t in _label_texts(sidebar.content_layout)]
    assert "Sense here" in sense
    _assert_row_pinned_at_bottom(sidebar)


def test_action_row_is_pinned_at_the_panel_bottom_for_an_idiom(
    sidebar, shown, db_session
):
    _, sentence = shown
    sidebar.resize(sidebar.width(), 700)
    sidebar.render_idiom(_idiom_over(db_session, sentence, 0, 1), sentence)
    _assert_row_pinned_at_bottom(sidebar)


def test_edit_button_emits_token_then_idiom(sidebar, shown, db_session, qtbot):
    token, sentence = shown
    sidebar.render_token(token, sentence)
    with qtbot.waitSignal(sidebar.edit_annotation_requested) as blocker:
        sidebar.edit_button.click()
    assert blocker.args == [token]

    idiom = _idiom_over(db_session, sentence, 0, 1)
    sidebar.render_idiom(idiom, sentence)
    with qtbot.waitSignal(sidebar.edit_annotation_requested) as blocker:
        sidebar.edit_button.click()
    assert blocker.args == [idiom]


def _open_more_menu(sidebar) -> list[str]:
    menu = sidebar.more_button.menu()
    menu.aboutToShow.emit()
    return [a.text() for a in menu.actions() if not a.isSeparator()]


def test_more_menu_repeats_the_four_actions_in_right_click_order(sidebar, shown):
    from oeapp.ui.token_actions import TokenActionMenu
    from PySide6.QtWidgets import QToolButton

    token, sentence = shown
    sidebar.render_token(token, sentence)
    assert sidebar.more_button.text() == "⋯"
    assert (
        sidebar.more_button.popupMode() == QToolButton.ToolButtonPopupMode.InstantPopup
    )
    assert tuple(_open_more_menu(sidebar)) == TokenActionMenu.LABELS
    # Rebuilt on every show, never appended to.
    assert tuple(_open_more_menu(sidebar)) == TokenActionMenu.LABELS


def test_more_menu_disabled_for_idiom_and_hidden_without_actions(
    sidebar, shown, db_session
):
    token, sentence = shown
    idiom = _idiom_over(db_session, sentence, 0, 1)
    sidebar.render_idiom(idiom, sentence)
    assert sidebar.more_button.isVisible()
    assert not sidebar.more_button.isEnabled()

    sidebar.render_token(token, sentence)
    assert sidebar.more_button.isEnabled()

    sidebar.set_token_actions(None)
    assert not sidebar.more_button.isVisible()
    assert sidebar.edit_button.isVisible()
    sidebar.render_token(token, sentence)
    assert not sidebar.more_button.isVisible()


def test_more_menu_on_a_detached_token_disables_actions(sidebar, shown, monkeypatch):
    """A token gone stale since it was shown must not raise from the menu."""
    from sqlalchemy.orm.exc import DetachedInstanceError

    token, sentence = shown
    sidebar.render_token(token, sentence)
    actions = sidebar._token_actions
    real = actions.populate

    def stale(menu, target, **kwargs):
        if target is not None:
            raise DetachedInstanceError
        real(menu, target, **kwargs)

    monkeypatch.setattr(actions, "populate", stale)
    menu = sidebar.more_button.menu()
    menu.aboutToShow.emit()
    assert [a.text() for a in menu.actions()] == list(actions.LABELS)
    assert not any(a.isEnabled() for a in menu.actions())


def _first_card_token(window):
    card = window.sentence_cards[0]
    token = min(card.sentence.tokens, key=lambda t: t.order_index)
    return card, token


def test_edit_with_unloaded_card_shows_message_and_does_not_raise(loaded_window):
    from unittest.mock import patch

    from oeapp.ui.sentence_card_controller import SentenceCardController

    window = loaded_window
    card, token = _first_card_token(window)
    sidebar = window.token_details_sidebar
    sidebar.render_token(token, card.sentence)
    window.project_ui.show_no_section()
    assert window.project_ui.find_sentence_card(card.sentence.id) is None
    with (
        patch.object(SentenceCardController, "open_token_modal") as opened,
        patch.object(window.messages, "show_message") as message,
    ):
        sidebar.edit_button.click()
    opened.assert_not_called()
    message.assert_called_once_with("That sentence is not on screen")


def test_edit_on_a_deleted_target_shows_message_and_does_not_raise(loaded_window):
    from unittest.mock import MagicMock, patch

    from sqlalchemy.orm.exc import ObjectDeletedError

    window = loaded_window
    gone = MagicMock()
    type(gone).sentence_id = property(
        lambda _self: (_ for _ in ()).throw(ObjectDeletedError(None))
    )
    with patch.object(window.messages, "show_message") as message:
        window._on_edit_annotation_requested(gone)
    message.assert_called_once_with("That sentence is not on screen")


def test_edit_opens_the_same_modal_as_double_click_for_token_and_idiom(
    loaded_window, db_session
):
    from unittest.mock import patch

    from oeapp.ui.sentence_card_controller import SentenceCardController

    window = loaded_window
    card, token = _first_card_token(window)
    sidebar = window.token_details_sidebar
    assert not sidebar.edit_button.isVisible()  # nothing shown yet
    with (
        patch.object(
            SentenceCardController, "open_token_modal", autospec=True
        ) as token_modal,
        patch.object(
            SentenceCardController, "open_idiom_modal", autospec=True
        ) as idiom_modal,
    ):
        sidebar.render_token(token, card.sentence)
        assert sidebar.edit_button.isVisible()  # main-window variant
        sidebar.edit_button.click()
        # Double-click / Enter goes through open_annotation_modal; with the
        # same token selected it reaches the same controller method.
        card.oe_text_edit.get_selected_token = lambda: token
        card.oe_text_edit.current_range = lambda: None
        card.controller.open_annotation_modal()
        assert token_modal.call_args_list[0].args == (card.controller, token)
        assert token_modal.call_args_list[1].args == (card.controller, token)

        idiom = _idiom_over(db_session, card.sentence, 0, 1)
        sidebar.render_idiom(idiom, card.sentence)
        sidebar.edit_button.click()
        idiom_modal.assert_called_once_with(card.controller, idiom)


def test_sidebar_has_no_main_window_reference_and_full_translation_sidebar_hides_actions(  # noqa: E501
    qtbot, shown, db_session
):
    from PySide6.QtWidgets import QMainWindow

    token, sentence = shown
    idiom = _idiom_over(db_session, sentence, 0, 1)
    read_only = TokenDetailsSidebar(show_actions=False)
    qtbot.addWidget(read_only)
    read_only.show()
    assert read_only.window() is read_only
    assert not any(isinstance(v, QMainWindow) for v in vars(read_only).values())

    read_only._on_token_selected(token)
    assert read_only._current_token is token
    assert not read_only.edit_button.isVisible()
    assert not read_only.more_button.isVisible()
    read_only._on_idiom_selected(idiom)
    assert read_only._current_idiom is idiom
    assert not read_only.edit_button.isVisible()
    read_only._on_token_deselected()
    assert "Word details" in _label_texts(read_only.content_layout)

    full = FullTranslationSidebar()
    qtbot.addWidget(full)
    full.set_sidebar_open(True)
    full.show()
    full._on_token_selected(token)
    assert full._current_token is token
    assert not full.edit_button.isVisible()
    assert not full.more_button.isVisible()


def test_action_row_fits_at_minimum_width(db_session, qapp):
    """Edit annotation and the more menu stay inside the dock at MIN_WIDTH."""
    project = create_test_project(db_session, name="Narrow", text="Se cyning")
    sentence = project.sentences[0]
    token = sentence.tokens[1]
    token.annotation.pos = "N"
    token.annotation.root = TestSidebarMinimumWidth.LONG_ROOT
    db_session.commit()

    sidebar = TokenDetailsSidebar(parent=None)
    sidebar.set_token_actions(_token_actions())
    sidebar.render_token(token, sentence)
    sidebar.resize(sidebar.minimumWidth(), 600)
    sidebar.show()
    qapp.processEvents()

    viewport = sidebar.content_widget.parentWidget()
    for button in (
        sidebar.edit_button,
        sidebar.more_button,
        _dictionary_button(sidebar),
    ):
        # The action row sits below the scroll area, so it is bounded by the
        # sidebar; the dictionary button sits inside the scrolled content.
        edge = viewport if button is _dictionary_button(sidebar) else sidebar
        right_edge = button.mapTo(edge, button.rect().topRight()).x()
        assert button.isVisible()
        assert 0 <= right_edge < edge.width()
    sidebar.deleteLater()


def test_edit_request_is_refused_while_the_card_is_in_oe_edit_mode(loaded_window):
    from unittest.mock import patch

    from oeapp.ui.sentence_card_controller import SentenceCardController

    window = loaded_window
    card, token = _first_card_token(window)
    card.oe_text_edit.in_edit_mode = True
    with (
        patch.object(SentenceCardController, "open_token_modal") as opened,
        patch.object(window.messages, "show_message") as message,
    ):
        window._on_edit_annotation_requested(token)
    opened.assert_not_called()
    message.assert_called_once_with(window.EDITING_TEXT)


def test_dock_actions_stay_enabled_and_are_guarded_while_a_card_is_editing(
    loaded_window,
):
    from unittest.mock import patch

    from oeapp.ui.sentence_card_controller import SentenceCardController

    window = loaded_window
    card, token = _first_card_token(window)
    sidebar = window.token_details_sidebar
    sidebar.render_token(token, card.sentence)
    window.update_search_ui_state(True)  # noqa: FBT003
    card.oe_text_edit.in_edit_mode = True
    try:
        assert sidebar.edit_button.isEnabled()
        assert sidebar.more_button.isEnabled()
        with (
            patch.object(SentenceCardController, "open_token_modal") as opened,
            patch.object(card, "flash_edit_outline") as flash,
        ):
            sidebar.edit_button.click()
        opened.assert_not_called()
        flash.assert_called_once_with()
    finally:
        card.oe_text_edit.in_edit_mode = False
        window.update_search_ui_state(False)  # noqa: FBT003
    assert sidebar.edit_button.isEnabled()
    assert sidebar.more_button.isEnabled()


def _labels_by_text(sidebar):
    return {w.text(): w for w in sidebar.findChildren(QLabel)}


def test_header_row_has_uppercase_spaced_title_and_muted_location(header_sidebar):
    sidebar, _, sentence = header_sidebar
    labels = _labels_by_text(sidebar)
    title = labels["Selected word"]
    font = title.font()
    assert font.capitalization() == QFont.Capitalization.AllUppercase
    assert font.letterSpacing() > 0
    assert font.pointSize() == 12  # points, like the rest of the app
    assert title.property("role") == "muted"
    assert title.styleSheet() == ""
    place = labels[sentence.location_label(sidebar._current_token)]
    assert place.property("role") == "muted"
    assert place.x() > title.x()  # right-aligned beside the title


def test_sections_use_the_new_headings_and_an_inset_sense_box(header_sidebar):
    sidebar, token, _ = header_sidebar
    labels = _labels_by_text(sidebar)
    assert "Dictionary sense" not in labels
    assert "In this line" not in labels
    for heading in ("Root definition", "Sense here"):
        assert labels[heading].font().capitalization() == (
            QFont.Capitalization.AllUppercase
        )
    unset = [w for w in labels.values() if w.text() == "Not set"]
    assert any(w.property("role") == "note-unset" and w.font().italic() for w in unset)


def test_confidence_is_a_teal_bar_with_a_percentage(db_session, qtbot):
    project = create_test_project(db_session, name="Conf", text="Se")
    sentence = project.sentences[0]
    token = sentence.tokens[0]
    annotation = token.annotation or Annotation(token_id=token.id)
    annotation.pos = "N"
    annotation.confidence = 80
    annotation.save()
    sidebar = TokenDetailsSidebar()
    qtbot.addWidget(sidebar)
    sidebar.render_token(token, sentence)
    bar = sidebar.findChild(QProgressBar, "confidence_bar")
    assert bar.value() == 80
    assert not bar.isTextVisible()
    assert "80%" in _labels_by_text(sidebar)


def test_edit_button_fills_the_row_beside_the_more_menu(header_sidebar):
    sidebar, _, _ = header_sidebar
    sidebar.set_token_actions(_token_actions())
    QApplication.processEvents()
    button, more = sidebar.edit_button, sidebar.more_button
    assert more.isVisible()
    assert more.menu() is not None
    assert button.geometry().right() >= more.x() - 20
    assert button.width() > sidebar.action_row.width() * 0.6


def test_verse_location_is_line_then_range(db_session):
    project = create_test_project(db_session, text="Se cyning cōm.")
    sentence = project.sentences[0]
    sentence.text_oe = "Se cyning\ncōm."
    sentence.verse_line_start = 4
    sentence.verse_line_end = 5
    tokens, _ = sentence.sorted_tokens
    by_surface = {t.surface: t for t in tokens}
    assert sentence.location_label(by_surface["Se"]) == "Line 4 · Lines 4\u20135"
    assert sentence.location_label(by_surface["cōm"]) == "Line 5 · Lines 4\u20135"
    sentence.verse_line_end = 4
    assert sentence.location_label(by_surface["Se"]) == "Line 4"


def test_verse_line_is_clamped_to_the_span_end(db_session):
    project = create_test_project(db_session, text="Se cyning cōm.")
    sentence = project.sentences[0]
    # Two extra newlines (gaps / user edits) push "cōm" past the 4-5 span.
    sentence.text_oe = "Se\n\ncyning\n\ncōm."
    sentence.verse_line_start = 4
    sentence.verse_line_end = 5
    by_surface = {t.surface: t for t in sentence.sorted_tokens[0]}
    assert sentence.verse_line_of(by_surface["cōm"]) == 5
    assert sentence.location_label(by_surface["cōm"]) == "Line 5 · Lines 4\u20135"


def test_idiom_location_uses_the_start_token(db_session, qtbot):
    project = create_test_project(db_session, text="Se cyning cōm.")
    sentence = project.sentences[0]
    sentence.text_oe = "Se cyning\ncōm."
    sentence.verse_line_start = 7
    sentence.verse_line_end = 8
    db_session.commit()
    first = sentence.sorted_tokens[0][0]
    idiom = _idiom_over(db_session, sentence, 0, 2)
    sidebar = TokenDetailsSidebar()
    qtbot.addWidget(sidebar)
    sidebar.render_idiom(idiom, sentence)
    assert "Selected idiom" in _labels_by_text(sidebar)
    assert sentence.location_label(first) in _labels_by_text(sidebar)
    assert "Line 7 · Lines 7\u20138" in _labels_by_text(sidebar)


def test_pos_label_has_no_shortcut_letter_but_the_dropdown_keeps_it(header_sidebar):
    sidebar, _, _ = header_sidebar
    labels = _labels_by_text(sidebar)
    assert "Noun" in labels
    assert "Noun (N)" not in labels
    assert labels["Noun"].property("role") == "pos-label"
    assert BaseTokenDetailsSidebar.PART_OF_SPEECH_MAP["N"] == "Noun (N)"
