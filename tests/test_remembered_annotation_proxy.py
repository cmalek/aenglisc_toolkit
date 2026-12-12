"""Tests for RememberedAnnotationProxy."""
# ruff: noqa: S101, PLR2004

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from oeapp.models.qt.remembered_annotation_proxy import RememberedAnnotationProxy
from oeapp.models.qt.remembered_annotation_table_model import (
    RememberedAnnotationTableModel,
    RememberedRow,
)
from oeapp.services.glossary import Glossary
from PySide6.QtCore import Qt
from PySide6.QtGui import QStandardItem, QStandardItemModel

if TYPE_CHECKING:
    from collections.abc import Sequence

#: Qt needs the shared application fixture.
pytestmark = pytest.mark.usefixtures("qapp")


def _r(  # noqa: PLR0913
    i: int,
    token: str,
    pos: str = "N",
    *,
    summary: str = "",
    root: str = "",
    meaning: str = "",
) -> RememberedRow:
    return RememberedRow(
        id=i, token_text=token, pos=pos, summary=summary, root=root, meaning=meaning
    )


def _build(rows: Sequence[RememberedRow]):
    model = RememberedAnnotationTableModel()
    model.reload_rows(rows)
    proxy = RememberedAnnotationProxy()
    proxy.setSourceModel(model)
    return model, proxy


def _col(proxy: RememberedAnnotationProxy, column: int = 0) -> list[str]:
    return [proxy.index(r, column).data() for r in range(proxy.rowCount())]


@pytest.fixture
def rows() -> list[RememberedRow]:
    return [
        _r(1, "ǣr", root="ǣr", meaning="before"),
        _r(2, "æþele", meaning="noble"),
        _r(3, "ġiefu", meaning="gift"),
        _r(4, "mid", pos="E", summary="prep dat"),
    ]


def test_text_filter_matches_token_root_meaning(rows) -> None:
    _, proxy = _build(rows)
    proxy.set_text("aer")
    assert _col(proxy) == ["ǣr"]
    proxy.set_text("aethele")
    assert _col(proxy) == ["æþele"]
    proxy.set_text("GIF")
    assert _col(proxy) == ["ġiefu"]


def test_text_filter_ignores_summary_and_pos(rows) -> None:
    _, proxy = _build(rows)
    proxy.set_text("prep")
    assert _col(proxy) == []
    proxy.set_text("N")
    assert "mid" not in _col(proxy)
    proxy.set_text("")
    assert proxy.rowCount() == 4


def test_metacharacters_are_literal() -> None:
    _, proxy = _build([_r(1, "a(b"), _r(2, "a.*b"), _r(3, "c[d"), _r(4, "plain")])
    proxy.set_text("(")
    assert _col(proxy) == ["a(b"]
    proxy.set_text(".*")
    assert _col(proxy) == ["a.*b"]
    proxy.set_text("[")
    assert _col(proxy) == ["c[d"]


def test_pos_filter_and_text_filter_combine() -> None:
    _, proxy = _build([_r(1, "god", "N"), _r(2, "godian", "V"), _r(3, "mid", "E")])
    proxy.set_pos("V")
    assert _col(proxy) == ["godian"]
    proxy.set_text("god")
    assert _col(proxy) == ["godian"]
    proxy.set_text("mid")
    assert _col(proxy) == []


def test_pos_none_shows_all(rows) -> None:
    _, proxy = _build(rows)
    proxy.set_pos("E")
    assert proxy.rowCount() == 1
    proxy.set_pos(None)
    assert proxy.rowCount() == 4


def test_blank_pos_sorts_last_ascending() -> None:
    _, proxy = _build([_r(1, "a", "N"), _r(2, "b", ""), _r(3, "c", "V")])
    proxy.sort(1, Qt.SortOrder.AscendingOrder)
    assert _col(proxy, 1) == ["Noun", "Verb", ""]
    proxy.sort(1, Qt.SortOrder.DescendingOrder)
    assert _col(proxy, 1) == ["", "Verb", "Noun"]


def test_pos_sorts_by_short_name() -> None:
    _, proxy = _build([_r(1, "a", "N"), _r(2, "b", "C"), _r(3, "c", "A")])
    proxy.sort(1, Qt.SortOrder.AscendingOrder)
    assert _col(proxy, 1) == ["Adj", "Conj", "Noun"]


def test_token_sort_uses_oe_collation() -> None:
    tokens = ["ġiefu", "god", "þing"]
    _, proxy = _build([_r(i, t) for i, t in enumerate(tokens)])
    expected = sorted(tokens, key=lambda t: Glossary().sort_key(t, ""))
    proxy.sort(0, Qt.SortOrder.AscendingOrder)
    assert _col(proxy) == expected
    proxy.sort(0, Qt.SortOrder.DescendingOrder)
    assert _col(proxy) == expected[::-1]


def test_header_shows_sort_glyph(rows) -> None:
    _, proxy = _build(rows)
    proxy.sort(0, Qt.SortOrder.AscendingOrder)
    h = Qt.Orientation.Horizontal
    assert proxy.headerData(0, h) == "Token ▴"
    assert proxy.headerData(1, h) == "POS"
    proxy.sort(0, Qt.SortOrder.DescendingOrder)
    assert proxy.headerData(0, h) == "Token ▾"
    assert proxy.headerData(4, h) == "Modern English"


def test_filter_updates_after_source_reload(rows) -> None:
    model, proxy = _build(rows)
    proxy.set_text("aer")
    model.reload_rows([_r(9, "bat", meaning="bare"), _r(10, "ǣr")])
    assert _col(proxy) == ["ǣr"]
    model.reload_rows([_r(11, "aer")])
    assert _col(proxy) == ["aer"]


def test_sort_emits_header_data_changed(qtbot, rows) -> None:
    _, proxy = _build(rows)
    with qtbot.waitSignal(proxy.headerDataChanged):
        proxy.sort(2, Qt.SortOrder.AscendingOrder)


def _std_proxy(tokens: list[str]):
    model = QStandardItemModel(0, 5)
    for t in tokens:
        model.appendRow([QStandardItem(t)] + [QStandardItem("") for _ in range(4)])
    proxy = RememberedAnnotationProxy()
    proxy.setSourceModel(model)
    proxy.set_text("aa")
    return model, proxy


def test_filter_tracks_row_insert_while_filtered() -> None:
    model, proxy = _std_proxy(["aa", "bb"])
    model.insertRow(0, [QStandardItem("zz")] + [QStandardItem("")] * 4)
    assert _col(proxy) == ["aa"]


def test_filter_tracks_data_change_while_filtered() -> None:
    model, proxy = _std_proxy(["aa", "bb"])
    model.item(0, 0).setText("qq")
    assert _col(proxy) == []


def test_filter_tracks_row_removal_while_filtered() -> None:
    model, proxy = _std_proxy(["bb", "aa"])
    model.removeRow(0)
    assert _col(proxy) == ["aa"]
