"""The ``capture`` and ``promote`` commands (ADR 0036, D7, D8)."""

from __future__ import annotations

import dataclasses
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

from qtscreenshotter.composite import CompositeBuilder
from qtscreenshotter.docrefs import DocReferenceScanner
from qtscreenshotter.log import get_logger
from qtscreenshotter.runner import CaptureRunner, ResultCollector, ShotResult
from qtscreenshotter.scratch import ScratchArea
from qtscreenshotter.shotlist import ShotList, ShotListError
from qtscreenshotter.shotlist_edit import ShotListEditor
from qtscreenshotter.snapshot import resolve_live_db
from qtscreenshotter.staging import Promoter, PromoteReport, StagedImageValidator

#: The module logger.
log = get_logger(__name__)

if TYPE_CHECKING:
    import argparse
    from collections.abc import Sequence

    from qtscreenshotter.shotlist import Shot
    from qtscreenshotter.snapshot import WitnessReport

#: Directory, relative to the repo root, holding the documentation images.
STATIC_DIR = "doc/source/_static"

#: Scratch directory, relative to the repo root (staging sits beside it).
SCRATCH_DIR = ".qtscreenshotter/scratch"

#: Theme names in the order their workers run.
_THEMES = ("light", "dark")

#: Device pixel ratio of captured images.
_SCALE = 2

#: One Shot's outcome: valid, and a message.
Verdict = tuple[bool, str]


class Runner(Protocol):
    """What the capture command needs from a capture runner."""

    #: Whether the live files changed during the last run.
    witness: WitnessReport | None

    def run(self, ids: Sequence[str] | None, themes: Sequence[str]) -> list[ShotResult]:
        """
        Capture the given window Shots.

        Args:
            ids: Shot ids to capture.
            themes: Themes to run.

        Returns:
            One result per Shot.

        """
        ...


#: Builds a runner from scratch, the Shot List and the live database.
RunnerFactory = Callable[[ScratchArea, ShotList, Path], Runner]


def add_capture_arguments(parser: argparse.ArgumentParser) -> None:
    """
    Add the ``capture`` options to a subparser.

    Args:
        parser: The ``capture`` subparser.

    Side Effects:
        Adds arguments to ``parser``.

    """
    parser.add_argument("--only", nargs="+", metavar="ID", help="only these Shot ids")
    parser.add_argument("--page", help="only Shots on docs whose path contains PAGE")
    parser.add_argument(
        "--theme",
        choices=_THEMES,
        help="only Shots of this theme (a composite is kept only when named with "
        "--only, and then its inputs of both themes are captured)",
    )
    parser.add_argument(
        "--promote", action="store_true", help="copy valid images into the docs"
    )
    parser.add_argument(
        "--accept-size",
        action="store_true",
        help="rewrite declared sizes in the shot list from the staged images",
    )
    parser.add_argument("--db", type=Path, help="live project database to snapshot")


@dataclass
class Selection:
    """
    The Shots one capture run covers.

    Args:
        windows: Window Shots to capture, in Shot List order.
        composites: Composite Shots to build, in Shot List order.

    """

    #: Window Shots to capture.
    windows: list[Shot] = field(default_factory=list)
    #: Composite Shots to build.
    composites: list[Shot] = field(default_factory=list)

    @property
    def ids(self) -> list[str]:
        """
        Every selected id, windows first.

        Returns:
            The ids.

        """
        return [s.id for s in (*self.windows, *self.composites)]

    @property
    def themes(self) -> list[str]:
        """
        Themes the window Shots need, in worker order.

        Returns:
            The themes.

        """
        needed = {s.theme for s in self.windows}
        return [t for t in _THEMES if t in needed]


class ShotSelector:
    """
    Resolve ``--only``, ``--page`` and ``--theme`` to a :class:`Selection`.

    Args:
        shotlist: The Shot List.
        repo: The repository root.

    """

    def __init__(self, shotlist: ShotList, repo: Path) -> None:
        """
        Store the collaborators.

        Args:
            shotlist: The Shot List.
            repo: The repository root.

        """
        #: The Shot List.
        self.shotlist = shotlist
        #: The repository root.
        self.repo = repo

    def select(
        self, only: Sequence[str] | None, page: str | None, theme: str | None
    ) -> Selection:
        """
        Apply the filters, then add the inputs of selected composites.

        Args:
            only: Shot ids to restrict to, or ``None`` for all.
            page: Substring of a documentation path, or ``None``.
            theme: Theme to restrict to, or ``None``.

        Returns:
            The selection; manual Shots are never selected.

        Raises:
            ShotListError: If ``only`` names an unknown Shot.

        """
        chosen = (
            [self.shotlist.get(i) for i in only] if only else list(self.shotlist.shots)
        )
        chosen = [s for s in chosen if s.kind != "manual"]
        if page:
            on_page = self._files_on_page(page)
            chosen = [s for s in chosen if s.file in on_page]
        if theme:
            named = set(only or ())
            chosen = [
                s
                for s in chosen
                if s.theme == theme or (s.kind == "composite" and s.id in named)
            ]
        wanted = {s.id for s in chosen}
        for shot in chosen:
            wanted.update(self.shotlist.get(i).id for i in shot.inputs)
        ordered = [s for s in self.shotlist.shots if s.id in wanted]
        return Selection(
            [s for s in ordered if s.kind == "window"],
            [s for s in ordered if s.kind == "composite"],
        )

    def _files_on_page(self, page: str) -> set[str]:
        """
        List screenshot files referenced by matching docs.

        Args:
            page: Substring of a repo-relative documentation path.

        Returns:
            The referenced file names.

        """
        refs = DocReferenceScanner(self.repo).scan()
        return {name for name, docs in refs.items() if any(page in d for d in docs)}


class SizeAcceptor:
    """
    Rewrite declared sizes in the Shot List from staged images.

    Args:
        shotlist_file: The Shot List file.

    """

    def __init__(self, shotlist_file: Path) -> None:
        """
        Store the file.

        Args:
            shotlist_file: The Shot List file.

        """
        #: The Shot List file.
        self.shotlist_file = shotlist_file

    def accept(self, shot: Shot, image: Path) -> Shot | None:
        """
        Adopt the staged image's size as the Shot's declared size.

        The change is printed before the file is written. If the edited file
        no longer loads, the original text is restored.

        Args:
            shot: The Shot whose size mismatched.
            image: The staged image.

        Returns:
            The Shot with its new size, or ``None`` when the image is not
            eligible (no mismatch, unreadable, blank, odd pixel size) or the
            edit failed.

        Side Effects:
            Prints the change, rewrites the Shot List file, and writes
            errors to standard error.

        """
        validator = StagedImageValidator(shot)
        if validator.size_problem(image) is None or validator.blank_problem(image):
            return None
        px_w, px_h = validator.pixel_size(image)
        if px_w % _SCALE or px_h % _SCALE:
            return None
        width, height = px_w // _SCALE, px_h // _SCALE
        log.info(
            "accept-size",
            shot=shot.id,
            declared=f"{shot.width}x{shot.height}",
            accepted=f"{width}x{height}",
        )
        original = self.shotlist_file.read_text(encoding="utf-8")
        try:
            ShotListEditor(self.shotlist_file).set_size(shot.id, width, height)
            ShotList.load(self.shotlist_file)
        except (KeyError, ShotListError, OSError) as exc:
            self.shotlist_file.write_text(original, encoding="utf-8")
            log.error("accept-size edit failed, restored", shot=shot.id, error=str(exc))  # noqa: TRY400 - expected failure, no traceback
            return None
        return dataclasses.replace(shot, width=width, height=height)


def _load_shotlist(args: argparse.Namespace, command: str) -> ShotList | None:
    """
    Load the Shot List named by the arguments.

    Args:
        args: Parsed arguments with ``repo`` and ``shotlist``.
        command: Command name for error messages.

    Returns:
        The Shot List, or ``None`` after printing the error.

    Side Effects:
        Writes an error to standard error.

    """
    path = args.shotlist if args.shotlist.is_absolute() else args.repo / args.shotlist
    try:
        return ShotList.load(path)
    except ShotListError as exc:
        log.error("shot list not loaded", command=command, error=str(exc))  # noqa: TRY400 - expected failure, no traceback
        return None


def _write_promote_report(report: PromoteReport) -> None:
    """
    Print what a promotion did.

    Args:
        report: The promotion outcome.

    Side Effects:
        Writes to standard output.

    """
    for label, ids in (
        ("copied", report.copied),
        ("unchanged", report.unchanged),
        ("skipped", report.skipped),
    ):
        for shot_id in ids:
            log.info("promote", outcome=label, shot=shot_id)


class CaptureCommand:
    """
    Run the ``capture`` command.

    Args:
        runner_factory: Builds the runner; tests inject a fake.

    """

    def __init__(self, runner_factory: RunnerFactory = CaptureRunner) -> None:
        """
        Store the runner factory.

        Args:
            runner_factory: Builds the runner.

        """
        #: Builds the runner.
        self.runner_factory = runner_factory

    def __call__(self, args: argparse.Namespace) -> int:
        """
        Capture, validate, build composites and optionally promote.

        Args:
            args: Parsed arguments.

        Returns:
            ``0`` when every selected Shot is valid, else ``1``.

        Side Effects:
            Runs the capture runner, writes staged images, may edit the Shot
            List (``--accept-size``) and promote images, and prints a table.

        """
        shotlist = _load_shotlist(args, "capture")
        if shotlist is None:
            return 1
        try:
            selection = ShotSelector(shotlist, args.repo).select(
                args.only, args.page, args.theme
            )
        except ShotListError as exc:
            log.error("selection failed", command="capture", error=str(exc))  # noqa: TRY400 - expected failure, no traceback
            return 1
        if not selection.ids:
            log.error("no Shots selected", command="capture")
            return 1
        scratch = ScratchArea(args.repo / SCRATCH_DIR)
        runner = self.runner_factory(scratch, shotlist, resolve_live_db(args.db))
        results = runner.run([s.id for s in selection.windows], selection.themes)
        staged = scratch.staged_dir
        verdicts = self._window_verdicts(args, shotlist, selection, results, staged)
        self._composites(shotlist, selection, verdicts, staged)
        self._print_table(selection, verdicts)
        self._print_witness(runner.witness)
        if args.promote:
            valid = {k: v[0] for k, v in verdicts.items()}
            promoter = Promoter(staged, args.repo / STATIC_DIR, shotlist)
            _write_promote_report(promoter.promote(selection.ids, valid))
        return 0 if all(ok for ok, _ in verdicts.values()) else 1

    def _window_verdicts(
        self,
        args: argparse.Namespace,
        shotlist: ShotList,
        selection: Selection,
        results: Sequence[ShotResult],
        staged: Path,
    ) -> dict[str, Verdict]:
        """
        Validate each captured window image, accepting sizes on request.

        Args:
            args: Parsed arguments.
            shotlist: The Shot List.
            selection: The selected Shots.
            results: The runner's results.
            staged: The staged directory.

        Returns:
            For each window Shot, ``(valid, message)``.

        Side Effects:
            With ``--accept-size``, edits the Shot List and prints changes.

        """
        verdicts: dict[str, Verdict] = {}
        by_id = {r.id: r for r in results}
        acceptor = SizeAcceptor(shotlist.source) if shotlist.source else None
        for shot in selection.windows:
            result = by_id.get(shot.id)
            if result is None or not result.ok:
                verdicts[shot.id] = (False, result.message if result else "no result")
                continue
            image = staged / f"{shot.id}.png"
            problem = StagedImageValidator(shot).validate(image)
            if problem and args.accept_size and acceptor and image.is_file():
                accepted = acceptor.accept(shot, image)
                if accepted:
                    problem = StagedImageValidator(accepted).validate(image)
            verdicts[shot.id] = (problem is None, problem or result.message)
        return verdicts

    @staticmethod
    def _composites(
        shotlist: ShotList,
        selection: Selection,
        verdicts: dict[str, Verdict],
        staged: Path,
    ) -> None:
        """
        Build each composite whose inputs are valid and validate it.

        Args:
            shotlist: The Shot List.
            selection: The selected Shots.
            verdicts: Updated in place with each composite's verdict.
            staged: The staged directory.

        Side Effects:
            Writes staged composite images.

        """
        builder = CompositeBuilder(shotlist)
        for shot in selection.composites:
            (staged / f"{shot.id}.png").unlink(missing_ok=True)
            bad = [i for i in shot.inputs if not verdicts.get(i, (False, ""))[0]]
            if bad:
                verdicts[shot.id] = (False, f"input not valid: {', '.join(bad)}")
                continue
            try:
                path = builder.build(shot, staged)
            except (ValueError, OSError) as exc:
                verdicts[shot.id] = (False, str(exc))
                continue
            problem = StagedImageValidator(shot).validate(path)
            verdicts[shot.id] = (problem is None, problem or "composite built")

    @staticmethod
    def _print_table(selection: Selection, verdicts: dict[str, Verdict]) -> None:
        """
        Print one line per selected Shot.

        Args:
            selection: The selected Shots.
            verdicts: Each Shot's ``(valid, message)``.

        Side Effects:
            Writes to standard output.

        """
        for shot_id in selection.ids:
            ok, message = verdicts.get(shot_id, (False, "not captured"))
            state = "ok" if ok else "FAILED"
            emit = log.info if ok else log.error
            emit("shot", shot=shot_id, state=state, message=message)

    @staticmethod
    def _print_witness(witness: WitnessReport | None) -> None:
        """
        Print the informational live-file witness line.

        Args:
            witness: The runner's report, if any.

        Side Effects:
            Writes to standard output.

        """
        if witness is None:
            return
        if witness.changed:
            log.warning(
                "live files changed (informational; -shm changes are expected "
                "while the app runs)",
                details=witness.details,
            )
        else:
            log.info("live files unchanged")


def run_capture(args: argparse.Namespace) -> int:
    """
    Run the ``capture`` command with the real runner.

    Args:
        args: Parsed arguments.

    Returns:
        The exit code.

    """
    return CaptureCommand()(args)


def run_promote(args: argparse.Namespace) -> int:
    """
    Run the ``promote`` command: promote what is staged and valid.

    Args:
        args: Parsed arguments with ``repo`` and ``shotlist``.

    Returns:
        ``0`` on success, ``1`` if the Shot List cannot be loaded.

    Side Effects:
        Copies images into the docs and prints the outcome.

    """
    shotlist = _load_shotlist(args, "promote")
    if shotlist is None:
        return 1
    staged = ScratchArea(args.repo / SCRATCH_DIR).staged_dir
    results: dict[str, ShotResult] = {}
    for results_file in sorted(staged.glob("results-*.jsonl")):
        results.update(ResultCollector.read(results_file))
    ids: list[str] = []
    valid: dict[str, bool] = {}
    for shot in shotlist.shots:
        image = staged / f"{shot.id}.png"
        if shot.kind == "manual" or not (image.is_file() or shot.id in results):
            continue
        ids.append(shot.id)
        recorded = results.get(shot.id)
        captured = shot.kind != "window" or (recorded is not None and recorded.ok)
        valid[shot.id] = captured and StagedImageValidator(shot).validate(image) is None
    promoter = Promoter(staged, args.repo / STATIC_DIR, shotlist)
    _write_promote_report(promoter.promote(ids, valid))
    return 0
