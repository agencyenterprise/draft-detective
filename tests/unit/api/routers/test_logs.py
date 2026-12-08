"""Unit tests for the admin logs router."""

import os
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi import HTTPException
from fastapi.responses import FileResponse

from lib.api.routers.logs import (
    _list_log_files,
    _write_logs_zip,
    download_all_logs,
    download_log_day,
    list_logs,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _patch_log_dir(tmp_path: Path):
    """Context manager that points FILE_UPLOADS_MOUNT_PATH at *tmp_path*."""
    return patch(
        "lib.api.routers.logs.env_config.FILE_UPLOADS_MOUNT_PATH",
        str(tmp_path),
    )


_HTTP_GET_SCOPE = {"type": "http", "method": "GET", "headers": []}


async def _no_receive():
    return {"type": "http.disconnect"}


async def _discard_send(message):
    pass


def _make_log_dir(tmp_path: Path) -> Path:
    log_dir = tmp_path / "logs"
    log_dir.mkdir()
    return log_dir


def _set_mtime(path: Path, when: datetime) -> None:
    os.utime(path, (when.timestamp(), when.timestamp()))


# ---------------------------------------------------------------------------
# _list_log_files
# ---------------------------------------------------------------------------


def test_list_log_files_missing_dir_returns_empty(tmp_path):
    """Returns an empty list when the logs directory does not exist."""
    with _patch_log_dir(tmp_path):
        result = _list_log_files()

    assert result == []


def test_list_log_files_filters_non_app_log_files(tmp_path):
    """Only files whose names start with 'app.log' are returned."""
    log_dir = _make_log_dir(tmp_path)
    (log_dir / "app.log").write_text("current")
    (log_dir / "app.log.2024-01-01").write_text("rotated")
    (log_dir / "app.log.2024-01-02.api-a.7").write_text("per process")
    (log_dir / "error.log").write_text("should be ignored")
    (log_dir / "README.txt").write_text("also ignored")

    with _patch_log_dir(tmp_path):
        result = _list_log_files()

    assert [f.name for f in result] == [
        "app.log",
        "app.log.2024-01-01",
        "app.log.2024-01-02.api-a.7",
    ]


# ---------------------------------------------------------------------------
# list_logs endpoint
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_list_logs_returns_empty_list(tmp_path):
    """Returns an empty list when no log files exist."""
    _make_log_dir(tmp_path)

    with _patch_log_dir(tmp_path):
        result = await list_logs()

    assert result == []


@pytest.mark.asyncio
async def test_list_logs_groups_every_process_file_by_day_newest_first(tmp_path):
    """One entry per day, summing the files every process wrote that day."""
    log_dir = _make_log_dir(tmp_path)
    (log_dir / "app.log.2026-12-03.api-a.7").write_text("12345")
    (log_dir / "app.log.2026-12-03.api-b.9").write_text("123")
    (log_dir / "app.log.2026-12-04.api-a.7").write_text("1")
    _set_mtime(log_dir / "app.log.2026-12-03.api-a.7", datetime(2026, 12, 3, 22))
    _set_mtime(log_dir / "app.log.2026-12-03.api-b.9", datetime(2026, 12, 3, 23, 59))

    with _patch_log_dir(tmp_path):
        result = await list_logs()

    assert [(d.date, d.file_count, d.size_bytes) for d in result] == [
        ("2026-12-04", 1, 1),
        ("2026-12-03", 2, 8),
    ]
    assert result[1].modified_at == datetime(2026, 12, 3, 23, 59)


@pytest.mark.asyncio
async def test_list_logs_files_from_before_per_day_names_join_their_day(tmp_path):
    """Old rotated files go by the date in their name, the old app.log by its last write."""
    log_dir = _make_log_dir(tmp_path)
    (log_dir / "app.log.2026-12-03").write_text("rotated")
    (log_dir / "app.log.2026-12-03.api-a.7").write_text("new style")
    (log_dir / "app.log").write_text("last shared file")
    _set_mtime(log_dir / "app.log", datetime(2026, 12, 5, 10))

    with _patch_log_dir(tmp_path):
        result = await list_logs()

    assert [(d.date, d.file_count) for d in result] == [
        ("2026-12-05", 1),
        ("2026-12-03", 2),
    ]


# ---------------------------------------------------------------------------
# download_log_day endpoint
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_download_log_day_zips_only_that_days_files(tmp_path):
    """The zip holds the day's files from every process, and nothing from other days."""
    log_dir = _make_log_dir(tmp_path)
    (log_dir / "app.log.2026-12-03.api-a.7").write_text("a\n")
    (log_dir / "app.log.2026-12-03.api-b.9").write_text("b\n")
    (log_dir / "app.log.2026-12-04.api-a.7").write_text("next day\n")

    with _patch_log_dir(tmp_path):
        response = await download_log_day(day="2026-12-03")

    assert response.media_type == "application/zip"
    assert response.headers["content-disposition"] == (
        'attachment; filename="logs-2026-12-03.zip"'
    )
    with zipfile.ZipFile(response.path) as archive:
        assert sorted(archive.namelist()) == [
            "app.log.2026-12-03.api-a.7",
            "app.log.2026-12-03.api-b.9",
        ]
    await response(_HTTP_GET_SCOPE, _no_receive, _discard_send)
    assert not Path(response.path).exists()


@pytest.mark.asyncio
@pytest.mark.parametrize("day", ["../etc", "2026-12-3", "2026-12-03.api-a.7", ""])
async def test_download_log_day_rejects_anything_but_a_date(tmp_path, day):
    """Only YYYY-MM-DD is accepted: 400, before touching the file system."""
    _make_log_dir(tmp_path)

    with _patch_log_dir(tmp_path):
        with pytest.raises(HTTPException) as exc_info:
            await download_log_day(day=day)

    assert exc_info.value.status_code == 400


@pytest.mark.asyncio
async def test_download_log_day_without_files_raises_404(tmp_path):
    """A day with no log files is a 404, not an empty archive."""
    log_dir = _make_log_dir(tmp_path)
    (log_dir / "app.log.2026-12-04.api-a.7").write_text("x")

    with _patch_log_dir(tmp_path):
        with pytest.raises(HTTPException) as exc_info:
            await download_log_day(day="2026-12-03")

    assert exc_info.value.status_code == 404


# ---------------------------------------------------------------------------
# download_all_logs endpoint
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_download_all_logs_zips_every_log_file(tmp_path):
    """The zip holds every app.log* file under its own name, and nothing else."""
    log_dir = _make_log_dir(tmp_path)
    (log_dir / "app.log").write_text("today\n")
    (log_dir / "app.log.2024-01-01").write_text("rotated\n")
    (log_dir / "error.log").write_text("not a log we serve\n")

    with _patch_log_dir(tmp_path):
        response = await download_all_logs()

    assert isinstance(response, FileResponse)
    assert response.media_type == "application/zip"
    assert response.headers["content-disposition"].startswith(
        'attachment; filename="logs-'
    )
    with zipfile.ZipFile(response.path) as archive:
        assert sorted(archive.namelist()) == ["app.log", "app.log.2024-01-01"]
        assert archive.read("app.log.2024-01-01") == b"rotated\n"

    await response(_HTTP_GET_SCOPE, _no_receive, _discard_send)
    assert not Path(response.path).exists()


@pytest.mark.asyncio
async def test_download_all_logs_deletes_the_zip_when_the_client_disconnects(tmp_path):
    """An aborted download still removes the temp zip."""
    log_dir = _make_log_dir(tmp_path)
    (log_dir / "app.log").write_text("today\n")

    with _patch_log_dir(tmp_path):
        response = await download_all_logs()

    async def failing_send(message):
        raise OSError("client went away")

    with pytest.raises(OSError):
        await response(_HTTP_GET_SCOPE, _no_receive, failing_send)
    assert not Path(response.path).exists()


@pytest.mark.asyncio
async def test_download_all_logs_without_files_raises_404(tmp_path):
    """No log files means nothing to zip: 404, not an empty archive."""
    _make_log_dir(tmp_path)

    with _patch_log_dir(tmp_path):
        with pytest.raises(HTTPException) as exc_info:
            await download_all_logs()

    assert exc_info.value.status_code == 404


def test_write_logs_zip_skips_a_file_deleted_since_listing(tmp_path):
    """A file the retention cleanup deleted after listing is left out, not a 500."""
    present = tmp_path / "app.log.2024-01-01"
    present.write_text("kept\n")

    zip_path = _write_logs_zip([tmp_path / "app.log", present])

    with zipfile.ZipFile(zip_path) as archive:
        assert archive.namelist() == ["app.log.2024-01-01"]
    zip_path.unlink()


def test_write_logs_zip_deletes_the_partial_zip_on_failure(tmp_path):
    """A failed write leaves no temp zip behind."""
    log_file = tmp_path / "app.log"
    log_file.write_text("x")
    created: list[str] = []
    real_mkstemp = tempfile.mkstemp

    def tracking_mkstemp(*args, **kwargs):
        fd, path = real_mkstemp(*args, dir=tmp_path, **kwargs)
        created.append(path)
        return fd, path

    with (
        patch("lib.api.routers.logs.tempfile.mkstemp", tracking_mkstemp),
        patch("zipfile.ZipFile.write", side_effect=OSError("disk full")),
        pytest.raises(OSError),
    ):
        _write_logs_zip([log_file])

    assert created and not Path(created[0]).exists()


def test_list_log_files_skips_symlinks_out_of_the_log_dir(tmp_path):
    """An app.log* symlink to a file outside the log dir is neither listed nor zipped."""
    log_dir = _make_log_dir(tmp_path)
    (log_dir / "app.log").write_text("real")
    secret = tmp_path / "secret.txt"
    secret.write_text("sensitive")
    (log_dir / "app.log.evil").symlink_to(secret)

    with _patch_log_dir(tmp_path):
        result = _list_log_files()

    assert [f.name for f in result] == ["app.log"]
