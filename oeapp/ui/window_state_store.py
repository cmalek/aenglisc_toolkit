"""Persist and restore the main window's geometry and splitter layout."""

from collections.abc import Callable
from typing import TYPE_CHECKING, Final

from PySide6.QtCore import QByteArray, QSettings

from oeapp.services.logs import get_logger
from oeapp.ui.screen_fit import ScreenFit

if TYPE_CHECKING:
    from PySide6.QtWidgets import QMainWindow, QSplitter

#: Module logger.
logger = get_logger(__name__)

#: ``QSettings`` key holding ``QMainWindow.saveGeometry()``.
GEOMETRY_KEY: Final[str] = "window/geometry"
#: ``QSettings`` key holding the main splitter's ``saveState()``.
SPLITTER_KEY: Final[str] = "window/splitter"


class WindowStateStore:
    """
    Save, restore and reset a window's geometry and splitter in ``QSettings``.

    Each key restores independently, so one bad value never discards the
    other. Restoring never leaves the window larger than its screen.

    Args:
        window: the window whose geometry is stored
        splitter: the splitter whose sizes are stored
        settings: the settings object to read and write
        apply_defaults: called by ``reset`` to reapply the default layout

    """

    def __init__(
        self,
        window: "QMainWindow",
        splitter: "QSplitter",
        settings: QSettings,
        apply_defaults: Callable[[], None],
    ) -> None:
        """
        Initialize the instance.

        Args:
            window: the window whose geometry is stored
            splitter: the splitter whose sizes are stored
            settings: the settings object to read and write
            apply_defaults: called by ``reset`` to reapply the default layout

        """
        #: The window whose geometry is stored.
        self.window = window
        #: The splitter whose sizes are stored.
        self.splitter = splitter
        #: The settings object that holds the saved layout.
        self.settings = settings
        #: Reapplies the default layout.
        self.apply_defaults = apply_defaults

    def save(self) -> None:
        """
        Write the current geometry and splitter state.

        Side Effects:
            Writes two settings keys and syncs them to disk. A failure,
            whether raised or reported by ``QSettings.status()``, is logged
            and never raised, so shutdown can continue.
        """
        try:
            self.settings.setValue(GEOMETRY_KEY, self.window.saveGeometry())
            self.settings.setValue(SPLITTER_KEY, self.splitter.saveState())
            self.settings.sync()
        except Exception:
            logger.warning("window_state_save_failed", exc_info=True)
            return
        # QSettings reports a failed write through status(), not an exception.
        if self.settings.status() != QSettings.Status.NoError:
            logger.warning(
                "window_state_save_failed", status=str(self.settings.status())
            )

    def restore(self) -> None:
        """
        Apply saved geometry, fit it to the screen, then apply the splitter.

        Side Effects:
            Moves and resizes the window and resizes the splitter. A missing
            or rejected value leaves that part at its current default.
        """
        geometry = self._read_bytes(GEOMETRY_KEY)
        if geometry is not None and self.window.restoreGeometry(geometry):
            frame = ScreenFit.for_widget(self.window).clamp(self.window.frameGeometry())
            self.window.setGeometry(frame)
        state = self._read_bytes(SPLITTER_KEY)
        if state is not None:
            width = self.window.width()
            self.splitter.restoreState(state)
            self._scale_splitter_to(width)

    def _scale_splitter_to(self, width: int) -> None:
        """
        Shrink restored splitter sizes that came from a wider window.

        Saved sizes are absolute pixels. Restored into a narrower window
        they would take the sidebar's pixels, not its share.

        Args:
            width: the window width the sizes must fit in

        """
        sizes = self.splitter.sizes()
        total = sum(sizes)
        if 0 < width < total:
            self.splitter.setSizes([size * width // total for size in sizes])

    def reset(self) -> None:
        """
        Forget the saved layout and reapply the defaults.

        Side Effects:
            Leaves maximized or full-screen state, removes both settings
            keys and syncs, and calls ``apply_defaults``.
        """
        self.window.showNormal()
        self.settings.remove(GEOMETRY_KEY)
        self.settings.remove(SPLITTER_KEY)
        self.settings.sync()
        self.apply_defaults()

    def _read_bytes(self, key: str) -> QByteArray | None:
        """
        Read a setting that must hold bytes.

        Args:
            key: the settings key

        Returns:
            The value as ``QByteArray``, or ``None`` when it is missing,
            empty, or any other type.

        """
        value = self.settings.value(key)
        if isinstance(value, QByteArray) and not value.isEmpty():
            return value
        if isinstance(value, bytes) and value:
            return QByteArray(value)
        return None
