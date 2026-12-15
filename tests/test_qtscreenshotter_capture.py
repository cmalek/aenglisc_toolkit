"""Tests for the capture and promote commands, with a fake runner."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

from PIL import Image
from qtscreenshotter.capture import CaptureCommand
from qtscreenshotter.cli import build_parser
from qtscreenshotter.runner import ShotResult
from qtscreenshotter.shotlist import ShotList
from qtscreenshotter.snapshot import WitnessReport

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    import pytest
    from qtscreenshotter.scratch import ScratchArea

_TOML = """\
[[shot]]
id = "light"
file = "screenshot-light.png"
width = 20
height = 10

[[shot]]
id = "dark"
file = "screenshot-dark.png"
width = 20
height = 10
theme = "dark"

[[shot]]
id = "themes"
file = "screenshot-themes.png"
kind = "composite"
inputs = ["light", "dark"]
split = 0.5
width = 20
height = 10

[[shot]]
id = "other"
file = "screenshot-other.png"
width = 20
height = 10
"""


def _noisy(path: Path, size: tuple[int, int], seed: int) -> None:
    img = Image.new("RGBA", size, (5, 5, 5, 255))
    for x in range(size[0]):
        img.putpixel((x, x % size[1]), (seed * 30, x * 3 % 255, 99, 255))
    img.save(path)


class FakeRunner:
    """Writes staged PNGs instead of starting a worker."""

    instances: list[FakeRunner] = []  # noqa: RUF012

    def __init__(
        self,
        scratch: ScratchArea,
        shotlist: ShotList,
        live_db: Path,
        size_for: dict[str, tuple[int, int]] | None = None,
        failing: Sequence[str] = (),
    ) -> None:
        self.scratch = scratch
        self.shotlist = shotlist
        self.live_db = live_db
        self.size_for = size_for or {}
        self.failing = failing
        self.calls: list[tuple[Sequence[str] | None, Sequence[str]]] = []
        self.witness: WitnessReport | None = WitnessReport(
            changed=True, details="default.db-shm: mtime"
        )
        FakeRunner.instances.append(self)

    def run(self, ids: Sequence[str] | None, themes: Sequence[str]) -> list[ShotResult]:
        self.calls.append((ids, themes))
        staged = self.scratch.staged_dir
        staged.mkdir(parents=True, exist_ok=True)
        results = []
        for shot_id in ids or []:
            if shot_id in self.failing:
                results.append(ShotResult(shot_id, ok=False, message="boom"))
                continue
            shot = self.shotlist.get(shot_id)
            size = self.size_for.get(shot_id, (shot.width * 2, shot.height * 2))
            _noisy(staged / f"{shot_id}.png", size, 1 if shot.theme == "light" else 2)
            results.append(ShotResult(shot_id, ok=True, message=""))
        return results


def _repo(tmp_path: Path, doc: str = "") -> Path:
    (tmp_path / "doc" / "source").mkdir(parents=True)
    (tmp_path / "doc" / "screenshots.toml").write_text(_TOML, encoding="utf-8")
    if doc:
        (tmp_path / "doc" / "source" / "page.rst").write_text(doc, encoding="utf-8")
    return tmp_path


def _run(repo: Path, argv: list[str], **runner_kw: object) -> int:
    FakeRunner.instances.clear()

    def factory(scratch: ScratchArea, shotlist: ShotList, db: Path) -> FakeRunner:
        return FakeRunner(scratch, shotlist, db, **runner_kw)  # type: ignore[arg-type]

    args = build_parser().parse_args(["--repo", str(repo), "capture", *argv])
    return CaptureCommand(factory)(args)


def test_capture_only_themes_also_captures_inputs(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    code = _run(repo, ["--only", "themes", "--db", str(tmp_path / "x.db")])
    ids, themes = FakeRunner.instances[0].calls[0]
    assert sorted(ids or []) == ["dark", "light"]
    assert list(themes) == ["light", "dark"]
    assert code == 0
    assert (repo / ".qtscreenshotter" / "staged" / "themes.png").is_file()


def test_page_filter_selects_shots_on_that_page(tmp_path: Path) -> None:
    repo = _repo(tmp_path, ".. image:: _static/screenshot-other.png\n")
    _run(repo, ["--page", "page", "--db", str(tmp_path / "x.db")])
    assert FakeRunner.instances[0].calls[0][0] == ["other"]


def test_theme_filter_limits_to_declared_theme(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    _run(repo, ["--theme", "dark", "--db", str(tmp_path / "x.db")])
    assert FakeRunner.instances[0].calls[0] == (["dark"], ["dark"])


def test_capture_logs_results_and_witness(
    tmp_path: Path, events: list[dict[str, Any]]
) -> None:
    repo = _repo(tmp_path)
    code = _run(
        repo,
        ["--only", "light", "other", "--db", str(tmp_path / "x.db")],
        failing=["other"],
    )
    assert code == 1
    shots = {e["shot"]: e for e in events if e["event"] == "shot"}
    assert shots["light"]["state"] == "ok"
    assert shots["light"]["log_level"] == "info"
    assert shots["other"]["state"] == "FAILED"
    assert shots["other"]["message"] == "boom"
    assert shots["other"]["log_level"] == "error"
    assert any(e["event"].startswith("live files changed") for e in events)
    assert not (repo / "doc" / "source" / "_static").exists()


def test_capture_promotes_only_with_flag(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    _run(repo, ["--only", "light", "--db", str(tmp_path / "x.db")])
    assert not (repo / "doc" / "source" / "_static" / "screenshot-light.png").exists()
    _run(repo, ["--only", "light", "--promote", "--db", str(tmp_path / "x.db")])
    assert (repo / "doc" / "source" / "_static" / "screenshot-light.png").is_file()


def test_accept_size_rewrites_toml_after_validation(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    code = _run(
        repo,
        ["--only", "other", "--accept-size", "--db", str(tmp_path / "x.db")],
        size_for={"other": (60, 40)},
    )
    shots = {s.id: s for s in ShotList.load(repo / "doc" / "screenshots.toml").shots}
    assert (shots["other"].width, shots["other"].height) == (30, 20)
    assert code == 0


def test_size_mismatch_without_accept_size_fails(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    code = _run(
        repo,
        ["--only", "other", "--db", str(tmp_path / "x.db")],
        size_for={"other": (60, 40)},
    )
    shots = {s.id: s for s in ShotList.load(repo / "doc" / "screenshots.toml").shots}
    assert code == 1
    assert shots["other"].width == 20


def test_promote_refuses_shot_with_failed_result_even_if_png_staged(
    tmp_path: Path,
) -> None:
    from qtscreenshotter.capture import run_promote  # noqa: PLC0415

    repo = _repo(tmp_path)
    staged = repo / ".qtscreenshotter" / "staged"
    staged.mkdir(parents=True)
    _noisy(staged / "light.png", (40, 20), 1)
    _noisy(staged / "other.png", (40, 20), 2)
    lines = [
        {"id": "light", "ok": True, "message": ""},
        {"id": "other", "ok": False, "message": "boom"},
    ]
    (staged / "results-light.jsonl").write_text(
        "\n".join(json.dumps(x) for x in lines), encoding="utf-8"
    )
    args = build_parser().parse_args(["--repo", str(repo), "promote"])
    assert run_promote(args) == 0
    static = repo / "doc" / "source" / "_static"
    assert (static / "screenshot-light.png").is_file()
    assert not (static / "screenshot-other.png").exists()


_TOML_TRAP = """\
# top comment
[[shot]]
id = "heading-dark"  # trap
file = "screenshot-heading-dark.png"
width = 20
height = 10
theme = "dark"

[[shot]]
id = "dark"
file = "screenshot-dark.png"
width = 20
height = 10
theme = "dark"
"""


def _trap_repo(tmp_path: Path) -> Path:
    (tmp_path / "doc").mkdir()
    (tmp_path / "doc" / "screenshots.toml").write_text(_TOML_TRAP, encoding="utf-8")
    return tmp_path


def test_accept_size_preserves_comments_and_other_entries(tmp_path: Path) -> None:
    repo = _trap_repo(tmp_path)
    _run(
        repo,
        ["--only", "dark", "--accept-size", "--db", str(tmp_path / "x.db")],
        size_for={"dark": (60, 40)},
    )
    text = (repo / "doc" / "screenshots.toml").read_text(encoding="utf-8")
    assert "# top comment" in text
    assert 'id = "heading-dark"  # trap' in text
    assert (
        text.replace("width = 30", "width = 20").replace("height = 20", "height = 10")
        == _TOML_TRAP
    )


def test_accept_size_does_not_match_id_substrings(tmp_path: Path) -> None:
    repo = _trap_repo(tmp_path)
    _run(
        repo,
        ["--only", "dark", "--accept-size", "--db", str(tmp_path / "x.db")],
        size_for={"dark": (60, 40)},
    )
    shots = {s.id: s for s in ShotList.load(repo / "doc" / "screenshots.toml").shots}
    assert (shots["heading-dark"].width, shots["heading-dark"].height) == (20, 10)
    assert (shots["dark"].width, shots["dark"].height) == (30, 20)


def test_accept_size_logs_change_before_writing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, events: list[dict[str, Any]]
) -> None:
    repo = _repo(tmp_path)
    seen: list[list[dict[str, Any]]] = []

    def spy(self: object, shot_id: str, width: int, height: int) -> None:
        seen.append(list(events))

    monkeypatch.setattr("qtscreenshotter.capture.ShotListEditor.set_size", spy)
    _run(
        repo,
        ["--only", "other", "--accept-size", "--db", str(tmp_path / "x.db")],
        size_for={"other": (60, 40)},
    )
    logged = [e for e in seen[0] if e["event"] == "accept-size"]
    assert logged
    assert logged[0]["shot"] == "other"
    assert (logged[0]["declared"], logged[0]["accepted"]) == ("20x10", "30x20")


def test_accept_size_restores_file_when_edit_breaks_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, events: list[dict[str, Any]]
) -> None:
    repo = _repo(tmp_path)

    def vandal(self: object, shot_id: str, width: int, height: int) -> None:
        (repo / "doc" / "screenshots.toml").write_text("garbage [[", encoding="utf-8")

    monkeypatch.setattr("qtscreenshotter.capture.ShotListEditor.set_size", vandal)
    code = _run(
        repo,
        ["--only", "other", "--accept-size", "--db", str(tmp_path / "x.db")],
        size_for={"other": (60, 40)},
    )
    assert code == 1
    assert (repo / "doc" / "screenshots.toml").read_text(encoding="utf-8") == _TOML
    assert any("restored" in e["event"] for e in events)


def test_composite_with_theme_filter_kept_only_when_named(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    _run(repo, ["--only", "themes", "--theme", "dark", "--db", str(tmp_path / "x.db")])
    assert sorted(FakeRunner.instances[0].calls[0][0] or []) == ["dark", "light"]
    assert (repo / ".qtscreenshotter" / "staged" / "themes.png").is_file()


def test_stale_composite_removed_when_inputs_fail(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    staged = repo / ".qtscreenshotter" / "staged"
    staged.mkdir(parents=True)
    _noisy(staged / "themes.png", (40, 20), 1)
    code = _run(
        repo,
        ["--only", "themes", "--db", str(tmp_path / "x.db")],
        failing=["dark"],
    )
    assert code == 1
    assert not (staged / "themes.png").exists()


def test_garbage_staged_image_fails_shot_not_crash(
    tmp_path: Path, events: list[dict[str, Any]]
) -> None:
    from qtscreenshotter.capture import run_promote  # noqa: PLC0415

    repo = _repo(tmp_path)
    staged = repo / ".qtscreenshotter" / "staged"
    staged.mkdir(parents=True)
    (staged / "light.png").write_bytes(b"junk")
    (staged / "results-light.jsonl").write_text(
        json.dumps({"id": "light", "ok": True, "message": ""}), encoding="utf-8"
    )
    args = build_parser().parse_args(["--repo", str(repo), "promote"])
    assert run_promote(args) == 0
    assert {"event": "promote", "outcome": "skipped", "shot": "light"}.items() <= next(
        e for e in events if e["event"] == "promote"
    ).items()
    assert not (repo / "doc" / "source" / "_static").exists()


def test_capture_garbage_image_reported_failed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, events: list[dict[str, Any]]
) -> None:
    repo = _repo(tmp_path)
    original = FakeRunner.run

    def junk_run(self: FakeRunner, ids: Sequence[str] | None, themes: Sequence[str]):  # type: ignore[no-untyped-def]
        results = original(self, ids, themes)
        (self.scratch.staged_dir / "light.png").write_bytes(b"junk")
        return results

    monkeypatch.setattr(FakeRunner, "run", junk_run)
    code = _run(repo, ["--only", "light", "--db", str(tmp_path / "x.db")])
    assert code == 1
    failed = [e for e in events if e["event"] == "shot" and e["state"] == "FAILED"]
    assert failed[0]["shot"] == "light"
    assert "cannot read staged image" in failed[0]["message"]


def test_promote_composite_path(tmp_path: Path) -> None:
    from qtscreenshotter.capture import run_promote  # noqa: PLC0415

    repo = _repo(tmp_path)
    staged = repo / ".qtscreenshotter" / "staged"
    staged.mkdir(parents=True)
    _noisy(staged / "themes.png", (40, 20), 1)
    args = build_parser().parse_args(["--repo", str(repo), "promote"])
    assert run_promote(args) == 0
    assert (repo / "doc" / "source" / "_static" / "screenshot-themes.png").is_file()
