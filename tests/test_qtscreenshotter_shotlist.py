"""Tests for the qtscreenshotter Shot List model and loader."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from qtscreenshotter.shotlist import Locator, ShotList, ShotListError

if TYPE_CHECKING:
    from pathlib import Path

SPLIT = 0.5
TALLER = 11


def _load(tmp_path: Path, body: str) -> ShotList:
    path = tmp_path / "screenshots.toml"
    path.write_text(body, encoding="utf-8")
    return ShotList.load(path)


def test_loads_defaults(tmp_path: Path) -> None:
    sl = _load(
        tmp_path,
        '[[shot]]\nid = "a"\nfile = "a.png"\nwidth = 100\nheight = 50\n',
    )
    shot = sl.get("a")
    assert shot.kind == "window"
    assert shot.theme == "light"
    assert shot.size_tolerance == 0
    assert shot.needs_review is False
    assert shot.scene is None
    assert shot.locator is None
    assert shot.inputs == ()
    assert dict(shot.text) == {}
    assert sl.by_file("a.png") is shot
    assert sl.by_file("nope.png") is None
    assert sl.shots == (shot,)


def test_locator_and_text_parsed(tmp_path: Path) -> None:
    sl = _load(
        tmp_path,
        '[[shot]]\nid = "a"\nfile = "a.png"\nwidth = 1\nheight = 1\n'
        'scene = "s"\nproject = "p"\n'
        'locator = {chapter=1, section=1, sentence=2, expect="Hwæt"}\n'
        'text = {name = "x"}\n',
    )
    shot = sl.get("a")
    assert shot.locator == Locator(1, 1, 2, "Hwæt")
    assert shot.text["name"] == "x"
    assert shot.project == "p"


def test_window_requires_width_and_height(tmp_path: Path) -> None:
    with pytest.raises(ShotListError, match=r"'a'.*width"):
        _load(tmp_path, '[[shot]]\nid = "a"\nfile = "a.png"\nheight = 5\n')
    with pytest.raises(ShotListError, match=r"'a'.*height"):
        _load(tmp_path, '[[shot]]\nid = "a"\nfile = "a.png"\nwidth = 5\n')


def test_window_without_scene_loads(tmp_path: Path) -> None:
    sl = _load(tmp_path, '[[shot]]\nid = "a"\nfile = "a.png"\nwidth = 5\nheight = 5\n')
    assert sl.get("a").scene is None


_BASE = (
    '[[shot]]\nid = "l"\nfile = "l.png"\nwidth = 10\nheight = 10\n'
    '[[shot]]\nid = "d"\nfile = "d.png"\nwidth = 10\nheight = 10\n'
    'theme = "dark"\n'
)


def test_composite_requires_inputs_size_and_forbids_scene(
    tmp_path: Path,
) -> None:
    ok = _BASE + (
        '[[shot]]\nid = "c"\nfile = "c.png"\nkind = "composite"\n'
        'width = 20\nheight = 10\ninputs = ["l", "d"]\nsplit = 0.5\n'
    )
    shot = _load(tmp_path, ok).get("c")
    assert shot.inputs == ("l", "d")
    assert shot.split == SPLIT
    head = '[[shot]]\nid = "c"\nfile = "c.png"\nkind = "composite"\n'
    with pytest.raises(ShotListError, match=r"'c'.*inputs"):
        _load(tmp_path, _BASE + head + "width = 20\nheight = 10\n")
    with pytest.raises(ShotListError, match=r"'c'.*width"):
        _load(tmp_path, _BASE + head + 'height = 10\ninputs = ["l"]\n')
    with pytest.raises(ShotListError, match=r"'c'.*scene"):
        _load(
            tmp_path,
            _BASE + head + 'width = 2\nheight = 1\ninputs = ["l"]\nscene = "s"\n',
        )


def test_split_only_on_two_input_composite(tmp_path: Path) -> None:
    head = '[[shot]]\nid = "c"\nfile = "c.png"\nkind = "composite"\n'
    with pytest.raises(ShotListError, match=r"'c'.*split"):
        _load(
            tmp_path,
            _BASE + head + 'width = 2\nheight = 1\ninputs = ["l"]\nsplit = 0.5\n',
        )
    with pytest.raises(ShotListError, match=r"'l'.*split"):
        _load(
            tmp_path,
            '[[shot]]\nid = "l"\nfile = "l.png"\nwidth = 1\nheight = 1\nsplit = 0.5\n',
        )
    with pytest.raises(ShotListError, match=r"'c'.*split"):
        _load(
            tmp_path,
            _BASE + head + 'width = 2\nheight = 1\ninputs = ["l", "d"]\nsplit = 1.5\n',
        )


def test_manual_needs_only_id_and_file(tmp_path: Path) -> None:
    shot = _load(tmp_path, '[[shot]]\nid = "m"\nfile = "m.png"\nkind = "manual"\n').get(
        "m"
    )
    assert shot.width is None
    assert shot.height is None


def test_duplicate_id_rejected(tmp_path: Path) -> None:
    body = '[[shot]]\nid = "a"\nfile = "a.png"\nkind = "manual"\n'
    with pytest.raises(ShotListError, match=r"duplicate.*'a'"):
        _load(tmp_path, body + body.replace("a.png", "b.png"))


def test_duplicate_file_rejected(tmp_path: Path) -> None:
    body = '[[shot]]\nid = "a"\nfile = "a.png"\nkind = "manual"\n'
    with pytest.raises(ShotListError, match=r"duplicate.*a\.png"):
        _load(tmp_path, body + body.replace('"a"', '"b"'))


def test_composite_input_must_exist(tmp_path: Path) -> None:
    with pytest.raises(ShotListError, match=r"'c'.*inputs.*'ghost'"):
        _load(
            tmp_path,
            '[[shot]]\nid = "c"\nfile = "c.png"\nkind = "composite"\n'
            'width = 2\nheight = 1\ninputs = ["ghost"]\n',
        )


def test_unknown_key_rejected(tmp_path: Path) -> None:
    with pytest.raises(ShotListError, match=r"'a'.*widht"):
        _load(
            tmp_path,
            '[[shot]]\nid = "a"\nfile = "a.png"\nwidht = 1\nkind = "manual"\n',
        )
    with pytest.raises(ShotListError, match=r"'a'.*sentense"):
        _load(
            tmp_path,
            '[[shot]]\nid = "a"\nfile = "a.png"\nkind = "manual"\n'
            "locator = {sentense = 1}\n",
        )
    with pytest.raises(ShotListError, match=r"shots"):
        _load(tmp_path, "[[shots]]\nid = 'a'\n")


def test_dark_and_light_same_size_not_enforced_here(tmp_path: Path) -> None:
    sl = _load(
        tmp_path,
        '[[shot]]\nid = "l"\nfile = "l.png"\nwidth = 10\nheight = 10\n'
        '[[shot]]\nid = "d"\nfile = "d.png"\nwidth = 10\nheight = 11\n'
        'theme = "dark"\n',
    )
    assert sl.get("d").height == TALLER


def test_invalid_enum_and_type_rejected(tmp_path: Path) -> None:
    with pytest.raises(ShotListError, match=r"'a'.*kind"):
        _load(tmp_path, '[[shot]]\nid = "a"\nfile = "a"\nkind = "x"\n')
    with pytest.raises(ShotListError, match=r"'a'.*theme"):
        _load(
            tmp_path,
            '[[shot]]\nid = "a"\nfile = "a"\nkind = "manual"\ntheme = "red"\n',
        )
    with pytest.raises(ShotListError, match=r"'a'.*width"):
        _load(
            tmp_path,
            '[[shot]]\nid = "a"\nfile = "a"\nwidth = "9"\nheight = 1\n',
        )


def test_get_unknown_raises(tmp_path: Path) -> None:
    sl = _load(tmp_path, '[[shot]]\nid = "a"\nfile = "a"\nkind = "manual"\n')
    with pytest.raises(ShotListError, match="ghost"):
        sl.get("ghost")


def test_window_size_falls_back_to_defaults(tmp_path: Path) -> None:
    sl = _load(
        tmp_path,
        "[defaults]\nwindow = [800, 600]\n"
        '[[shot]]\nid = "a"\nfile = "a"\nwidth = 1\nheight = 1\n'
        '[[shot]]\nid = "b"\nfile = "b"\nwidth = 1\nheight = 1\n'
        "window_size = [900, 700]\n",
    )
    assert sl.default_window == (800, 600)
    assert sl.get("a").window_size is None
    assert sl.window_size_for(sl.get("a")) == (800, 600)
    assert sl.get("b").window_size == (900, 700)
    assert sl.window_size_for(sl.get("b")) == (900, 700)


def test_defaults_table_optional(tmp_path: Path) -> None:
    sl = _load(tmp_path, '[[shot]]\nid = "a"\nfile = "a"\nkind = "manual"\n')
    assert sl.default_window == (1337, 1006)
    with pytest.raises(ShotListError, match=r"defaults.*bogus"):
        _load(tmp_path, "[defaults]\nbogus = 1\n")
    with pytest.raises(ShotListError, match=r"defaults.*window"):
        _load(tmp_path, "[defaults]\nwindow = [1]\n")


def test_malformed_toml_and_missing_file(tmp_path: Path) -> None:
    with pytest.raises(ShotListError):
        _load(tmp_path, "[[shot\n")
    with pytest.raises(ShotListError):
        ShotList.load(tmp_path / "missing.toml")
