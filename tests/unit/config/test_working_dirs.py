"""Partial uploads, logs and Word exports each have a folder of their own."""

import logging
from pathlib import Path

import pytest
from pydantic import ValidationError

from lib.config.env import Config, _working_dir, config
from lib.config.log_files import DailyProcessFileHandler
from lib.config.logger import _attach_file_handler
from lib.services.docx.manipulator import DocxManipulatorService

FOLDERS = [
    ("TUS_WORKING_DIR", "tus"),
    ("LOG_DIR", "logs"),
    ("DOCX_EXPORT_DIR", "processed_docx"),
]


@pytest.mark.parametrize(("variable", "folder"), FOLDERS)
@pytest.mark.parametrize("value", [None, ""])
def test_unset_or_empty_is_a_folder_in_the_uploads_folder(
    variable: str, folder: str, value: str | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FILE_UPLOADS_MOUNT_PATH", "/app/uploads")
    if value is None:
        monkeypatch.delenv(variable, raising=False)
    else:
        monkeypatch.setenv(variable, value)

    assert _working_dir(variable, folder) == f"/app/uploads/{folder}"


@pytest.mark.parametrize(("variable", "folder"), FOLDERS)
def test_a_set_folder_is_used_as_given(
    variable: str, folder: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(variable, "/data/elsewhere")

    assert _working_dir(variable, folder) == "/data/elsewhere"


@pytest.mark.parametrize(
    "taken",
    ["/app/uploads/", "/app/uploads/extracted_images", "/data/logs", "/data/exports"],
)
def test_partial_uploads_cannot_share_a_folder(taken: str) -> None:
    settings = config.model_dump() | {
        "FILE_UPLOADS_MOUNT_PATH": "/app/uploads",
        "LOG_DIR": "/data/logs",
        "DOCX_EXPORT_DIR": "/data/exports",
        "TUS_WORKING_DIR": taken,
    }

    with pytest.raises(ValidationError, match="TUS_WORKING_DIR"):
        Config(**settings)


def test_exports_go_to_their_folder_which_is_created(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    export_dir = tmp_path / "not" / "there" / "yet"
    monkeypatch.setattr(config, "DOCX_EXPORT_DIR", str(export_dir))

    assert DocxManipulatorService().get_output_dir() == export_dir
    assert export_dir.is_dir()


def test_logs_go_to_their_folder_which_is_created(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    log_dir = tmp_path / "not" / "there" / "yet"
    monkeypatch.setattr(config, "LOG_DIR", str(log_dir))
    logger = logging.Logger("test")

    _attach_file_handler(logger)

    (handler,) = logger.handlers
    assert isinstance(handler, DailyProcessFileHandler)
    assert Path(handler.baseFilename).parent == log_dir
    assert log_dir.is_dir()
