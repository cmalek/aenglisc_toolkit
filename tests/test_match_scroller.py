"""
Tests for MatchScroller: settle the layout, align the match, verify (ADR 0025 D2).

Most tests use a scripted stand-in for the main window. Each read looks the card
up by sentence id, and that lookup applies the next scripted step: the content
height, the scrollbar range that height implies, the viewport height, and the
card's top, height and match line. This makes the lazy layout after a section
load deterministic, including the interim geometry a one-shot scroll would
wrongly align to. ``MatchLocator`` is replaced by a stand-in that reports the
scripted match line.

The last tests use the real ``MainWindow`` with a tall note and a long Modern
English translation, and measure the match independently of the scroller.
"""

from collections.abc import Sequence
from dataclasses import dataclass

import pytest
from oeapp.models.chapter import Chapter
from oeapp.models.note import Note
from oeapp.models.paragraph import Paragraph
from oeapp.models.project import Project
from oeapp.models.search_result import SearchResult
from oeapp.models.section import Section
from oeapp.models.sentence import Sentence
from oeapp.ui import match_scroller
from oeapp.ui.main_window import MainWindow
from oeapp.ui.match_locator import MatchLocator
from oeapp.ui.match_scroller import MatchScroller
from PySide6.QtCore import QObject, QPoint, QRect
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import QScrollBar

#: Default viewport height of the scripted scroll area.
VIEWPORT = 600


@dataclass
class Step:
    """
    One read's geometry.

    ``match`` is the match line's top inside the card (``None``: no match, a
    stale result); ``maximum`` overrides the scrollbar maximum the content
    height implies (a stale range).
    """

    content: int
    top: int
    height: int
    match: int | None = 10
    viewport: int = VIEWPORT
    match_height: int = 20
    maximum: int | None = None


class _StubCard:
    """Card stand-in whose geometry is set by the script."""

    def __init__(self) -> None:
        self.top = 0
        self._height = 0
        self.match: int | None = 10
        self.match_height = 20

    def height(self) -> int:
        return self._height

    def width(self) -> int:
        return 100

    def mapTo(self, _parent: object, point: QPoint) -> QPoint:
        return QPoint(point.x(), self.top + point.y())


class _ScriptedLocator:
    """MatchLocator stand-in returning the scripted match rectangle."""

    def __init__(self, card: _StubCard) -> None:
        self.card = card

    def rect(self, *_args: object) -> QRect | None:
        if self.card.match is None:
            return None
        return QRect(0, self.card.match, 100, self.card.match_height)


class _Sized:
    """Widget stand-in with a settable height."""

    def __init__(self, height: int) -> None:
        self._height = height

    def height(self) -> int:
        return self._height


class _ScrollArea:
    """Scroll area stand-in with a real scrollbar."""

    def __init__(self, content: int, value: int) -> None:
        self.bar = QScrollBar()
        self.content = _Sized(content)
        self.view = _Sized(VIEWPORT)
        self.set_content(content)
        self.bar.setValue(value)

    def set_content(
        self, height: int, viewport: int = VIEWPORT, maximum: int | None = None
    ) -> None:
        self.content._height = height
        self.view._height = viewport
        self.bar.setRange(0, max(0, height - viewport) if maximum is None else maximum)

    def widget(self) -> _Sized:
        return self.content

    def viewport(self) -> _Sized:
        return self.view

    def verticalScrollBar(self) -> QScrollBar:
        return self.bar


class _ProjectUI:
    """Card lookup that applies the next scripted step on every read."""

    def __init__(self, window: "_ScriptedWindow") -> None:
        self.window = window
        self.requested: list[int] = []

    def find_sentence_card(self, sentence_id: int) -> _StubCard | None:
        self.requested.append(sentence_id)
        return self.window.next_card()


class _StatusBar:
    """Status bar stand-in recording messages."""

    def __init__(self) -> None:
        self.messages: list[tuple[str, int]] = []

    def showMessage(self, text: str, timeout: int) -> None:
        self.messages.append((text, timeout))


class _ScriptedWindow(QObject):
    """Main window stand-in driven by a per-read geometry script."""

    def __init__(
        self, steps: Sequence[Step | None], *, content: int, value: int
    ) -> None:
        super().__init__()
        self.steps = list(steps)
        self.polls = 0
        self.card = _StubCard()
        self.main_column = _ScrollArea(content, value)
        self.project_ui = _ProjectUI(self)
        self.status = _StatusBar()

    def statusBar(self) -> _StatusBar:
        return self.status

    def next_card(self) -> _StubCard | None:
        step = self.steps[min(self.polls, len(self.steps) - 1)]
        self.polls += 1
        if step is None:
            return None
        self.main_column.set_content(step.content, step.viewport, step.maximum)
        self.card.top = step.top
        self.card._height = step.height
        self.card.match = step.match
        self.card.match_height = step.match_height
        return self.card

    @property
    def value(self) -> int:
        return self.main_column.bar.value()

    @property
    def viewport_height(self) -> int:
        return self.main_column.view.height()

    def match_in_view(self) -> bool:
        assert self.card.match is not None
        top = self.card.top + self.card.match
        bottom = top + self.card.match_height
        return self.value <= top and bottom <= self.value + self.viewport_height


@pytest.fixture(autouse=True)
def scripted_locator(request, monkeypatch):
    """Use the scripted locator, except in the real-window tests."""
    if "real_window" not in request.fixturenames:
        monkeypatch.setattr(match_scroller, "MatchLocator", _ScriptedLocator)


@pytest.fixture
def align_polls(monkeypatch):
    """Record the scripted window's read count each time the scroller aligns."""
    calls: list[int] = []
    original = MatchScroller._align

    def spy(self, run, card, card_top):
        calls.append(self.main_window.polls)
        return original(self, run, card, card_top)

    monkeypatch.setattr(MatchScroller, "_align", spy)
    return calls


def _result(sentence_id: int = 1, kind: str = "oe_surface") -> SearchResult:
    return SearchResult(
        chapter_id=1, section_id=1, sentence_id=sentence_id, match_kind=kind
    )


def _reveal(qtbot, window: _ScriptedWindow) -> MatchScroller:
    """Start a reveal and wait until it has finished (verified or stopped)."""
    scroller = MatchScroller(window)  # type: ignore[arg-type]
    scroller.reveal(_result(), "cyning")
    assert scroller.pending
    qtbot.waitUntil(lambda: not scroller.pending, timeout=3000)
    qtbot.wait(5 * MatchScroller.SETTLE_POLL_MS)
    return scroller


def test_card_fits_and_fully_visible_does_not_scroll(qapp, qtbot):
    steps = [Step(5000, 1200, 300)] * 3
    window = _ScriptedWindow(steps, content=5000, value=1100)
    _reveal(qtbot, window)
    assert window.value == 1100


def test_card_fits_but_below_viewport_aligns_card_top_with_padding(qapp, qtbot):
    steps = [Step(5000, 2500, 300)] * 3
    window = _ScriptedWindow(steps, content=5000, value=100)
    _reveal(qtbot, window)
    assert window.value == 2500 - MatchScroller.PADDING_PX


def test_card_taller_than_viewport_aligns_match_line_with_padding(qapp, qtbot):
    steps = [Step(8000, 2000, 1500, match=900)] * 3
    window = _ScriptedWindow(steps, content=8000, value=0)
    _reveal(qtbot, window)
    assert window.value == 2000 + 900 - MatchScroller.PADDING_PX


def test_waits_for_stable_geometry_then_aligns_to_the_final_position(
    qapp, qtbot, align_polls
):
    # Reads 1-3: interim card (height 180, top 74290) while the content height
    # still changes; then the final layout (height 344, top 9).
    steps = [
        Step(90000, 74290, 180),
        Step(85000, 74290, 180),
        Step(80000, 74290, 180),
        Step(3844, 9, 344),
        Step(3844, 9, 344),
        Step(3844, 9, 344),
    ]
    window = _ScriptedWindow(steps, content=90000, value=5000)
    _reveal(qtbot, window)
    assert align_polls == [5]
    assert window.value == 9 - MatchScroller.PADDING_PX


def test_stale_scrollbar_maximum_is_not_settled(qapp, qtbot, align_polls):
    # The content and card are already final, but the scrollbar range still
    # belongs to the previous (short) section for two reads.
    steps = [
        Step(5000, 2500, 300, maximum=1000),
        Step(5000, 2500, 300, maximum=1000),
        Step(5000, 2500, 300),
        Step(5000, 2500, 300),
    ]
    window = _ScriptedWindow(steps, content=5000, value=0)
    _reveal(qtbot, window)
    assert align_polls == [4]
    assert window.value == 2500 - MatchScroller.PADDING_PX


def test_aligns_with_last_geometry_after_max_polls_and_match_is_in_view(
    qapp, qtbot, align_polls
):
    # The card never stops moving: it alternates between two positions.
    steps = [
        Step(6000, 3000 if poll % 2 else 3100, 300)
        for poll in range(3 * MatchScroller.MAX_POLLS)
    ]
    window = _ScriptedWindow(steps, content=6000, value=0)
    _reveal(qtbot, window)
    assert align_polls == [MatchScroller.MAX_POLLS]
    assert window.match_in_view()


def test_stale_scrollbar_value_from_previous_section_is_replaced(qapp, qtbot):
    # "Be sacerdum": the scrollbar is left at 3107 of 17519 by the previous
    # section, and the new card first appears at an interim y = 0, height 480.
    steps = [
        Step(18119, 0, 480),
        Step(18119, 13842, 330),
        Step(18119, 13842, 330),
        Step(18119, 13842, 330),
    ]
    window = _ScriptedWindow(steps, content=18119, value=3107)
    assert window.main_column.bar.maximum() == 17519
    _reveal(qtbot, window)
    assert window.value == 13842 - MatchScroller.PADDING_PX


def test_short_section_clamped_at_maximum_still_shows_card(qapp, qtbot):
    # "Be eorlum": the previous (long) section's content height lingers for a
    # read, then the short section (content 3838, maximum 3238) settles with
    # the scrollbar clamped at its maximum and the card at y = 1457 above it.
    steps = [
        Step(18119, 0, 480),
        Step(3838, 1457, 320),
        Step(3838, 1457, 320),
        Step(3838, 1457, 320),
    ]
    window = _ScriptedWindow(steps, content=18119, value=9000)
    window.main_column.set_content(3838)
    window.main_column.bar.setValue(3238)
    assert window.value == window.main_column.bar.maximum() == 3238
    _reveal(qtbot, window)
    assert window.value == 1457 - MatchScroller.PADDING_PX


def test_lingering_interim_layout_is_corrected_by_the_deferred_pass(qapp, qtbot):
    # The interim layout (card at y = 0, height 480, the previous section's
    # content height) is read twice in a row, so the settle rule is fooled;
    # the final layout only arrives after the align.
    steps = [
        Step(18119, 0, 480),
        Step(18119, 0, 480),
        Step(9000, 6000, 300),
        Step(9000, 6000, 300),
    ]
    window = _ScriptedWindow(steps, content=18119, value=3107)
    _reveal(qtbot, window)
    assert window.value == 6000 + 10 - MatchScroller.PADDING_PX
    assert window.match_in_view()


def test_card_deleted_mid_reveal_stops_without_error(qapp, qtbot):
    steps = [Step(5000, 0, 480), None, Step(5000, 2500, 300), Step(5000, 2500, 300)]
    window = _ScriptedWindow(steps, content=5000, value=700)
    _reveal(qtbot, window)
    assert window.polls == 2
    assert window.value == 700


def test_second_reveal_replaces_the_first(qapp, qtbot):
    window = _ScriptedWindow([Step(5000, 4000, 300)] * 3, content=5000, value=100)
    scroller = MatchScroller(window)  # type: ignore[arg-type]
    scroller.reveal(_result(1), "cyning")
    scroller.reveal(_result(2), "cyning")
    qtbot.waitUntil(lambda: not scroller.pending, timeout=3000)
    qtbot.wait(5 * MatchScroller.SETTLE_POLL_MS)
    assert set(window.project_ui.requested) == {2}
    assert window.value == 4000 - MatchScroller.PADDING_PX


def test_cancel_stops_the_pending_reveal(qapp, qtbot):
    window = _ScriptedWindow([Step(5000, 2500, 300)] * 3, content=5000, value=100)
    scroller = MatchScroller(window)  # type: ignore[arg-type]
    scroller.reveal(_result(), "cyning")
    scroller.cancel()
    assert not scroller.pending
    qtbot.wait(10 * MatchScroller.SETTLE_POLL_MS)
    assert window.polls == 0
    assert window.value == 100


def test_corrects_when_the_field_grows_after_the_first_scroll(qapp, qtbot):
    # Aligned to a 300 px card; then its note label gains lines, the card grows
    # to 1000 px and the match line moves down to 700 inside it.
    steps = [
        Step(5000, 2500, 300, match=250),
        Step(5000, 2500, 300, match=250),
        Step(5700, 2500, 1000, match=700),
    ]
    window = _ScriptedWindow(steps, content=5000, value=100)
    _reveal(qtbot, window)
    assert window.value == 2500 + 700 - MatchScroller.PADDING_PX
    assert window.match_in_view()
    assert window.status.messages == []


def test_corrects_when_the_window_is_resized_during_the_reveal(qapp, qtbot):
    # Aligned in a 600 px viewport; then the window shrinks to a 200 px one
    # and the match line (250 into the card) falls below it.
    steps = [
        Step(5000, 2500, 300, match=250),
        Step(5000, 2500, 300, match=250),
        Step(5000, 2500, 300, match=250, viewport=200),
    ]
    window = _ScriptedWindow(steps, content=5000, value=100)
    _reveal(qtbot, window)
    assert window.viewport_height == 200
    assert window.value == 2500 + 250 - MatchScroller.PADDING_PX
    assert window.match_in_view()


def test_viewport_shorter_than_a_line_puts_match_top_at_viewport_top_and_shows_message(
    qapp, qtbot
):
    steps = [Step(5000, 2500, 300, match=100, viewport=12)] * 3
    window = _ScriptedWindow(steps, content=5000, value=0)
    window.main_column.set_content(5000, 12)
    _reveal(qtbot, window)
    assert window.value == 2500 + 100
    assert window.status.messages == [
        (MatchScroller.UNSHOWN_MESSAGE, MatchScroller.MESSAGE_MS)
    ]


def test_match_just_shorter_than_the_viewport_fits_with_less_padding_and_no_message(
    qapp, qtbot
):
    # A 596 px match (a note label) in a 600 px viewport: the full 8 px
    # padding would push its bottom out, so it gets 4 px and no message.
    steps = [Step(5000, 2500, 1000, match=100, match_height=VIEWPORT - 4)] * 3
    window = _ScriptedWindow(steps, content=5000, value=0)
    _reveal(qtbot, window)
    assert window.match_in_view()
    assert window.value == 2500 + 100 - 4
    assert window.status.messages == []


def test_stale_match_aligns_the_card_and_shows_no_message(qapp, qtbot):
    steps = [Step(5000, 2500, 300, match=None)] * 3
    window = _ScriptedWindow(steps, content=5000, value=100)
    _reveal(qtbot, window)
    assert window.value == 2500 - MatchScroller.PADDING_PX
    assert window.status.messages == []


def test_stale_match_in_a_tall_card_aligns_its_top_and_shows_no_message(qapp, qtbot):
    steps = [Step(8000, 2500, 1500, match=None)] * 3
    window = _ScriptedWindow(steps, content=8000, value=100)
    _reveal(qtbot, window)
    assert window.value == 2500 - MatchScroller.PADDING_PX
    assert window.status.messages == []


# Real MainWindow -----------------------------------------------------------


@pytest.fixture
def real_window(qtbot, db_session):
    """A shown 1280x720 MainWindow using the real MatchLocator."""
    win = MainWindow()
    win.app_context.session = db_session
    qtbot.addWidget(win)
    win.resize(1280, 720)
    win.show()
    qtbot.waitExposed(win)
    return win


def _load_one_sentence(window, *, modern: str, note: str = "") -> Sentence:
    """Load a project with one sentence (and an optional note) into ``window``."""
    session = window.app_context.session
    project = Project(name="Scroller Project")
    session.add(project)
    session.flush()
    chapter = Chapter(project_id=project.id, number=1)
    session.add(chapter)
    session.flush()
    section = Section(chapter_id=chapter.id, number=1)
    session.add(section)
    session.flush()
    paragraph = Paragraph(section_id=section.id, order=1)
    session.add(paragraph)
    session.flush()
    sentence = Sentence.create(
        project_id=project.id,
        paragraph_id=paragraph.id,
        display_order=1,
        text_oe="Se hund rad.",
        session=session,
    )
    sentence.text_modern = modern
    if note:
        Note.create(
            sentence_id=sentence.id,
            note_text_md=note,
            note_type="sentence",
            session=session,
        )
    session.commit()
    db_project = session.get(Project, project.id)
    assert db_project is not None
    window.load_project(db_project)
    return sentence


def _reveal_real(qtbot, window, sentence, kind: str, pattern: str) -> None:
    window.main_column.verticalScrollBar().setValue(0)
    scroller = MatchScroller(window)
    scroller.reveal(_result(sentence.id, kind), pattern)
    qtbot.waitUntil(lambda: not scroller.pending, timeout=3000)


def _viewport_span(window) -> tuple[int, int]:
    value = window.main_column.verticalScrollBar().value()
    return value, value + window.main_column.viewport().height()


def test_tall_note_match_ends_inside_viewport(qapp, qtbot, real_window):
    words = " ".join(f"word{i}" for i in range(1500))
    sentence = _load_one_sentence(
        real_window, modern="The dog rode.", note=f"{words} king"
    )
    card = real_window.project_ui.find_sentence_card(sentence.id)
    viewport_height = real_window.main_column.viewport().height()
    qtbot.waitUntil(lambda: card.height() > viewport_height, timeout=3000)
    _reveal_real(qtbot, real_window, sentence, "note_text", "king")
    # "king" ends the note, so its line is the label's last line.
    label = card.notes_panel.matching_labels("king")[0]
    content = real_window.main_column.widget()
    label_top = label.mapTo(content, QPoint(0, 0)).y()
    label_bottom = label_top + label.height()
    assert label.height() > viewport_height
    top, bottom = _viewport_span(real_window)
    assert label_top < top
    assert top < label_bottom <= bottom


def test_long_modern_english_hidden_line_ends_inside_viewport(qapp, qtbot, real_window):
    modern = "\n".join(f"line {i}" for i in range(15)) + "\nthe king sat"
    sentence = _load_one_sentence(real_window, modern=modern)
    card = real_window.project_ui.find_sentence_card(sentence.id)
    box = card.translation_edit
    box.verticalScrollBar().setValue(0)
    _reveal_real(qtbot, real_window, sentence, "mode_text", "king")
    hit = box.document().find("king")
    cursor = QTextCursor(hit)
    cursor.setPosition(hit.selectionStart())
    local = box.cursorRect(cursor)
    assert box.viewport().rect().contains(local)
    content = real_window.main_column.widget()
    line_top = box.viewport().mapTo(content, local.topLeft()).y()
    top, bottom = _viewport_span(real_window)
    assert top <= line_top
    assert line_top + local.height() <= bottom


def test_tall_note_measurement_survives_repeated_calls(qapp, qtbot, real_window):
    # Regression: MatchLocator built a QTextDocument from Python on every call,
    # which crashed intermittently in PySide 6.12 (segfault in the document's
    # constructor, in SignalManager::retrieveMetaObject).
    words = " ".join(f"word{i}" for i in range(1500))
    sentence = _load_one_sentence(
        real_window, modern="The dog rode.", note=f"{words} king"
    )
    card = real_window.project_ui.find_sentence_card(sentence.id)
    qtbot.waitUntil(lambda: card.height() > 700, timeout=3000)
    result = _result(sentence.id, "note_text")
    locator = MatchLocator(card)
    first = locator.rect(result, "king", 0, 600)
    assert first is not None
    for _ in range(300):
        assert locator.rect(result, "king", 0, 600) == first
