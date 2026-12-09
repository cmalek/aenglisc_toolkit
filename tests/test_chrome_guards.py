"""Source-level guards for the ADR 0029 chrome, dock and dialog work."""
# ruff: noqa: S101

from __future__ import annotations

import re
from pathlib import Path

import oeapp

PACKAGE = Path(oeapp.__file__).parent
REPO = PACKAGE.parent
NEW_MODULES = [
    "search_scope",
    "section_navigator",
    "breadcrumb_bar",
    "search_field",
    "main_toolbar",
    "token_actions",
    "wrapped_line_edit",
]
SESSION_NAMES = (
    "get_runtime_session",
    "set_runtime_session",
    "clear_runtime_session",
    "SessionLocal",
    "app_context.session",
)
CHROME_SELECTORS = [
    "main_toolbar",
    "search_field",
    "scope_chip",
    "breadcrumb_segment",
    "dock_title",
    "section_heading",
    "details_edit",
    "open_project_dialog",
]
REMOVED_COMBO_NAMES = ("chapter_combo", "section_combo", "search_scope_combo")


def _source(name: str) -> str:
    return (PACKAGE / "ui" / f"{name}.py").read_text()


def test_new_modules_never_call_set_style_sheet() -> None:
    """ADR 0026 D3: chrome is styled by the stylesheet, not in code."""
    for name in NEW_MODULES:
        assert "setStyleSheet" not in _source(name), name


def test_new_modules_do_not_use_the_runtime_session() -> None:
    for name in NEW_MODULES:
        text = _source(name)
        for needle in SESSION_NAMES:
            assert needle not in text, (name, needle)


def test_no_combo_reads_remain() -> None:
    allowed = {Path(__file__).resolve(), REPO / "tests" / "test_search_field.py"}
    offenders: list[str] = []
    for root in (PACKAGE, REPO / "tests"):
        for path in root.rglob("*.py"):
            if path.resolve() in allowed:
                continue
            text = path.read_text()
            offenders.extend(
                f"{path}: {name}" for name in REMOVED_COMBO_NAMES if name in text
            )
    assert offenders == []


def test_chrome_qss_selectors_exist() -> None:
    qss = (PACKAGE / "themes" / "default.qss").read_text()
    for name in CHROME_SELECTORS:
        assert re.search(rf"#{name}\b", qss), name


def test_other_dialogs_have_no_local_chrome_overrides() -> None:
    """ADR 0029 D9: dialogs inherit the global stylesheet."""
    offenders = [
        str(path.relative_to(REPO))
        for path in (PACKAGE / "ui" / "dialogs").rglob("*.py")
        if "setStyleSheet" in path.read_text()
    ]
    assert offenders == []
