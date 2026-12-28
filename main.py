"""Application entry point for the Engauge Digitizer Clone.

Usage:
    python main.py [optional_image_path]
"""

from __future__ import annotations

import ctypes
import logging
import sys
from pathlib import Path
from types import TracebackType

from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QApplication, QMessageBox

import config
from controllers.app_controller import AppController
from services.logger import get_logger, setup_logging
from ui.i18n import load_saved_language, set_language
from ui.main_window import MainWindow
from ui.styles import apply_theme, load_saved_theme

PROJECT_ROOT = Path(__file__).resolve().parent


def resource_path(relative_path: str) -> Path:
    """Resolve bundled resource paths for both source and PyInstaller --onefile runs."""
    base_dir = Path(getattr(sys, "_MEIPASS", PROJECT_ROOT))
    return base_dir / relative_path


def _set_windows_app_id() -> None:
    """Set an explicit AppUserModelID on Windows so the taskbar uses the app icon."""
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            "EngaugeDigitizer.Clone.1.0"
        )
    except Exception:
        pass


def _install_exception_hook(logger: logging.Logger) -> None:
    """Log unhandled exceptions and show them instead of aborting the Qt event loop."""

    def handle_exception(
        exc_type: type[BaseException],
        exc_value: BaseException,
        exc_traceback: TracebackType | None,
    ) -> None:
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_traceback)
            return
        logger.critical("Unhandled exception", exc_info=(exc_type, exc_value, exc_traceback))
        if QApplication.instance() is not None:
            QMessageBox.critical(
                None,
                "Unexpected Error",
                f"An unexpected error occurred:\n\n{exc_value}\n\n"
                "See the log file for details.",
            )

    sys.excepthook = handle_exception


def main(argv: list[str] | None = None) -> int:
    """Create the application, main window, and controller, then run the event loop."""
    args = list(sys.argv if argv is None else argv)

    setup_logging(log_file=PROJECT_ROOT / config.LOG_DIR_NAME / config.LOG_FILE_NAME)
    logger = get_logger("main")
    _install_exception_hook(logger)

    _set_windows_app_id()
    app = QApplication(args)
    app.setApplicationName(config.APP_NAME)
    app.setApplicationVersion(config.APP_VERSION)
    set_language(load_saved_language())
    apply_theme(app, load_saved_theme())

    icon_path = resource_path("assets/logo.ico")
    app_icon = QIcon(str(icon_path)) if icon_path.is_file() else QIcon()
    if not app_icon.isNull():
        app.setWindowIcon(app_icon)

    controller = AppController()
    window = MainWindow(controller)
    if not app_icon.isNull():
        window.setWindowIcon(app_icon)
    window.show()

    if len(args) > 1:
        window.open_image_path(args[1])

    logger.info("%s started.", config.WINDOW_TITLE)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
