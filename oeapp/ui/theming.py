"""Single source of truth for resolving and applying application themes."""

from __future__ import annotations

import os
import tempfile
from dataclasses import dataclass, fields
from pathlib import Path
from string import Template
from typing import TYPE_CHECKING, Final, Literal

from PySide6.QtCore import QEvent, QObject, QStandardPaths, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPalette, QWindow
from PySide6.QtWidgets import QApplication, QWidget
from shiboken6 import isValid

from oeapp.utils import get_resource_path

if TYPE_CHECKING:
    from collections.abc import Mapping

    from PySide6.QtCore import QSettings

#: Name of a selectable concrete theme.
ThemeName = Literal["light", "dim", "dark"]

#: Highlight category kinds that have palette colors.
CategoryKind = Literal["pos", "case", "number"]

#: ``QSettings`` key holding the user's theme choice.
THEME_KEY: Final = "theme/name"

#: User-facing theme setting values.
SettingValue = Literal["system", "light", "dim", "dark"]

#: Legacy theme names from the old palette package, mapped to their setting value.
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
        ``"system"``, ``"light"``, ``"dim"`` or ``"dark"``; legacy names are mapped and
        anything unrecognized becomes ``"system"``.

    """
    value = stored.strip().lower()
    if value in _LEGACY_SETTINGS:
        return _LEGACY_SETTINGS[value]
    if value == "light":
        return "light"
    if value == "dim":
        return "dim"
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
        name: Theme name, ``"dark"``, ``"dim"`` or ``"light"``.
        window: Main window background hex.
        title_bar: Title bar background hex.
        toolbar: Toolbar background hex.
        card: Card surface hex.
        dialog: Dialog surface hex.
        input: Text input background hex.
        button: Button background hex.
        chip: Chip background hex.
        raised_segment: Background hex of a checked segment button.
        divider: Divider line hex.
        input_border: Input border hex.
        hover_border: Hover border hex.
        row_hover: Hover background hex of a list row.
        text_primary: Primary text hex.
        text_heading: Heading and title text hex.
        text_body: Body text hex.
        text_secondary: Secondary text hex.
        text_modern: Modern-English text hex.
        muted: Muted text hex.
        faint: Faint text hex.
        accent: Accent hex.
        on_accent: Text on accent hex.
        positive: Positive-state hex.
        danger: Danger-state hex.
        card_active_outline: Outline hex around a card being edited.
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
    #: Hex color for ``raised_segment``.
    raised_segment: str
    #: Hex color for ``divider``.
    divider: str
    #: Hex color for ``input_border``.
    input_border: str
    #: Hex color for ``hover_border``.
    hover_border: str
    #: Hex color for ``row_hover``.
    row_hover: str
    #: Hex color for ``text_primary``.
    text_primary: str
    #: Hex color for ``text_heading``.
    text_heading: str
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
    #: Hex color for ``card_active_outline``.
    card_active_outline: str
    #: Alpha (0-255) applied by :meth:`tint`.
    tint_alpha: int
    #: Map of kind -> stored annotation code -> hex color.
    categories: Mapping[str, Mapping[str, str]]

    @property
    def is_dark(self) -> bool:
        """
        Report whether this is a dark-family palette.

        Returns:
            ``True`` for the dark and dim palettes.

        """
        return self.name in {"dark", "dim"}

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
    raised_segment="#262b35",
    divider="#23272f",
    input_border="#2c313b",
    hover_border="#434b5a",
    row_hover="#21252d",
    text_primary="#f0ece2",
    text_heading="#f0ece2",
    text_body="#e7e4dc",
    text_secondary="#d6d2c8",
    text_modern="#c4c9d2",
    muted="#8a919d",
    faint="#6f7684",
    accent="#e0a458",
    on_accent="#1b1407",
    positive="#6cc4b8",
    danger="#e58a7e",
    card_active_outline="#867863",
    tint_alpha=0x70,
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
    raised_segment="#ece7dd",
    divider="#e3ded3",
    input_border="#d8d2c5",
    hover_border="#b9b1a2",
    row_hover="#f1ece3",
    text_primary="#24211c",
    text_heading="#24211c",
    text_body="#2a2722",
    text_secondary="#3b3832",
    text_modern="#4a4740",
    muted="#7d786e",
    faint="#9a958b",
    accent="#b06a22",
    on_accent="#ffffff",
    positive="#2f9488",
    danger="#c0453a",
    card_active_outline="#6b5237",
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

#: Scriptorium dim palette: warm charcoal, sharing dark's accents and hues.
DIM_PALETTE: Final[Palette] = Palette(
    name="dim",
    window="#2e2b27",
    title_bar="#24221f",
    toolbar="#292723",
    card="#34312c",
    dialog="#2e2b27",
    input="#26241f",
    button="#34312c",
    chip="#3d3933",
    raised_segment="#4a453e",
    divider="#3d3934",
    input_border="#4a453d",
    hover_border="#6b6458",
    row_hover="#3a3631",
    text_primary="#eee8dc",
    text_heading="#f4efe4",
    text_body="#e6e0d4",
    text_secondary="#d4cdbf",
    text_modern="#c9c2b4",
    muted="#a59d8f",
    faint="#8e8679",
    accent=DARK_PALETTE.accent,
    on_accent=DARK_PALETTE.on_accent,
    positive=DARK_PALETTE.positive,
    danger=DARK_PALETTE.danger,
    card_active_outline="#9a8b73",
    tint_alpha=0x5B,
    categories=DARK_PALETTE.categories,
)

#: Palettes keyed by theme name.
PALETTES: Final[Mapping[ThemeName, Palette]] = {
    "dark": DARK_PALETTE,
    "dim": DIM_PALETTE,
    "light": LIGHT_PALETTE,
}


#: sRGB channel value below which WCAG uses the linear segment.
_SRGB_LINEAR_CUTOFF: Final = 0.03928


def composite(over: QColor, tint: QColor) -> QColor:
    """
    Composite a translucent tint onto an opaque color (source-over).

    Args:
        over: Opaque backdrop color; its alpha is ignored.
        tint: Translucent source color.

    Returns:
        A new opaque color; neither argument is modified.

    """
    alpha = tint.alphaF()
    pairs = (
        (tint.red(), over.red()),
        (tint.green(), over.green()),
        (tint.blue(), over.blue()),
    )
    r, g, b = (round(t * alpha + o * (1.0 - alpha)) for t, o in pairs)
    return QColor(r, g, b)


def _relative_luminance(color: QColor) -> float:
    """
    Compute WCAG 2.x relative luminance.

    Args:
        color: Opaque color.

    Returns:
        Luminance in the range 0 to 1.

    """

    def linear(value: int) -> float:
        c = value / 255.0
        return c / 12.92 if c <= _SRGB_LINEAR_CUTOFF else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (linear(v) for v in (color.red(), color.green(), color.blue()))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_ratio(a: QColor, b: QColor) -> float:
    """
    Compute the WCAG 2.x contrast ratio between two opaque colors.

    Args:
        a: First color.
        b: Second color.

    Returns:
        Ratio from 1.0 to 21.0.

    """
    hi, lo = sorted((_relative_luminance(a), _relative_luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


class QPaletteBuilder:
    """Translate a :class:`Palette` into an application ``QPalette``."""

    def build(self, palette: Palette) -> QPalette:
        """
        Build the ``QPalette`` for a theme palette.

        Args:
            palette: Source semantic palette.

        Returns:
            A palette for ``QApplication.setPalette``.

        """
        qt = QPalette()
        role = QPalette.ColorRole
        roles = {
            role.Window: palette.window,
            role.WindowText: palette.text_body,
            role.Base: palette.input,
            role.AlternateBase: palette.toolbar,
            role.Text: palette.text_body,
            role.Button: palette.button,
            role.ButtonText: palette.text_body,
            role.Highlight: palette.accent,
            role.HighlightedText: palette.on_accent,
            role.ToolTipBase: palette.dialog,
            role.ToolTipText: palette.text_body,
            role.PlaceholderText: palette.faint,
        }
        for key, value in roles.items():
            qt.setColor(key, QColor(value))
        disabled = QPalette.ColorGroup.Disabled
        for key in (role.WindowText, role.Text, role.ButtonText):
            qt.setColor(disabled, key, QColor(palette.muted))
        self._derive_chrome(qt, palette)
        return qt

    def _derive_chrome(self, qt: QPalette, palette: Palette) -> None:
        """
        Derive bevel, frame and link roles so no system color survives.

        Args:
            qt: Palette to update in place.
            palette: Source semantic palette.

        """
        role = QPalette.ColorRole
        button = QColor(palette.button)
        qt.setColor(role.Light, button.lighter(150))
        qt.setColor(role.Midlight, button.lighter(125))
        qt.setColor(role.Mid, button.darker(130))
        qt.setColor(role.Dark, button.darker(160))
        qt.setColor(role.Shadow, button.darker(220))
        qt.setColor(role.Link, QColor(palette.accent))
        qt.setColor(role.LinkVisited, QColor(palette.accent).darker(120))
        qt.setColor(role.BrightText, QColor(palette.text_primary))
        accent_role = getattr(role, "Accent", None)
        if accent_role is not None:
            qt.setColor(accent_role, QColor(palette.accent))


#: SVG for a downward chevron; ``{color}`` is substituted.
_CHEVRON_DOWN: Final = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="12" height="12" '
    'viewBox="0 0 12 12"><path d="M2 4l4 4 4-4" fill="none" '
    'stroke="{color}" stroke-width="1.6" stroke-linecap="round" '
    'stroke-linejoin="round"/></svg>'
)

#: SVG for an upward chevron; ``{color}`` is substituted.
_CHEVRON_UP: Final = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="12" height="12" '
    'viewBox="0 0 12 12"><path d="M2 8l4-4 4 4" fill="none" '
    'stroke="{color}" stroke-width="1.6" stroke-linecap="round" '
    'stroke-linejoin="round"/></svg>'
)

#: SVG for a checked checkbox indicator.
_CHECK: Final = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" '
    'viewBox="0 0 14 14"><rect width="14" height="14" rx="3" fill="{fill}"/>'
    '<path d="M3.5 7.3l2.4 2.4 4.6-5" fill="none" stroke="{mark}" '
    'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>'
)


class ThemeAssets:
    """
    Generates per-theme arrow and indicator SVG files for QSS ``url()``.

    File names embed the palette name because Qt caches QSS images by file
    name; a shared name would show the previous theme's arrow after a switch.
    Files are written to a temporary sibling and moved into place, and a file
    whose content is already identical is left untouched.

    Args:
        directory: Directory that receives the SVG files; created on demand.

    """

    def __init__(self, directory: Path) -> None:
        """
        Remember the target directory.

        Args:
            directory: Directory that receives the SVG files.

        """
        #: Directory that receives the SVG files.
        self.directory: Path = directory

    def write(self, palette: Palette) -> dict[str, str]:
        """
        Write the SVG files for ``palette`` and return QSS-ready paths.

        Args:
            palette: Palette whose colors fill the images.

        Returns:
            Map of ``arrow_down``, ``check``, ``spin_up`` and ``spin_down`` to
            POSIX paths without quotes.

        Side Effects:
            Creates the directory and writes or repairs SVG files in it.

        """
        self.directory.mkdir(parents=True, exist_ok=True)
        name = palette.name
        arrow = _CHEVRON_DOWN.format(color=palette.muted)
        up = _CHEVRON_UP.format(color=palette.muted)
        check = _CHECK.format(fill=palette.accent, mark=palette.on_accent)
        files = {
            "arrow_down": (f"combo-arrow-{name}.svg", arrow),
            "check": (f"check-{name}.svg", check),
            "spin_up": (f"spin-up-{name}.svg", up),
            "spin_down": (f"spin-down-{name}.svg", arrow),
        }
        return {
            token: self._write_file(file_name, content)
            for token, (file_name, content) in files.items()
        }

    def _write_file(self, file_name: str, content: str) -> str:
        """
        Write one file atomically unless it already holds ``content``.

        Args:
            file_name: Name inside the target directory.
            content: Full SVG text.

        Returns:
            POSIX path of the file.

        Side Effects:
            Writes or replaces the file.

        """
        path = self.directory / file_name
        try:
            if path.read_text(encoding="utf-8") == content:
                return path.as_posix()
        except (OSError, UnicodeDecodeError):
            pass
        fd, tmp = tempfile.mkstemp(dir=self.directory, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(content)
            Path(tmp).replace(path)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise
        return path.as_posix()


class StyleSheetRenderer:
    """
    Fills the ``string.Template`` QSS file from a palette.

    Args:
        template: Path of the QSS template.
        assets: Writer of the themed SVG files referenced by ``url()``.

    """

    def __init__(self, template: Path, assets: ThemeAssets) -> None:
        """
        Remember the template and the asset writer.

        Args:
            template: Path of the QSS template.
            assets: Writer of the themed SVG files.

        """
        #: Path of the QSS template.
        self._template = template
        #: Writer of the themed SVG files.
        self._assets = assets

    def tokens(self, palette: Palette) -> dict[str, str]:
        """
        Return every token a template may reference for ``palette``.

        Args:
            palette: Palette to read.

        Returns:
            Scalar palette fields, asset paths and derived tokens, all as
            strings.

        Side Effects:
            Writes the themed SVG files.

        """
        result = {
            f.name: str(getattr(palette, f.name))
            for f in fields(palette)
            if isinstance(getattr(palette, f.name), (str, int))
        }
        result.update(self._assets.write(palette))
        result["accent_tint"] = self._rgba(palette.tint(QColor(palette.accent)))
        # Same tint alpha as the accent; the real rendered invalid input
        # keeps AA contrast with its text in both themes (see test_search).
        danger = palette.tint(QColor(palette.danger))
        result["danger_tint"] = self._rgba(danger)
        return result

    @staticmethod
    def _rgba(color: QColor) -> str:
        """
        Format a color as a QSS ``rgba(...)`` value.

        Args:
            color: Color to format.

        Returns:
            The ``rgba(r, g, b, a)`` string with 0-255 alpha.

        """
        return f"rgba({color.red()}, {color.green()}, {color.blue()}, {color.alpha()})"

    def render(self, palette: Palette) -> str:
        """
        Render the template for ``palette``.

        Args:
            palette: Palette to render.

        Returns:
            The finished stylesheet text.

        Raises:
            KeyError: If the template references an unknown token.

        """
        text = self._template.read_text(encoding="utf-8")
        return Template(text).substitute(self.tokens(palette))


#: Family name of the bundled Old English face (``assets/Junicode-Regular.ttf``).
OE_FAMILY: Final[str] = "Junicode"


#: Pixel size of a token's word in the details panel and the Annotate dialog.
OE_WORD_PIXEL_SIZE: Final[int] = 32


def oe_word_font() -> QFont:
    """
    Build the font a token's word is shown in: Old English face at 32 px.

    Returns:
        The font shared by the details panel's word and the Annotate
        dialog's token.

    """
    font = QFont(OE_FAMILY)
    font.setPixelSize(OE_WORD_PIXEL_SIZE)
    return font


def ui_font(point_size: int, *, bold: bool = False) -> QFont:
    """
    Build a font that names no family, so the application font (Inter) applies.

    Args:
        point_size: Size in points; the application font is point-sized, so
            the same unit keeps the former rendered size.

    Keyword Args:
        bold: Whether to embolden the font.

    Returns:
        A font with only size and weight set; the family is inherited.

    """
    font = QFont()
    font.setPointSize(point_size)
    font.setBold(bold)
    return font


def set_style_property(widget: QWidget, name: str, value: str | None) -> None:
    """
    Set a dynamic property and re-evaluate the widget's QSS rules.

    Args:
        widget: Widget to restyle.
        name: Dynamic property name (for example ``"variant"``).
        value: Property value; the string ``"true"`` for flags or ``None``
            to clear it.

    Side Effects:
        Sets the property, re-polishes the widget and schedules a repaint.

    """
    widget.setProperty(name, value)
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)
    widget.update()


class Theme(QObject):
    """
    Owns the application style, palette and color scheme.

    Args:
        parent: Optional QObject parent.

    Keyword Args:
        assets_dir: Directory that receives the themed SVG files.

    """

    #: Emitted with the new :class:`Palette` when the effective palette changes.
    changed = Signal(object)

    def __init__(
        self, parent: QObject | None = None, *, assets_dir: Path | None = None
    ) -> None:
        """
        Create the theme and hook scheme-change notifications.

        Args:
            parent: Optional QObject parent.

        Keyword Args:
            assets_dir: Directory that receives the themed SVG files.

        Side Effects:
            Connects ``colorSchemeChanged`` and installs an application
            event filter.

        """
        super().__init__(parent)
        #: Palette currently applied.
        self._palette: Palette = DARK_PALETTE
        #: Normalized setting last applied (``None`` before the first apply).
        self._setting: SettingValue | None = None
        #: Whether ``apply`` is running (suppresses scheme re-entrancy).
        self._applying = False
        #: Builder for ``QPalette`` instances.
        self._builder = QPaletteBuilder()
        #: Whether Fusion was installed by this theme.
        self._fusion_set = False
        #: Renderer of the application stylesheet.
        self._renderer = StyleSheetRenderer(
            get_resource_path("oeapp/themes/default.qss"),
            ThemeAssets(
                assets_dir or Path(tempfile.gettempdir()) / "aenglisc-toolkit-theme"
            ),
        )
        #: Application the filter is installed on.
        self._app = QApplication.instance()
        #: Whether a coalesced scheme re-apply is already queued.
        self._pending = False
        if isinstance(self._app, QApplication):
            self._app.styleHints().colorSchemeChanged.connect(self._on_scheme_changed)
            self._app.installEventFilter(self)

    def current(self) -> Palette:
        """
        Return the palette currently applied.

        Returns:
            The active :class:`Palette`.

        """
        return self._palette

    def system_scheme(self) -> Qt.ColorScheme:
        """
        Return the operating system color scheme (overridable seam).

        Returns:
            The scheme reported by Qt; ``Unknown`` is reported as is.

        """
        app = QApplication.instance()
        if not isinstance(app, QApplication):
            return Qt.ColorScheme.Unknown
        return app.styleHints().colorScheme()

    def _set_color_scheme(self, scheme: Qt.ColorScheme) -> None:
        """
        Ask Qt to use a color scheme (the only ``setColorScheme`` caller).

        Args:
            scheme: Requested scheme; ``Unknown`` follows the system.

        Side Effects:
            Changes the ``QStyleHints`` color scheme.

        """
        app = QApplication.instance()
        if isinstance(app, QApplication):
            app.styleHints().setColorScheme(scheme)

    def apply(self, stored: str) -> ThemeName:
        """
        Apply a stored theme setting to the running application.

        Args:
            stored: Raw stored setting value.

        Returns:
            ``"light"``, ``"dim"`` or ``"dark"``, the palette that was applied.

        Side Effects:
            Sets Fusion, the application palette and color scheme; emits
            :attr:`changed` when the setting or palette changed.

        """
        setting = normalize_theme_setting(stored)
        self._applying = True
        try:
            self._set_color_scheme(_SCHEMES[setting])
            name = self._effective(setting)
            palette = PALETTES[name]
            self._install_palette(palette)
        finally:
            self._applying = False
        unchanged = setting == self._setting and palette is self._palette
        self._setting = setting
        self._palette = palette
        if not unchanged:
            self.changed.emit(palette)
        return name

    @property
    def setting(self) -> SettingValue | None:
        """
        Return the normalized setting last applied.

        Returns:
            The setting, or ``None`` before the first apply.

        """
        return self._setting

    def _effective(self, setting: SettingValue) -> ThemeName:
        """
        Resolve a setting to a concrete palette name.

        Args:
            setting: Normalized setting.

        Returns:
            ``"light"``, ``"dim"`` or ``"dark"``; ``"system"`` never resolves to
            ``"dim"`` and an unknown system scheme is dark.

        """
        if setting == "light":
            return "light"
        if setting == "dim":
            return "dim"
        if setting == "dark":
            return "dark"
        if self.system_scheme() == Qt.ColorScheme.Light:
            return "light"
        return "dark"

    def _install_palette(self, palette: Palette) -> None:
        """
        Set Fusion (once), the application palette and the stylesheet.

        Args:
            palette: Palette to install.

        Side Effects:
            Changes the application style, palette and stylesheet.

        """
        app = QApplication.instance()
        if not isinstance(app, QApplication):
            return
        # With a stylesheet installed ``style().name()`` is empty (the
        # QStyleSheetStyle proxy), so only a non-empty foreign name counts.
        current = app.style().name().lower()
        if current != "fusion" and (current or not self._fusion_set):
            app.setStyle("Fusion")
        self._fusion_set = True
        app.setPalette(self._builder.build(palette))
        css = self._renderer.render(palette)
        if app.styleSheet() != css:
            app.setStyleSheet(css)

    def _on_scheme_changed(self, *_args: object) -> None:
        """
        React to an OS scheme change or ``ThemeChange`` event.

        Args:
            *_args: Ignored signal arguments.

        Side Effects:
            Re-applies the palette; for ``system`` also re-resolves and may
            emit :attr:`changed`.

        """
        if self._applying or self._setting is None:
            return
        if self._setting == "system":
            self.apply("system")
            return
        self._applying = True
        try:
            self._install_palette(self._palette)
        finally:
            self._applying = False

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        """
        Treat ``ThemeChange`` on a window or the application as a scheme change.

        Args:
            watched: Object the event was sent to.
            event: The event.

        Returns:
            Always ``False``; the event is never consumed.

        """
        if event.type() != QEvent.Type.ThemeChange:
            return False
        if (
            watched is self._app
            or isinstance(watched, QWindow)
            or (isinstance(watched, QWidget) and watched.isWindow())
        ) and not self._pending:
            self._pending = True
            QTimer.singleShot(0, self._flush_scheme_change)
        return False

    def _flush_scheme_change(self) -> None:
        """
        Run one scheme re-apply for a burst of ``ThemeChange`` events.

        Side Effects:
            Clears the pending flag and re-applies the palette.

        """
        self._pending = False
        self._on_scheme_changed()


#: Color scheme requested for each setting value.
_SCHEMES: Final[Mapping[SettingValue, Qt.ColorScheme]] = {
    "system": Qt.ColorScheme.Unknown,
    "light": Qt.ColorScheme.Light,
    "dim": Qt.ColorScheme.Dark,
    "dark": Qt.ColorScheme.Dark,
}

#: Lazily created application theme.
_THEME: Theme | None = None


def default_assets_dir() -> Path:
    """
    Return the per-user directory that receives the themed SVG files.

    Returns:
        ``<AENGLISC_TOOLKIT_CACHE_PATH>/theme`` when that variable is set,
        else ``<CacheLocation>/theme``; the shared temp directory only when
        the platform reports no cache location.

    """
    override = os.environ.get("AENGLISC_TOOLKIT_CACHE_PATH")
    if override:
        return Path(override) / "theme"
    cache = QStandardPaths.writableLocation(
        QStandardPaths.StandardLocation.CacheLocation
    )
    if cache:
        return Path(cache) / "theme"
    return Path(tempfile.gettempdir()) / "aenglisc-toolkit-theme"


def theme() -> Theme:
    """
    Return the application :class:`Theme`, creating it on first use.

    Returns:
        The singleton, parented to the ``QApplication``.

    """
    global _THEME  # noqa: PLW0603
    if _THEME is None or not isValid(_THEME):
        _THEME = Theme(QApplication.instance(), assets_dir=default_assets_dir())
    return _THEME


def apply_theme(stored: str) -> str:
    """
    Apply a stored theme setting to the running application.

    Args:
        stored: Raw stored setting value.

    Returns:
        ``"light"``, ``"dim"`` or ``"dark"``.

    """
    return theme().apply(stored)
