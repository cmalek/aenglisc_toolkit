"""Shot List model and TOML loader for qtscreenshotter (ADR 0036, D3)."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Literal, cast

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

#: Length of a ``[width, height]`` pair or a two-input composite.
_PAIR = 2

#: Window size used when neither the Shot nor ``[defaults]`` gives one.
FALLBACK_WINDOW: tuple[int, int] = (1337, 1006)

#: Allowed ``kind`` values.
KINDS: tuple[str, ...] = ("window", "composite", "manual")

#: Allowed ``theme`` values.
THEMES: tuple[str, ...] = ("light", "dark")

#: Keys accepted in a ``[[shot]]`` table.
_SHOT_KEYS: frozenset[str] = frozenset(
    {
        "id",
        "file",
        "kind",
        "width",
        "height",
        "window_size",
        "theme",
        "scene",
        "project",
        "locator",
        "text",
        "inputs",
        "split",
        "size_tolerance",
        "needs_review",
    }
)

#: Keys accepted in a ``locator`` inline table.
_LOCATOR_KEYS: frozenset[str] = frozenset({"chapter", "section", "sentence", "expect"})

#: Keys accepted at the top level of the Shot List.
_TOP_KEYS: frozenset[str] = frozenset({"shot", "defaults"})

#: Keys accepted in the ``[defaults]`` table.
_DEFAULT_KEYS: frozenset[str] = frozenset({"window"})


class ShotListError(ValueError):
    """Raised when the Shot List is missing, malformed, or inconsistent."""


@dataclass(frozen=True)
class Locator:
    """
    Where in a project's content a Shot is taken (ADR 0036, D4).

    Args:
        chapter: Chapter number, if any.
        section: Section number, if any.
        sentence: Sentence number, if any.
        expect: Text the located sentence is expected to contain.

    """

    #: Chapter number, if any.
    chapter: int | None = None
    #: Section number, if any.
    section: int | None = None
    #: Sentence number, if any.
    sentence: int | None = None
    #: Text the located sentence is expected to contain.
    expect: str | None = None


@dataclass(frozen=True)
class Shot:
    """
    The static facts of one documentation screenshot.

    Args:
        id: Unique Shot id.
        file: Unique output filename.
        kind: ``window``, ``composite`` or ``manual``.
        width: Captured width in points.
        height: Captured height in points.
        theme: ``light`` or ``dark``.
        scene: Name of the scene function, for window Shots.
        project: Project the Shot is taken in.
        locator: Content location shown.
        text: Typed-in text for the scene.
        inputs: Shot ids a composite is built from.
        size_tolerance: Allowed size difference in pixels.
        needs_review: Whether a human must review the result.
        window_size: Main window size, overriding the list default.
        split: Composite seam as a fraction of the width.

    """

    #: Unique Shot id.
    id: str
    #: Unique output filename.
    file: str
    #: Shot kind.
    kind: Literal["window", "composite", "manual"] = "window"
    #: Captured width in points (client area).
    width: int | None = None
    #: Captured height in points (client area).
    height: int | None = None
    #: Theme the Shot is taken in.
    theme: Literal["light", "dark"] = "light"
    #: Scene function name.
    scene: str | None = None
    #: Project the Shot is taken in.
    project: str | None = None
    #: Content location shown.
    locator: Locator | None = None
    #: Typed-in text for the scene.
    text: Mapping[str, str] = field(default_factory=dict)
    #: Shot ids a composite is built from.
    inputs: tuple[str, ...] = ()
    #: Allowed size difference in pixels.
    size_tolerance: int = 0
    #: Whether a human must review the result.
    needs_review: bool = False
    #: Main window size override in points.
    window_size: tuple[int, int] | None = None
    #: Composite seam as a fraction of the width (0-1).
    split: float | None = None


class _Fields:
    """
    Typed accessors over one TOML table, reporting errors with context.

    Args:
        table: The raw TOML table.
        where: Prefix for error messages, such as ``shot 'a'``.

    """

    def __init__(self, table: Mapping[str, Any], where: str) -> None:
        """
        Wrap a table.

        Args:
            table: The raw TOML table.
            where: Prefix for error messages, such as ``shot 'a'``.

        """
        #: The raw table.
        self.table = table
        #: Error-message prefix.
        self.where = where

    def fail(self, key: str, problem: str) -> ShotListError:
        """
        Build an error naming the table and key.

        Args:
            key: Offending key.
            problem: What is wrong.

        Returns:
            The error to raise.

        """
        return ShotListError(f"{self.where}: key '{key}' {problem}")

    def reject_unknown(self, allowed: frozenset[str]) -> None:
        """
        Reject keys outside ``allowed``.

        Args:
            allowed: Permitted key names.

        Raises:
            ShotListError: If an unknown key is present.

        """
        for key in self.table:
            if key not in allowed:
                raise self.fail(key, "is not a recognised key")

    def int_(self, key: str, *, minimum: int = 0) -> int | None:
        """
        Read an optional integer.

        Args:
            key: Key name.

        Keyword Args:
            minimum: Smallest allowed value.

        Returns:
            The value, or None if absent.

        Raises:
            ShotListError: If not an integer at least ``minimum``.

        """
        value = self.table.get(key)
        if value is None:
            return None
        if isinstance(value, bool) or not isinstance(value, int):
            raise self.fail(key, "must be an integer")
        if value < minimum:
            raise self.fail(key, f"must be at least {minimum}")
        return value

    def str_(self, key: str) -> str | None:
        """
        Read an optional string.

        Args:
            key: Key name.

        Returns:
            The value, or None if absent.

        Raises:
            ShotListError: If not a string.

        """
        value = self.table.get(key)
        if value is not None and not isinstance(value, str):
            raise self.fail(key, "must be a string")
        return value

    def choice(self, key: str, allowed: tuple[str, ...], default: str) -> str:
        """
        Read a string restricted to ``allowed``.

        Args:
            key: Key name.
            allowed: Permitted values.
            default: Value when absent.

        Returns:
            The value.

        Raises:
            ShotListError: If not one of ``allowed``.

        """
        value = self.table.get(key, default)
        if value not in allowed:
            raise self.fail(key, f"must be one of {', '.join(allowed)}")
        return cast("str", value)

    def size_pair(self, key: str) -> tuple[int, int] | None:
        """
        Read an optional ``[width, height]`` pair.

        Args:
            key: Key name.

        Returns:
            The pair, or None if absent.

        Raises:
            ShotListError: If not two positive integers.

        """
        value = self.table.get(key)
        if value is None:
            return None
        ok = (
            isinstance(value, list)
            and len(value) == _PAIR
            and all(
                isinstance(v, int) and not isinstance(v, bool) and v > 0 for v in value
            )
        )
        if not ok:
            raise self.fail(key, "must be [width, height] positive integers")
        return (value[0], value[1])


def _parse_locator(raw: object, where: str) -> Locator | None:
    """
    Parse a ``locator`` inline table.

    Args:
        raw: The raw value, or None.
        where: Error-message prefix.

    Returns:
        The locator, or None if absent.

    Raises:
        ShotListError: If malformed.

    """
    if raw is None:
        return None
    if not isinstance(raw, dict):
        msg = f"{where}: key 'locator' must be a table"
        raise ShotListError(msg)
    fields = _Fields(raw, f"{where}: locator")
    fields.reject_unknown(_LOCATOR_KEYS)
    return Locator(
        chapter=fields.int_("chapter"),
        section=fields.int_("section"),
        sentence=fields.int_("sentence"),
        expect=fields.str_("expect"),
    )


def _parse_text(fields: _Fields) -> dict[str, str]:
    """
    Parse the ``text`` table of string values.

    Args:
        fields: Accessors for the Shot table.

    Returns:
        The text mapping (empty if absent).

    Raises:
        ShotListError: If not a table of strings.

    """
    raw = fields.table.get("text", {})
    if not isinstance(raw, dict) or not all(isinstance(v, str) for v in raw.values()):
        msg = "text"
        raise fields.fail(msg, "must be a table of strings")
    return dict(raw)


def _parse_inputs(fields: _Fields) -> tuple[str, ...]:
    """
    Parse the ``inputs`` list of Shot ids.

    Args:
        fields: Accessors for the Shot table.

    Returns:
        The input ids.

    Raises:
        ShotListError: If not a list of strings.

    """
    raw = fields.table.get("inputs", [])
    if not isinstance(raw, list) or not all(isinstance(v, str) for v in raw):
        msg = "inputs"
        raise fields.fail(msg, "must be a list of Shot ids")
    return tuple(raw)


def _parse_split(fields: _Fields) -> float | None:
    """
    Parse ``split``, a fraction strictly between 0 and 1.

    Args:
        fields: Accessors for the Shot table.

    Returns:
        The fraction, or None if absent.

    Raises:
        ShotListError: If not a number in (0, 1).

    """
    raw = fields.table.get("split")
    if raw is None:
        return None
    if isinstance(raw, bool) or not isinstance(raw, int | float):
        msg = "split"
        raise fields.fail(msg, "must be a number")
    if not 0 < raw < 1:
        msg = "split"
        raise fields.fail(msg, "must be between 0 and 1 (exclusive)")
    return float(raw)


def _check_kind_rules(shot: Shot, fields: _Fields) -> None:
    """
    Enforce the per-kind required and forbidden keys.

    Args:
        shot: The parsed Shot.
        fields: Accessors for the Shot table.

    Raises:
        ShotListError: If the Shot violates its kind's rules.

    """
    if shot.kind in ("window", "composite"):
        for key in ("width", "height"):
            if getattr(shot, key) is None:
                raise fields.fail(key, f"is required for kind '{shot.kind}'")
    if shot.kind == "composite":
        if not shot.inputs:
            msg = "inputs"
            raise fields.fail(msg, "is required for kind 'composite'")
        if shot.scene is not None:
            msg = "scene"
            raise fields.fail(msg, "is not allowed on a composite")
    elif shot.inputs:
        msg = "inputs"
        raise fields.fail(msg, "is only legal on a composite")
    if shot.split is not None and not (
        shot.kind == "composite" and len(shot.inputs) == _PAIR
    ):
        msg = "split"
        raise fields.fail(msg, "is only legal on a two-input composite")


def _parse_shot(raw: object, index: int) -> Shot:
    """
    Parse and validate one ``[[shot]]`` table.

    Args:
        raw: The raw table.
        index: Position in the list, for messages before the id is known.

    Returns:
        The validated Shot.

    Raises:
        ShotListError: If invalid.

    """
    if not isinstance(raw, dict):
        msg = f"shot #{index}: must be a table"
        raise ShotListError(msg)
    where = f"shot '{raw.get('id', f'#{index}')}'"
    fields = _Fields(raw, where)
    fields.reject_unknown(_SHOT_KEYS)
    id_, file = fields.str_("id"), fields.str_("file")
    for key, value in (("id", id_), ("file", file)):
        if not value:
            raise fields.fail(key, "is required")
    shot = Shot(
        id=cast("str", id_),
        file=cast("str", file),
        kind=cast(
            "Literal['window', 'composite', 'manual']",
            fields.choice("kind", KINDS, "window"),
        ),
        width=fields.int_("width", minimum=1),
        height=fields.int_("height", minimum=1),
        theme=cast("Literal['light', 'dark']", fields.choice("theme", THEMES, "light")),
        scene=fields.str_("scene"),
        project=fields.str_("project"),
        locator=_parse_locator(raw.get("locator"), where),
        text=_parse_text(fields),
        inputs=_parse_inputs(fields),
        size_tolerance=fields.int_("size_tolerance") or 0,
        needs_review=_parse_bool(fields, "needs_review"),
        window_size=fields.size_pair("window_size"),
        split=_parse_split(fields),
    )
    _check_kind_rules(shot, fields)
    return shot


def _parse_bool(fields: _Fields, key: str) -> bool:
    """
    Read an optional boolean, default false.

    Args:
        fields: Accessors for the table.
        key: Key name.

    Returns:
        The value.

    Raises:
        ShotListError: If not a boolean.

    """
    value = fields.table.get(key, False)
    if not isinstance(value, bool):
        raise fields.fail(key, "must be true or false")
    return value


def _check_uniqueness(shots: tuple[Shot, ...]) -> None:
    """
    Reject duplicate ids or files, and composite inputs naming no Shot.

    Args:
        shots: All parsed Shots.

    Raises:
        ShotListError: On a duplicate or dangling input.

    """
    ids: set[str] = set()
    files: set[str] = set()
    for shot in shots:
        if shot.id in ids:
            msg = f"duplicate shot id '{shot.id}'"
            raise ShotListError(msg)
        if shot.file in files:
            msg = f"shot '{shot.id}': duplicate file '{shot.file}'"
            raise ShotListError(msg)
        ids.add(shot.id)
        files.add(shot.file)
    for shot in shots:
        for name in shot.inputs:
            if name not in ids:
                msg = f"shot '{shot.id}': key 'inputs' names unknown shot '{name}'"
                raise ShotListError(msg)


def _parse_defaults(raw: object) -> tuple[int, int]:
    """
    Parse the optional ``[defaults]`` table.

    Args:
        raw: The raw value, or None.

    Returns:
        The default main-window size.

    Raises:
        ShotListError: If malformed.

    """
    if raw is None:
        return FALLBACK_WINDOW
    if not isinstance(raw, dict):
        msg = "defaults: must be a table"
        raise ShotListError(msg)
    fields = _Fields(raw, "defaults")
    fields.reject_unknown(_DEFAULT_KEYS)
    return fields.size_pair("window") or FALLBACK_WINDOW


class ShotList:
    """
    The validated collection of Shots declared in ``screenshots.toml``.

    Args:
        shots: The validated Shots, in file order.
        default_window: Main-window size for Shots without ``window_size``.
        source: The file the Shots were loaded from, if any.

    """

    def __init__(
        self,
        shots: tuple[Shot, ...],
        default_window: tuple[int, int] = FALLBACK_WINDOW,
        source: Path | None = None,
    ) -> None:
        """
        Store the Shots and index them.

        Args:
            shots: The validated Shots, in file order.
            default_window: Main-window size for Shots without
                ``window_size``.
            source: The file the Shots were loaded from, if any.

        """
        #: The absolute file the Shots were loaded from, if any.
        self.source: Path | None = source
        #: The Shots in file order.
        self.shots: tuple[Shot, ...] = shots
        #: Default main-window size in points.
        self.default_window: tuple[int, int] = default_window
        #: Shots keyed by id.
        self._by_id = {s.id: s for s in shots}
        #: Shots keyed by output filename.
        self._by_file = {s.file: s for s in shots}

    @classmethod
    def load(cls, path: Path) -> ShotList:
        """
        Load and validate a Shot List file.

        Args:
            path: Path to the TOML file.

        Returns:
            The validated Shot List.

        Raises:
            ShotListError: If unreadable, malformed or inconsistent.

        """
        try:
            data = tomllib.loads(path.read_text(encoding="utf-8"))
        except (OSError, tomllib.TOMLDecodeError) as exc:
            msg = f"cannot read {path}: {exc}"
            raise ShotListError(msg) from exc
        for key in data:
            if key not in _TOP_KEYS:
                msg = (
                    f"top level: key '{key}' is not recognised "
                    "(expected [[shot]] and [defaults])"
                )
                raise ShotListError(msg)
        raw_shots = data.get("shot", [])
        if not isinstance(raw_shots, list):
            msg = "top level: 'shot' must be an array of tables"
            raise ShotListError(msg)
        shots = tuple(_parse_shot(raw, i) for i, raw in enumerate(raw_shots))
        _check_uniqueness(shots)
        return cls(shots, _parse_defaults(data.get("defaults")), path.resolve())

    def get(self, shot_id: str) -> Shot:
        """
        Return the Shot with the given id.

        Args:
            shot_id: Shot id.

        Returns:
            The Shot.

        Raises:
            ShotListError: If no such Shot exists.

        """
        try:
            return self._by_id[shot_id]
        except KeyError:
            msg = f"unknown shot id '{shot_id}'"
            raise ShotListError(msg) from None

    def by_file(self, name: str) -> Shot | None:
        """
        Return the Shot producing the given filename.

        Args:
            name: Output filename.

        Returns:
            The Shot, or None.

        """
        return self._by_file.get(name)

    def window_size_for(self, shot: Shot) -> tuple[int, int]:
        """
        Return the main-window size to use for a Shot.

        Args:
            shot: The Shot.

        Returns:
            The Shot's ``window_size``, else the list default.

        """
        return shot.window_size or self.default_window
