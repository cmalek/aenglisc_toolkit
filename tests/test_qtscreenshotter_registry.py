"""Tests for the qtscreenshotter scene registry."""

from __future__ import annotations

import pytest
from qtscreenshotter import scenes


@pytest.fixture(autouse=True)
def _isolated_registry(monkeypatch: pytest.MonkeyPatch) -> None:
    """Run each test against an empty registry."""
    monkeypatch.setattr(scenes, "_REGISTRY", {})


def test_registry_rejects_duplicate_names() -> None:
    """Registering the same name twice raises ValueError."""

    @scenes.scene("a")
    def first(_ctx: object) -> None:
        return None

    with pytest.raises(ValueError, match="a"):

        @scenes.scene("a")
        def second(_ctx: object) -> None:
            return None


def test_scene_names_matches_registered() -> None:
    """scene_names reports exactly the registered names."""

    @scenes.scene("x")
    def x(_ctx: object) -> None:
        return None

    @scenes.scene("y")
    def y(_ctx: object) -> None:
        return None

    assert scenes.scene_names() == frozenset({"x", "y"})
    assert scenes.get_scene("x") is x


def test_get_scene_unknown_raises_keyerror() -> None:
    """Unknown names raise KeyError."""
    with pytest.raises(KeyError):
        scenes.get_scene("nope")


def test_scene_names_empty_before_any_scene_module_exists() -> None:
    """A fresh registry has no scenes."""
    assert scenes.scene_names() == frozenset()
