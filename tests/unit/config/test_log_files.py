"""Per-process daily log files: each process writes its own file, and no file is ever renamed."""

import logging
import os
import subprocess
import sys
import textwrap
import time
from datetime import date, datetime
from pathlib import Path
from unittest.mock import patch

from lib.config.log_files import (
    DailyProcessFileHandler,
    delete_expired_logs,
    log_file_name,
)

DAY1 = date(2026, 12, 3)
DAY2 = date(2026, 12, 4)


def _at(day: date, hour: int) -> float:
    return datetime(day.year, day.month, day.day, hour).timestamp()


def _record(created: float, msg: str) -> logging.LogRecord:
    return logging.makeLogRecord(
        {"msg": msg, "levelno": logging.INFO, "levelname": "INFO", "created": created}
    )


def _handler(log_dir: Path, today: date = DAY1) -> DailyProcessFileHandler:
    with patch("lib.config.log_files.date") as fake_date:
        fake_date.today.return_value = today
        handler = DailyProcessFileHandler(log_dir, retention_days=90)
    handler.setFormatter(logging.Formatter("%(message)s"))
    return handler


def test_log_file_name_puts_the_day_first_and_cleans_the_host():
    assert (
        log_file_name(DAY1, "api-7d9f/x y", 12) == "app.log.2026-12-03.api-7d9f-x-y.12"
    )


def test_log_file_name_keeps_dots_so_distinct_hosts_never_share_a_file():
    assert log_file_name(DAY1, "api.a", 7) != log_file_name(DAY1, "api-a", 7)


def test_records_go_to_this_process_file_for_their_day(tmp_path):
    handler = _handler(tmp_path)
    handler.handle(_record(_at(DAY1, 23), "late on day 1"))
    handler.handle(_record(_at(DAY2, 0) + 1, "just after midnight"))
    handler.close()

    host = handler._host
    day1 = tmp_path / log_file_name(DAY1, host, os.getpid())
    day2 = tmp_path / log_file_name(DAY2, host, os.getpid())
    assert day1.read_text() == "late on day 1\n"
    assert day2.read_text() == "just after midnight\n"
    assert sorted(p.name for p in tmp_path.iterdir()) == [day1.name, day2.name]


def test_a_late_record_from_yesterday_goes_back_to_yesterdays_file(tmp_path):
    handler = _handler(tmp_path)
    handler.handle(_record(_at(DAY2, 0) + 1, "after midnight"))
    handler.handle(_record(_at(DAY2, 0) - 1, "made before midnight, emitted after"))
    handler.close()

    day1 = tmp_path / log_file_name(DAY1, handler._host, os.getpid())
    assert day1.read_text() == "made before midnight, emitted after\n"


def test_a_forked_child_writes_its_own_file(tmp_path):
    handler = _handler(tmp_path)
    handler.handle(_record(_at(DAY1, 10), "parent"))
    with patch("lib.config.log_files.os.getpid", return_value=99999):
        handler.handle(_record(_at(DAY1, 11), "child"))
    handler.close()

    assert (
        tmp_path / log_file_name(DAY1, handler._host, os.getpid())
    ).read_text() == "parent\n"
    assert (
        tmp_path / log_file_name(DAY1, handler._host, 99999)
    ).read_text() == "child\n"


def test_a_file_that_cannot_be_opened_is_reported_not_raised(tmp_path):
    """Logging must never break the caller, even when the log volume fails."""
    handler = _handler(tmp_path)
    with (
        patch.object(handler, "_open", side_effect=OSError("No space left on device")),
        patch.object(handler, "handleError") as handle_error,
    ):
        handler.handle(_record(_at(DAY2, 1), "day 2"))

    handle_error.assert_called_once()


def test_delete_expired_logs_removes_only_old_log_files(tmp_path):
    now = time.time()
    old_new_style = tmp_path / "app.log.2026-08-01.api-a.7"
    old_rotated = tmp_path / "app.log.2026-08-01"
    recent = tmp_path / "app.log.2026-12-03.api-b.8"
    old_other = tmp_path / "notes.txt"
    for path in (old_new_style, old_rotated, recent, old_other):
        path.write_text("x")
    for path in (old_new_style, old_rotated, old_other):
        os.utime(path, (now - 91 * 86400, now - 91 * 86400))

    delete_expired_logs(tmp_path, retention_days=90, now=now)

    assert sorted(p.name for p in tmp_path.iterdir()) == [recent.name, "notes.txt"]


def test_new_day_deletes_expired_logs(tmp_path):
    expired = tmp_path / "app.log.2026-08-01.api-a.7"
    expired.write_text("x")
    handler = _handler(tmp_path)
    old = _at(DAY2, 0) - 91 * 86400
    os.utime(expired, (old, old))

    handler.handle(_record(_at(DAY2, 1), "day 2"))
    assert handler._cleanup is not None
    handler._cleanup.join(timeout=10)
    handler.close()

    assert not expired.exists()


def test_cleanup_runs_once_per_day_even_when_a_late_record_goes_back(tmp_path):
    handler = _handler(tmp_path)
    with patch("lib.config.log_files.delete_expired_logs") as delete:
        handler.handle(_record(_at(DAY2, 0) + 1, "day 2"))
        handler.handle(_record(_at(DAY2, 0) - 1, "late day 1"))
        handler.handle(_record(_at(DAY2, 0) + 2, "day 2 again"))
        assert handler._cleanup is not None
        handler._cleanup.join(timeout=10)
    handler.close()

    assert delete.call_count == 1


def test_cleanup_skips_files_it_cannot_delete(tmp_path):
    expired = tmp_path / "app.log.2026-08-01.api-a.7"
    deletable = tmp_path / "app.log.2026-08-02.api-a.7"
    for path in (expired, deletable):
        path.write_text("x")
        os.utime(path, (0, 0))
    real_unlink = Path.unlink

    def unlink(self: Path, missing_ok: bool = False) -> None:
        if self == expired:
            raise PermissionError("read-only")
        real_unlink(self, missing_ok=missing_ok)

    with patch.object(Path, "unlink", unlink):
        delete_expired_logs(tmp_path, retention_days=90, now=time.time())

    assert expired.exists() and not deletable.exists()


_WRITER = textwrap.dedent(
    """
    import logging, sys
    from datetime import datetime
    from pathlib import Path
    from lib.config.log_files import DailyProcessFileHandler

    log_dir, worker = Path(sys.argv[1]), sys.argv[2]
    handler = DailyProcessFileHandler(log_dir, retention_days=90)
    handler.setFormatter(logging.Formatter("%(message)s"))
    start = datetime(2026, 12, 3, 23, 59, 59).timestamp()
    for seq in range(2000):
        created = start + seq / 1000  # crosses midnight at seq 1000
        day = datetime.fromtimestamp(created).date().isoformat()
        handler.handle(logging.makeLogRecord(
            {"msg": f"{day} {worker} {seq}", "levelno": logging.INFO, "created": created}
        ))
    handler.close()
    """
)


def test_many_processes_crossing_midnight_lose_and_misfile_nothing(tmp_path):
    """Eight writer processes on one directory: every record lands once, in its own day's file."""
    procs = [
        subprocess.Popen(
            [sys.executable, "-c", _WRITER, str(tmp_path), str(w)], cwd=os.getcwd()
        )
        for w in range(8)
    ]
    assert all(p.wait(timeout=60) == 0 for p in procs)

    seen: set[tuple[str, str]] = set()
    files = sorted(tmp_path.iterdir())
    assert len(files) == 16  # one file per process per day
    for path in files:
        file_day = path.name.split(".")[2]
        for line in path.read_text().splitlines():
            day, worker, seq = line.split()
            assert day == file_day
            seen.add((worker, seq))
    assert len(seen) == 8 * 2000
