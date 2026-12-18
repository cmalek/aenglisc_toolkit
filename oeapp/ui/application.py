import sys

from PySide6.QtCore import QSettings, QTimer
from PySide6.QtGui import QFont, QFontDatabase, QGuiApplication, QIcon
from PySide6.QtWidgets import QApplication, QSystemTrayIcon

from oeapp import __version__
from oeapp.db import resolve_project_db_path
from oeapp.identity import configure_identity
from oeapp.services.logs import configure_logging, get_logger
from oeapp.services.single_instance import LockResult, SingleInstanceGuard
from oeapp.ui.dialogs.instance_lock_notice import InstanceLockNotice
from oeapp.utils import get_resource_path, migrate_legacy_data_path

from .main_window import MainWindow
from .theming import THEME_KEY, apply_theme, migrate_theme_setting

#: Fonts.
FONTS = [
    "assets/Junicode-Regular.ttf",
    "assets/Inter-Regular.ttf",
    "assets/Inter-SemiBold.ttf",
]


def register_fonts() -> dict[str, list[str]]:
    """
    Register the bundled application fonts with Qt.

    Side Effects:
        Adds each existing font file in :data:`FONTS` to the application font
        database.

    Returns:
        A mapping of each registered font path to the families it provides.

    """
    registered: dict[str, list[str]] = {}
    for font in FONTS:
        font_path = get_resource_path(font)
        if not font_path.exists():
            continue
        font_id = QFontDatabase.addApplicationFont(str(font_path))
        if font_id != -1:
            registered[font] = QFontDatabase.applicationFontFamilies(font_id)
    return registered


def apply_ui_font(app: QApplication) -> None:
    """
    Make Inter the application default family, keeping the current size.

    Args:
        app: The running application.

    Side Effects:
        Replaces the application default font.

    """
    font = QFont(app.font())
    font.setFamily("Inter")
    app.setFont(font)


#: The instance guard, kept for the life of the process so its lock is held and
#: the ``aboutToQuit`` connection stays alive. ``None`` until the lock is taken.
_guard: SingleInstanceGuard | None = None


def begin_session(app: QApplication) -> SingleInstanceGuard:
    """
    Take the instance lock, then prepare the data directory and logging.

    Order matters (ADR 0020 D3): a launch that cannot take the lock must not
    rename the legacy data directory, create the log folder or write a log
    line, because another copy may be using them.

    Args:
        app: The running application; the lock is released when it quits.

    Side Effects:
        Renames the legacy Linux data directory when needed, configures
        logging and writes the first log line. When the lock cannot be taken,
        prints one line to stderr, shows a dialog and exits with status 1.

    Returns:
        The guard holding the lock.

    """
    global _guard  # noqa: PLW0603
    guard = SingleInstanceGuard(
        SingleInstanceGuard.lock_path_for(resolve_project_db_path())
    )
    result = guard.acquire()
    if result is not LockResult.ACQUIRED:
        notice = InstanceLockNotice(guard, result)
        print(notice.stderr_line(), file=sys.stderr)  # noqa: T201
        notice.show()
        sys.exit(1)
    _guard = guard
    app.aboutToQuit.connect(guard.release)
    migrate_legacy_data_path()  # must precede anything that creates the data dir
    configure_logging()
    get_logger(__name__).info("Application starting")
    return guard


def create_application() -> QApplication:
    """
    Create the application.

    Returns:
        The computed value.

    """
    configure_identity()

    app = QApplication(sys.argv)
    begin_session(app)
    settings = QSettings()
    apply_theme(migrate_theme_setting(settings))
    # Create the icon
    icon_path = get_resource_path("assets/logo.icns")
    icon = QIcon(str(icon_path))
    # Create the tray
    tray = QSystemTrayIcon()
    tray.setIcon(icon)
    tray.setVisible(True)
    tray.showMessage(
        "Ænglisc Toolkit",
        "Welcome to Ænglisc Toolkit",
        QSystemTrayIcon.MessageIcon.Information,
        5000,
    )

    # Set the organization and application name
    app.setApplicationName("Ænglisc Toolkit")
    app.setApplicationVersion(__version__)

    # Set display name for macOS menu bar
    # Note: Process name should already be set at module level for best results
    QGuiApplication.setApplicationDisplayName("Ænglisc Toolkit")

    # Set application icon
    logo_path = get_resource_path("assets/logo.png")
    if logo_path.exists():
        app.setWindowIcon(QIcon(str(logo_path)))

    register_fonts()
    apply_ui_font(app)

    window = MainWindow()
    window.show()

    # Show startup dialog after window is displayed
    # Use QTimer to ensure it runs after the event loop starts

    QTimer.singleShot(0, window._show_startup_dialog)
    return app


def build_app_for_capture(theme: str) -> tuple[QApplication, MainWindow]:
    """
    Build the application and main window for screenshot capture (ADR 0036 D6).

    Unlike :func:`create_application` this takes no instance lock, runs no
    legacy migration, configures no logging, creates no tray icon and schedules
    no startup dialog. The caller is responsible for isolation.

    Args:
        theme: The theme setting to store and apply (``light``, ``dim``, ``dark`` ...).

    Side Effects:
        Creates the ``QApplication`` when none exists, registers fonts, writes
        the theme key to ``QSettings``, applies the theme and shows a window.

    Returns:
        The application and the shown main window.

    """
    app = QApplication.instance()
    if not isinstance(app, QApplication):
        app = QApplication(sys.argv)
    register_fonts()
    apply_ui_font(app)
    QSettings().setValue(THEME_KEY, theme)
    apply_theme(theme)
    window = MainWindow()
    window.show()
    return app, window
