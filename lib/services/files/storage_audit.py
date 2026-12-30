"""Compare the uploads folder with the files table, reading both and changing neither.

`scripts/storage_audit.py` runs it and explains what it reports.
"""

import os
from collections.abc import AsyncIterator, Iterable, Sequence
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict
from sqlalchemy import select, text
from sqlmodel import col

from lib.config.database import get_async_db_session
from lib.config.env import EXTRACTED_IMAGES_DIRNAME, Config
from lib.models.file import File
from lib.services.storage.base import OutsideStorageError
from lib.services.storage.local import resolve_path

BATCH_SIZE = 1000

# Settings that name a folder no row points to, by what the app keeps there.
WORKING_DIRS = {
    "TUS_WORKING_DIR": "partial uploads",
    "LOG_DIR": "logs",
    "DOCX_EXPORT_DIR": "Word exports",
}


class FileRow(BaseModel):
    """The columns of a `files` row the audit reads."""

    model_config = ConfigDict(from_attributes=True)

    file_name: str
    file_path: str
    original_file_path: str | None
    content_hash: str
    file_size: int


class Finding(BaseModel):
    path: str
    size: int
    # What the row says; None for a file found on disk.
    column: Literal["file_path", "original_file_path"] | None = None
    file_name: str | None = None
    content_hash: str | None = None


class Section(BaseModel):
    count: int
    distinct_paths: int
    total_bytes: int
    findings: list[Finding]


class WorkingDir(BaseModel):
    path: str
    purpose: str
    count: int
    total_bytes: int


class Report(BaseModel):
    uploads_dir: str
    rows: int
    files_on_disk: int
    bytes_on_disk: int
    missing_files: Section
    orphans: Section
    name_mismatches: Section
    outside_uploads: Section
    working_dirs: dict[str, WorkingDir]


def walk_files(root: str) -> dict[str, int]:
    """Every file under `root`, by absolute path, with its size."""

    def fail(error: OSError) -> None:
        # Skipping an unreadable folder in silence would turn its files into findings.
        # One deleted since it was listed (a Word export's scratch folder) has none.
        if not isinstance(error, FileNotFoundError):
            raise error

    sizes: dict[str, int] = {}
    for folder, _, names in os.walk(root, onerror=fail):
        for name in names:
            path = os.path.join(folder, name)
            try:
                sizes[path] = os.stat(path).st_size
            except FileNotFoundError:
                continue  # a broken link, or deleted since the folder was listed
    return sizes


def locate(root: str, path: str) -> tuple[str, bool]:
    """Where a row's path is on disk, and whether that is inside the storage.

    Resolved as the app does it: a row holds a full path, a relative one or a key.
    """
    try:
        return resolve_path(root, path), True
    except OutsideStorageError:
        return os.path.abspath(path), False


def make_section(root: str, findings: list[Finding]) -> Section:
    # Rows can spell one path in several ways: relative, absolute, or as a key.
    sizes = {locate(root, finding.path)[0]: finding.size for finding in findings}
    return Section(
        count=len(findings),
        distinct_paths=len(sizes),
        total_bytes=sum(sizes.values()),
        findings=sorted(findings, key=lambda finding: finding.path),
    )


class StorageAudit:
    """Walks the uploads folder once, then takes the rows a batch at a time."""

    def __init__(self, uploads_dir: str, working_dirs: dict[str, str]) -> None:
        self.root = os.path.abspath(uploads_dir)
        self.working_dirs = self._apart_from_stored_files(working_dirs)
        self.disk = walk_files(self.root)
        self.rows = 0
        self.referenced: set[str] = set()
        self.missing: list[Finding] = []
        self.mismatched: list[Finding] = []
        self.outside: list[Finding] = []

    def _apart_from_stored_files(self, working_dirs: dict[str, str]) -> dict[str, str]:
        """The working folders inside the uploads folder that hold no stored files.

        Logs and exports may share the uploads or extracted images folder. Leaving
        one of those out would hide the orphans in it. Links are resolved to compare
        the folders, then each path is given as the walk spells it.
        """
        root = Path(os.path.realpath(self.root))
        images = Path(os.path.realpath(root / EXTRACTED_IMAGES_DIRNAME))
        kept: dict[str, str] = {}
        for name, path in working_dirs.items():
            folder = Path(os.path.realpath(path))
            holds_stored_files = folder == root or images.is_relative_to(folder)
            if folder.is_relative_to(root) and not holds_stored_files:
                kept[name] = os.path.join(self.root, folder.relative_to(root))
        return kept

    def _working_dir_of(self, path: str) -> str | None:
        folders = [
            folder
            for folder in self.working_dirs.values()
            if path.startswith(folder + os.sep)
        ]
        # One working folder may hold another: the innermost is the file's own.
        return max(folders, key=len, default=None)

    def add_rows(self, rows: Iterable[FileRow]) -> None:
        for row in rows:
            self.rows += 1
            self._check_path(row, "file_path", row.file_path)
            if row.original_file_path:
                self._check_path(row, "original_file_path", row.original_file_path)
            extension = os.path.splitext(row.file_path)[1]
            if os.path.basename(row.file_path) != row.content_hash + extension:
                self.mismatched.append(_finding(row, "file_path", row.file_path))

    def _check_path(
        self,
        row: FileRow,
        column: Literal["file_path", "original_file_path"],
        path: str,
    ) -> None:
        resolved, inside = locate(self.root, path)
        self.referenced.add(resolved)
        if not inside:
            self.outside.append(_finding(row, column, path))
        # Not in the walk: outside the folder, or uploaded since. Ask the disk.
        if resolved not in self.disk and not os.path.isfile(resolved):
            self.missing.append(_finding(row, column, path))

    def report(self) -> Report:
        working: dict[str, list[int]] = {
            folder: [] for folder in self.working_dirs.values()
        }
        orphans: list[Finding] = []
        for path, size in self.disk.items():
            if folder := self._working_dir_of(path):
                working[folder].append(size)
            elif path not in self.referenced:
                orphans.append(Finding(path=path, size=size))
        return Report(
            uploads_dir=self.root,
            rows=self.rows,
            files_on_disk=len(self.disk),
            bytes_on_disk=sum(self.disk.values()),
            missing_files=make_section(self.root, self.missing),
            orphans=make_section(self.root, orphans),
            name_mismatches=make_section(self.root, self.mismatched),
            outside_uploads=make_section(self.root, self.outside),
            working_dirs={
                name: WorkingDir(
                    path=folder,
                    purpose=WORKING_DIRS[name],
                    count=len(working[folder]),
                    total_bytes=sum(working[folder]),
                )
                # Settings that share a folder each show all of it.
                for name, folder in self.working_dirs.items()
            },
        )


def _finding(
    row: FileRow, column: Literal["file_path", "original_file_path"], path: str
) -> Finding:
    return Finding(
        path=path,
        size=row.file_size,
        column=column,
        file_name=row.file_name,
        content_hash=row.content_hash,
    )


async def stream_rows() -> AsyncIterator[Sequence[FileRow]]:
    """The whole table in batches, from one read-only transaction."""
    stmt = select(
        col(File.file_name),
        col(File.file_path),
        col(File.original_file_path),
        col(File.content_hash),
        col(File.file_size),
    ).execution_options(yield_per=BATCH_SIZE)
    async with get_async_db_session() as session:
        await session.execute(text("SET TRANSACTION READ ONLY"))
        result = await session.stream(stmt)
        async for batch in result.partitions():
            yield [FileRow.model_validate(row) for row in batch]


async def run_audit(config: Config) -> Report:
    working_dirs = {name: getattr(config, name) for name in WORKING_DIRS}
    audit = StorageAudit(config.FILE_UPLOADS_MOUNT_PATH, working_dirs)
    async for batch in stream_rows():
        audit.add_rows(batch)
    return audit.report()
