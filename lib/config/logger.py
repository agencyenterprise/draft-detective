"""Logging configuration for the application.

Provides centralized logging setup with support for rich console output
or simple stdout/stderr handlers based on environment configuration.
Always writes logs to daily files under FILE_UPLOADS_MOUNT_PATH/logs, one per process.
"""

import logging
import re
import sys
import warnings
from pathlib import Path

from rich.logging import RichHandler

from lib.config.env import config as env_config
from lib.config.log_files import DailyProcessFileHandler

logger = logging.getLogger(__name__)

_HEALTH_PATH = "/api/health"
_HEALTH_METHODS = ("GET", "HEAD")
# Credentials a URL carries: a share link's token, in its path on the public
# share route or as a query parameter elsewhere, and a sign-in code.
_SECRETS_IN_URL = re.compile(
    r"(/api/public/share/|[?&](?:share_token|code|token|access_token)=)[^/?&#]*"
)
_UVICORN_LOGGERS = ("uvicorn", "uvicorn.error", "uvicorn.access")


class _MaxLevelFilter(logging.Filter):
    """Filter that only allows records below a certain level."""

    def __init__(self, max_level: int):
        super().__init__()
        self.max_level = max_level

    def filter(self, record: logging.LogRecord) -> bool:
        return record.levelno < self.max_level


class _AccessLineFilter(logging.Filter):
    """Tidy uvicorn's request lines before any handler writes them.

    Credentials in a URL's query are masked, since these lines reach the daily
    log files admins download. Health checks drop to DEBUG, so they show only
    when DEBUG is on: the load balancer and Docker ask for /api/health several
    times a minute, which otherwise makes up most of an idle API's log.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        # uvicorn's request line: (client, method, path, HTTP version, status)
        if not (isinstance(record.args, tuple) and len(record.args) == 5):
            return True
        client, method, path, version, status = record.args
        if isinstance(path, str):
            path = _SECRETS_IN_URL.sub(r"\1[redacted]", path)
            record.args = (client, method, path, version, status)
        if method not in _HEALTH_METHODS or path != _HEALTH_PATH:
            return True
        record.levelno, record.levelname = logging.DEBUG, "DEBUG"
        return logging.getLogger(record.name).isEnabledFor(logging.DEBUG)


def _route_uvicorn_through_root() -> None:
    """Give uvicorn's lines the app's format and handlers instead of its own.

    Run from the uvicorn CLI, uvicorn sets up these loggers with handlers of its
    own; dropping them lets the lines propagate to the root logger's handlers.
    uvicorn's --no-access-log leaves the access logger with neither handlers nor
    propagation, and it stays that way.
    """
    access = logging.getLogger("uvicorn.access")
    access_on = bool(access.handlers) or access.propagate
    for name in _UVICORN_LOGGERS:
        if name == access.name and not access_on:
            continue
        uvicorn_logger = logging.getLogger(name)
        uvicorn_logger.handlers.clear()
        uvicorn_logger.propagate = True
    if access_on and not any(isinstance(f, _AccessLineFilter) for f in access.filters):
        access.addFilter(_AccessLineFilter())


def _apply_log_level(level_name: str | None) -> None:
    """Set the lowest level the app's own code and the request log write (LOG_LEVEL).

    Libraries stay at the root's INFO: at DEBUG they would bury the app's lines.
    At DEBUG the request log includes health checks. The daily log files keep
    INFO and above whatever the level. Unset, nothing changes: the app follows
    the root's INFO and the request log uvicorn's --log-level.
    """
    if level_name is None:
        return
    level = logging.getLevelNamesMapping()[level_name]
    logging.getLogger("lib").setLevel(level)
    logging.getLogger("uvicorn.access").setLevel(level)


def setup_logger() -> None:
    """Configure the root logger with appropriate handlers and filters.

    Sets up logging based on the LOG_RICH_HANDLER environment configuration:
    - If enabled, uses RichHandler for colorized console output with tracebacks
    - If disabled, uses simple stdout/stderr handlers with standard formatting

    Also suppresses noisy logs from OpenTelemetry, LangChain, and SQLAlchemy.
    """
    root_logger = logging.getLogger()
    root_logger.setLevel(logging.INFO)
    _apply_log_level(env_config.LOG_LEVEL)

    if env_config.LOG_RICH_HANDLER:
        _attach_rich_handler(root_logger)
        logger.info("Using rich handler for logging")
    else:
        _attach_simple_stdout_stderr_handlers(root_logger)
        logger.info("Using simple stdout/stderr handlers for logging")

    _attach_file_handler(root_logger)
    _route_uvicorn_through_root()
    logger.info(
        "File logging enabled, writing to %s/logs",
        env_config.FILE_UPLOADS_MOUNT_PATH,
    )

    # Suppress Pydantic serialization warnings for workflow_type enum mismatches
    # (old workflow types stored in DB that no longer match the current enum)
    warnings.filterwarnings("ignore", message="Pydantic serializer warnings")

    # Suppress noisy OpenTelemetry errors for trace export failures
    # These don't affect the actual workflow execution, they're just telemetry issues
    logging.getLogger("opentelemetry.sdk._shared_internal").setLevel(logging.CRITICAL)
    logging.getLogger("opentelemetry.exporter.otlp").setLevel(logging.CRITICAL)
    logging.getLogger("opentelemetry.exporter.otlp.proto.http").setLevel(
        logging.CRITICAL
    )

    # Debug fastmcp context to client logging
    logging.getLogger(name="fastmcp.server.context.to_client").setLevel(logging.DEBUG)

    # Suppress noisy langchain text splitter warnings
    logging.getLogger("langchain_text_splitters.base").setLevel(logging.ERROR)

    # Suppress noisy logs from sqlalchemy
    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)


def _attach_rich_handler(logger: logging.Logger) -> None:
    """Attach a RichHandler to the logger for colorized console output.

    Args:
        logger: The logger instance to attach the handler to.
    """
    rich_handler = RichHandler(
        rich_tracebacks=True,
        show_time=True,
        show_path=True,
        log_time_format="%d/%m %H:%M:%S",
    )
    logger.addHandler(rich_handler)


def _attach_simple_stdout_stderr_handlers(logger: logging.Logger) -> None:
    """Attach stdout and stderr handlers to the logger.

    Configures logging to send INFO/DEBUG messages to stdout and
    WARNING/ERROR/CRITICAL messages to stderr.

    Args:
        logger: The logger instance to attach the handlers to.
    """
    formatter = logging.Formatter(
        fmt="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    stdout_handler = logging.StreamHandler(sys.stdout)
    stdout_handler.setLevel(logging.DEBUG)
    stdout_handler.addFilter(_MaxLevelFilter(logging.WARNING))
    stdout_handler.setFormatter(formatter)
    logger.addHandler(stdout_handler)

    stderr_handler = logging.StreamHandler(sys.stderr)
    stderr_handler.setLevel(logging.WARNING)
    stderr_handler.setFormatter(formatter)
    logger.addHandler(stderr_handler)


def _attach_file_handler(logger: logging.Logger) -> None:
    """Attach a handler that writes this process's own daily log file.

    The API runs several workers per pod and several pods on one shared volume,
    so each process writes its own file and keeps 90 days of them (see
    ``lib/config/log_files.py``). The log directory is created if it does not exist.

    Args:
        logger: The logger instance to attach the handler to.
    """
    log_dir = Path(env_config.FILE_UPLOADS_MOUNT_PATH) / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)

    file_handler = DailyProcessFileHandler(log_dir, retention_days=90)
    file_handler.setLevel(logging.INFO)
    file_handler.setFormatter(
        logging.Formatter(
            fmt="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
    )
    logger.addHandler(file_handler)
