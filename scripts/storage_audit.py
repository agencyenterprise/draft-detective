"""Compare the uploads folder with the files table, without changing either.

    uv run python scripts/storage_audit.py [--sample N] [--json]

It audits the folder in FILE_UPLOADS_MOUNT_PATH against the database in DATABASE_URL,
both read from the environment or `.env`, and reports:

- missing files: rows whose `file_path` or `original_file_path` isn't on disk
- orphans: files on disk that no row points to
- name mismatches: rows whose stored file isn't named `<content_hash><extension>`,
  the name vector search collections are built from (`get_collection_id`)
- paths outside the uploads folder
- the working folders (partial uploads, logs, Word exports), which no row points to

A row can appear in several sections. Relative paths resolve against the current
directory, as they do in the app, so run it from the directory the app runs in.
Sizes count each path once: the size on disk for files found there, the row's
`file_size` in the sections about rows. Files uploaded or deleted during the run can
show up as findings, so check again before acting on one.

`--json` prints every finding instead of a sample.
"""

import argparse
import asyncio
import os
from collections.abc import AsyncIterator, Iterable, Sequence
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict
from sqlalchemy import select, text
from sqlmodel import col

from lib.config.database import get_async_db_session
from lib.config.env import config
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
    working_dirs: dict[str, WorkingDir]


def walk_files(root: str) -> dict[str, int]:
    """Every file under `root`, by absolute path, with its size."""

    def fail(error: OSError) -> None:
        # A folder skipped in silence would turn its files into findings.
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
        self.root = os.path.abspath(uploads_dir)
        self.disk = walk_files(self.root)
        self.rows = 0
        self.referenced: set[str] = set()
        self.missing: list[Finding] = []
        self.mismatched: list[Finding] = []
        self.outside: list[Finding] = []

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


def human_size(size: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024:
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} TB"


def _describe(finding: Finding) -> str:
    line = f"  {finding.path} ({human_size(finding.size)})"
    if finding.column is None:
        return line
    return (
        f"{line} {finding.column} of {finding.file_name!r}, hash {finding.content_hash}"
    )


def format_section(title: str, section: Section, sample: int) -> list[str]:
    lines = [
        "",
        f"{title}: {section.count} "
        f"({section.distinct_paths} distinct paths, {human_size(section.total_bytes)})",
    ]
    lines += [_describe(finding) for finding in section.findings[:sample]]
    if section.count > sample:
        lines.append(f"  ... {section.count - sample} more (--json lists them all)")
    return lines


def format_report(report: Report, sample: int) -> str:
    lines = [
        f"Uploads folder: {report.uploads_dir}",
        f"On disk: {report.files_on_disk} files, {human_size(report.bytes_on_disk)}",
        f"In the database: {report.rows} rows",
    ]
    lines += format_section("Missing files", report.missing_files, sample)
    lines += format_section("Orphans", report.orphans, sample)
    lines += format_section("Name mismatches", report.name_mismatches, sample)
    lines += format_section(
        "Paths outside the uploads folder", report.outside_uploads, sample
    )
    lines += ["", "Working folders (not uploads):"]
    lines += [
        f"  {name}/ ({folder.purpose}): {folder.count} files, {human_size(folder.total_bytes)}"
        for name, folder in report.working_dirs.items()
    ]
    return "\n".join(lines)


def sample_size(value: str) -> int:
    number = int(value)
    if number < 0:
        raise argparse.ArgumentTypeError("must be 0 or more")
    return number


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="Compare the uploads folder with the files table (read-only)."
    )
    parser.add_argument(
        "--sample", type=sample_size, default=10, help="findings to print per section"
    )
    parser.add_argument(
        "--json", action="store_true", help="print every finding, as JSON"
    )
    args = parser.parse_args(argv)
    uploads_dir = config.FILE_UPLOADS_MOUNT_PATH
    if not os.path.isdir(uploads_dir):
        raise SystemExit(f"No uploads folder at {os.path.abspath(uploads_dir)}.")
    report = asyncio.run(run_audit(uploads_dir))
    if args.json:
        print(report.model_dump_json(indent=2))
    else:
        print(format_report(report, args.sample))


if __name__ == "__main__":
    main()
