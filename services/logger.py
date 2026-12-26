"""Centralized standard-library logging configuration for the application."""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

from config import (
    DEFAULT_LOG_LEVEL,
    LOG_BACKUP_COUNT,
    LOG_DATE_FORMAT,
    LOG_FORMAT,
    LOG_MAX_BYTES,
    LOGGER_ROOT_NAME,
)


def setup_logging(
    level: int | str = DEFAULT_LOG_LEVEL,
    log_file: Path | str | None = None,
    enable_console: bool = True,
) -> logging.Logger:
    """Configure and return the root application logger.

    Existing handlers on the application logger are cleared before attaching
    new ones so repeated calls remain idempotent.

    Args:
        level: Logging level (e.g., logging.INFO or "DEBUG").
        log_file: Optional path to a rotating UTF-8 log file.
        enable_console: Whether to attach a console StreamHandler.

    Returns:
        The configured root application logger instance.
    """
    logger = logging.getLogger(LOGGER_ROOT_NAME)
    logger.setLevel(level)
    logger.propagate = False

    # Clear previously attached handlers to avoid duplicate log entries.
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()

    formatter = logging.Formatter(fmt=LOG_FORMAT, datefmt=LOG_DATE_FORMAT)

    if enable_console:
        console_handler = logging.StreamHandler()
        console_handler.setLevel(level)
        console_handler.setFormatter(formatter)
        logger.addHandler(console_handler)

    if log_file is not None:
        log_path = Path(log_file)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        file_handler = RotatingFileHandler(
            filename=log_path,
            maxBytes=LOG_MAX_BYTES,
            backupCount=LOG_BACKUP_COUNT,
            encoding="utf-8",
        )
        file_handler.setLevel(level)
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)

    return logger


def get_logger(name: str) -> logging.Logger:
    """Return a module logger namespaced under the root application logger.

    Args:
        name: Typically ``__name__`` of the calling module.

    Returns:
        A child logger under the application's logging hierarchy.
    """
    if name == LOGGER_ROOT_NAME or name.startswith(f"{LOGGER_ROOT_NAME}."):
        return logging.getLogger(name)
    return logging.getLogger(f"{LOGGER_ROOT_NAME}.{name}")
