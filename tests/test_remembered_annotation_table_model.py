"""Tests for RememberedAnnotationTableModel and RememberedAnnotation.summary."""
# ruff: noqa: S101, PLR2004, S106, S107

from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest
from oeapp.models.qt.remembered_annotation_table_model import (
    POS_SHORT_NAMES,
    RememberedAnnotationTableModel,
    RememberedRow,
)
from oeapp.services.glossary import Glossary
from oeapp.services.remembered_annotation_service import RememberedAnnotationService
from oeapp.ui import highlight_categories
from PySide6.QtCore import Qt

if TYPE_CHECKING:
    from oeapp.models import Annotation

ROLE_ID = RememberedAnnotationTableModel.ENTRY_ID_ROLE
ROLE_FILTER = RememberedAnnotationTableModel.FILTER_ROLE
ROLE_SORT = RememberedAnnotationTableModel.SORT_ROLE


def _row(token: str = "ġiefu", **kw: object) -> RememberedRow:
    values = {
        "id": 1,
        "token_text": token,
        "pos": "N",
        "summary": "noun fem sg",
        "root": "ġiefu",
        "meaning": "gift",
    }
    values.update(kw)
    return RememberedRow(**values)  # type: ignore[arg-type]


def _model(*rows: RememberedRow) -> RememberedAnnotationTableModel:
    model = RememberedAnnotationTableModel()
    model.reload_rows(list(rows))
    return model


def test_display_role_returns_column_text() -> None:
    model = _model(_row())
    got = [model.index(0, c).data(Qt.ItemDataRole.DisplayRole) for c in range(5)]
    assert got == ["ġiefu", "Noun", "noun fem sg", "ġiefu", "gift"]
    assert RememberedAnnotationTableModel.COLUMNS == [
        "Token",
        "POS",
        "Summary",
        "Root",
        "Modern English",
    ]


def test_entry_id_role_returns_id_on_every_column() -> None:
    model = _model(_row(id=42))
    assert [model.index(0, c).data(ROLE_ID) for c in range(5)] == [42] * 5
    assert model.row_id(0) == 42
    assert model.row_id(5) is None
    assert model.row_id(-1) is None


def test_filter_role_folds_old_english() -> None:
    model = _model(_row("ġiefu", id=1), _row("ðæt", id=2), _row("gōd", id=3))
    assert model.index(0, 0).data(ROLE_FILTER) == "giefu"
    assert model.index(1, 0).data(ROLE_FILTER) == "þæt"
    assert model.index(2, 0).data(ROLE_FILTER) == "god"


def test_filter_role_returns_only_that_column() -> None:
    model = _model(_row("ġiefu", meaning="Gift"))
    assert model.index(0, 4).data(ROLE_FILTER) == "gift"
    assert "giefu" not in model.index(0, 4).data(ROLE_FILTER)


def test_sort_role_orders_like_glossary_collation() -> None:
    tokens = ["þæt", "æfter", "tō", "ġiefu", "bēon", "ġeset"]
    model = _model(*[_row(t, id=i) for i, t in enumerate(tokens)])
    by_role = sorted(
        tokens, key=lambda t: model.index(tokens.index(t), 0).data(ROLE_SORT)
    )
    expected = sorted(tokens, key=lambda t: Glossary().sort_key(t, ""))
    assert by_role == expected


def test_sort_role_is_plain_text_for_other_columns() -> None:
    model = _model(_row())
    assert model.index(0, 1).data(ROLE_SORT) == "Noun"
    assert model.index(0, 2).data(ROLE_SORT) == "noun fem sg"
    assert model.index(0, 4).data(ROLE_SORT) == "gift"


def test_sort_role_root_column_uses_collation() -> None:
    model = _model(_row(root="þing"))
    expected = "".join(f"{n:07d}" for n in Glossary().sort_key("þing", ""))
    assert model.index(0, 3).data(ROLE_SORT) == expected


def test_reload_rows_resets_once() -> None:
    model = _model(_row())
    seen: list[int] = []
    model.modelReset.connect(lambda: seen.append(1))
    model.reload_rows([_row(id=1), _row(id=2)])
    assert seen == [1]
    assert model.rowCount() == 2


@pytest.mark.usefixtures("db_session")
def test_summary_drops_pos_abbreviation_keeps_qualifiers() -> None:
    service = RememberedAnnotationService()
    entry = service.save_entry(
        token_text="ġiefu",
        project_id=None,
        field_data={
            "pos": "N",
            "declension": "s",
            "gender": "f",
            "number": "s",
            "case": "n",
        },
    )
    e = cast("Annotation", entry)
    pos_text = entry.format_pos(e)
    qualifiers = pos_text.partition(":")[2].strip()
    expected = " ".join(
        p for p in (qualifiers, entry.format_gender(e), entry.format_context(e)) if p
    )
    assert qualifiers
    assert expected
    assert entry.summary == expected
    assert not entry.summary.startswith(pos_text.partition(":")[0])
    bare = service.save_entry(token_text="in", project_id=None, field_data={"pos": "E"})
    assert bare.summary == ""
    no_pos = service.save_entry(token_text="x", project_id=None, field_data={})
    assert no_pos.summary == ""


def test_pos_code_role_returns_letter() -> None:
    model = _model(_row(pos="V"))
    assert [
        model.index(0, c).data(RememberedAnnotationTableModel.POS_CODE_ROLE)
        for c in range(5)
    ] == ["V"] * 5


def test_unknown_pos_code_displays_empty() -> None:
    model = _model(_row(id=1, pos="Z"), _row(id=2, pos=""))
    assert model.index(0, 1).data() == ""
    assert model.index(1, 1).data() == ""


def test_tooltip_role_only_on_summary_and_meaning() -> None:
    model = _model(_row())
    tip = Qt.ItemDataRole.ToolTipRole
    assert [model.index(0, c).data(tip) for c in range(5)] == [
        None,
        None,
        "noun fem sg",
        None,
        "gift",
    ]


def test_pos_short_names_match_highlight_categories() -> None:
    codes = {c for cat in highlight_categories.POS_CATEGORIES for c in cat.codes}
    assert set(POS_SHORT_NAMES) == codes


def test_models_qt_modules_do_not_import_ui() -> None:
    qt_dir = Path(__file__).resolve().parent.parent / "oeapp" / "models" / "qt"
    for name in (
        "remembered_annotation_table_model.py",
        "remembered_annotation_proxy.py",
    ):
        path = qt_dir / name
        assert path.exists(), f"missing {name}"
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [node.module or ""]
            else:
                continue
            assert not any(n == "oeapp.ui" or n.startswith("oeapp.ui.") for n in names)


@pytest.mark.usefixtures("db_session")
def test_reload_builds_rows_from_entries() -> None:
    entry = RememberedAnnotationService().save_entry(
        token_text="ġiefu",
        project_id=None,
        field_data={
            "pos": "N",
            "gender": "f",
            "root": "ġiefu",
            "modern_english_meaning": "gift",
        },
    )
    model = RememberedAnnotationTableModel()
    model.reload([entry])
    assert model.rowCount() == 1
    assert model.row_id(0) == entry.id
    assert model.index(0, 0).data() == "ġiefu"
    assert model.index(0, 2).data() == entry.summary
    assert model.index(0, 4).data() == "gift"


def test_importing_oeapp_models_does_not_import_the_qt_submodule() -> None:
    repo = Path(__file__).resolve().parent.parent
    result = subprocess.run(
        [
            sys.executable,
            "-I",
            "-c",
            "import sys, oeapp.models; print('oeapp.models.qt' in sys.modules)",
        ],
        capture_output=True,
        text=True,
        cwd=repo,
        env={"PYTHONPATH": str(repo), "PATH": ""},
        check=False,
    )
    assert result.stdout.strip() == "False", result.stderr
