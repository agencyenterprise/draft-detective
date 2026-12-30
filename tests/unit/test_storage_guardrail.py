"""Only the storage module opens stored files.

A file's stored path (``File.file_path``) is a name to give the storage, not a path to
open: a storage that isn't this machine's disk has nothing there. Two checks read the
code for it. What they can't follow, a path passed along under another name, fails in
the unit tests instead, since the storage they run on has no files on disk.
"""

import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CODE = ("lib", "scripts", "evals_inspectai")

SETTING = "FILE_UPLOADS_MOUNT_PATH"
USES_THE_SETTING = {
    "lib/config/env.py",  # defines it, and the folders inside it
    "lib/services/storage/current.py",  # opens the storage there
    # The audit compares that folder with the rows, so it reads the folder itself.
    "lib/services/files/storage_audit.py",
    "scripts/storage_audit.py",
}

PATH_COLUMNS = {"file_path", "original_file_path", "image_path"}
STORAGE_METHODS = {
    "key",
    "read",
    "exists",
    "size",
    "delete",
    "download_response",
    "local_copy",
}
MAY_TAKE_A_STORED_PATH = {
    # What passes the path on to the storage
    *("stored_file_response", "delete_unreferenced_files"),
    # What reads the name only
    *("splitext", "basename"),
    # Queries, rows and logs
    *("col", "filter", "File", "debug", "info", "warning", "error"),
}


def _sources() -> dict[str, str]:
    return {
        path.relative_to(ROOT).as_posix(): path.read_text(encoding="utf-8")
        for folder in CODE
        for path in (ROOT / folder).rglob("*.py")
    }


def _names_the_setting(source: str) -> bool:
    return any(
        (isinstance(node, ast.Attribute) and node.attr == SETTING)
        or (isinstance(node, ast.Constant) and node.value == SETTING)
        for node in ast.walk(ast.parse(source))
    )


def _is_stored_path(node: ast.expr) -> bool:
    if isinstance(node, ast.Tuple | ast.List):
        return any(_is_stored_path(item) for item in node.elts)
    return isinstance(node, ast.Attribute) and node.attr in PATH_COLUMNS


def _may_take_a_stored_path(function: ast.expr) -> bool:
    if isinstance(function, ast.Attribute):
        # `os.path.exists` shares its name with the storage's own.
        if function.attr in STORAGE_METHODS:
            return ast.unparse(function.value) == "get_storage()"
        return function.attr in MAY_TAKE_A_STORED_PATH
    return isinstance(function, ast.Name) and function.id in MAY_TAKE_A_STORED_PATH


def _calls_given_a_stored_path(source: str) -> list[str]:
    """``line: call`` for each call that may not take a stored path and is given one."""
    return [
        f"{node.lineno}: {ast.unparse(node)}"
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Call)
        and not _may_take_a_stored_path(node.func)
        and any(map(_is_stored_path, [*node.args, *(kw.value for kw in node.keywords)]))
    ]


def test_only_the_storage_knows_where_files_are() -> None:
    users = {path for path, source in _sources().items() if _names_the_setting(source)}

    assert users == USES_THE_SETTING, (
        f"Only the storage module may use {SETTING}. Save, read and delete files "
        "through get_storage() (lib/services/storage/current.py)."
    )


def test_stored_paths_go_only_to_the_storage() -> None:
    calls = [
        f"{path}:{call}"
        for path, source in _sources().items()
        if path not in USES_THE_SETTING
        for call in _calls_given_a_stored_path(source)
    ]

    assert calls == [], (
        "A stored path is not a path to open. Use get_storage(): read() for the "
        "bytes, local_copy() for a tool that needs a file on disk. If the call opens "
        "nothing, add its name to MAY_TAKE_A_STORED_PATH."
    )


@pytest.mark.parametrize(
    "code",
    [
        "open(file.file_path)",
        "Path(row.original_file_path).read_bytes()",
        "os.remove(image.image_path)",
        "FileResponse(path=file.file_path)",
        "markitdown_converter.convert_to_markdown(file.file_path)",
        "os.path.exists(file.file_path)",
        "archive.read(file.file_path)",
        "asyncio.to_thread(shutil.copyfile, file.file_path, target)",
    ],
)
def test_the_check_sees_a_stored_path_opened(code: str) -> None:
    assert _calls_given_a_stored_path(code)


def test_the_check_lets_the_storage_take_a_stored_path() -> None:
    assert not _calls_given_a_stored_path("get_storage().exists(file.file_path)")


def test_the_check_sees_the_setting_used() -> None:
    assert _names_the_setting(f"os.path.join(config.{SETTING}, name)")
    assert _names_the_setting(f"os.getenv('{SETTING}')")
