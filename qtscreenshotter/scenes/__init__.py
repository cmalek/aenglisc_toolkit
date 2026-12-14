"""Scene registry: named functions that stage the UI for a screenshot."""

from __future__ import annotations

import importlib
import pkgutil
from collections.abc import Callable
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from PySide6.QtCore import QRect

    from qtscreenshotter.worker.context import SceneContext

#: A scene stages the UI from a context and optionally returns a crop rectangle.
SceneFn = Callable[["SceneContext"], "QRect | None"]

#: Registered scenes keyed by name.
_REGISTRY: dict[str, SceneFn] = {}


def scene(name: str) -> Callable[[SceneFn], SceneFn]:
    """
    Register a scene function under ``name``.

    Args:
        name: Unique scene name.

    Returns:
        A decorator that registers and returns the function unchanged.

    Raises:
        ValueError: If ``name`` is already registered.

    """

    def decorator(fn: SceneFn) -> SceneFn:
        if name in _REGISTRY:
            msg = f"duplicate scene name: {name}"
            raise ValueError(msg)
        _REGISTRY[name] = fn
        return fn

    return decorator


def get_scene(name: str) -> SceneFn:
    """
    Look up a registered scene.

    Args:
        name: Scene name.

    Returns:
        The registered scene function.

    Raises:
        KeyError: If no scene has that name.

    """
    return _REGISTRY[name]


def scene_names() -> frozenset[str]:
    """
    Return the names of all registered scenes.

    Returns:
        The registered scene names.

    """
    return frozenset(_REGISTRY)


def _import_submodules() -> None:
    """
    Import every scene submodule so its decorators run.

    Side Effects:
        Populates the scene registry.

    """
    for info in pkgutil.iter_modules(__path__):
        importlib.import_module(f"{__name__}.{info.name}")


_import_submodules()
