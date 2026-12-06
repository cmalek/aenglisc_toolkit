"""Single source of truth for resolving and applying application themes."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, Literal

import qt_themes
from PySide6.QtGui import QColor

if TYPE_CHECKING:
    from collections.abc import Mapping

    from PySide6.QtCore import QSettings

#: Name of a selectable concrete theme.
ThemeName = Literal["light", "dark"]

#: Highlight category kinds that have palette colors.
CategoryKind = Literal["pos", "case", "number"]

#: Map of user-facing setting values to ``qt_themes`` theme names.
THEMES: Final[dict[str, str]] = {
    "dark": "nord",
    "light": "modern_light",
}

#: Theme applied when the stored setting value is unrecognized.
DEFAULT_THEME: Final[str] = "nord"


def resolve_theme_name(stored: str) -> str:
    """
    Resolve a stored settings value to a ``qt_themes`` theme name.

    Accepts either a user-facing value (``"dark"``/``"light"``) or an
    already-resolved ``qt_themes`` name, so callers need not know which form
    was persisted.

    Args:
        stored: Value read from ``QSettings`` under ``theme/name``.

    Returns:
        A ``qt_themes`` theme name.

    """
    if stored in THEMES:
        return THEMES[stored]
    if stored in THEMES.values():
        return stored
    return DEFAULT_THEME


#: ``QSettings`` key holding the user's theme choice.
THEME_KEY: Final = "theme/name"

#: User-facing theme setting values.
SettingValue = Literal["system", "light", "dark"]

#: Legacy ``qt_themes`` names mapped to the setting value they meant.
_LEGACY_SETTINGS: Final[dict[str, SettingValue]] = {
    "nord": "dark",
    "modern_light": "light",
}


def normalize_theme_setting(stored: str) -> SettingValue:
    """
    Normalize a stored theme value to a valid setting value.

    Args:
        stored: Raw value read from ``QSettings``.

    Returns:
        ``"system"``, ``"light"`` or ``"dark"``; legacy names are mapped and
        anything unrecognized becomes ``"system"``.

    """
    value = stored.strip().lower()
    if value in _LEGACY_SETTINGS:
        return _LEGACY_SETTINGS[value]
    if value == "light":
        return "light"
    if value == "dark":
        return "dark"
    return "system"


def migrate_theme_setting(settings: QSettings) -> SettingValue:
    """
    Read the stored theme setting, rewriting legacy or invalid values.

    Args:
        settings: Settings store holding :data:`THEME_KEY`.

    Returns:
        The normalized setting value (``"system"`` when the key is absent).

    Side Effects:
        Rewrites :data:`THEME_KEY` when the stored value is not already
        normalized. Nothing is written when the key is absent.

    """
    stored = str(settings.value(THEME_KEY, "system"))
    value = normalize_theme_setting(stored)
    if settings.contains(THEME_KEY) and stored != value:
        settings.setValue(THEME_KEY, value)
    return value


@dataclass(frozen=True)
class Palette:
    """
    Immutable set of semantic colors for one concrete theme.

    Args:
        name: Theme name, ``"dark"`` or ``"light"``.
        window: Main window background hex.
        title_bar: Title bar background hex.
        toolbar: Toolbar background hex.
        card: Card surface hex.
        dialog: Dialog surface hex.
        input: Text input background hex.
        button: Button background hex.
        chip: Chip background hex.
        divider: Divider line hex.
        input_border: Input border hex.
        hover_border: Hover border hex.
        text_primary: Primary text hex.
        text_body: Body text hex.
        text_secondary: Secondary text hex.
        text_modern: Modern-English text hex.
        muted: Muted text hex.
        faint: Faint text hex.
        accent: Accent hex.
        on_accent: Text on accent hex.
        positive: Positive-state hex.
        danger: Danger-state hex.
        tint_alpha: Alpha (0-255) applied to highlight tints.
        categories: Map of kind to stored annotation code to hex color.

    """

    #: Theme name.
    name: str
    #: Hex color for ``window``.
    window: str
    #: Hex color for ``title_bar``.
    title_bar: str
    #: Hex color for ``toolbar``.
    toolbar: str
    #: Hex color for ``card``.
    card: str
    #: Hex color for ``dialog``.
    dialog: str
    #: Hex color for ``input``.
    input: str
    #: Hex color for ``button``.
    button: str
    #: Hex color for ``chip``.
    chip: str
    #: Hex color for ``divider``.
    divider: str
    #: Hex color for ``input_border``.
    input_border: str
    #: Hex color for ``hover_border``.
    hover_border: str
    #: Hex color for ``text_primary``.
    text_primary: str
    #: Hex color for ``text_body``.
    text_body: str
    #: Hex color for ``text_secondary``.
    text_secondary: str
    #: Hex color for ``text_modern``.
    text_modern: str
    #: Hex color for ``muted``.
    muted: str
    #: Hex color for ``faint``.
    faint: str
    #: Hex color for ``accent``.
    accent: str
    #: Hex color for ``on_accent``.
    on_accent: str
    #: Hex color for ``positive``.
    positive: str
    #: Hex color for ``danger``.
    danger: str
    #: Alpha (0-255) applied by :meth:`tint`.
    tint_alpha: int
    #: Map of kind -> stored annotation code -> hex color.
    categories: Mapping[str, Mapping[str, str]]

    @property
    def is_dark(self) -> bool:
        """
        Report whether this is the dark palette.

        Returns:
            ``True`` for the dark palette.

        """
        return self.name == "dark"

    def category_color(self, kind: CategoryKind, key: str) -> QColor:
        """
        Return the solid hue for an annotation category.

        Args:
            kind: Category kind (``"pos"``, ``"case"`` or ``"number"``).
            key: Stored annotation code within the kind.

        Returns:
            The solid category color.

        Raises:
            KeyError: If the kind or code is unknown.

        """
        return QColor(self.categories[kind][key])

    def tint(self, color: QColor) -> QColor:
        """
        Return ``color`` with this palette's tint alpha.

        Args:
            color: Source color; it is not modified.

        Returns:
            A copy with alpha set to ``tint_alpha``.

        """
        tinted = QColor(color)
        tinted.setAlpha(self.tint_alpha)
        return tinted


#: Scriptorium dark palette.
DARK_PALETTE: Final[Palette] = Palette(
    name="dark",
    window="#14161b",
    title_bar="#0f1115",
    toolbar="#171a20",
    card="#191c22",
    dialog="#1b1e25",
    input="#1d2128",
    button="#1a1d24",
    chip="#262b35",
    divider="#23272f",
    input_border="#2c313b",
    hover_border="#434b5a",
    text_primary="#f0ece2",
    text_body="#e7e4dc",
    text_secondary="#d6d2c8",
    text_modern="#c4c9d2",
    muted="#8a919d",
    faint="#6f7684",
    accent="#e0a458",
    on_accent="#1b1407",
    positive="#6cc4b8",
    danger="#e58a7e",
    tint_alpha=0x80,
    categories={
        "case": {
            "n": "#4ea8f0",
            "a": "#5ec46e",
            "g": "#e6cf3c",
            "d": "#f39a3c",
            "i": "#ef6f8e",
        },
        "number": {
            "s": "#4ea8f0",
            "d": "#5ec46e",
            "pl": "#ef6f8e",
            "p": "#ef6f8e",
        },
        "pos": {
            "N": "#4ea8f0",
            "A": "#5ec46e",
            "E": "#e6cf3c",
            "R": "#f39a3c",
            "V": "#ef6f8e",
            "D": "#b08cf0",
            "B": "#3fc6c6",
            "C": "#e05ad0",
            "I": "#ff8a7a",
            "L": "#a6d23c",
        },
    },
)

#: Scriptorium light palette.
LIGHT_PALETTE: Final[Palette] = Palette(
    name="light",
    window="#f6f3ec",
    title_bar="#e9e5dc",
    toolbar="#efebe3",
    card="#fffdf8",
    dialog="#fbf9f4",
    input="#ffffff",
    button="#ffffff",
    chip="#ece7dd",
    divider="#e3ded3",
    input_border="#d8d2c5",
    hover_border="#b9b1a2",
    text_primary="#24211c",
    text_body="#2a2722",
    text_secondary="#3b3832",
    text_modern="#4a4740",
    muted="#7d786e",
    faint="#9a958b",
    accent="#b06a22",
    on_accent="#ffffff",
    positive="#2f9488",
    danger="#c0453a",
    tint_alpha=0x4D,
    categories={
        "case": {
            "n": "#2f80c9",
            "a": "#3a9a4f",
            "g": "#c9a400",
            "d": "#e07b1f",
            "i": "#d64f73",
        },
        "number": {
            "s": "#2f80c9",
            "d": "#3a9a4f",
            "pl": "#d64f73",
            "p": "#d64f73",
        },
        "pos": {
            "N": "#2f80c9",
            "A": "#3a9a4f",
            "E": "#c9a400",
            "R": "#e07b1f",
            "V": "#d64f73",
            "D": "#8a63d6",
            "B": "#1f9d9d",
            "C": "#c43ab5",
            "I": "#e0604f",
            "L": "#7fa81c",
        },
    },
)

#: Palettes keyed by theme name.
PALETTES: Final[Mapping[ThemeName, Palette]] = {
    "dark": DARK_PALETTE,
    "light": LIGHT_PALETTE,
}


def apply_theme(stored: str) -> str:
    """
    Apply a theme to the running application.

    Safe to call after startup: ``qt_themes.set_theme`` sets the application
    palette, which Qt propagates to existing widgets.

    Args:
        stored: Value read from ``QSettings`` under ``theme/name``.

    Returns:
        The ``qt_themes`` theme name that was applied.

    """
    resolved = resolve_theme_name(stored)
    qt_themes.set_theme(resolved)
    return resolved
