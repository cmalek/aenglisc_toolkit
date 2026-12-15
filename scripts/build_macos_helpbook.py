#!/usr/bin/env python3
"""Build Apple Help Book assets from rendered help HTML pages."""

from __future__ import annotations

import argparse
import plistlib
import shutil
import subprocess
from pathlib import Path

from oeapp.help.topics import DEFAULT_HTML_PAGE

#: Project root path.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
#: Source directory containing rendered HTML help pages.
HTML_SOURCE_DIR = PROJECT_ROOT / "oeapp" / "help" / "assets"
#: Output root for generated macOS Help Book assets.
HELPBOOK_OUTPUT_ROOT = PROJECT_ROOT / "oeapp" / "help" / "macos"
#: Help Book folder name copied into the app bundle resources.
HELPBOOK_FOLDER_NAME = "AengliscToolkit.help"
#: Final generated Help Book path.
HELPBOOK_DIR = HELPBOOK_OUTPUT_ROOT / HELPBOOK_FOLDER_NAME
#: Path to Help Book ``Contents`` directory.
HELPBOOK_CONTENTS_DIR = HELPBOOK_DIR / "Contents"
#: Path to localized resource directory containing HTML files.
HELPBOOK_LOCALE_DIR = HELPBOOK_CONTENTS_DIR / "Resources" / "en.lproj"
#: Path to generated Apple Help search index.
HELPBOOK_INDEX_PATH = HELPBOOK_LOCALE_DIR / "search.helpindex"
#: Help Book bundle identifier.
HELPBOOK_BUNDLE_ID = "org.placodermi.aenglisc-toolkit.help"
#: Visible Apple Help Book title.
HELPBOOK_TITLE = "Ænglisc Toolkit Help"
#: Page whose shortcut names are rewritten for macOS while it is copied.
KEYBINDINGS_PAGE = "keybindings.html"
#: Exact ``(source, macOS)`` rewrites applied to ``keybindings.html``.
#:
#: Qt reads ``Ctrl`` in a key sequence as the Command key on macOS (and
#: ``Meta`` as the Control key), so every ``Ctrl+`` shortcut in the app is a
#: ``Command+`` shortcut there. The rewrites are listed one by one, not done as
#: a blanket text swap, because Redo also has no ``Ctrl+Y`` form on macOS and
#: the Copy and Paste rows already name both platforms.
#: ``tests/test_edit_menu.py`` freezes the result. Each source string must
#: occur exactly once, so a change to ``keybindings.md`` fails the build
#: instead of silently shipping the wrong key names.
MACOS_KEYBINDING_REWRITES: tuple[tuple[str, str], ...] = (
    (
        "<strong>Cmd+C</strong> / <strong>Ctrl+C</strong>",
        "<strong>Command+C</strong>",
    ),
    (
        "<strong>Cmd+C</strong> (<strong>Ctrl+C</strong> on Windows and Linux)",
        "<strong>Command+C</strong>",
    ),
    (
        "<strong>Cmd+V</strong> / <strong>Ctrl+V</strong>",
        "<strong>Command+V</strong>",
    ),
    (
        "<strong>Ctrl+Shift+D</strong>",
        "<strong>Command+Shift+D</strong>",
    ),
    (
        "<strong>Ctrl+S</strong>",
        "<strong>Command+S</strong>",
    ),
    (
        "<strong>Cmd+E</strong> / <strong>Ctrl+E</strong>",
        "<strong>Command+E</strong>",
    ),
    (
        "<strong>Cmd+Enter</strong> / <strong>Ctrl+Enter</strong>",
        "<strong>Command+Enter</strong>",
    ),
    (
        "<strong>Cmd+Shift+N</strong> / <strong>Ctrl+Shift+N</strong>",
        "<strong>Command+Shift+N</strong>",
    ),
    (
        "<strong>Cmd+Shift+A</strong> / <strong>Ctrl+Shift+A</strong>",
        "<strong>Command+Shift+A</strong>",
    ),
    (
        "<strong>Cmd+Option+A</strong> / <strong>Ctrl+Alt+A</strong>",
        "<strong>Command+Option+A</strong>",
    ),
    (
        "<strong>Cmd+Shift+M</strong> / <strong>Ctrl+Shift+M</strong>",
        "<strong>Command+Shift+M</strong>",
    ),
    (
        "<strong>Cmd+T</strong> / <strong>Ctrl+T</strong>",
        "<strong>Command+T</strong>",
    ),
    (
        "<strong>Cmd+Shift+P</strong> / <strong>Ctrl+Shift+P</strong>",
        "<strong>Command+Shift+P</strong>",
    ),
    (
        "<strong>Ctrl+Shift+E</strong>",
        "<strong>Command+Shift+E</strong>",
    ),
    (
        "<strong>Cmd+[</strong> / <strong>Ctrl+[</strong>",
        "<strong>Command+[</strong>",
    ),
    (
        "<strong>Cmd+Shift+[</strong> / <strong>Ctrl+Shift+[</strong>",
        "<strong>Command+Shift+[</strong>",
    ),
    (
        "<strong>Cmd+]</strong> / <strong>Ctrl+]</strong>",
        "<strong>Command+]</strong>",
    ),
    (
        "<strong>Cmd+Shift+]</strong> / <strong>Ctrl+Shift+]</strong>",
        "<strong>Command+Shift+]</strong>",
    ),
    (
        "<strong>Ctrl+Z</strong> or <strong>Alt+Backspace</strong>",
        "<strong>Command+Z</strong> or <strong>Alt+Backspace</strong>",
    ),
    (
        (
            "<strong>Ctrl+Y</strong> or <strong>Ctrl+Shift+Z</strong> or "
            "<strong>Alt+Shift+Backspace</strong>"
        ),
        "<strong>Command+Shift+Z</strong> or <strong>Alt+Shift+Backspace</strong>",
    ),
    (
        "<strong>Ctrl+F</strong>",
        "<strong>Command+F</strong>",
    ),
    (
        (
            "undoable with <code>Ctrl+Z</code> or <code>Alt+Backspace</code> "
            "(and redo with <code>Ctrl+Y</code>, <code>Ctrl+Shift+Z</code>, or "
            "<code>Alt+Shift+Backspace</code>)"
        ),
        (
            "undoable with <code>Command+Z</code> or <code>Alt+Backspace</code> "
            "(and redo with <code>Command+Shift+Z</code> or "
            "<code>Alt+Shift+Backspace</code>)"
        ),
    ),
)


def parse_args() -> argparse.Namespace:
    """
    Parse command-line arguments.

    Returns:
        Parsed namespace with runtime options.

    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--skip-index",
        action="store_true",
        help="Skip hiutil indexing even when the tool is available.",
    )
    return parser.parse_args()


def main() -> None:
    """
    Build the macOS Help Book folder and optional ``hiutil`` search index.

    Returns:
        None

    """
    args = parse_args()
    _validate_source_html()
    _prepare_output_directory()
    copy_html_pages()
    _write_helpbook_info_plist()
    _build_help_index(skip_index=args.skip_index)
    print(f"macOS Help Book ready at: {HELPBOOK_DIR}")  # noqa: T201


def _validate_source_html() -> None:
    """
    Ensure generated help HTML exists before creating Help Book assets.

    Returns:
        None

    Raises:
        FileNotFoundError: If no rendered help HTML pages are present.

    """
    html_pages = list(HTML_SOURCE_DIR.glob("*.html"))
    if html_pages:
        return
    msg = (
        f"No rendered help HTML found under {HTML_SOURCE_DIR}. "
        "Run `python scripts/build_help.py` first."
    )
    raise FileNotFoundError(msg)


def _prepare_output_directory() -> None:
    """
    Recreate the Help Book output directory.

    Returns:
        None

    """
    if HELPBOOK_DIR.exists():
        shutil.rmtree(HELPBOOK_DIR)
    HELPBOOK_LOCALE_DIR.mkdir(parents=True, exist_ok=True)


def copy_html_pages(
    source_dir: Path = HTML_SOURCE_DIR,
    locale_dir: Path = HELPBOOK_LOCALE_DIR,
) -> None:
    """
    Copy rendered HTML pages into the Help Book locale directory.

    Every page is copied verbatim except ``keybindings.html``, which gets the
    macOS shortcut names from ``MACOS_KEYBINDING_REWRITES``.

    Side Effects:
        Creates ``locale_dir`` if needed and writes one file per page into it.

    Args:
        source_dir: Directory holding the rendered HTML pages.
        locale_dir: Directory the pages are written to.

    """
    locale_dir.mkdir(parents=True, exist_ok=True)
    for html_path in source_dir.glob("*.html"):
        target = locale_dir / html_path.name
        if html_path.name == KEYBINDINGS_PAGE:
            html = html_path.read_text(encoding="utf-8")
            target.write_text(_macos_keybindings_html(html), encoding="utf-8")
        else:
            shutil.copy2(html_path, target)


def _macos_keybindings_html(html: str) -> str:
    """
    Rewrite the keybindings page to use macOS shortcut names.

    Args:
        html: Rendered ``keybindings.html`` content.

    Returns:
        The page with every entry of ``MACOS_KEYBINDING_REWRITES`` applied.

    Raises:
        ValueError: If a rewrite source does not occur exactly once.

    """
    for source, replacement in MACOS_KEYBINDING_REWRITES:
        count = html.count(source)
        if count != 1:
            msg = (
                f"Expected exactly one occurrence of {source!r} in "
                f"{KEYBINDINGS_PAGE} (Ctrl shortcut rewrite for macOS), "
                f"found {count}. Update MACOS_KEYBINDING_REWRITES."
            )
            raise ValueError(msg)
        html = html.replace(source, replacement)
    return html


def _write_helpbook_info_plist() -> None:
    """
    Write Help Book metadata plist consumed by Help Viewer.

    Returns:
        None

    """
    info_plist = {
        "CFBundleDevelopmentRegion": "en",
        "CFBundleIdentifier": HELPBOOK_BUNDLE_ID,
        "CFBundleInfoDictionaryVersion": "6.0",
        "CFBundlePackageType": "BNDL",
        "CFBundleShortVersionString": "1.0",
        "CFBundleSignature": "hbwr",
        "CFBundleVersion": "1.0",
        "HPDBookAccessPath": f"en.lproj/{DEFAULT_HTML_PAGE}",
        "HPDBookIndexPath": "en.lproj/search.helpindex",
        "HPDBookTitle": HELPBOOK_TITLE,
        "HPDBookType": "3",
    }
    output_path = HELPBOOK_CONTENTS_DIR / "Info.plist"
    with output_path.open("wb") as plist_file:
        plistlib.dump(info_plist, plist_file)


def _build_help_index(*, skip_index: bool) -> None:
    """
    Build ``search.helpindex`` using ``hiutil`` when available.

    Args:
        skip_index: Whether indexing is explicitly disabled.

    Returns:
        None

    """
    if skip_index:
        return

    hiutil_path = shutil.which("hiutil")
    if hiutil_path is None:
        print("Warning: hiutil not found; skipping Apple Help index build.")  # noqa: T201
        return

    subprocess.run(
        [
            hiutil_path,
            "-Caf",
            str(HELPBOOK_INDEX_PATH),
            str(HELPBOOK_LOCALE_DIR),
        ],
        check=True,
    )


if __name__ == "__main__":
    main()
