"""Delivered exports are deleted, and stored uploads never are."""

import os
import time
import uuid
from pathlib import Path

import pytest

from lib.config.env import config
from lib.services.docx.export_files import delete_export, is_export, sweep_exports
from lib.services.docx.manipulator import DocxManipulatorType, docx_manipulator_service
from lib.services.docx.tracked_changes.models import editor_workspace

TWO_DAYS_AGO = time.time() - 2 * 24 * 3600


@pytest.fixture
def export_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(config, "DOCX_EXPORT_DIR", str(tmp_path / "exports"))
    return docx_manipulator_service.get_output_dir()


def _file(path: Path, *, old: bool = False) -> Path:
    path.write_bytes(b"docx")
    if old:
        os.utime(path, (TWO_DAYS_AGO, TWO_DAYS_AGO))
    return path


@pytest.mark.parametrize("docx_type", list(DocxManipulatorType))
def test_an_export_is_deleted_once_delivered(
    export_dir: Path, docx_type: DocxManipulatorType
) -> None:
    export = _file(
        docx_manipulator_service.get_output_path(uuid.uuid4().hex, docx_type)
    )

    delete_export(export)

    assert not export.exists()


def test_a_stored_upload_is_never_deleted(export_dir: Path) -> None:
    """Not even when the exports share the uploads folder."""
    upload = _file(export_dir / f"{uuid.uuid4().hex}.docx", old=True)

    assert not is_export(upload)
    delete_export(upload)
    sweep_exports()

    assert upload.exists()


def test_a_file_outside_the_export_folder_is_not_an_export(
    export_dir: Path, tmp_path: Path
) -> None:
    elsewhere = _file(tmp_path / f"{uuid.uuid4().hex}_comments.docx")

    delete_export(elsewhere)

    assert elsewhere.exists()


def test_the_sweep_removes_old_exports_under_every_name_they_have_had(
    export_dir: Path,
) -> None:
    project = uuid.uuid4()
    for name in (
        f"{uuid.uuid4().hex}_comments.docx",
        f"{uuid.uuid4()}_reviewed.docx",
        f"{uuid.uuid4()}_with_metadata.docx",
        f"{project}_shared_v3_sev_high_wf_active_voice_comments-with-links.docx",
        f"{project}_base_add-in.docx",
    ):
        _file(export_dir / name, old=True)

    assert sweep_exports() == 5
    assert list(export_dir.iterdir()) == []


def test_the_sweep_keeps_recent_exports_and_files_it_does_not_know(
    export_dir: Path,
) -> None:
    kept = {
        _file(export_dir / f"{uuid.uuid4().hex}_comments.docx"),
        _file(export_dir / "notes.docx", old=True),
    }

    assert sweep_exports() == 0
    assert set(export_dir.iterdir()) == kept


def test_the_sweep_removes_only_abandoned_workspaces(export_dir: Path) -> None:
    with editor_workspace(str(export_dir)) as workspace:
        (Path(workspace) / "document.xml").write_text("<xml/>")
        assert sweep_exports() == 0
        os.utime(workspace, (TWO_DAYS_AGO, TWO_DAYS_AGO))
        assert sweep_exports() == 1
        assert not Path(workspace).exists()


def test_the_sweep_does_nothing_without_an_export_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(config, "DOCX_EXPORT_DIR", str(tmp_path / "missing"))

    assert sweep_exports() == 0
