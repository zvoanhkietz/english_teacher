"""structlog configuration. Event names are `group.action`; never log speech text at INFO."""

from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

import structlog

# TUTOR_LOG_FILE (Docker: data/server.log in the volume) keeps at most this much, in turns
LOG_FILE_BYTES = 10 * 1024 * 1024
LOG_FILE_BACKUPS = 5
# libraries that log every request at INFO: the app asks the speech service for /health every
# 2 s (43,000 lines a day pushed the lessons' events out of the rotated file); warnings remain
QUIET_LIBRARIES = ("httpx", "httpcore")


def configure_logging(level: str = "INFO", log_file: Path | None = None) -> None:
    """Our events and the libraries' messages to stdout, and to `log_file` when one is given:
    in a container stdout goes away with the container on each deploy."""
    handlers: list[logging.Handler] = [logging.StreamHandler(sys.stdout)]
    if log_file is not None:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        handlers.append(
            RotatingFileHandler(
                log_file, maxBytes=LOG_FILE_BYTES, backupCount=LOG_FILE_BACKUPS, encoding="utf-8"
            )
        )
    logging.basicConfig(format="%(message)s", level=level, handlers=handlers, force=True)
    for name in QUIET_LIBRARIES:
        logging.getLogger(name).setLevel(logging.WARNING)
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="%Y-%m-%d %H:%M:%S.%f", utc=False),
            structlog.dev.ConsoleRenderer(colors=False),
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.make_filtering_bound_logger(logging.getLevelName(level)),
        cache_logger_on_first_use=True,
    )
