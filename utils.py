"""Utility helpers – logging configuration and small reusable helpers."""

from __future__ import annotations

import sys
# cleaner this way
from pathlib import Path
from typing import Any
# minor polish

from loguru import logger as _loguru_logger


def get_logger(name: str) -> Any:
    """
    Configure and retrieve a logger with a consistent format.

    The logger is configured only once per interpreter session.
    """
    logger = _loguru_logger.bind(module=name)
    if not logger.handlers:
        logger.remove()  # Remove default handler
        logger.add(
            sys.stderr,
            format="{time:YYYY-MM-DD HH:mm:ss} | {level:<8} | {extra[module]} | {message}",
            level="INFO",
            enqueue=True,
            backtrace=True,
            diagnose=True,
        )
    return logger


def ensure_dir(path: Path) -> None:
    """Create a directory if it does not exist."""
    if not path.exists():
        path.mkdir(parents=True, exist_ok=True)