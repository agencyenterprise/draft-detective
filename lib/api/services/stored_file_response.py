"""Serve a stored file to a client.

Every download of one goes through here, so a storage that can hand out links of its
own (signed S3 URLs) changes nothing in the routes.
"""

from fastapi import HTTPException, Response

from lib.services.storage.base import OutsideStorageError
from lib.services.storage.current import get_storage


async def stored_file_response(
    path: str,
    *,
    media_type: str,
    filename: str,
    inline: bool = False,
    headers: dict[str, str] | None = None,
) -> Response:
    try:
        return await get_storage().download_response(
            path,
            media_type=media_type,
            filename=filename,
            inline=inline,
            headers=headers,
        )
    except OutsideStorageError as error:
        raise HTTPException(
            status_code=400, detail="File path is not within the upload mount path"
        ) from error
    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail="File not found on disk") from error
