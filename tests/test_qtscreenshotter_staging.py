"""Tests for staged-image validation, promotion and the size editor."""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

import pytest
from PIL import Image, PngImagePlugin
from qtscreenshotter.shotlist import Shot, ShotList
from qtscreenshotter.shotlist_edit import ShotListEditor
from qtscreenshotter.staging import Promoter, StagedImageValidator

if TYPE_CHECKING:
    from pathlib import Path

W, H = 40, 30


def _png(path: Path, size: tuple[int, int] = (W * 2, H * 2), seed: int = 1) -> Path:
    img = Image.new("RGBA", size, (10, 20, 30, 255))
    for x in range(0, size[0], 7):
        img.putpixel((x, x % size[1]), (seed * 40, 200, 50, 255))
    img.save(path)
    return path


def _shot(**kw: object) -> Shot:
    kw.setdefault("width", W)
    kw.setdefault("height", H)
    return Shot(id="s", file="screenshot-s.png", **kw)  # type: ignore[arg-type]


def _list(*shots: Shot) -> ShotList:
    return ShotList(shots)


def test_validator_accepts_exact_double_size(tmp_path: Path) -> None:
    assert StagedImageValidator(_shot()).validate(_png(tmp_path / "a.png")) is None


def test_validator_rejects_wrong_size(tmp_path: Path) -> None:
    message = StagedImageValidator(_shot()).validate(
        _png(tmp_path / "a.png", (W * 2 + 2, H * 2))
    )
    assert message is not None
    assert "expected" in message


def test_validator_honours_tolerance(tmp_path: Path) -> None:
    image = _png(tmp_path / "a.png", (W * 2 + 2, H * 2 - 2))
    assert StagedImageValidator(_shot(size_tolerance=1)).validate(image) is None


def test_validator_rejects_blank_image(tmp_path: Path) -> None:
    path = tmp_path / "a.png"
    Image.new("RGBA", (W * 2, H * 2), (255, 255, 255, 255)).save(path)
    message = StagedImageValidator(_shot()).validate(path)
    assert message is not None
    assert "blank" in message


def test_validator_rejects_missing_image(tmp_path: Path) -> None:
    assert StagedImageValidator(_shot()).validate(tmp_path / "no.png") is not None


@pytest.fixture
def dirs(tmp_path: Path) -> tuple[Path, Path]:
    staged, static = tmp_path / "staged", tmp_path / "static"
    staged.mkdir()
    static.mkdir()
    return staged, static


def test_promote_copies_only_changed_pixels(dirs: tuple[Path, Path]) -> None:
    staged, static = dirs
    _png(static / "screenshot-s.png")
    # Same pixels, different PNG metadata -> unchanged.
    info = PngImagePlugin.PngInfo()
    info.add_text("k", "different")
    Image.open(static / "screenshot-s.png").save(staged / "s.png", pnginfo=info)
    before = (static / "screenshot-s.png").read_bytes()
    report = Promoter(staged, static, _list(_shot())).promote(["s"], {"s": True})
    assert report.unchanged == ["s"]
    assert report.copied == []
    assert (static / "screenshot-s.png").read_bytes() == before
    _png(staged / "s.png", seed=3)
    report = Promoter(staged, static, _list(_shot())).promote(["s"], {"s": True})
    assert report.copied == ["s"]
    assert (static / "screenshot-s.png").read_bytes() == (staged / "s.png").read_bytes()


def test_promote_creates_missing_destination(dirs: tuple[Path, Path]) -> None:
    staged, static = dirs
    _png(staged / "s.png")
    report = Promoter(staged, static, _list(_shot())).promote(["s"], {"s": True})
    assert report.copied == ["s"]


def test_failed_shot_never_overwrites_existing_image(dirs: tuple[Path, Path]) -> None:
    staged, static = dirs
    _png(static / "screenshot-s.png", seed=1)
    _png(staged / "s.png", seed=3)
    before = (static / "screenshot-s.png").read_bytes()
    report = Promoter(staged, static, _list(_shot())).promote(["s"], {"s": False})
    assert report.skipped == ["s"]
    assert (static / "screenshot-s.png").read_bytes() == before


def test_promote_touches_unchanged_file_mtime(dirs: tuple[Path, Path]) -> None:
    staged, static = dirs
    dst = _png(static / "screenshot-s.png")
    _png(staged / "s.png")
    os.utime(dst, (1_000_000, 1_000_000))
    Promoter(staged, static, _list(_shot())).promote(["s"], {"s": True})
    assert dst.stat().st_mtime > 1_000_000


_TOML = """\
# header comment
[defaults]
window = [1400, 900]

[[shot]]
id = "heading-dark"  # the substring trap
file = "screenshot-heading-dark.png"
width = 10
height = 11

[[shot]]
id = "dark"
file = "screenshot-dark.png"
width = 50
height = 60  # old size
theme = "dark"

[[shot]]
id = "bare"
file = "screenshot-bare.png"
kind = "manual"
"""


def _toml(tmp_path: Path) -> Path:
    path = tmp_path / "screenshots.toml"
    path.write_text(_TOML, encoding="utf-8")
    return path


def test_accept_size_rewrites_block(tmp_path: Path) -> None:
    path = _toml(tmp_path)
    ShotListEditor(path).set_size("dark", 70, 80)
    shots = {s.id: s for s in ShotList.load(path).shots}
    assert (shots["dark"].width, shots["dark"].height) == (70, 80)


def test_accept_size_preserves_comments_and_other_entries(tmp_path: Path) -> None:
    path = _toml(tmp_path)
    ShotListEditor(path).set_size("dark", 70, 80)
    new = path.read_text(encoding="utf-8").splitlines()
    old = _TOML.splitlines()
    assert "# header comment" in new
    assert 'id = "heading-dark"  # the substring trap' in new
    assert sorted(set(old) - set(new)) == ["height = 60  # old size", "width = 50"]


def test_accept_size_does_not_match_id_substrings(tmp_path: Path) -> None:
    path = _toml(tmp_path)
    ShotListEditor(path).set_size("dark", 70, 80)
    shots = {s.id: s for s in ShotList.load(path).shots}
    assert (shots["heading-dark"].width, shots["heading-dark"].height) == (10, 11)
    with pytest.raises(KeyError):
        ShotListEditor(path).set_size("ark", 1, 1)


def test_accept_size_adds_width_height_when_absent(tmp_path: Path) -> None:
    path = _toml(tmp_path)
    ShotListEditor(path).set_size("bare", 33, 44)
    shots = {s.id: s for s in ShotList.load(path).shots}
    assert (shots["bare"].width, shots["bare"].height) == (33, 44)
    assert shots["bare"].kind == "manual"


def test_validator_reports_garbage_file(tmp_path: Path) -> None:
    path = tmp_path / "a.png"
    path.write_bytes(b"this is not a png")
    message = StagedImageValidator(_shot()).validate(path)
    assert message is not None
    assert message.startswith("cannot read staged image")


def test_validator_reports_truncated_png(tmp_path: Path) -> None:
    path = _png(tmp_path / "a.png")
    path.write_bytes(path.read_bytes()[:-40])
    message = StagedImageValidator(_shot()).validate(path)
    assert message is not None
    assert message.startswith("cannot read staged image")


def test_failing_copy_leaves_original_and_no_temp(
    dirs: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    staged, static = dirs
    dst = _png(static / "screenshot-s.png", seed=1)
    _png(staged / "s.png", seed=3)
    before = dst.read_bytes()

    def broken(src: Path, tmp: Path) -> None:
        tmp.write_bytes(b"partial")
        msg = "disk full"
        raise OSError(msg)

    monkeypatch.setattr("qtscreenshotter.staging.shutil.copyfile", broken)
    with pytest.raises(OSError, match="disk full"):
        Promoter(staged, static, _list(_shot())).promote(["s"], {"s": True})
    assert dst.read_bytes() == before
    assert [p.name for p in static.iterdir()] == ["screenshot-s.png"]


def test_corrupt_existing_destination_is_replaced(dirs: tuple[Path, Path]) -> None:
    staged, static = dirs
    (static / "screenshot-s.png").write_bytes(b"corrupt")
    _png(staged / "s.png")
    report = Promoter(staged, static, _list(_shot())).promote(["s"], {"s": True})
    assert report.copied == ["s"]
