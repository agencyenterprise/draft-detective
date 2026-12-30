import logging
import re
import uuid

import httpx
from langchain.tools import ToolRuntime, tool
from pydantic import BaseModel, Field
from tenacity import (
    before_sleep_log,
    retry,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential,
)

from lib.config.env import config
from lib.models.file import AUTO_DOWNLOADED_DESCRIPTION_PREFIX, FileRole
from lib.services.files.service import create_file_record
from lib.services.postgres_rate_limiter import PostgresRateLimiter
from lib.services.storage.base import StoredFile
from lib.services.storage.current import get_storage
from lib.workflows.context import ContextSchema
from lib.workflows.reference_downloader.tools.direct_fetch import fetch_pdf_directly
from lib.workflows.reference_downloader.tools.url_guard import BlockedUrlError

logger = logging.getLogger(__name__)

# Jina Reader rate limits (requests per minute): 20 anonymously, per source IP;
# 500 with an API key, per key. https://jina.ai/api-dashboard/rate-limit
JINA_ANONYMOUS_RPM = 20
JINA_AUTHENTICATED_RPM = 500


def _jina_headers() -> dict[str, str]:
    """Bearer auth when a key is configured; anonymous otherwise."""
    if config.JINA_API_KEY:
        return {"Authorization": f"Bearer {config.JINA_API_KEY}"}
    return {}


def _jina_rpm() -> int:
    return JINA_AUTHENTICATED_RPM if config.JINA_API_KEY else JINA_ANONYMOUS_RPM


# Backed by Postgres so the cap is enforced across all workers/pods, not per-worker.
jina_rate_limiter = PostgresRateLimiter(
    bucket_key="jina-api",
    requests_per_second=_jina_rpm() / 60,
    check_every_n_seconds=1.0,
    max_bucket_size=_jina_rpm(),
)


class DownloadFileFromUrlResponse(BaseModel):
    file_id: str | None = Field(description="The ID of the downloaded file")
    message: str = Field(
        description="A message with the outcome details of the download operation"
    )
    success: bool = Field(description="Whether the download operation was successful")


@tool()
async def download_file_from_url(
    url: str, reference: str, runtime: ToolRuntime[ContextSchema]
) -> str:
    """
    Download a file from a URL.

    Args:
        url: The URL of the file to download.
        reference: The original reference text of the file being downloaded.

    Returns:
        A JSON string with the response from the download operation, containing the fields:
        - file_id: The ID of the downloaded file or null if the download operation failed
        - message: A message with the outcome details of the download operation or the error message if the download operation failed
        - success: Whether the download operation was successful or false if it failed
    """

    response = await _download_file_from_url_async(url, reference, runtime.context)
    return response.model_dump_json()


async def _download_file_from_url_async(
    url: str, reference: str, context: ContextSchema
) -> DownloadFileFromUrlResponse:
    try:
        saved_file = await _download_direct_url(url)
    except BlockedUrlError as exc:
        logger.warning("Refused to download %s: %s", url, exc)
        return DownloadFileFromUrlResponse(
            file_id=None,
            message=(
                f"Refused to download {url}: it points to a private or internal "
                "address. Only public URLs can be downloaded."
            ),
            success=False,
        )
    except httpx.HTTPError as exc:
        # Includes connect errors and timeouts, so a blocked egress path shows up here.
        logger.warning("Download failed for %s: %s: %s", url, type(exc).__name__, exc)
        return DownloadFileFromUrlResponse(
            file_id=None,
            message=f"Failed to download content from {url}. Error: {exc}",
            success=False,
        )
    except Exception as exc:
        logger.error(
            "Unexpected error downloading %s: %s: %s",
            url,
            type(exc).__name__,
            exc,
            exc_info=True,
        )
        raise

    file_id = await _persist_file_record(
        saved_file=saved_file,
        reference_details=reference,
        project_id=context.project_id,
        user_id=uuid.UUID(context.user_id) if context.user_id else None,
    )
    if file_id is None:
        return DownloadFileFromUrlResponse(
            file_id=None,
            message=(
                f"Downloaded content from {url} but could not save it as a project "
                "file. This is an internal error, not a problem with the URL; "
                "retrying the same URL is unlikely to help."
            ),
            success=False,
        )

    return DownloadFileFromUrlResponse(
        file_id=file_id,
        message=f"Successfully downloaded content from {url} and saved to file with ID {file_id}",
        success=True,
    )


class SavedFile(StoredFile):
    extension: str
    content_type: str


async def _download_direct_url(url: str) -> SavedFile:
    """Download content from URL, saving a PDF directly and anything else via Jina.

    Any failure of the direct fetch falls back to Jina, which fetches from its own
    network. A blocked egress path usually drops the connection (connect error or
    timeout) instead of answering with an HTTP status, so the fallback cannot be
    limited to status errors.

    The exception is a URL ``refuse_non_public`` blocks: it raises, and is not
    handed to Jina either, so an internal address never leaves the deployment.
    """
    try:
        pdf = await fetch_pdf_directly(url)
    except BlockedUrlError:
        raise
    except Exception as exc:
        logger.warning(
            "Direct fetch of %s failed (%s); falling back to Jina",
            url,
            _describe_error(exc),
        )
        return await _download_with_jina_api(url)

    if pdf is None:
        return await _download_with_jina_api(url)

    saved_file = await _save_content(pdf.content, ".pdf", "application/pdf")
    logger.info(
        "Saved PDF from %s (%d bytes, final URL %s) as %s",
        url,
        len(pdf.content),
        pdf.final_url,
        saved_file.path,
    )
    return saved_file


def _describe_error(exc: Exception) -> str:
    if isinstance(exc, httpx.HTTPStatusError):
        return _describe_http_error(exc)
    # Timeouts often stringify to '', so name the exception class explicitly.
    return f"{type(exc).__name__}: {exc}"


def _describe_http_error(exc: httpx.HTTPStatusError) -> str:
    """Status plus who answered and what they said.

    A 403 from a corporate egress proxy, from a publisher's bot protection and from
    r.jina.ai itself all reach the tool as the same exception; the `server` header
    and the first line of the body are what tell them apart in the log.
    """
    response = exc.response
    server = response.headers.get("server", "-")
    via = response.headers.get("via", "-")
    body = response.text[:200].replace("\n", " ") if response.text else ""
    return (
        f"HTTP {response.status_code} final_url={response.url} server={server!r} "
        f"via={via!r} body={body!r}"
    )


def is_rate_limited(exc: BaseException) -> bool:
    return isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code == 429


@retry(
    retry=retry_if_exception(is_rate_limited),
    stop=stop_after_attempt(5),
    wait=wait_exponential(multiplier=30, min=30, max=360),
    before_sleep=before_sleep_log(logger, logging.WARNING),
)
async def _download_with_jina_api(url: str) -> SavedFile:
    """Download content using Jina API and save as markdown; raises on any fetch failure or empty content."""

    await jina_rate_limiter.aacquire()
    jina_url = f"https://r.jina.ai/{url}"
    headers = _jina_headers()
    logger.info(
        "Fetching %s via Jina reader (%s)",
        url,
        "authenticated" if headers else "anonymous",
    )
    try:
        async with httpx.AsyncClient(timeout=120.0, headers=headers) as client:
            response = await client.get(jina_url, follow_redirects=True)
            response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        # Logged here, before the caller collapses it into a generic failure, so the
        # log says which hop failed: the publisher or r.jina.ai itself.
        logger.warning("Jina reader failed for %s (%s)", url, _describe_http_error(exc))
        raise
    except httpx.HTTPError as exc:
        # Timeouts often stringify to '', so name the exception class explicitly.
        logger.warning(
            "Jina reader failed for %s: %s: %s", url, type(exc).__name__, exc
        )
        raise

    markdown_content = response.text
    if not markdown_content:
        raise ValueError(f"Jina API returned empty content for {url}")

    saved_file = await _save_content(
        markdown_content.encode("utf-8"), ".md", "text/markdown"
    )
    logger.info(
        "Saved markdown from %s via Jina (%d chars) as %s",
        url,
        len(markdown_content),
        saved_file.path,
    )
    return saved_file


async def _persist_file_record(
    saved_file: SavedFile,
    reference_details: str,
    project_id: str,
    user_id: uuid.UUID | None,
) -> str | None:
    """Create a File record for a downloaded file and return its UUID."""
    if not user_id:
        raise ValueError(
            f"Cannot create file record because user_id is missing: user_id={user_id}"
        )

    try:
        project_uuid = uuid.UUID(str(project_id))
        user_id_uuid = uuid.UUID(str(user_id))

        description = f"{AUTO_DOWNLOADED_DESCRIPTION_PREFIX} for the reference: {reference_details}]"

        file = await create_file_record(
            project_id=project_uuid,
            file_name=_build_file_name(reference_details, saved_file.extension),
            file_path=saved_file.path,
            file_type=saved_file.content_type,
            file_size=saved_file.size,
            content_hash=saved_file.content_hash,
            role=FileRole.SUPPORTING_CANDIDATE,
            uploaded_by=user_id_uuid,
            original_file_path=None,
            description=description,
        )

        return str(file.id)
    except Exception as exc:
        logger.error(
            f"Failed to create file record for {saved_file.path}: {exc}", exc_info=True
        )
        return None


def _build_file_name(reference_details: str, extension: str) -> str:
    """Generate a user-friendly file name based on the reference details."""
    sanitized = re.sub(r"[^a-z0-9]+", "_", reference_details.lower()).strip("_")
    trimmed = sanitized[:80] if sanitized else "reference"
    return f"{trimmed}{extension}"


async def _save_content(content: bytes, extension: str, content_type: str) -> SavedFile:
    stored = await get_storage().save(content, extension)
    return SavedFile(
        **stored.model_dump(), extension=extension, content_type=content_type
    )
