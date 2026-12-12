"""Structured logging: structlog through the stdlib, JSON in production, console in dev."""

import logging
import sys
from logging import Filter, LogRecord
from typing import Any

import structlog
from structlog.contextvars import merge_contextvars
from structlog.dev import ConsoleRenderer, plain_traceback, set_exc_info
from structlog.processors import (
    JSONRenderer,
    TimeStamper,
    UnicodeDecoder,
    add_log_level,
    format_exc_info,
)
from structlog.stdlib import (
    BoundLogger,
    LoggerFactory,
    ProcessorFormatter,
    add_logger_name,
)
from structlog.stdlib import get_logger as get_raw_logger

from cadre import settings


def get_logger(name: str) -> BoundLogger:
    """Return the structured logger for a module."""
    return get_raw_logger(name)


def configure_logging() -> None:
    """Route every logger, uvicorn's included, through one structlog formatter."""
    shared_processors: list[Any] = [
        add_log_level,
        add_logger_name,
        merge_contextvars,
        set_exc_info,
        TimeStamper(fmt="iso"),
        UnicodeDecoder(),
    ]
    if settings.LOG_JSON:
        shared_processors.append(format_exc_info)
        shared_processors.append(format_json)
        formatter = ProcessorFormatter(
            foreign_pre_chain=shared_processors, processor=JSONRenderer()
        )
    else:
        formatter = ProcessorFormatter(
            foreign_pre_chain=shared_processors,
            processor=ConsoleRenderer(exception_formatter=plain_traceback),
        )

    structlog.configure(
        cache_logger_on_first_use=True,
        wrapper_class=BoundLogger,
        processors=shared_processors + [ProcessorFormatter.wrap_for_formatter],
        context_class=dict,
        logger_factory=LoggerFactory(),
    )

    # The application logs each request itself; uvicorn's access log would duplicate it.
    logging.getLogger("uvicorn").handlers = []
    uv_access = logging.getLogger("uvicorn.access")
    uv_access.handlers = []
    uv_access.setLevel(logging.WARNING)
    uv_access.propagate = True
    logging.getLogger("httpcore").setLevel(logging.WARNING)

    out_handler = logging.StreamHandler(sys.stdout)
    out_handler.setLevel(settings.LOG_LEVEL)
    out_handler.addFilter(_MaxLevelFilter(logging.WARNING))
    out_handler.setFormatter(formatter)
    error_handler = logging.StreamHandler(sys.stderr)
    error_handler.setLevel(logging.ERROR)
    error_handler.setFormatter(formatter)

    root_logger = logging.getLogger()
    root_logger.setLevel(settings.LOG_LEVEL)
    root_logger.handlers = [out_handler, error_handler]


def format_json(_: Any, __: Any, event: dict[str, Any]) -> dict[str, Any]:
    """Use the `message` and `severity` keys Google Cloud Logging displays."""
    event["message"] = event.pop("event")
    event["severity"] = str(event.pop("level", "info")).upper()
    return event


class _MaxLevelFilter(Filter):
    def __init__(self, highest_log_level: int) -> None:
        self._highest_log_level = highest_log_level

    def filter(self, record: LogRecord) -> bool:
        return record.levelno <= self._highest_log_level
