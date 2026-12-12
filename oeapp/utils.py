"""Utility functions for Ænglisc Toolkit."""

import os
import re
import sys
import unicodedata
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, cast
from urllib.parse import quote

from PySide6.QtCore import QStandardPaths, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

if TYPE_CHECKING:
    from PySide6.QtWidgets import QLayout, QLayoutItem


#: Directory name used under the platform's generic data location.
APP_DATA_DIRNAME = "Ænglisc Toolkit"


def get_app_data_path() -> Path:
    """
    Get the base path for application data.

    - If AENGLISC_TOOLKIT_DATA_PATH environment variable is set, use that.
    - Otherwise ``QStandardPaths.GenericDataLocation`` / ``Ænglisc Toolkit``:
      ``~/Library/Application Support`` on macOS, ``%LOCALAPPDATA%`` on
      Windows, ``~/.local/share`` (or ``XDG_DATA_HOME``) on Linux. The
      generic location is used so the organization name is not added.
      See ADR 0016.

    Returns:
        Path to the application data directory

    """
    env_path = os.environ.get("AENGLISC_TOOLKIT_DATA_PATH")
    if env_path:
        return Path(env_path)
    base = QStandardPaths.writableLocation(
        QStandardPaths.StandardLocation.GenericDataLocation
    )
    return Path(base) / APP_DATA_DIRNAME


def migrate_legacy_data_path() -> None:
    """
    Move the pre-ADR-0016 Linux data directory to the XDG data location.

    Run before logging or the database create the new directory. Does
    nothing off Linux, with ``AENGLISC_TOOLKIT_DATA_PATH`` set, when the
    legacy directory is missing, or when the new directory exists.

    Side Effects:
        Renames ``~/.config/Ænglisc Toolkit`` to the new data path. On
        ``OSError`` the error goes to stderr and nothing is moved.
    """
    if sys.platform != "linux" or os.environ.get("AENGLISC_TOOLKIT_DATA_PATH"):
        return
    legacy = Path.home() / ".config" / APP_DATA_DIRNAME
    new = get_app_data_path()
    if not legacy.is_dir() or new.exists():
        return
    try:
        new.parent.mkdir(parents=True, exist_ok=True)
        os.replace(legacy, new)  # noqa: PTH105
    except OSError as exc:
        print(  # noqa: T201
            f"Could not move {legacy} to {new}: {exc}", file=sys.stderr
        )


def get_resource_path(relative_path: str) -> Path:
    """
    Get resource path for bundled application or development.

    Args:
        relative_path: Relative path from project root

    Returns:
        Path to resource file

    """
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        # Running in PyInstaller bundle
        base_path = Path(sys._MEIPASS)
    else:
        # Running in development
        base_path = Path(__file__).parent.parent
    return base_path / relative_path


def to_utc_iso(dt: datetime | None) -> str | None:
    """
    Convert datetime to UTC ISO format string.

    Args:
        dt: Datetime object to convert, or None

    Returns:
        ISO format string with UTC timezone, or None

    """
    if dt is None:
        return None
    # If datetime is naive, assume it's already UTC (database stores UTC)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    # Convert to UTC if not already
    dt_utc = dt.astimezone(UTC)
    return dt_utc.isoformat()


def from_utc_iso(iso_str: str | None) -> datetime | None:
    """
    Parse UTC ISO format string to datetime.

    Args:
        iso_str: ISO format string, or None

    Returns:
        Naive datetime object (UTC), or None

    """
    if iso_str is None:
        return None
    dt = datetime.fromisoformat(iso_str)
    # Ensure it's in UTC
    dt = dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)
    # Return naive datetime (SQLite doesn't handle timezone-aware datetimes well)
    return dt.replace(tzinfo=None)


def get_logo_pixmap(size: int = 75) -> QPixmap | None:
    """
    Get the application logo as a QPixmap at the specified size.

    Args:
        size: Size of the pixmap in pixels (default: 75)

    Returns:
        QPixmap of the logo at the specified size, or None if logo not found

    """
    logo_path = get_resource_path("assets/logo.png")
    if not logo_path.exists():
        return None
    pixmap = QPixmap(str(logo_path))
    if pixmap.isNull():
        return None
    # Scale to specified size while maintaining aspect ratio
    return pixmap.scaled(
        size,
        size,
        Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )


def render_svg(svg_data: str, size: int = 16) -> QIcon:
    """
    Render SVG data to a QPixmap at the specified size.

    Args:
        svg_data: SVG data to render
        size: Size of the pixmap in pixels (default: 16)

    Returns:
        QPixmap of the rendered SVG, or None if SVG data is invalid

    """
    renderer = QSvgRenderer()
    renderer.load(svg_data.encode("utf-8"))

    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pixmap)
    renderer.render(painter)
    painter.end()

    return QIcon(pixmap)


def open_bosworth_toller(root_value: str) -> None:
    """
    Open the Bosworth-Toller dictionary search page for the given root value.

    Args:
        root_value: The root value to search for

    """
    # Remove hyphens, en-dashes, and em-dashes
    cleaned_root = re.sub(r"[-–—]", "", root_value)  # noqa: RUF001

    # URL-encode the cleaned root value
    encoded_root = quote(cleaned_root)

    # Construct URL
    url = QUrl(f"https://bosworthtoller.com/search?q={encoded_root}")

    # Open in default browser
    QDesktopServices.openUrl(url)


def clear_layout(layout: "QLayout") -> None:
    """
    Clear a layout of all widgets.  This is a recursive function that clears all
    widgets and child layouts that can contain widgets.

    Args:
        layout: Layout to clear

    """
    while layout.count():
        item = cast("QLayoutItem", layout.takeAt(0))

        widget = item.widget()
        if widget is not None:
            widget.hide()
            widget.deleteLater()
            continue

        child_layout = item.layout()
        if child_layout is not None:
            clear_layout(child_layout)
            child_layout.deleteLater()


#: Combining macron. Partially normalized spellings keep this mark.
_COMBINING_MACRON = "\u0304"


def _old_english_comparison_key(text: str, *, keep_macrons: bool) -> str:
    """
    Build a lowercase Old English comparison key.

    Args:
        text: Source spelling.

    Keyword Args:
        keep_macrons: When true, length marks stay in the key.

    Returns:
        Comparison key.

    """
    lowered = text.strip().lower().replace("ð", "þ")
    decomposed = unicodedata.normalize("NFD", lowered)
    without_marks = "".join(
        ch
        for ch in decomposed
        if unicodedata.category(ch) != "Mn"
        or (keep_macrons and ch == _COMBINING_MACRON)
    )
    stripped_internal_hyphen = re.sub(
        r"(?<=\S)[-\u2013\u2014](?=\S)",
        "",
        without_marks,
    )
    return unicodedata.normalize("NFC", stripped_internal_hyphen)


def normalize_old_english(text: str | None) -> str | None:
    """
    Normalize Old English token/root text for stable grouping/search.

    Rules:
        - Lowercase
        - Remove combining-mark diacritics
        - Remove internal hyphen/dash characters
        - Replace eth with thorn
        - Preserve OE letters like ``æ`` and ``þ``

    Args:
        text: The source text.

    Returns:
        Normalized text, or ``None`` when input is ``None``.

    """
    if text is None:
        return None
    return _old_english_comparison_key(text, keep_macrons=False)


def fold_for_search(text: str | None) -> str:
    """
    Fold text so plain letters match Old English ones.

    Args:
        text: Text to fold.

    Returns:
        Lowercase text without diacritics, with ``æ`` as ``ae`` and ``þ`` as ``th``.

    """
    folded = normalize_old_english(text) or ""
    return folded.replace("æ", "ae").replace("þ", "th")


def partially_normalize_old_english(text: str | None) -> str | None:
    """
    Build a partially normalized Old English spelling.

    This is a normalized form that keeps length marks. It lowercases, folds
    eth to thorn, removes hyphens, and removes diacritics other than macrons.

    Args:
        text: The source text.

    Returns:
        Partially normalized spelling, or ``None`` when input is ``None``.

    """
    if text is None:
        return None
    return _old_english_comparison_key(text, keep_macrons=True)
