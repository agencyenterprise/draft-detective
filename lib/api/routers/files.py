from fastapi import APIRouter, Depends, HTTPException, Query

from lib.api.auth import get_current_user_optional
from lib.api.services.stored_file_response import stored_file_response
from lib.models.user import User
from lib.services.files.access import (
    check_file_access,
    check_file_access_by_share_token,
)

router = APIRouter(tags=["files"])

# Types a browser shows without running anything the file carries. A file's
# type comes from its bytes (libmagic on upload, the document for an extracted
# image, the remote server for a downloaded reference), so anything else, HTML
# and SVG above all, is sent as a download: rendered inline through the
# frontend's same-origin proxy, its script would run with the viewer's session.
_INLINE_TYPES = frozenset(
    {
        "application/pdf",
        "image/png",
        "image/jpeg",
        "image/gif",
        "image/webp",
        "image/bmp",
        "text/plain",
    }
)


@router.get("/api/files/download/{file_id}")
async def download_file(
    file_id: str,
    share_token: str | None = Query(None, description="Share token for public access"),
    current_user: User | None = Depends(get_current_user_optional),
):
    """
    Download a file by ID with access control.

    This endpoint supports two access modes:
    1. Authenticated access: User may read the project containing the file (its
       owner, or an admin when the project is shared with admins)
    2. Share token access: Valid share token for the project grants read access

    Args:
        file_id: UUID of the file to download
        share_token: Optional share token for unauthenticated access
        current_user: Authenticated user from JWT token (optional when share_token provided)

    Returns:
        The file contents

    Raises:
        HTTPException: 400 for invalid file ID, 401 if not authenticated, 404 if file not found, 403 if access denied
    """
    # Check access via share token or user authentication
    if share_token:
        file = await check_file_access_by_share_token(file_id, share_token)
    elif current_user:
        file = await check_file_access(file_id, current_user)
    else:
        raise HTTPException(status_code=401, detail="Authentication required")

    # Named after the upload, or the browser names it after the URL (the file's
    # id). Inline, so a PDF or image still opens in the tab the link opens.
    return await stored_file_response(
        file.file_path,
        media_type=file.file_type,
        filename=file.file_name,
        inline=file.file_type in _INLINE_TYPES,
        headers={"X-Content-Type-Options": "nosniff"},
    )
