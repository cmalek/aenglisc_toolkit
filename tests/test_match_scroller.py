"""
Tests for MatchScroller: settle the layout, then align the match (ADR 0025 D2).

The main window here is a scripted stand-in. Each poll looks the card up by
sentence id, and that lookup applies the next scripted step: the content height,
the scrollbar range that height implies, and the card's top and height. This
makes the lazy layout after a section load deterministic, including the interim
geometry a one-shot scroll would wrongly align to.
"""

from collections.abc import Sequence
from dataclasses import dataclass

import pytest
from oeapp.models.search_result import SearchResult
from oeapp.ui import match_scroller
from oeapp.ui.match_scroller import MatchScroller
from PySide6.QtCore import QObject, QPoint, QRect
from PySide6.QtWidgets import QScrollBar

#: Viewport height of the scripted scroll area.
VIEWPORT = 600


@dataclass
class Step:
    """One poll's geometry: content height, card top and card height."""

    content: int
    top: int
    height: int


class _StubCard:
    """Card stand-in whose geometry is set by the script."""

    def __init__(self) -> None:
        self.top = 0
        self._height = 0

    def height(self) -> int:
        return self._height

    def mapTo(self, _parent: object, point: QPoint) -> QPoint:
        return QPoint(point.x(), self.top + point.y())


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

    def set_content(self, height: int) -> None:
        self.content._height = height
        self.bar.setRange(0, max(0, height - VIEWPORT))

    def widget(self) -> _Sized:
        return self.content

    def viewport(self) -> _Sized:
        return self.view

    def verticalScrollBar(self) -> QScrollBar:
        return self.bar


class _ProjectUI:
    """Card lookup that applies the next scripted step on every poll."""

    def __init__(self, window: "_ScriptedWindow") -> None:
        self.window = window
        self.requested: list[int] = []

    def find_sentence_card(self, sentence_id: int) -> _StubCard | None:
        self.requested.append(sentence_id)
        return self.window.next_card()


class _ScriptedWindow(QObject):
    """Main window stand-in driven by a per-poll geometry script."""

    def __init__(
        self, steps: Sequence[Step | None], *, content: int, value: int
    ) -> None:
        super().__init__()
        self.steps = list(steps)
        self.polls = 0
        self.card = _StubCard()
        self.main_column = _ScrollArea(content, value)
        self.project_ui = _ProjectUI(self)

    def next_card(self) -> _StubCard | None:
        step = self.steps[min(self.polls, len(self.steps) - 1)]
        self.polls += 1
        if step is None:
            return None
        self.main_column.set_content(step.content)
        self.card.top = step.top
        self.card._height = step.height
        return self.card

    @property
    def value(self) -> int:
        return self.main_column.bar.value()


class _FixedLocator:
    """MatchLocator stand-in returning a fixed rectangle."""

    rect_top = 0

    def __init__(self, _card: object) -> None:
        pass

    def rect(self, *_args: object) -> QRect:
        return QRect(0, self.rect_top, 100, 20)


def _result(sentence_id: int = 1) -> SearchResult:
    return SearchResult(
        chapter_id=1, section_id=1, sentence_id=sentence_id, match_kind="oe_surface"
    )


def _reveal(qtbot, window: _ScriptedWindow) -> None:
    """Start a reveal and wait until it has finished (aligned or stopped)."""
    scroller = MatchScroller(window)  # type: ignore[arg-type]
    scroller.reveal(_result(), "cyning")
    qtbot.waitUntil(lambda: scroller._run is None, timeout=2000)
    qtbot.wait(5 * MatchScroller.SETTLE_POLL_MS)


@pytest.fixture
def fixed_locator(monkeypatch):
    monkeypatch.setattr(match_scroller, "MatchLocator", _FixedLocator)
    return _FixedLocator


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


def test_card_taller_than_viewport_aligns_match_line_with_padding(
    qapp, qtbot, fixed_locator, monkeypatch
):
    monkeypatch.setattr(fixed_locator, "rect_top", 900)
    steps = [Step(8000, 2000, 1500)] * 3
    window = _ScriptedWindow(steps, content=8000, value=0)
    _reveal(qtbot, window)
    assert window.value == 2000 + 900 - MatchScroller.PADDING_PX


def test_waits_for_stable_geometry_then_aligns_to_the_final_position(qapp, qtbot):
    # Polls 1-3: interim card (height 180, top 74290) while the content height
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
    assert window.polls == 5
    assert window.value == 9 - MatchScroller.PADDING_PX


def test_aligns_with_last_geometry_after_max_polls_and_match_is_in_view(qapp, qtbot):
    # The card never stops moving: it alternates between two positions.
    steps = [
        Step(6000, 3000 if poll % 2 else 3100, 300)
        for poll in range(MatchScroller.MAX_POLLS + 5)
    ]
    window = _ScriptedWindow(steps, content=6000, value=0)
    _reveal(qtbot, window)
    assert window.polls == MatchScroller.MAX_POLLS
    card = window.card
    assert window.value <= card.top
    assert card.top + card.height() <= window.value + VIEWPORT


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
    # poll, then the short section (content 3844, maximum 3238) settles with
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
    qtbot.waitUntil(lambda: scroller._run is None, timeout=2000)
    qtbot.wait(5 * MatchScroller.SETTLE_POLL_MS)
    assert set(window.project_ui.requested) == {2}
    assert window.value == 4000 - MatchScroller.PADDING_PX


def test_cancel_stops_the_pending_reveal(qapp, qtbot):
    window = _ScriptedWindow([Step(5000, 2500, 300)] * 3, content=5000, value=100)
    scroller = MatchScroller(window)  # type: ignore[arg-type]
    scroller.reveal(_result(), "cyning")
    scroller.cancel()
    qtbot.wait(10 * MatchScroller.SETTLE_POLL_MS)
    assert window.polls == 0
    assert window.value == 100
