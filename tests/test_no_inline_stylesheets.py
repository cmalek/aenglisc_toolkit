"""Guard rails: stylesheets and invalid palette roles stay out of Python code."""

import re
from pathlib import Path

OEAPP_ROOT = Path(__file__).resolve().parent.parent / "oeapp"
REPO_ROOT = OEAPP_ROOT.parent
THEME_MODULE = OEAPP_ROOT / "ui" / "theming.py"
SKIPPED_DIRS = {"__pycache__", ".mypy_cache"}
MIN_PY_FILES = 50
INVALID_PALETTE_ROLE = re.compile(r"palette\((text-muted|border|accent)\)")


def _python_sources() -> list[Path]:
    """
    Return every ``.py`` file under ``oeapp``, skipping cache directories.

    Returns:
        Sorted list of absolute paths to Python source files.

    """
    assert OEAPP_ROOT.is_dir(), f"oeapp root not found: {OEAPP_ROOT}"
    files = [
        path
        for path in OEAPP_ROOT.rglob("*.py")
        if not SKIPPED_DIRS.intersection(path.relative_to(OEAPP_ROOT).parts)
    ]
    assert len(files) > MIN_PY_FILES, f"suspiciously few sources: {len(files)}"
    return sorted(files)


def _matching_lines(path: Path, pattern: re.Pattern[str]) -> list[str]:
    """
    Return ``path:line`` locations (repo-relative) whose text matches ``pattern``.

    Args:
        path: Source file to scan.
        pattern: Compiled regular expression to search each line with.

    Returns:
        List of ``relative/path.py:lineno`` strings for matching lines.

    """
    rel = path.relative_to(REPO_ROOT).as_posix()
    lines = path.read_text(encoding="utf-8").splitlines()
    return [
        f"{rel}:{number}"
        for number, line in enumerate(lines, 1)
        if pattern.search(line)
    ]


def test_set_style_sheet_only_in_theming() -> None:
    """Only ``oeapp/ui/theming.py`` may call ``setStyleSheet(``."""
    pattern = re.compile(re.escape("setStyleSheet("))
    sources = _python_sources()
    assert THEME_MODULE in sources
    assert _matching_lines(THEME_MODULE, pattern), "matcher failed to find theming.py"
    offenders = [
        hit
        for path in sources
        if path != THEME_MODULE
        for hit in _matching_lines(path, pattern)
    ]
    assert offenders == []


def test_no_invalid_palette_roles_in_python() -> None:
    """No Python source references the retired palette roles."""
    offenders = [
        hit
        for path in _python_sources()
        for hit in _matching_lines(path, INVALID_PALETTE_ROLE)
    ]
    assert offenders == []
