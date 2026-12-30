"""The storage this process uses."""

from lib.config.env import config
from lib.services.storage.base import Storage
from lib.services.storage.local import LocalStorage

_storage: Storage = LocalStorage(config.FILE_UPLOADS_MOUNT_PATH)


def get_storage() -> Storage:
    """Call it where the storage is used, never at import: tests swap it."""
    return _storage
