"""The storage audit: how it compares the uploads folder with the rows, and its script."""

import importlib.util
import os
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from lib.services.files import storage_audit

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "storage_audit.py"


@pytest.fixture(scope="module")
def script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("storage_audit", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def uploads(tmp_path: Path) -> Path:
    folder = tmp_path / "uploads"
    folder.mkdir()
    return folder


def store(path: Path, size: int = 10) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x" * size)
    return str(path)


def default_dirs(uploads: Path | str) -> dict[str, str]:
    return {
        "TUS_WORKING_DIR": os.path.join(uploads, "tus"),
        "LOG_DIR": os.path.join(uploads, "logs"),
        "DOCX_EXPORT_DIR": os.path.join(uploads, "processed_docx"),
    }


def audit(
    uploads: Path | str,
    *rows: dict[str, Any],
    working_dirs: dict[str, str] | None = None,
) -> Any:
    """The report for `rows`, each given as the columns that matter to the test."""
    defaults = {"file_name": "a.pdf", "original_file_path": None, "file_size": 10}
    dirs = default_dirs(uploads) | (working_dirs or {})
    run = storage_audit.StorageAudit(str(uploads), dirs)
    # One row per batch: the findings must not depend on where batches split.
    for row in rows:
        run.add_rows([storage_audit.FileRow(**(defaults | row))])
    return run.report()


def paths(section: Any) -> list[str]:
    return [finding.path for finding in section.findings]


def test_folder_and_table_that_agree(uploads: Path) -> None:
    document = store(uploads / "h1.pdf")
    image = store(uploads / "extracted_images" / "h2.png")

    report = audit(
        uploads,
        {"file_path": document, "content_hash": "h1"},
        {"file_path": document, "content_hash": "h1"},
        {"file_path": image, "content_hash": "h2"},
    )

    assert (report.rows, report.files_on_disk, report.bytes_on_disk) == (3, 2, 20)
    for section in (
        report.missing_files,
        report.orphans,
        report.name_mismatches,
        report.outside_uploads,
    ):
        assert section.count == 0


def test_missing_files_count_a_shared_path_once_in_the_size(uploads: Path) -> None:
    gone = str(uploads / "h1.pdf")

    section = audit(
        uploads,
        {"file_path": gone, "content_hash": "h1"},
        {"file_path": gone, "content_hash": "h1"},
    ).missing_files

    assert (section.count, section.distinct_paths, section.total_bytes) == (2, 1, 10)


def test_one_missing_path_spelled_two_ways_counts_once(
    uploads: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(uploads.parent)

    section = audit(
        uploads,
        {"file_path": "uploads/h1.pdf", "content_hash": "h1"},
        {"file_path": str(uploads / "h1.pdf"), "content_hash": "h1"},
    ).missing_files

    assert (section.count, section.distinct_paths, section.total_bytes) == (2, 1, 10)


def test_links_are_read_through_to_their_target(uploads: Path) -> None:
    broken = uploads / "h1.pdf"
    broken.symlink_to(uploads.parent / "nowhere.pdf")
    valid = uploads / "h2.pdf"
    valid.symlink_to(store(uploads.parent / "target.pdf", size=500))

    report = audit(
        uploads,
        {"file_path": str(broken), "content_hash": "h1"},
        {"file_path": str(valid), "content_hash": "h2"},
    )

    assert paths(report.missing_files) == [str(broken)]
    assert report.bytes_on_disk == 500


def test_missing_original(uploads: Path) -> None:
    converted = store(uploads / "h1.pdf")
    original = str(uploads / "h1.docx")

    report = audit(
        uploads,
        {"file_path": converted, "original_file_path": original, "content_hash": "h1"},
    )

    assert paths(report.missing_files) == [original]
    assert report.missing_files.findings[0].column == "original_file_path"


def test_file_stored_after_the_walk_is_not_missing(uploads: Path) -> None:
    run = storage_audit.StorageAudit(str(uploads), default_dirs(uploads))
    late = store(uploads / "h1.pdf")

    run.add_rows(
        [
            storage_audit.FileRow(
                file_name="a.pdf",
                file_path=late,
                original_file_path=None,
                content_hash="h1",
                file_size=10,
            )
        ]
    )

    assert run.report().missing_files.count == 0


def test_orphans_leave_out_originals_and_working_folders(uploads: Path) -> None:
    converted = store(uploads / "h1.pdf")
    original = store(uploads / "h1.docx")
    orphan = store(uploads / "h2.pdf", size=7)
    orphan_image = store(uploads / "extracted_images" / "h3.png", size=5)
    store(uploads / "tus" / ".locks" / "u1.lock", size=1)
    store(uploads / "tus" / "u1", size=2)
    store(uploads / "logs" / "app.log.2026-12-30.host.1", size=3)

    report = audit(
        uploads,
        {"file_path": converted, "original_file_path": original, "content_hash": "h1"},
    )

    assert sorted(paths(report.orphans)) == sorted([orphan, orphan_image])
    assert report.orphans.total_bytes == 12
    sizes = {n: (d.count, d.total_bytes) for n, d in report.working_dirs.items()}
    assert sizes == {
        "TUS_WORKING_DIR": (2, 3),
        "LOG_DIR": (1, 3),
        "DOCX_EXPORT_DIR": (0, 0),
    }


def test_working_folders_follow_their_settings(uploads: Path) -> None:
    log = store(uploads / "var" / "logs" / "app.log")
    beside = store(uploads / "var" / "h1.pdf")
    # Left behind in the default folder, which nothing uses any more.
    old_log = store(uploads / "logs" / "app.log")
    elsewhere = uploads.parent / "exports"
    store(elsewhere / "run.docx")

    report = audit(
        uploads,
        working_dirs={
            "LOG_DIR": os.path.dirname(log),
            "DOCX_EXPORT_DIR": str(elsewhere),
        },
    )

    assert sorted(paths(report.orphans)) == sorted([beside, old_log])
    assert set(report.working_dirs) == {"TUS_WORKING_DIR", "LOG_DIR"}
    assert report.working_dirs["LOG_DIR"].count == 1


def test_file_counts_in_the_innermost_working_folder(uploads: Path) -> None:
    log = store(uploads / "work" / "app.log", size=3)
    export = store(uploads / "work" / "exports" / "run.docx", size=5)

    working = audit(
        uploads,
        working_dirs={
            "LOG_DIR": os.path.dirname(log),
            "DOCX_EXPORT_DIR": os.path.dirname(export),
        },
    ).working_dirs

    assert working["LOG_DIR"].total_bytes == 3
    assert working["DOCX_EXPORT_DIR"].total_bytes == 5


def test_settings_that_share_a_folder_both_show_its_files(uploads: Path) -> None:
    shared = os.path.dirname(store(uploads / "work" / "app.log"))

    report = audit(uploads, working_dirs={"LOG_DIR": shared, "DOCX_EXPORT_DIR": shared})

    assert report.working_dirs["LOG_DIR"].count == 1
    assert report.working_dirs["DOCX_EXPORT_DIR"].count == 1


@pytest.mark.parametrize("linked", ["uploads", "setting"])
def test_working_folder_is_recognized_through_a_link(
    uploads: Path, linked: str
) -> None:
    store(uploads / "logs" / "app.log")
    link = uploads.parent / "link"
    link.symlink_to(uploads)
    root, log_root = (link, uploads) if linked == "uploads" else (uploads, link)

    report = audit(root, working_dirs={"LOG_DIR": str(log_root / "logs")})

    assert report.orphans.count == 0
    assert report.working_dirs["LOG_DIR"].count == 1
    assert report.working_dirs["LOG_DIR"].path == str(root / "logs")


@pytest.mark.parametrize("shared", ["", "extracted_images"])
def test_logs_beside_stored_files_do_not_hide_orphans(
    uploads: Path, shared: str
) -> None:
    orphan = store(uploads / shared / "h1.png")

    report = audit(uploads, working_dirs={"LOG_DIR": os.path.join(uploads, shared)})

    assert paths(report.orphans) == [orphan]
    assert "LOG_DIR" not in report.working_dirs


def test_folder_deleted_during_the_walk_is_skipped(
    uploads: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    kept = store(uploads / "h1.pdf")
    scratch = uploads / "processed_docx"
    scratch.mkdir()
    real_stat = os.stat

    def stat_then_delete(path: Any, *args: Any, **kwargs: Any) -> os.stat_result:
        # The walk lists the uploads folder, sizes its files, then enters its folders.
        if str(path) == kept and scratch.exists():
            scratch.rmdir()
        return real_stat(path, *args, **kwargs)

    monkeypatch.setattr(storage_audit.os, "stat", stat_then_delete)

    assert storage_audit.walk_files(str(uploads)) == {kept: 10}
    assert not scratch.exists()


def test_unreadable_folder_stops_the_audit(
    uploads: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(path: str) -> None:
        raise PermissionError(path)

    monkeypatch.setattr(storage_audit.os, "scandir", refuse)

    with pytest.raises(PermissionError):
        storage_audit.walk_files(str(uploads))


def test_name_mismatch_uses_the_stored_extension(uploads: Path) -> None:
    # Early .docx uploads were stored as a PDF named for the .docx's hash.
    converted = store(uploads / "h1.pdf")
    renamed = store(uploads / "other.pdf")

    section = audit(
        uploads,
        {"file_name": "a.docx", "file_path": converted, "content_hash": "h1"},
        {"file_path": renamed, "content_hash": "h2"},
    ).name_mismatches

    assert paths(section) == [renamed]


def test_outside_uploads(uploads: Path) -> None:
    # A sibling folder that shares the prefix is still outside.
    sibling = store(uploads.parent / "uploads-old" / "h1.pdf")
    escaping = os.path.join(str(uploads), "..", "h2.pdf")

    report = audit(
        uploads,
        {"file_path": sibling, "content_hash": "h1"},
        {"file_path": escaping, "content_hash": "h2"},
    )

    assert sorted(paths(report.outside_uploads)) == sorted([sibling, escaping])
    assert paths(report.missing_files) == [escaping]


@pytest.mark.parametrize("mount_is_relative", [True, False])
def test_relative_row_paths_resolve_against_the_working_directory(
    uploads: Path,
    monkeypatch: pytest.MonkeyPatch,
    mount_is_relative: bool,
) -> None:
    monkeypatch.chdir(uploads.parent)
    store(uploads / "h1.pdf")

    report = audit(
        "uploads" if mount_is_relative else uploads,
        {"file_path": "uploads/h1.pdf", "content_hash": "h1"},
    )

    assert report.missing_files.count == 0
    assert report.orphans.count == 0
    assert report.outside_uploads.count == 0


def test_rows_holding_keys_find_their_files(uploads: Path) -> None:
    document = store(uploads / "h1.pdf")
    store(uploads / "h1.docx")
    store(uploads / "extracted_images" / "h2.png")

    report = audit(
        uploads,
        {
            "file_path": "h1.pdf",
            "original_file_path": "h1.docx",
            "content_hash": "h1",
        },
        {"file_path": document, "content_hash": "h1"},
        {"file_path": "extracted_images/h2.png", "content_hash": "h2"},
    )

    for section in (
        report.missing_files,
        report.orphans,
        report.name_mismatches,
        report.outside_uploads,
    ):
        assert section.count == 0


def test_a_missing_file_spelled_as_key_and_path_counts_once(uploads: Path) -> None:
    section = audit(
        uploads,
        {"file_path": "h1.pdf", "content_hash": "h1"},
        {"file_path": str(uploads / "h1.pdf"), "content_hash": "h1"},
    ).missing_files

    assert (section.count, section.distinct_paths, section.total_bytes) == (2, 1, 10)


def test_text_report_prints_a_sample(script: ModuleType, uploads: Path) -> None:
    orphans = [store(uploads / f"h{n}.pdf") for n in range(3)]

    printed = script.format_report(audit(uploads), sample=2)

    assert orphans[1] in printed
    assert orphans[2] not in printed
    assert "1 more" in printed


def test_stops_when_the_uploads_folder_is_missing(
    script: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        script.config, "FILE_UPLOADS_MOUNT_PATH", str(tmp_path / "nowhere")
    )

    with pytest.raises(SystemExit, match="No uploads folder"):
        script.main([])
