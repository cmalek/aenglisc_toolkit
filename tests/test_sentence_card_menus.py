from types import SimpleNamespace

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QMenu

import oeapp.ui.sentence_card_menus as m
from oeapp.ui.sentence_actions import SentenceAction as A
from oeapp.ui.sentence_card_controller import HierarchyPosition as P


@pytest.mark.parametrize(
    ("role", "pos", "label"),
    [
        ("chapter", P(True, True, True), "Chapter heading"),
        ("section", P(True, True, False), "Section heading"),
        ("subsection", P(False, False, False), "Subsection heading"),
        (None, P(True, True, True), "Chapter start"),
        (None, P(True, True, False), "Section start"),
        (None, P(True, False, False), "Paragraph start"),
        (None, P(False, False, False), None),
    ],
)
def test_pill_label_precedence(role, pos, label):
    assert m.structure_pill_label(role, pos) == label


def _build(monkeypatch, *, pos, order=2, role=None, offered=None, has_paragraph=True):
    monkeypatch.setattr(m, "allowed_role", lambda s: offered)
    sentence = SimpleNamespace(
        paragraph=object() if has_paragraph else None,
        display_order=order,
        heading_role=role,
    )
    ctrl = SimpleNamespace(
        get_hierarchy_position=lambda s: pos,
        on_split_paragraph_clicked=lambda: True,
    )
    ran = []
    menu = QMenu()
    b = m.MarkAsMenuBuilder(sentence, ctrl, ran.append, lambda: None)
    return b.populate(menu), [a.text() for a in menu.actions()], menu, ran, ctrl


@pytest.mark.parametrize(
    ("pos", "texts"),
    [
        (P(False, False, False), ["Paragraph Start"]),
        (P(True, False, False), ["Not Paragraph Start", "Section Start"]),
        (
            P(True, True, False),
            ["Not Paragraph Start", "Not Section Start", "Chapter Start"],
        ),
        (
            P(True, True, True),
            ["Not Paragraph Start", "Not Section Start", "Not Chapter Start"],
        ),
    ],
)
def test_menu_items_by_position(monkeypatch, pos, texts):
    ok, got, *_ = _build(monkeypatch, pos=pos)
    assert ok and got == texts


def test_heading_items(monkeypatch):
    class R:  # stands in for HeadingRole
        value = "section"

    ok, got, *_ = _build(monkeypatch, pos=P(False, False, False), offered=R)
    assert got[-1] == "Section heading"
    _, got, *_ = _build(
        monkeypatch, pos=P(False, False, False), offered=R, role="section"
    )
    assert got[-1] == "Not a heading" and "Section heading" not in got


def test_empty_gating(monkeypatch):
    assert _build(monkeypatch, pos=P(True, True, True), has_paragraph=False)[0] is False
    ok, got, *_ = _build(monkeypatch, pos=P(True, True, True), order=1)
    assert ok is False and got == []


def test_trigger_runs_controller_action(monkeypatch):
    _, _, menu, ran, ctrl = _build(monkeypatch, pos=P(False, False, False))
    menu.actions()[0].trigger()
    assert ran == [ctrl.on_split_paragraph_clicked]


def test_more_menu_order_and_submenu(qtbot):
    emitted = []
    menu = QMenu()
    b = m.MoreMenuBuilder(emitted.append)
    b.populate(menu)
    top = [("-" if a.isSeparator() else a.text()) for a in menu.actions()]
    assert top == ["Add Sentence", "Merge with next", "Token table", "-", "Delete"]
    sub = menu.actions()[0].menu()
    assert [a.text() for a in sub.actions()] == ["Before", "After"]


def test_more_menu_triggers_emit_actions():
    emitted = []
    menu = QMenu()
    b = m.MoreMenuBuilder(emitted.append)
    b.populate(menu)
    order = (A.ADD_BEFORE, A.ADD_AFTER, A.MERGE_NEXT, A.TOGGLE_TABLE, A.DELETE)
    for action in order:
        b.actions[action].trigger()
    assert emitted == list(order)


def test_sync_enabled_and_checkmark():
    menu = QMenu()
    b = m.MoreMenuBuilder(lambda a: None)
    b.populate(menu)
    b.sync({A.MERGE_NEXT: False, A.DELETE: True}, table_open=True)
    assert not b.actions[A.MERGE_NEXT].isEnabled()
    toggle = b.actions[A.TOGGLE_TABLE]
    assert toggle.isCheckable()
    assert toggle.isChecked()


def test_delete_is_last_after_a_divider():
    menu = QMenu()
    m.MoreMenuBuilder(lambda a: None).populate(menu)
    assert menu.actions()[-2].isSeparator()


def _popup(qtbot):
    emitted = []
    menu = QMenu()
    qtbot.addWidget(menu)
    b = m.MoreMenuBuilder(emitted.append)
    b.populate(menu)
    menu.popup(QPoint(10, 10))
    return menu, b, emitted


def test_delete_reachable_by_arrows_and_return_triggers_once(qtbot):
    menu, b, emitted = _popup(qtbot)
    for _ in range(4):
        QTest.keyClick(menu, Qt.Key.Key_Down)
    assert menu.activeAction() is b.actions[A.DELETE]
    QTest.keyClick(menu, Qt.Key.Key_Return)
    assert emitted == [A.DELETE]
    assert not menu.isVisible()


def test_delete_button_click_triggers_once_and_closes(qtbot):
    menu, b, emitted = _popup(qtbot)
    button = b.actions[A.DELETE].defaultWidget()
    assert button.property("variant") == "danger-text"
    button.click()
    assert emitted == [A.DELETE]
    assert not menu.isVisible()


def test_delete_disabled_state_respected(qtbot):
    menu, b, emitted = _popup(qtbot)
    b.sync({A.DELETE: False}, table_open=False)
    assert not b.actions[A.DELETE].isEnabled()
    assert not b.actions[A.DELETE].defaultWidget().isEnabled()
    b.actions[A.DELETE].defaultWidget().click()
    assert emitted == []


def test_sync_before_populate_does_not_raise():
    m.MoreMenuBuilder(lambda a: None).sync({A.DELETE: True}, table_open=True)
