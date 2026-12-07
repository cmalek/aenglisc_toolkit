"""Size guards for the sentence card and its collaborators (ADR 0027 D10)."""

import ast
import pathlib

NEW = [
    "sentence_selection",
    "sentence_card_header",
    "sentence_card_menus",
    "sentence_actions",
    "sentence_menu",
]


def test_sentence_card_did_not_grow():
    lines = pathlib.Path("oeapp/ui/sentence_card.py").read_text().count("\n")
    assert lines < 1285


def test_new_collaborators_keep_methods_short():
    for name in NEW:
        path = pathlib.Path(f"oeapp/ui/{name}.py")
        if not path.exists():
            continue
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                assert node.end_lineno - node.lineno + 1 <= 60, (name, node.name)


def test_sentence_card_methods_stay_within_sixty_lines():
    path = pathlib.Path("oeapp/ui/sentence_card.py")
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.FunctionDef) and node.name not in {"highlight_search"}:
            assert node.end_lineno - node.lineno + 1 <= 60, node.name
