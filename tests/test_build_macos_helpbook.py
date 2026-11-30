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
    for name in ("Command+Z", "Command+Shift+Z", "Command+F", "Command+Shift+D"):
        assert f"<strong>{name}</strong>" in html, name
    assert "Ctrl+Y" not in html
    assert "<code>Command+Shift+Z</code>" in html


#: ``Ctrl`` shortcuts that stay as ``Ctrl`` on macOS (the Mac-native menu
#: shortcuts are rewritten to Command by MACOS_KEYBINDING_REWRITES). A new
#: ``Ctrl+`` row in keybindings.md must either be added to that table or, if it
#: really is Ctrl on macOS too, to this allowlist.
CTRL_ALLOWLIST = frozenset({"Ctrl+C", "Ctrl+E", "Ctrl+S", "Ctrl+V"})


def test_every_remaining_ctrl_shortcut_is_allowlisted(built: Path) -> None:
    html = (built / "keybindings.html").read_text(encoding="utf-8")
    remaining = set(re.findall(r"Ctrl\+\w+(?:\+\w+)*", html))
    unlisted = sorted(remaining - CTRL_ALLOWLIST)
    assert not unlisted, (
        f"Unrewritten Ctrl shortcuts on the macOS keybindings page: {unlisted}. "
        "Add them to MACOS_KEYBINDING_REWRITES in scripts/build_macos_helpbook.py, "
        "or to CTRL_ALLOWLIST if they really are Ctrl on macOS."
    )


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
