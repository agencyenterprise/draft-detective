"""Convert files to markdown and persist them as cached DB artifacts.

Used by any workflow that needs the cached `File.markdown` column populated —
either as part of normal document processing, or after introducing new files
mid-pipeline (e.g. files downloaded by `reference_downloader`).
"""

import asyncio
import logging
import os
import shutil
import tempfile
from pathlib import Path

from langchain_core.messages.utils import count_tokens_approximately

from lib.models.file import FileRole
from lib.services.converters.archive_limits import check_archive_expansion
from lib.services.converters.base import convert_to_markdown as convert_to_markdown_fn
from lib.services.converters.docx_preprocessor import docx_preprocessor
from lib.services.docx.drawing_rasterization import rasterize_docx_drawings
from lib.services.docx.image_display_sizes import (
    DisplaySizes,
    read_docx_image_display_sizes,
)
from lib.services.files.document import FileDocument
from lib.services.files.image_extraction import extract_data_uri_images
from lib.services.files.images import replace_extracted_images
from lib.services.files.service import (
    get_file_by_id,
    load_file_document,
    update_file_artifacts,
)

logger = logging.getLogger(__name__)


def _converter_for(file_path: str, role: FileRole) -> str:
    """Pick the converter backend based on file role and extension.

    The main document, reviewer/response memos, and Review Assistant inputs
    (which may be any of those) go through markitdown for
    higher-fidelity output (tables, headings, bold/highlight, etc.). Downstream
    agents depend on that structure for the main document, and memos rely on
    formatting cues (e.g. the reviewer's rating marked by bold or highlight, or
    the echoed reviewer point set apart from the reply); memos are also few and
    small, so the memory trade-off does not apply. Supporting PDFs go through
    pypdfium2 — text-only but with a near-flat memory profile, which is what we
    need to convert academic reference batches without OOMing the worker.
    Non-PDF supporting files fall back to markitdown so .docx / .html / .csv
    etc. still work.
    """
    if role in (
        FileRole.MAIN,
        FileRole.REVIEWER_MEMO,
        FileRole.RESPONSE_MEMO,
        FileRole.REVIEW_INPUT,
    ):
        return "markitdown"
    if file_path.lower().endswith(".pdf"):
        return "pypdfium"
    return "markitdown"


async def convert_docx(
    docx_path: str, keep_data_uris: bool
) -> tuple[str, DisplaySizes | None]:
    """Convert a docx via markitdown; returns (markdown, display sizes).

    When images are being extracted (``keep_data_uris``), native charts and
    metafile pictures are first rendered to web-displayable images, and the
    images' display sizes are read from the same document the markdown came
    from.
    """
    # Before anything opens the package: rasterization and the display-size
    # read parse it with python-docx, ahead of and apart from markitdown.
    await asyncio.to_thread(check_archive_expansion, docx_path)
    rasterized = await rasterize_docx_drawings(docx_path) if keep_data_uris else None
    conversion_path = rasterized or docx_path
    try:
        markdown = await convert_to_markdown_fn(
            conversion_path, converter="markitdown", keep_data_uris=keep_data_uris
        )
        display_sizes = None
        if keep_data_uris:
            display_sizes = await asyncio.to_thread(
                read_docx_image_display_sizes, conversion_path
            )
        return markdown, display_sizes
    finally:
        if rasterized:
            os.remove(rasterized)


async def _convert_legacy_doc(
    file_path: str, is_legacy_doc_mime: bool, keep_data_uris: bool
) -> tuple[str, DisplaySizes | None]:
    """Convert a legacy .doc through a .docx made in a private temp directory.

    Uploads are deduplicated by content, so projects holding the same .doc
    share its stored path and can convert it at once. A .docx written beside
    the upload would be shared too: one run would delete it while another
    still reads it, or LibreOffice would hand back the other run's output.
    An ``application/msword`` file goes through LibreOffice; any other .doc
    is a .docx under the wrong extension and is just copied.
    """
    stored = Path(file_path)
    with tempfile.TemporaryDirectory(prefix="legacy-doc-") as workdir:
        if is_legacy_doc_mime:
            source = os.path.join(workdir, stored.name)
            await asyncio.to_thread(shutil.copyfile, file_path, source)
            docx_file_path = await docx_preprocessor.convert_doc_to_docx(source)
            logger.info(f"Converted {file_path} to DOCX: {docx_file_path}")
        else:
            docx_file_path = os.path.join(workdir, f"{stored.stem}.docx")
            await asyncio.to_thread(shutil.copyfile, file_path, docx_file_path)
            logger.info(f"Copied {file_path} to {docx_file_path}")
        return await convert_docx(docx_file_path, keep_data_uris)


async def convert_file_document_to_markdown(
    file_document: FileDocument,
    role: FileRole = FileRole.MAIN,
) -> FileDocument:
    """Return a copy of ``file_document`` with its markdown content populated.

    Handles legacy ``.doc`` files by first converting them to ``.docx``. If
    the document already has markdown set, returns it unchanged.

    The converter backend is chosen from the file's role: see
    ``_converter_for``. Legacy .doc/.docx files always go through
    markitdown regardless of role (pypdfium is PDF-only).
    """
    if file_document.markdown:
        logger.info(
            f"Using cached markdown for file {file_document.file_name} ({file_document.file_id})"
        )
        return file_document

    # Uploads keep their extension's case (`<hash>.DOCX`), so the path itself
    # is used as stored for every file operation; only the extension checks
    # are case-insensitive. Lowercasing the whole path fails to open the file
    # on a case-sensitive filesystem.
    file_path = file_document.file_path
    extension = os.path.splitext(file_path)[1].lower()
    is_legacy_doc_mime = file_document.file_type == "application/msword"
    is_legacy_doc_extension = extension == ".doc"

    # Keep embedded images as full data URIs only where they get extracted
    # below — everywhere else the truncated stub keeps the markdown small.
    keep_data_uris = role == FileRole.MAIN and bool(file_document.file_id)
    display_sizes: DisplaySizes | None = None

    if is_legacy_doc_mime or is_legacy_doc_extension:
        markdown, display_sizes = await _convert_legacy_doc(
            file_path, is_legacy_doc_mime, keep_data_uris
        )
    elif extension == ".docx":
        markdown, display_sizes = await convert_docx(file_path, keep_data_uris)
    else:
        markdown = await convert_to_markdown_fn(
            file_path,
            converter=_converter_for(file_path, role),
            keep_data_uris=keep_data_uris,
        )

    if keep_data_uris:
        # Move embedded images out of the markdown before it is persisted or
        # token-counted; each src is rewritten in place, so line numbers match
        # the un-extracted conversion exactly. Rows are replaced even when
        # nothing was extracted, so a reconversion clears children a previous
        # conversion created.
        extraction = await extract_data_uri_images(markdown, display_sizes)
        await replace_extracted_images(file_document.file_id, extraction.images)
        markdown = extraction.markdown

    return file_document.model_copy(
        update={
            "markdown": markdown,
            "markdown_token_count": count_tokens_approximately([markdown]),
        }
    )


async def convert_and_cache_file_markdown(file_id: str) -> None:
    """Convert a file to markdown (if not already cached) and persist to DB.

    Loads the file by id, runs markdown conversion when ``has_cached_markdown``
    is False, and writes the result back via ``update_file_artifacts`` so
    consumers reading via ``file_artifacts_service.get_project_files()`` serve
    it from the DB cache instead of converting the markdown on demand.
    """
    file = await get_file_by_id(file_id)
    if file.has_cached_markdown:
        return

    file_document = await load_file_document(file, use_cached_artifacts=False)
    # Files entering here come from reference_downloader (always supporting),
    # so route through the pypdfium path for PDFs.
    converted = await convert_file_document_to_markdown(
        file_document, role=FileRole.SUPPORT
    )
    if not converted.markdown:
        logger.warning(
            "Markdown conversion produced empty content for file %s; skipping cache write",
            file_id,
        )
        return

    await update_file_artifacts(file_id=file_id, markdown=converted.markdown)
