"""Application entry point for the Engauge Digitizer Clone.

Usage:
    python main.py [optional_image_path]
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path
from types import TracebackType

from PyQt6.QtWidgets import QApplication, QMessageBox

import config
from controllers.app_controller import AppController
from services.logger import get_logger, setup_logging
from ui.i18n import load_saved_language, set_language
from ui.main_window import MainWindow
from ui.styles import apply_theme, load_saved_theme

PROJECT_ROOT = Path(__file__).resolve().parent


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

    app = QApplication(args)
    app.setApplicationName(config.APP_NAME)
    app.setApplicationVersion(config.APP_VERSION)
    set_language(load_saved_language())
    apply_theme(app, load_saved_theme())

    controller = AppController()
    window = MainWindow(controller)
    window.show()

    if len(args) > 1:
        window.open_image_path(args[1])

    logger.info("%s started.", config.WINDOW_TITLE)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
