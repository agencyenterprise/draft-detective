"""Unit tests for the admin logs router."""

import tempfile
import time
import zipfile
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi import HTTPException
from fastapi.responses import FileResponse

from lib.api.routers.logs import (
    _list_log_files,
    _resolve_safe_path,
    _write_logs_zip,
    download_all_logs,
    download_log,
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


# ---------------------------------------------------------------------------
# _resolve_safe_path
# ---------------------------------------------------------------------------


def test_resolve_safe_path_valid_file(tmp_path):
    """A file that exists inside the log directory is returned."""
    log_dir = _make_log_dir(tmp_path)
    log_file = log_dir / "app.log"
    log_file.write_text("hello")

    with _patch_log_dir(tmp_path):
        result = _resolve_safe_path("app.log")

    assert result == log_file.resolve()


def test_resolve_safe_path_dot_dot_traversal(tmp_path):
    """Classic ../ traversal is rejected with 400."""
    _make_log_dir(tmp_path)

    with _patch_log_dir(tmp_path):
        with pytest.raises(HTTPException) as exc_info:
            _resolve_safe_path("../../../etc/passwd")

    assert exc_info.value.status_code == 400


def test_resolve_safe_path_sibling_dir_bypass(tmp_path):
    """A path escaping into a sibling directory is rejected with 400.

    This is the specific case that broke the old str.startswith() check:
    if log_dir is /uploads/logs, a candidate at /uploads/logs-evil/secret
    would pass startswith('/uploads/logs') but is correctly rejected by
    is_relative_to().
    """
    _make_log_dir(tmp_path)

    # Create the sibling directory and a file inside it to ensure the path
    # exists — the old code would only catch this via a 404 (file not found),
    # not via the traversal guard.
    evil_dir = tmp_path / "logs-evil"
    evil_dir.mkdir()
    (evil_dir / "secret").write_text("sensitive")

    with _patch_log_dir(tmp_path):
        with pytest.raises(HTTPException) as exc_info:
            _resolve_safe_path("../logs-evil/secret")

    assert exc_info.value.status_code == 400


def test_resolve_safe_path_absolute_path_rejected(tmp_path):
    """An absolute path as filename is rejected with 400.

    Python's Path joining replaces the base when the right operand is absolute,
    e.g. Path('/a/b') / '/c/d' == Path('/c/d'). is_relative_to() must catch this.
    """
    _make_log_dir(tmp_path)

    with _patch_log_dir(tmp_path):
        with pytest.raises(HTTPException) as exc_info:
            _resolve_safe_path("/etc/passwd")

    assert exc_info.value.status_code == 400


def test_resolve_safe_path_nonexistent_file_raises_404(tmp_path):
    """A filename that stays within the log dir but does not exist returns 404."""
    _make_log_dir(tmp_path)

    with _patch_log_dir(tmp_path):
        with pytest.raises(HTTPException) as exc_info:
            _resolve_safe_path("app.log.2024-01-01")

    assert exc_info.value.status_code == 404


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
    (log_dir / "error.log").write_text("should be ignored")
    (log_dir / "README.txt").write_text("also ignored")

    with _patch_log_dir(tmp_path):
        result = _list_log_files()

    names = {f.name for f in result}
    assert "app.log" in names
    assert "app.log.2024-01-01" in names
    assert "error.log" not in names
    assert "README.txt" not in names


def test_list_log_files_sorted_newest_first(tmp_path):
    """Files are returned sorted by modification time, newest first."""
    log_dir = _make_log_dir(tmp_path)

    oldest = log_dir / "app.log.2024-01-01"
    oldest.write_text("old")
    oldest.touch()
    time.sleep(0.02)

    middle = log_dir / "app.log.2024-06-01"
    middle.write_text("middle")
    middle.touch()
    time.sleep(0.02)

    newest = log_dir / "app.log"
    newest.write_text("new")
    newest.touch()

    with _patch_log_dir(tmp_path):
        result = _list_log_files()

    assert [f.name for f in result] == [
        "app.log",
        "app.log.2024-06-01",
        "app.log.2024-01-01",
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
async def test_list_logs_returns_correct_metadata(tmp_path):
    """Returns LogFileInfo with the correct filename, size, and mtime."""
    log_dir = _make_log_dir(tmp_path)
    log_file = log_dir / "app.log"
    log_file.write_text("log content")

    with _patch_log_dir(tmp_path):
        result = await list_logs()

    assert len(result) == 1
    info = result[0]
    assert info.filename == "app.log"
    assert info.size_bytes == log_file.stat().st_size
    assert info.modified_at is not None


@pytest.mark.asyncio
async def test_list_logs_multiple_files_newest_first(tmp_path):
    """Multiple log files are listed newest first."""
    log_dir = _make_log_dir(tmp_path)
    (log_dir / "app.log.2024-01-01").write_text("old")
    time.sleep(0.02)
    (log_dir / "app.log").write_text("new")

    with _patch_log_dir(tmp_path):
        result = await list_logs()

    assert result[0].filename == "app.log"
    assert result[1].filename == "app.log.2024-01-01"


# ---------------------------------------------------------------------------
# download_log endpoint
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_download_log_returns_file_response(tmp_path):
    """A valid log file download returns a FileResponse with correct attributes."""
    log_dir = _make_log_dir(tmp_path)
    log_file = log_dir / "app.log"
    log_file.write_text("log line 1\nlog line 2\n")

    with _patch_log_dir(tmp_path):
        response = await download_log(filename="app.log")

    assert isinstance(response, FileResponse)
    assert response.media_type == "text/plain"
    assert response.headers["content-disposition"] == 'attachment; filename="app.log"'


@pytest.mark.asyncio
async def test_download_log_traversal_raises_400(tmp_path):
    """A path traversal attempt raises HTTP 400."""
    _make_log_dir(tmp_path)

    with _patch_log_dir(tmp_path):
        with pytest.raises(HTTPException) as exc_info:
            await download_log(filename="../../../etc/passwd")

    assert exc_info.value.status_code == 400


@pytest.mark.asyncio
async def test_download_log_nonexistent_raises_404(tmp_path):
    """A valid-looking but absent filename raises HTTP 404."""
    _make_log_dir(tmp_path)

    with _patch_log_dir(tmp_path):
        with pytest.raises(HTTPException) as exc_info:
            await download_log(filename="app.log.2099-01-01")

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


def test_write_logs_zip_skips_a_file_rotated_away(tmp_path):
    """A file renamed by the midnight rotation after listing is left out, not a 500."""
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
