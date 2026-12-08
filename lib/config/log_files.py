"""Daily log files that many processes on many hosts can write side by side.

Every process writes its own file, named for the day, the host and the process:
``app.log.<YYYY-MM-DD>.<hostname>.<pid>``. At midnight it moves on to the next day's
file. Nothing is ever renamed, so there is no rotation for processes to race over.
No two processes append to the same file, which a shared NFS volume can't do safely.
Files older than the retention period are deleted by age, which also clears the
files of pods and workers that have since gone away.
"""

import logging
import os
import re
import socket
import threading
import time
from datetime import date, datetime, timedelta
from pathlib import Path

LOG_FILE_PREFIX = "app.log"
_UNSAFE_NAME_CHARS = re.compile(r"[^A-Za-z0-9._-]+")


def log_file_name(day: date, host: str, pid: int) -> str:
    """The file one process writes on *day*. The day comes first, so one day's files sort together."""
    return (
        f"{LOG_FILE_PREFIX}.{day.isoformat()}.{_UNSAFE_NAME_CHARS.sub('-', host)}.{pid}"
    )


def delete_expired_logs(log_dir: Path, retention_days: int, now: float) -> None:
    """Delete log files last written more than *retention_days* ago.

    Best effort: every process runs this, so another one may delete a file first, and a
    file this process can't inspect or delete is left for the next run.
    """
    cutoff = now - retention_days * 86400
    for path in log_dir.glob(f"{LOG_FILE_PREFIX}*"):
        try:
            if path.is_file() and path.stat().st_mtime < cutoff:
                path.unlink()
        except OSError:
            continue


def _day_bounds(day: date) -> tuple[float, float]:
    """Local midnight at the start of *day* and of the day after, as timestamps."""
    start = datetime.combine(day, datetime.min.time())
    return start.timestamp(), (start + timedelta(days=1)).timestamp()


class DailyProcessFileHandler(logging.FileHandler):
    """Writes this process's records to its own file for the record's day.

    The day is the record's local date, like the timestamp the formatter prints, so a
    record made just before midnight and emitted just after still goes to its own day.
    A forked child moves to a file with its own pid on its first record, so no file
    ever gets a second writer. Expired files are deleted in a background thread, once
    per day, so logging never waits on a scan of the shared log directory.
    """

    def __init__(self, log_dir: Path, retention_days: int) -> None:
        self._log_dir = log_dir
        self._retention_days = retention_days
        self._host = socket.gethostname()
        self._pid = os.getpid()
        self._set_day(date.today())
        self._cleaned_day: date | None = None
        self._cleanup: threading.Thread | None = None
        super().__init__(self._path(), encoding="utf-8", delay=True)
        self._clean_up_once_for(self._day, time.time())

    def _set_day(self, day: date) -> None:
        self._day = day
        self._day_starts_at, self._next_day_at = _day_bounds(day)

    def _path(self) -> str:
        return str(self._log_dir / log_file_name(self._day, self._host, self._pid))

    def emit(self, record: logging.LogRecord) -> None:
        # Handler.handle holds the handler's lock here, so switching files is safe.
        # FileHandler.emit opens the file outside its own error handling, so a full or
        # missing volume would raise into the caller: report it like any handler error.
        try:
            in_day = self._day_starts_at <= record.created < self._next_day_at
            if not in_day or os.getpid() != self._pid:
                self._switch_file(record.created)
            super().emit(record)
        except Exception:
            self.handleError(record)

    def _switch_file(self, created: float) -> None:
        day = datetime.fromtimestamp(created).date()
        if self.stream is not None:
            self.stream.close()
            self.stream = None  # type: ignore[assignment]  # FileHandler reopens it on the next emit
        self._pid = os.getpid()
        self._set_day(day)
        self.baseFilename = os.path.abspath(self._path())
        self._clean_up_once_for(day, created)

    def _clean_up_once_for(self, day: date, now: float) -> None:
        """Start the day's cleanup, unless it ran for this day or a later one already."""
        if self._cleaned_day is not None and day <= self._cleaned_day:
            return
        self._cleaned_day = day
        self._cleanup = threading.Thread(
            target=delete_expired_logs,
            args=(self._log_dir, self._retention_days, now),
            name="log-retention",
            daemon=True,
        )
        self._cleanup.start()
