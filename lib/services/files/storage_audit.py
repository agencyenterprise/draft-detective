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
from lib.models.file import File

BATCH_SIZE = 1000

# Folders under the uploads folder that hold no uploads, by what the app keeps there:
# `lib/api/routers/tus_upload.py`, `lib/config/logger.py`, `lib/services/docx/manipulator.py`.
WORKING_DIRS = {
    "tus": "partial uploads",
    "logs": "logs",
    "processed_docx": "Word exports",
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
    refused_paths: Section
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


def make_section(findings: list[Finding]) -> Section:
    # Rows can spell one path in several ways, relative and absolute.
    sizes = {os.path.abspath(finding.path): finding.size for finding in findings}
    return Section(
        count=len(findings),
        distinct_paths=len(sizes),
        total_bytes=sum(sizes.values()),
        findings=sorted(findings, key=lambda finding: finding.path),
    )


class StorageAudit:
    """Walks the uploads folder once, then takes the rows a batch at a time."""

    def __init__(self, uploads_dir: str) -> None:
        self.uploads_dir = uploads_dir
        self.root = os.path.abspath(uploads_dir)
        self.disk = walk_files(self.root)
        self.rows = 0
        self.referenced: set[str] = set()
        self.missing: list[Finding] = []
        self.mismatched: list[Finding] = []
        self.outside: list[Finding] = []
        self.refused: list[Finding] = []

    def add_rows(self, rows: Iterable[FileRow]) -> None:
        for row in rows:
            self.rows += 1
            self._check_path(row, "file_path", row.file_path)
            if row.original_file_path:
                self._check_path(row, "original_file_path", row.original_file_path)
            extension = os.path.splitext(row.file_path)[1]
            if os.path.basename(row.file_path) != row.content_hash + extension:
                self.mismatched.append(_finding(row, "file_path", row.file_path))
            # The check downloads make (`routers/files.py`, `projects/zip.py`): on the
            # path as stored, so another spelling of the same folder fails it.
            if not row.file_path.startswith(self.uploads_dir):
                self.refused.append(_finding(row, "file_path", row.file_path))

    def _check_path(
        self,
        row: FileRow,
        column: Literal["file_path", "original_file_path"],
        path: str,
    ) -> None:
        resolved = os.path.abspath(path)
        self.referenced.add(resolved)
        if not Path(resolved).is_relative_to(self.root):
            self.outside.append(_finding(row, column, path))
        # Not in the walk: outside the folder, or uploaded since. Ask the disk.
        if resolved not in self.disk and not os.path.isfile(resolved):
            self.missing.append(_finding(row, column, path))

    def report(self) -> Report:
        working: dict[str, list[int]] = {name: [] for name in WORKING_DIRS}
        orphans: list[Finding] = []
        for path, size in self.disk.items():
            folder = Path(path).relative_to(self.root).parts[0]
            if folder in working and path != os.path.join(self.root, folder):
                working[folder].append(size)
            elif path not in self.referenced:
                orphans.append(Finding(path=path, size=size))
        return Report(
            uploads_dir=self.root,
            rows=self.rows,
            files_on_disk=len(self.disk),
            bytes_on_disk=sum(self.disk.values()),
            missing_files=make_section(self.missing),
            orphans=make_section(orphans),
            name_mismatches=make_section(self.mismatched),
            outside_uploads=make_section(self.outside),
            refused_paths=make_section(self.refused),
            working_dirs={
                name: WorkingDir(
                    purpose=WORKING_DIRS[name], count=len(sizes), total_bytes=sum(sizes)
                )
                for name, sizes in working.items()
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


async def run_audit(uploads_dir: str) -> Report:
    audit = StorageAudit(uploads_dir)
    async for batch in stream_rows():
        audit.add_rows(batch)
    return audit.report()
