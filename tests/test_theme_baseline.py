"""Baseline of what Dark and Light render, so later theme work cannot change them."""

import json
import os
from pathlib import Path

import pytest
from oeapp.ui.theming import (
    DARK_PALETTE,
    LIGHT_PALETTE,
    QPaletteBuilder,
    StyleSheetRenderer,
    ThemeAssets,
)
from oeapp.utils import get_resource_path
from PySide6.QtGui import QPalette

FIXTURES = Path(__file__).parent / "fixtures" / "theme_baseline"
PALETTES = {"dark": DARK_PALETTE, "light": LIGHT_PALETTE}
GROUPS = (
    QPalette.ColorGroup.Active,
    QPalette.ColorGroup.Inactive,
    QPalette.ColorGroup.Disabled,
)


def _roles() -> list[QPalette.ColorRole]:
    """Return every distinct settable color role."""
    seen: dict[int, QPalette.ColorRole] = {}
    for role in QPalette.ColorRole.__members__.values():
        if role in (QPalette.ColorRole.NoRole, QPalette.ColorRole.NColorRoles):
            continue
        seen.setdefault(int(role.value), role)
    return list(seen.values())


def render_baseline(name: str, assets_dir: Path) -> tuple[str, dict[str, str]]:
    """
    Render the stylesheet and QPalette dump for a built-in theme.

    Args:
        name: ``"dark"`` or ``"light"``.
        assets_dir: Directory the theme SVG assets are written to.

    Returns:
        Stylesheet text with the asset directory replaced by ``@ASSETS@``, and
        a ``{"<group>.<role>": "#rrggbbaa"}`` palette dump.

    """
    palette = PALETTES[name]
    renderer = StyleSheetRenderer(
        get_resource_path("oeapp/themes/default.qss"), ThemeAssets(assets_dir)
    )
    css = renderer.render(palette).replace(assets_dir.as_posix(), "@ASSETS@")
    qt = QPaletteBuilder().build(palette)
    dump = {
        f"{group.name}.{role.name}": qt.color(group, role).name(
            qt.color(group, role).NameFormat.HexArgb
        )
        for group in GROUPS
        for role in _roles()
    }
    return css, dump


def _regen(name: str, css: str, dump: dict[str, str]) -> None:
    """Write fixtures only when ``REGEN_THEME_BASELINE`` is set."""
    if os.environ.get("REGEN_THEME_BASELINE"):
        FIXTURES.mkdir(parents=True, exist_ok=True)
        (FIXTURES / f"{name}.qss").write_text(css, encoding="utf-8")
        (FIXTURES / f"{name}_qpalette.json").write_text(
            json.dumps(dump, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )


@pytest.mark.usefixtures("qapp")
@pytest.mark.parametrize("name", ["dark", "light"])
def test_dark_light_stylesheet_is_unchanged(name, tmp_path):
    css, dump = render_baseline(name, tmp_path)
    _regen(name, css, dump)
    assert css == (FIXTURES / f"{name}.qss").read_text(encoding="utf-8")


@pytest.mark.usefixtures("qapp")
@pytest.mark.parametrize("name", ["dark", "light"])
def test_dark_light_qpalette_is_unchanged(name, tmp_path):
    css, dump = render_baseline(name, tmp_path)
    _regen(name, css, dump)
    expected = json.loads(
        (FIXTURES / f"{name}_qpalette.json").read_text(encoding="utf-8")
    )
    assert dump == expected
