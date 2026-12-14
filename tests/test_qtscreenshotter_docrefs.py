"""Tests for the qtscreenshotter documentation reference scanner."""

from __future__ import annotations

from typing import TYPE_CHECKING

from qtscreenshotter.docrefs import DocReferenceScanner

if TYPE_CHECKING:
    from pathlib import Path


def _write(root: Path, rel: str, text: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_rst_directives_found(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "doc/source/a.rst",
        ".. thumbnail:: /_static/screenshot-a.png\n"
        "\n.. image:: ../_static/screenshot-i.png\n"
        "   :width: 10\n"
        ".. figure:: /_static/screenshot-f.png\n",
    )
    assert DocReferenceScanner(tmp_path).scan() == {
        "screenshot-a.png": ("doc/source/a.rst",),
        "screenshot-i.png": ("doc/source/a.rst",),
        "screenshot-f.png": ("doc/source/a.rst",),
    }


def test_readme_markdown_image_found(tmp_path: Path) -> None:
    _write(tmp_path, "README.md", "![](doc/source/_static/screenshot-b.png)\n")
    assert DocReferenceScanner(tmp_path).scan() == {"screenshot-b.png": ("README.md",)}


def test_prose_and_shotlist_ignored(tmp_path: Path) -> None:
    _write(tmp_path, "doc/source/changelog.rst", "Retook ``screenshot-c.png``.\n")
    _write(
        tmp_path,
        "doc/screenshot_shotlist.md",
        "![](screenshot-d.png)\n",
    )
    assert DocReferenceScanner(tmp_path).scan() == {}


def test_multiple_pages_sorted(tmp_path: Path) -> None:
    _write(tmp_path, "doc/source/z.rst", ".. image:: /_static/screenshot-a.png\n")
    _write(tmp_path, "doc/source/sub/b.rst", ".. image:: /_static/screenshot-a.png\n")
    _write(tmp_path, "README.md", "![x](screenshot-a.png)\n")
    assert DocReferenceScanner(tmp_path).scan() == {
        "screenshot-a.png": (
            "README.md",
            "doc/source/sub/b.rst",
            "doc/source/z.rst",
        )
    }


def test_non_screenshot_images_ignored(tmp_path: Path) -> None:
    _write(tmp_path, "doc/source/a.rst", ".. image:: /_static/logo.png\n")
    assert DocReferenceScanner(tmp_path).scan() == {}
