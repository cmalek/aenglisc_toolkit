# ruff: noqa: S101
"""Tests for the macOS Help Book page-copy step."""

import importlib.util
import re
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "build_macos_helpbook.py"
ASSETS = ROOT / "oeapp" / "help" / "assets"
COMMITTED_MACOS = (
    ROOT
    / "oeapp"
    / "help"
    / "macos"
    / "AengliscToolkit.help"
    / "Contents"
    / "Resources"
    / "en.lproj"
)


def _load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("build_macos_helpbook", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


#: A ``Ctrl`` shortcut, including punctuation keys such as ``Ctrl+[``,
#: ``Ctrl+Shift+]`` and ``Ctrl+,``; it ends at whitespace or markup.
CTRL_SHORTCUT = re.compile(r"Ctrl\+[^\s<]+")


@pytest.fixture
def built(tmp_path: Path) -> Path:
    """Copy the pages into a temporary locale directory and return it."""
    _load_script().copy_html_pages(ASSETS, tmp_path)
    return tmp_path


def test_every_asset_page_is_copied(built: Path) -> None:
    names = {p.name for p in ASSETS.glob("*.html")}
    assert names
    assert {p.name for p in built.glob("*.html")} == names


def test_keybindings_page_has_macos_shortcuts(built: Path) -> None:
    html = (built / "keybindings.html").read_text(encoding="utf-8")
    names = (
        "Command+C",
        "Command+V",
        "Command+S",
        "Command+E",
        "Command+Z",
        "Command+Shift+Z",
        "Command+F",
        "Command+Shift+D",
    )
    for name in names:
        assert f"<strong>{name}</strong>" in html, name
    assert "Ctrl+Y" not in html
    assert "<code>Command+Shift+Z</code>" in html


def test_no_ctrl_shortcut_remains(built: Path) -> None:
    """Qt's ``Ctrl`` is the Command key on macOS, so none may be left."""
    html = (built / "keybindings.html").read_text(encoding="utf-8")
    remaining = sorted(set(CTRL_SHORTCUT.findall(html)))
    assert not remaining, (
        f"Unrewritten Ctrl shortcuts on the macOS keybindings page: {remaining}. "
        "Add them to MACOS_KEYBINDING_REWRITES in scripts/build_macos_helpbook.py."
    )


@pytest.mark.parametrize(
    "text",
    [
        "<strong>Ctrl+[</strong>",
        "<strong>Ctrl+Shift+]</strong>",
        "<code>Ctrl+,</code>",
        "<strong>Ctrl+{</strong>",
        "press Ctrl+Z to undo",
    ],
)
def test_ctrl_pattern_finds_punctuation_shortcuts(text: str) -> None:
    assert CTRL_SHORTCUT.findall(text), text


def test_keybindings_page_matches_committed_macos_page(built: Path) -> None:
    committed = (COMMITTED_MACOS / "keybindings.html").read_bytes()
    assert (built / "keybindings.html").read_bytes() == committed


def test_other_pages_are_verbatim_copies(built: Path) -> None:
    for page in ASSETS.glob("*.html"):
        if page.name == "keybindings.html":
            continue
        assert (built / page.name).read_bytes() == page.read_bytes(), page.name


def test_drifted_keybindings_source_fails_loudly(tmp_path: Path) -> None:
    source = tmp_path / "src"
    source.mkdir()
    (source / "keybindings.html").write_text("<p>no shortcuts</p>", encoding="utf-8")
    with pytest.raises(ValueError, match="Expected exactly one"):
        _load_script().copy_html_pages(source, tmp_path / "out")
