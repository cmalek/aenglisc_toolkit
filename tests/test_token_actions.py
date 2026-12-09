# ruff: noqa: S101, PLR2004
"""Tests for the shared token action menu."""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from oeapp.ui.sentence_card import SentenceCard
from oeapp.ui.token_actions import TokenActionMenu
from PySide6.QtCore import QPoint
from PySide6.QtGui import QUndoStack
from PySide6.QtWidgets import QMenu

from tests.conftest import create_test_project, create_test_sentence


def _token(*, safe=False, root="root", meaning="meaning", annotation=True):
    annotation_obj = None
    if annotation:
        annotation_obj = SimpleNamespace(
            is_safe_to_auto_fill=lambda: safe,
            root_normalized=root,
            modern_english_meaning=meaning,
        )
    return SimpleNamespace(annotation=annotation_obj, order_index=0)


@pytest.fixture
def service():
    return MagicMock()


@pytest.fixture
def builder(service):
    return TokenActionMenu(service, lambda: 7)


def _populate(builder, token, **kwargs):
    menu = QMenu()
    builder.populate(menu, token, **kwargs)
    return menu


def test_actions_are_added_in_the_documented_order(builder):
    menu = _populate(builder, _token())
    assert [a.text() for a in menu.actions()] == list(TokenActionMenu.LABELS)


@pytest.mark.parametrize(
    ("case", "expected"),
    [
        ("no_token", (False, False, False, False)),
        ("range_blocks", (False, False, False, False)),
        ("safe", (False, False, False, False)),
        ("no_project", (True, False, True, True)),
        ("no_root", (True, True, True, False)),
        ("no_meaning", (True, True, True, False)),
        ("all_ok", (True, True, True, True)),
    ],
)
def test_enable_rules_match_the_old_context_menu(service, case, expected):
    project_id = None if case == "no_project" else 7
    builder = TokenActionMenu(service, lambda: project_id)
    token = _token()
    kwargs = {}
    if case == "no_token":
        token = None
    elif case == "range_blocks":
        kwargs["range_blocks"] = True
    elif case == "safe":
        token = _token(safe=True)
    elif case == "no_root":
        token = _token(root="")
    elif case == "no_meaning":
        token = _token(meaning=None)
    menu = _populate(builder, token, **kwargs)
    assert tuple(a.isEnabled() for a in menu.actions()) == expected


def test_each_action_calls_the_matching_service_method(builder, service):
    token = _token()
    menu = _populate(builder, token)
    for action in menu.actions():
        action.trigger()
    assert service.remember_token_annotation.call_args_list == [
        ((token, None),),
        ((token, 7),),
    ]
    service.propagate_token_annotation.assert_called_once_with(token)
    service.force_propagate_token_meaning.assert_called_once_with(token)


def test_idiom_or_no_token_disables_all_four(builder):
    menu = _populate(builder, None)
    assert len(menu.actions()) == 4
    assert not any(a.isEnabled() for a in menu.actions())


def test_right_click_menu_uses_the_shared_builder(db_session, mock_main_window):
    project = create_test_project(db_session)
    sentence = create_test_sentence(db_session, project.id, "Se cyning")
    mock_main_window.token_actions = MagicMock()
    card = SentenceCard(sentence, undo_stack=QUndoStack(), main_window=mock_main_window)
    edit = card.oe_text_edit
    fake_menu = MagicMock()
    edit.createStandardContextMenu = MagicMock(return_value=fake_menu)
    event = MagicMock()
    event.pos.return_value = QPoint(0, 0)
    event.globalPos.return_value = QPoint(0, 0)
    edit.contextMenuEvent(event)
    mock_main_window.token_actions.populate.assert_called_once()
    assert mock_main_window.token_actions.populate.call_args.args[0] is fake_menu
