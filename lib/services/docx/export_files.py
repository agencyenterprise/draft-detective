"""Delete Word exports, which nobody reads again once they are delivered.

Each download writes a file of its own to ``DOCX_EXPORT_DIR``, and whoever delivers
it deletes it (``delete_export``). A sweep when the API starts clears the rest: the
exports from before that rule, and what a failure or a restart left behind.

An "original" download serves the stored upload itself, so nothing here goes by
path alone: only names exports have ever had are deleted. Those are an id, an
underscore and more, while an upload is stored as ``<content hash><extension>``.
"""

import logging
import os
import re
import shutil
import threading
import time
from datetime import timedelta
from pathlib import Path

from lib.config.env import config
from lib.services.docx.tracked_changes.models import WORKSPACE_PREFIX

logger = logging.getLogger(__name__)

# Far longer than an export takes to write and download.
MAX_AGE = timedelta(days=1)

_EXPORT_NAME = re.compile(
    r"([0-9a-f]{32}|[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12})_.+\.docx"
)


def is_export(path: str | Path) -> bool:
    """Whether ``path`` is a generated export, and not a stored upload."""
    path = Path(path)
    in_export_dir = path.parent.resolve() == Path(config.DOCX_EXPORT_DIR).resolve()
    return in_export_dir and _EXPORT_NAME.fullmatch(path.name) is not None


def delete_export(path: str | Path) -> None:
    """Delete a delivered export. A stored upload is left alone.

    Best effort: the caller has the document already, and the sweep tries again.
    """
    if not is_export(path):
        return
    try:
        Path(path).unlink(missing_ok=True)
    except OSError:
        logger.warning("Could not delete the DOCX export %s", path)


def sweep_exports(max_age: timedelta = MAX_AGE) -> int:
    """Delete exports and docx-editor workspaces older than ``max_age``.

    Returns the count removed. Every API process may run it at once, so an entry
    that is already gone is no error.
    """
    cutoff = time.time() - max_age.total_seconds()
    try:
        with os.scandir(config.DOCX_EXPORT_DIR) as entries:
            removed = sum(_remove_if_older(entry, cutoff) for entry in entries)
    except FileNotFoundError:
        return 0
    if removed:
        logger.info("Removed %d old DOCX exports", removed)
    return removed


def _remove_if_older(entry: os.DirEntry[str], cutoff: float) -> bool:
    try:
        if entry.stat(follow_symlinks=False).st_mtime >= cutoff:
            return False
        if entry.is_file(follow_symlinks=False) and _EXPORT_NAME.fullmatch(entry.name):
            os.remove(entry.path)
            return True
        if entry.is_dir(follow_symlinks=False) and entry.name.startswith(
            WORKSPACE_PREFIX
        ):
            shutil.rmtree(entry.path)
            return True
    except FileNotFoundError:
        pass
    except OSError:
        logger.warning("Could not remove the old DOCX export %s", entry.path)
    return False


def _sweep_and_log_failure() -> None:
    try:
        sweep_exports()
    except Exception:
        logger.exception("The DOCX export sweep failed")


def start_export_sweep() -> threading.Thread:
    """Sweep in the background, so neither startup nor shutdown waits for it."""
    thread = threading.Thread(
        target=_sweep_and_log_failure, name="docx-export-sweep", daemon=True
    )
    thread.start()
    return thread
