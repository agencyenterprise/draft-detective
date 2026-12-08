"""
Admin endpoints for listing and downloading log files, grouped by day.

Each API process writes its own file per day (see ``lib/config/log_files.py``),
so a day has many files: the page lists days and downloads a day as one zip.
"""

import os
import re
import tempfile
import zipfile
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from pydantic import BaseModel
from starlette.types import Receive, Scope, Send

from lib.api.auth import require_admin
from lib.config.env import config as env_config
from lib.config.log_files import LOG_FILE_PREFIX
from lib.models.user import User

router = APIRouter(prefix="/api/admin/logs", tags=["admin"])


_DAY = re.compile(r"\d{4}-\d{2}-\d{2}")
_DAY_IN_NAME = re.compile(
    rf"{re.escape(LOG_FILE_PREFIX)}\.(\d{{4}}-\d{{2}}-\d{{2}})(?:\.|$)"
)


class LogDayInfo(BaseModel):
    date: str
    file_count: int
    size_bytes: int
    modified_at: datetime


def _get_log_dir() -> Path:
    return Path(env_config.FILE_UPLOADS_MOUNT_PATH) / "logs"


def _list_log_files() -> list[Path]:
    log_dir = _get_log_dir()
    if not log_dir.exists():
        return []
    resolved_dir = log_dir.resolve()
    return sorted(
        f
        for f in log_dir.iterdir()
        if f.is_file()
        and f.name.startswith(LOG_FILE_PREFIX)
        and f.resolve().is_relative_to(resolved_dir)
    )


def _log_day(path: Path) -> str:
    """The day a file holds: from its name, or its last write for files named before per-day names."""
    match = _DAY_IN_NAME.match(path.name)
    if match:
        return match.group(1)
    return datetime.fromtimestamp(path.stat().st_mtime).date().isoformat()


def _group_by_day(files: list[Path]) -> dict[str, list[Path]]:
    days: dict[str, list[Path]] = defaultdict(list)
    for f in files:
        try:
            days[_log_day(f)].append(f)
        except FileNotFoundError:
            continue  # deleted by the retention cleanup since it was listed
    return days


def _day_info(day: str, files: list[Path]) -> LogDayInfo | None:
    stats = []
    for f in files:
        try:
            stats.append(f.stat())
        except FileNotFoundError:
            continue  # deleted by the retention cleanup since it was listed
    if not stats:
        return None
    return LogDayInfo(
        date=day,
        file_count=len(stats),
        size_bytes=sum(st.st_size for st in stats),
        modified_at=datetime.fromtimestamp(max(st.st_mtime for st in stats)),
    )


def _list_log_days() -> list[LogDayInfo]:
    days = _group_by_day(_list_log_files())
    infos = (_day_info(day, days[day]) for day in sorted(days, reverse=True))
    return [info for info in infos if info is not None]


@router.get("", response_model=list[LogDayInfo])
async def list_logs(_admin: User = Depends(require_admin)) -> list[LogDayInfo]:
    """Return one entry per day that has log files, newest day first."""
    return await run_in_threadpool(_list_log_days)


def _write_logs_zip(files: list[Path]) -> Path:
    """Compress *files* into a temporary zip on disk and return its path; the caller deletes it."""
    fd, zip_path = tempfile.mkstemp(suffix=".zip")
    try:
        with (
            os.fdopen(fd, "wb") as out,
            zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive,
        ):
            for f in files:
                try:
                    archive.write(f, arcname=f.name)
                except FileNotFoundError:
                    continue  # deleted by the retention cleanup since it was listed
    except BaseException:
        Path(zip_path).unlink(missing_ok=True)
        raise
    return Path(zip_path)


class _TempFileResponse(FileResponse):
    """A FileResponse that deletes its file once sent, even when the client disconnects mid-download.

    A background task wouldn't do: Starlette runs it only after a send that succeeds.
    """

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:
            Path(self.path).unlink(missing_ok=True)


async def _zip_response(files: list[Path], zip_name: str) -> FileResponse:
    zip_path = await run_in_threadpool(_write_logs_zip, files)
    return _TempFileResponse(
        path=str(zip_path), media_type="application/zip", filename=zip_name
    )


@router.get("/download-all")
async def download_all_logs(_admin: User = Depends(require_admin)) -> FileResponse:
    """Download every log file in one zip. Logs can be large, so the zip goes to a temp file, not memory."""
    files = await run_in_threadpool(_list_log_files)
    if not files:
        raise HTTPException(status_code=404, detail="No log files found")
    return await _zip_response(files, f"logs-{datetime.now(UTC):%Y-%m-%d}.zip")


@router.get("/download-day/{day}")
async def download_log_day(
    day: str,
    _admin: User = Depends(require_admin),
) -> FileResponse:
    """Download one day's log files, from every process, in one zip."""
    if not _DAY.fullmatch(day):
        raise HTTPException(status_code=400, detail="Invalid day, expected YYYY-MM-DD")
    files = (await run_in_threadpool(lambda: _group_by_day(_list_log_files()))).get(day)
    if not files:
        raise HTTPException(status_code=404, detail="No log files for that day")
    return await _zip_response(files, f"logs-{day}.zip")
