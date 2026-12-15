"""Run one Shot's scene against the real main window (ADR 0036, D1/D3)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, cast

from oeapp.db import ui_db_busy
from PySide6.QtCore import QPoint, QRect, Qt, QTimer
from PySide6.QtGui import QCursor, QScreen

from qtscreenshotter.scenes import get_scene
from qtscreenshotter.shotlist import FALLBACK_WINDOW
from qtscreenshotter.worker.context import SceneTimeout

if TYPE_CHECKING:
    from collections.abc import Callable

    from PySide6.QtGui import QImage
    from PySide6.QtWidgets import QMainWindow

    from qtscreenshotter.scenes import SceneFn
    from qtscreenshotter.worker.context import SceneContext
    from qtscreenshotter.worker.pump import PopupCloser

#: Pause after the window is placed and activated, in milliseconds.
WINDOW_SETTLE_MS = 300

#: Pause before grabbing a returned rectangle, after the UI went quiet.
GRAB_SETTLE_MS = 100

#: Longest wait for background DB work and status messages to clear.
UI_QUIET_TIMEOUT_MS = 10_000

#: Distance in points from the screen corner where the pointer is parked,
#: so it hovers nothing and does not trigger a macOS hot corner.
POINTER_INSET = 2


class ShotError(RuntimeError):
    """Raised when one Shot cannot be captured; the worker goes on to the next."""


class WindowSizeError(RuntimeError):
    """Raised when the main window cannot take a Shot's window size."""


class ProjectNotOpenError(RuntimeError):
    """Raised when the located project is not open after loading it."""


class SceneWatchdog:
    """
    Fail a scene that outlives its time limit inside a nested event loop.

    On expiry it closes the active popup or modal so the scene's ``exec()``
    returns. A scene stuck in plain Python never yields to the event loop;
    only the parent process's timeout can stop it.

    Args:
        timeout_ms: The scene's time limit.
        closer: Closes popups and modals.

    """

    def __init__(self, timeout_ms: int, closer: PopupCloser) -> None:
        """
        Arm (but do not start) the timer.

        Args:
            timeout_ms: The scene's time limit.
            closer: Closes popups and modals.

        """
        #: The scene's time limit in milliseconds.
        self.timeout_ms = timeout_ms
        #: Closes popups and modals.
        self.closer = closer
        #: Whether the limit passed while the scene ran.
        self.expired = False
        #: Fires once at the limit.
        self._timer = QTimer()
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._expire)

    def start(self) -> None:
        """
        Start the countdown.

        Side Effects:
            Starts the timer.

        """
        self._timer.start(self.timeout_ms)

    def stop(self) -> None:
        """
        Cancel the countdown.

        Side Effects:
            Stops the timer.

        """
        self._timer.stop()

    def _expire(self) -> None:
        """
        Timer slot: mark the scene failed and close what it opened.

        Side Effects:
            Closes popups and modals.

        """
        self.expired = True
        self.closer.close_all()


class SceneRunner:
    """
    Take one Shot: place the window, open the location, run the scene, grab.

    Every failure, including a :class:`~qtscreenshotter.worker.grab.GrabError`
    or an exception in the scene, is raised as :class:`ShotError` so the
    worker can carry on with the next Shot.

    Args:
        context: The Shot's scene context.

    Keyword Args:
        default_window: Shot List default window size, used when the Shot has
            no ``window_size``.
        scene_timeout_s: The scene's time limit in seconds.
        scenes: Looks a scene up by name.
        on_stage: Called with a stage name (``project-loaded``,
            ``scene-started``, ``grab-done``) as the Shot progresses, so the
            parent can tell a slow Shot from a hung one.

    """

    def __init__(
        self,
        context: SceneContext,
        *,
        default_window: tuple[int, int] = FALLBACK_WINDOW,
        scene_timeout_s: float = 60,
        scenes: Callable[[str], SceneFn] = get_scene,
        on_stage: Callable[[str], None] | None = None,
    ) -> None:
        """
        Store the context and limits.

        Args:
            context: The Shot's scene context.

        Keyword Args:
            default_window: Shot List default window size, used when the Shot
                has no ``window_size``.
            scene_timeout_s: The scene's time limit in seconds.
            scenes: Looks a scene up by name.
            on_stage: Called with a stage name as the Shot progresses.

        """
        #: The Shot's scene context.
        self.context = context
        #: Shot List default window size.
        self.default_window = default_window
        #: The scene's time limit in seconds.
        self.scene_timeout_s = scene_timeout_s
        #: Looks a scene up by name.
        self.scenes = scenes
        #: Called with a stage name as the Shot progresses.
        self.on_stage = on_stage or (lambda _stage: None)

    @property
    def window(self) -> QMainWindow:
        """
        The main window being driven.

        Returns:
            The context's window.

        """
        return cast("QMainWindow", self.context.window)

    def run(self) -> QImage:
        """
        Capture the Shot.

        Returns:
            The captured image.

        Raises:
            ShotError: If any step fails; the cause is chained.

        Side Effects:
            Moves, resizes and drives the main window; moves the pointer;
            reports each stage to :attr:`on_stage`.

        """
        shot = self.context.shot
        try:
            self._check_guard()
            self.prepare_window()
            self._check_guard()
            self.open_location()
            self._check_guard()
            self._check_project_open()
            self.on_stage("project-loaded")
            # Loading a project can raise the minimum size; re-place and recheck.
            self.place_window()
            self.wait_until_quiet()
            self._check_guard()
            # macOS can clamp the size asynchronously; recheck after settling.
            self._check_size()
            self.on_stage("scene-started")
            image = self._run_scene()
        except Exception as exc:
            msg = f"Shot {shot.id!r} failed: {exc}"
            raise ShotError(msg) from exc
        self.on_stage("grab-done")
        return image

    def _check_guard(self) -> None:
        """
        Fail if the guard closed a dialog nobody asked for.

        Raises:
            UnexpectedDialogError: If one appeared since the last check.

        """
        if self.context.guard is not None:
            self.context.guard.raise_if_tripped()

    def _check_project_open(self) -> None:
        """
        Fail unless the window reports the located project as open.

        A window without an ``app_context`` (a test stand-in) is not checked.

        Raises:
            ProjectNotOpenError: If another or no project is open.

        """
        app_context = getattr(self.window, "app_context", None)
        if app_context is None:
            return
        wanted = self.context.location.project
        current = app_context.current_project_id
        if current != wanted.id:
            msg = (
                f"Project {wanted.name!r} (id {wanted.id}) is not open in the "
                f"window after loading; the open project id is {current!r}"
            )
            raise ProjectNotOpenError(msg)

    def prepare_window(self) -> None:
        """
        Place the window, park the pointer, activate it and settle.

        Side Effects:
            Shows, resizes, moves, activates and raises the window; moves the
            pointer; runs the event loop.

        Raises:
            WindowSizeError: If the window cannot take the requested size.
            SceneTimeout: If background work or a status message does not
                clear in time.

        """
        window = self.window
        window.setWindowState(Qt.WindowState.WindowNoState)
        if not window.isVisible():
            window.show()
        self.place_window()
        screen = self.target_screen
        corner = screen.geometry().bottomRight()
        QCursor.setPos(screen, corner - QPoint(POINTER_INSET, POINTER_INSET))
        window.activateWindow()
        window.raise_()
        self.context.pump.wait_idle()
        self.context.pump.settle(WINDOW_SETTLE_MS)
        self.wait_until_quiet()
        self._check_size()

    def place_window(self) -> None:
        """
        Size the window and move it to the top-left of the target screen.

        The window takes the Shot's ``window_size`` (or the list default),
        never the capture size, which is only the grabbed rectangle. It moves
        to :attr:`target_screen` before resizing, so a smaller screen it
        started on cannot clamp the size.

        Side Effects:
            Resizes and moves the window; runs the event loop.

        Raises:
            WindowSizeError: If the window cannot take the requested size.

        """
        window = self.window
        window.move(self.target_screen.availableGeometry().topLeft())
        window.resize(*self._window_size())
        window.move(self.target_screen.availableGeometry().topLeft())
        self.context.pump.wait_idle()
        self._check_size()

    @property
    def target_screen(self) -> QScreen:
        """
        The screen the window is placed and captured on.

        Returns:
            The grabber's screen when it is a real ``QScreen`` (the 2x
            screen on a multi-display desk), else the window's screen.

        """
        screen = self.context.grabber.screen
        if isinstance(screen, QScreen):
            return screen
        return self.window.screen()

    def _window_size(self) -> tuple[int, int]:
        """
        Return the declared main-window size for the Shot.

        Returns:
            The Shot's ``window_size``, else the Shot List default.

        """
        return self.context.shot.window_size or self.default_window

    def _check_size(self) -> None:
        """
        Fail if the window does not have the declared size.

        Raises:
            WindowSizeError: If a minimum size or the screen constrained it.

        """
        width, height = self._window_size()
        size = self.window.size()
        if (size.width(), size.height()) != (width, height):
            msg = (
                f"Window could not be sized to {width}x{height}pt; it is "
                f"{size.width()}x{size.height()}pt (minimum size or screen limit)"
            )
            raise WindowSizeError(msg)

    def open_location(self) -> None:
        """
        Load the located project and navigate to its sentence, if any.

        Side Effects:
            Loads the project into the window and shows the sentence.

        """
        location = self.context.location
        window = cast("Any", self.window)
        window.load_project(location.project)
        if location.sentence_id is None:
            return
        assert location.chapter_id is not None  # noqa: S101 - set with sentence
        assert location.section_id is not None  # noqa: S101 - set with sentence
        window.project_ui.navigate_to_sentence(
            location.chapter_id, location.section_id, location.sentence_id
        )

    def wait_until_quiet(self) -> None:
        """
        Wait for idle, no background DB job and an empty status bar.

        Raises:
            SceneTimeout: If they do not clear in time.

        Side Effects:
            Runs the event loop.

        """
        pump = self.context.pump
        pump.wait_idle()
        if not pump.wait_until(self._quiet, UI_QUIET_TIMEOUT_MS):
            message = self.window.statusBar().currentMessage()
            msg = (
                f"UI did not settle within {UI_QUIET_TIMEOUT_MS} ms "
                f"(db busy: {ui_db_busy()}, status bar: {message!r})"
            )
            raise SceneTimeout(msg)

    def _quiet(self) -> bool:
        """
        Return whether no DB job runs and the status bar is empty.

        Returns:
            True when quiet.

        """
        return not ui_db_busy() and not self.window.statusBar().currentMessage()

    def _run_scene(self) -> QImage:
        """
        Run the scene under the watchdog and return its image.

        Returns:
            The grabbed rectangle, or the image the scene captured itself.

        Raises:
            SceneTimeout: If the watchdog expired or nothing was captured.
            UnexpectedDialogError: If a dialog the scene did not expect
                appeared (it was closed at once).

        """
        shot = self.context.shot
        if shot.scene is None:
            msg = "Shot has no scene"
            raise SceneTimeout(msg)
        scene = self.scenes(shot.scene)
        watchdog = SceneWatchdog(int(self.scene_timeout_s * 1000), self.context.closer)
        watchdog.start()
        try:
            result = scene(self.context)
        except Exception as exc:
            if watchdog.expired:
                raise self._timeout() from exc
            # A closed unexpected dialog explains the scene's failure best.
            self._check_guard()
            raise
        finally:
            watchdog.stop()
        if watchdog.expired:
            raise self._timeout()
        self._check_guard()
        if isinstance(result, QRect):
            # A late status message must not be grabbed with the window; once
            # it has cleared, let the repaint that removes it happen.
            self.wait_until_quiet()
            self.context.pump.wait_idle()
            self.context.pump.settle(GRAB_SETTLE_MS)
            self._check_guard()
            return self.context.grabber.grab(result)
        if self.context.captured is None:
            msg = "Scene returned no rectangle and captured nothing"
            raise SceneTimeout(msg)
        return self.context.captured

    def _timeout(self) -> SceneTimeout:
        """
        Build the watchdog's timeout error.

        Returns:
            The error naming the scene and limit.

        """
        return SceneTimeout(
            f"Scene {self.context.shot.scene!r} timed out after "
            f"{self.scene_timeout_s:g} s"
        )
