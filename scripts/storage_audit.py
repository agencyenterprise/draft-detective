"""Compare the uploads folder with the files table, without changing either.

    uv run python scripts/storage_audit.py [--sample N] [--json]

It audits the folder in FILE_UPLOADS_MOUNT_PATH against the database in DATABASE_URL,
both read from the environment or `.env`, and reports:

- missing files: rows whose `file_path` or `original_file_path` isn't on disk
- orphans: files on disk that no row points to
- name mismatches: rows whose stored file isn't named `<content_hash><extension>`,
  the name vector search collections are built from (`get_collection_id`)
- paths outside the uploads folder
- paths the app refuses: rows whose `file_path`, as stored, doesn't start with
  FILE_UPLOADS_MOUNT_PATH, so downloads reject it even when the file is in the folder
- the working folders (TUS_WORKING_DIR, LOG_DIR and DOCX_EXPORT_DIR), which no row
  points to. One outside the uploads folder isn't read. One that is the uploads or
  extracted images folder is audited like the rest of it, so its files are orphans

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

from lib.config.env import config
from lib.services.files.storage_audit import Finding, Report, Section, run_audit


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
    lines += format_section("Paths the app refuses", report.refused_paths, sample)
    lines += ["", "Working folders in the uploads folder:"]
    lines += [
        f"  {folder.path} ({folder.purpose}): {folder.count} files, {human_size(folder.total_bytes)}"
        for folder in report.working_dirs.values()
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
    report = asyncio.run(run_audit(config))
    if args.json:
        print(report.model_dump_json(indent=2))
    else:
        print(format_report(report, args.sample))


if __name__ == "__main__":
    main()
