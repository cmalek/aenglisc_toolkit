"""Contrast guard for the Dim theme (ADR 0039 D6)."""

from __future__ import annotations

import pytest
from oeapp.ui.theming import (
    DARK_PALETTE,
    DIM_PALETTE,
    LIGHT_PALETTE,
    composite,
    contrast_ratio,
)
from PySide6.QtGui import QColor

AA = 4.5
TEXT_ROLES = (
    "text_primary",
    "text_heading",
    "text_body",
    "text_secondary",
    "text_modern",
    "muted",
)
SURFACES = ("window", "card", "dialog", "input")
TINT_BACKDROPS = ("window", "card")
CATEGORY_CASES = [
    (kind, code) for kind, codes in DIM_PALETTE.categories.items() for code in codes
]


@pytest.mark.parametrize("surface", SURFACES)
@pytest.mark.parametrize("role", TEXT_ROLES)
def test_text_roles_meet_aa_on_surfaces(role: str, surface: str) -> None:
    """Every text role reaches WCAG AA on every Dim surface."""
    ratio = contrast_ratio(
        QColor(getattr(DIM_PALETTE, role)), QColor(getattr(DIM_PALETTE, surface))
    )
    assert ratio >= AA, f"{role} on {surface}: {ratio:.2f}"


@pytest.mark.parametrize("backdrop", TINT_BACKDROPS)
@pytest.mark.parametrize(("kind", "code"), CATEGORY_CASES)
def test_primary_text_over_every_tint_meets_aa(
    kind: str, code: str, backdrop: str
) -> None:
    """Primary text stays AA over each translucent category tint."""
    tint = DIM_PALETTE.tint(DIM_PALETTE.category_color(kind, code))  # type: ignore[arg-type]
    blended = composite(QColor(getattr(DIM_PALETTE, backdrop)), tint)
    ratio = contrast_ratio(QColor(DIM_PALETTE.text_primary), blended)
    assert ratio >= AA, f"{kind}/{code} on {backdrop}: {ratio:.2f}"


def test_faint_is_deliberately_exempt() -> None:
    """Faint text is below AA by design; changing that is a decision."""
    ratio = contrast_ratio(QColor(DIM_PALETTE.faint), QColor(DIM_PALETTE.card))
    assert ratio < AA, (
        f"faint now meets AA ({ratio:.2f}); ADR 0039 D6 exempts it deliberately"
    )


@pytest.mark.parametrize("surface", ["window", "card"])
def test_dim_lightness_sits_between_dark_and_light(surface: str) -> None:
    """Dim surfaces are lighter than Dark and darker than Light."""
    dark, dim, light = (
        QColor(getattr(p, surface)).lightnessF()
        for p in (DARK_PALETTE, DIM_PALETTE, LIGHT_PALETTE)
    )
    assert dark < dim < light, f"{surface}: {dark:.3f} {dim:.3f} {light:.3f}"
