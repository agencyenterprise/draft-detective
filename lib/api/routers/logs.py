"""
Admin endpoints for listing and downloading daily log files.
"""

import os
import tempfile
import zipfile
from datetime import UTC, datetime
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from pydantic import BaseModel
from starlette.types import Receive, Scope, Send

from lib.api.auth import require_admin
from lib.config.env import config as env_config
from lib.models.user import User

router = APIRouter(prefix="/api/admin/logs", tags=["admin"])


class LogFileInfo(BaseModel):
    filename: str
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
        (
            f
            for f in log_dir.iterdir()
            if f.is_file()
            and f.name.startswith("app.log")
            and f.resolve().is_relative_to(resolved_dir)
        ),
        key=lambda f: f.stat().st_mtime,
        reverse=True,
    )


def _resolve_safe_path(filename: str) -> Path:
    """Resolve the log file path and ensure it stays within the log directory."""
    log_dir = _get_log_dir().resolve()
    candidate = (log_dir / filename).resolve()
    if not candidate.is_relative_to(log_dir):
        raise HTTPException(status_code=400, detail="Invalid filename")
    if not candidate.exists() or not candidate.is_file():
        raise HTTPException(status_code=404, detail="Log file not found")
    return candidate


@router.get("", response_model=list[LogFileInfo])
async def list_logs(_admin: User = Depends(require_admin)) -> list[LogFileInfo]:
    """Return metadata for all available log files, newest first."""
    files = _list_log_files()
    return [
        LogFileInfo(
            filename=f.name,
            size_bytes=f.stat().st_size,
            modified_at=datetime.fromtimestamp(f.stat().st_mtime),
        )
        for f in files
    ]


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
                    continue  # rotated away since it was listed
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


@router.get("/download-all")
async def download_all_logs(_admin: User = Depends(require_admin)) -> FileResponse:
    """Download every log file in one zip. Logs can be large, so the zip goes to a temp file, not memory."""
    files = _list_log_files()
    if not files:
        raise HTTPException(status_code=404, detail="No log files found")
    zip_path = await run_in_threadpool(_write_logs_zip, files)
    return _TempFileResponse(
        path=str(zip_path),
        media_type="application/zip",
        filename=f"logs-{datetime.now(UTC):%Y-%m-%d}.zip",
    )


@router.get("/download/{filename}")
async def download_log(
    filename: str,
    _admin: User = Depends(require_admin),
) -> FileResponse:
    """Download a specific log file by name."""

    log_path = _resolve_safe_path(filename)
    return FileResponse(path=str(log_path), media_type="text/plain", filename=filename)
