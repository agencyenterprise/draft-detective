"""Unit tests for `lib.services.files.conversion`.

DB and converter dependencies are mocked; the file under test is just a thin
orchestrator over them, so the value is in pinning down its branching:
cached-markdown short-circuit, legacy `.doc` MIME / extension handling, and
the cache-write path in ``convert_and_cache_file_markdown``.
"""

import asyncio
import os
import shutil
import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from lib.models.file import FileRole
from lib.services.files.conversion import (
    _converter_for,
    convert_and_cache_file_markdown,
    convert_file_document_to_markdown,
)
from lib.services.files.document import FileDocument
from tests.memory_storage import MemoryStorage

MODULE = "lib.services.files.conversion"
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


# What the `File` rows would say, by file id.
_STORED_PATHS: dict[str, str] = {}


def _converted(convert: AsyncMock) -> str:
    """The name of the file the converter was given, once."""
    convert.assert_awaited_once()
    assert convert.await_args is not None
    return os.path.basename(convert.await_args.args[0])


@pytest.fixture(autouse=True)
def _stored_paths(storage: MemoryStorage):
    async def get_stored_path(file_id: str) -> str:
        return _STORED_PATHS[file_id]

    with patch(f"{MODULE}.get_stored_path", new=get_stored_path):
        for name in ("abc.docx", "ref.pdf", "ABC.MD", "ABC.DOCX"):
            storage.put(name)
        yield
    _STORED_PATHS.clear()


def _file_document(
    *,
    file_path: str = "abc.docx",
    file_type: str = DOCX_MIME,
    markdown: str = "",
) -> FileDocument:
    file_id = str(uuid.uuid4())
    _STORED_PATHS[file_id] = file_path
    return FileDocument(
        file_id=file_id,
        file_name="main_document.docx",
        file_type=file_type,
        markdown=markdown,
        markdown_token_count=0,
    )


# --- convert_file_document_to_markdown ---


@pytest.mark.asyncio
async def test_returns_cached_markdown_unchanged():
    cached = _file_document(markdown="# already converted")

    with patch(f"{MODULE}.convert_to_markdown_fn") as convert_mock:
        result = await convert_file_document_to_markdown(cached)

    assert result is cached
    convert_mock.assert_not_called()


@pytest.mark.asyncio
async def test_converts_modern_docx_via_markitdown():
    doc = _file_document(file_path="abc.docx")

    with (
        patch(f"{MODULE}.rasterize_docx_drawings", new=AsyncMock(return_value=None)),
        patch(
            f"{MODULE}.replace_extracted_images", new=AsyncMock()
        ) as replace_images_mock,
        patch(
            f"{MODULE}.convert_to_markdown_fn",
            new=AsyncMock(return_value="# converted"),
        ) as convert_mock,
    ):
        result = await convert_file_document_to_markdown(doc)

    assert _converted(convert_mock) == "abc.docx"
    assert convert_mock.await_args.kwargs == {
        "converter": "markitdown",
        "keep_data_uris": True,
    }
    assert result is not doc
    assert result.markdown == "# converted"
    assert result.markdown_token_count > 0
    assert doc.markdown == ""  # original untouched (model_copy)
    # Rows are replaced even when extraction finds nothing, so reconversion
    # clears children a previous conversion created.
    replace_images_mock.assert_awaited_once_with(doc.file_id, [])


@pytest.mark.asyncio
async def test_legacy_doc_mime_is_preprocessed_to_docx(storage: MemoryStorage):
    """`application/msword` is converted by LibreOffice, in a scratch folder."""
    stored = storage.put("legacy.doc", b"binary")
    doc = _file_document(file_path=stored, file_type="application/msword")
    scratch_dirs: list[str] = []

    async def fake_doc_to_docx(path: str, scratch_dir: str) -> str:
        assert os.path.dirname(path) != scratch_dir
        scratch_dirs.append(scratch_dir)
        return shutil.copy(path, os.path.join(scratch_dir, "legacy.docx"))

    preprocessor = MagicMock()
    preprocessor.convert_doc_to_docx = AsyncMock(side_effect=fake_doc_to_docx)

    with (
        patch(f"{MODULE}.docx_preprocessor", preprocessor),
        patch(f"{MODULE}.rasterize_docx_drawings", new=AsyncMock(return_value=None)),
        patch(f"{MODULE}.replace_extracted_images", new=AsyncMock()),
        patch(
            f"{MODULE}.convert_to_markdown_fn",
            new=AsyncMock(return_value="# legacy"),
        ) as convert_mock,
    ):
        result = await convert_file_document_to_markdown(doc)

    [scratch_dir] = scratch_dirs
    convert_mock.assert_awaited_once_with(
        os.path.join(scratch_dir, "legacy.docx"),
        converter="markitdown",
        keep_data_uris=True,
    )
    assert not os.path.exists(scratch_dir)
    assert result.markdown == "# legacy"


@pytest.mark.asyncio
async def test_a_docx_labelled_msword_is_read_as_it_is():
    doc = _file_document(file_path="abc.docx", file_type="application/msword")
    preprocessor = MagicMock()

    with (
        patch(f"{MODULE}.docx_preprocessor", preprocessor),
        patch(
            f"{MODULE}.convert_docx", new=AsyncMock(return_value=("# Reply", None))
        ) as docx_mock,
    ):
        await convert_file_document_to_markdown(doc, role=FileRole.SUPPORT)

    assert _converted(docx_mock) == "abc.docx"
    preprocessor.convert_doc_to_docx.assert_not_called()


@pytest.mark.asyncio
async def test_legacy_doc_extension_without_msword_mime_uses_copy_path(
    storage: MemoryStorage,
):
    """`.doc` extension (with non-msword MIME) is copied to a private `.docx`."""
    stored = storage.put("legacy.doc", b"zip")
    doc = _file_document(file_path=stored, file_type="application/octet-stream")

    with (
        patch(f"{MODULE}.rasterize_docx_drawings", new=AsyncMock(return_value=None)),
        patch(f"{MODULE}.replace_extracted_images", new=AsyncMock()),
        patch(
            f"{MODULE}.convert_to_markdown_fn",
            new=AsyncMock(return_value="# copied"),
        ) as convert_mock,
    ):
        result = await convert_file_document_to_markdown(doc)

    assert _converted(convert_mock) == "legacy.docx"
    assert convert_mock.await_args is not None
    assert not os.path.exists(convert_mock.await_args.args[0])
    assert result.markdown == "# copied"


# --- convert_and_cache_file_markdown ---


def _file_row(*, has_cached: bool, file_id: str | None = None) -> SimpleNamespace:
    """Lightweight stand-in for a SQLModel `File` row."""
    return SimpleNamespace(
        id=file_id or str(uuid.uuid4()),
        has_cached_markdown=has_cached,
    )


@pytest.mark.asyncio
async def test_cache_skip_when_file_already_has_markdown():
    file_id = str(uuid.uuid4())
    file_row = _file_row(has_cached=True, file_id=file_id)

    with (
        patch(f"{MODULE}.get_file_by_id", new=AsyncMock(return_value=file_row)),
        patch(f"{MODULE}.load_file_document") as load_mock,
        patch(f"{MODULE}.update_file_artifacts") as update_mock,
    ):
        await convert_and_cache_file_markdown(file_id)

    load_mock.assert_not_called()
    update_mock.assert_not_called()


@pytest.mark.asyncio
async def test_cache_persists_converted_markdown():
    file_id = str(uuid.uuid4())
    file_row = _file_row(has_cached=False, file_id=file_id)
    loaded = _file_document(markdown="")
    converted = loaded.model_copy(
        update={"markdown": "# fresh", "markdown_token_count": 2}
    )

    with (
        patch(f"{MODULE}.get_file_by_id", new=AsyncMock(return_value=file_row)),
        patch(f"{MODULE}.load_file_document", new=AsyncMock(return_value=loaded)),
        patch(
            f"{MODULE}.convert_file_document_to_markdown",
            new=AsyncMock(return_value=converted),
        ),
        patch(f"{MODULE}.update_file_artifacts", new=AsyncMock()) as update_mock,
    ):
        await convert_and_cache_file_markdown(file_id)

    update_mock.assert_awaited_once_with(file_id=file_id, markdown="# fresh")


@pytest.mark.asyncio
async def test_cache_skips_write_when_conversion_yields_empty_markdown():
    """Empty markdown shouldn't overwrite the DB cache (logged + skipped)."""
    file_id = str(uuid.uuid4())
    file_row = _file_row(has_cached=False, file_id=file_id)
    loaded = _file_document(markdown="")
    empty_converted = loaded.model_copy(
        update={"markdown": "", "markdown_token_count": 0}
    )

    with (
        patch(f"{MODULE}.get_file_by_id", new=AsyncMock(return_value=file_row)),
        patch(f"{MODULE}.load_file_document", new=AsyncMock(return_value=loaded)),
        patch(
            f"{MODULE}.convert_file_document_to_markdown",
            new=AsyncMock(return_value=empty_converted),
        ),
        patch(f"{MODULE}.update_file_artifacts", new=AsyncMock()) as update_mock,
    ):
        await convert_and_cache_file_markdown(file_id)

    update_mock.assert_not_called()


# --- _converter_for ---


@pytest.mark.parametrize(
    ("path", "role", "expected"),
    [
        ("/uploads/a.pdf", FileRole.MAIN, "opendataloader"),
        ("/uploads/a.PDF", FileRole.MAIN, "opendataloader"),
        ("/uploads/a.html", FileRole.MAIN, "markitdown"),
        ("/uploads/a.pdf", FileRole.REVIEW_INPUT, "opendataloader"),
        ("/uploads/a.pdf", FileRole.REVIEWER_MEMO, "opendataloader"),
        ("/uploads/a.pdf", FileRole.RESPONSE_MEMO, "opendataloader"),
        ("/uploads/a.pdf", FileRole.SUPPORT, "pypdfium"),
        ("/uploads/a.pdf", FileRole.SUPPORTING_CANDIDATE, "pypdfium"),
        ("/uploads/a.docx", FileRole.SUPPORT, "markitdown"),
    ],
)
def test_converter_for(path, role, expected):
    assert _converter_for(path, role) == expected


def test_a_supporting_pdf_without_an_extension_goes_through_pypdfium(tmp_path):
    stored = tmp_path / "0a1b2c"
    stored.write_bytes(b"%PDF-1.7\n")

    assert _converter_for(str(stored), FileRole.SUPPORT) == "pypdfium"


@pytest.mark.asyncio
async def test_supporting_pdf_goes_through_pypdfium_without_extraction():
    doc = _file_document(file_path="ref.pdf", file_type="application/pdf")

    with (
        patch(
            f"{MODULE}.convert_to_markdown_fn",
            new=AsyncMock(return_value="pdf text"),
        ) as convert_mock,
        patch(f"{MODULE}.replace_extracted_images", new=AsyncMock()) as replace_mock,
    ):
        result = await convert_file_document_to_markdown(doc, role=FileRole.SUPPORT)

    assert _converted(convert_mock) == "ref.pdf"
    assert convert_mock.await_args.kwargs == {
        "converter": "pypdfium",
        "keep_data_uris": False,
    }
    replace_mock.assert_not_awaited()
    assert result.markdown == "pdf text"


@pytest.mark.asyncio
async def test_rasterized_temp_docx_is_used_and_removed(tmp_path):
    """When charts were rendered, the conversion and the display-size read
    both use the rasterized copy, which is deleted afterwards."""
    doc = _file_document(file_path="abc.docx")
    rasterized_path = str(tmp_path / "rasterized.docx")
    with open(rasterized_path, "wb") as f:
        f.write(b"fake docx")

    with (
        patch(
            f"{MODULE}.rasterize_docx_drawings",
            new=AsyncMock(return_value=rasterized_path),
        ),
        patch(f"{MODULE}.replace_extracted_images", new=AsyncMock()),
        patch(
            f"{MODULE}.read_docx_image_display_sizes", return_value=None
        ) as sizes_mock,
        patch(
            f"{MODULE}.convert_to_markdown_fn",
            new=AsyncMock(return_value="# converted"),
        ) as convert_mock,
    ):
        await convert_file_document_to_markdown(doc)

    convert_mock.assert_awaited_once_with(
        rasterized_path, converter="markitdown", keep_data_uris=True
    )
    sizes_mock.assert_called_once_with(rasterized_path)
    assert not os.path.exists(rasterized_path)


# --- path casing ---


@pytest.mark.asyncio
async def test_uppercase_extension_path_is_opened_as_stored():
    # Uploads keep their extension's case, and production's filesystem is
    # case-sensitive, so a lowercased path would not open.
    doc = _file_document(file_path="ABC.MD", file_type="text/markdown")
    with patch(
        f"{MODULE}.convert_to_markdown_fn", new=AsyncMock(return_value="# Reply")
    ) as convert_mock:
        await convert_file_document_to_markdown(doc, role=FileRole.REVIEWER_MEMO)

    assert _converted(convert_mock) == "ABC.MD"


@pytest.mark.asyncio
async def test_uppercase_docx_extension_takes_the_docx_path_as_stored():
    doc = _file_document(file_path="ABC.DOCX")
    with patch(
        f"{MODULE}.convert_docx", new=AsyncMock(return_value=("# Reply", None))
    ) as docx_mock:
        await convert_file_document_to_markdown(doc, role=FileRole.REVIEWER_MEMO)

    assert _converted(docx_mock) == "ABC.DOCX"


@pytest.mark.asyncio
async def test_uppercase_doc_extension_is_copied_as_docx(storage: MemoryStorage):
    # With the stored case, `.replace(".doc", ".docx")` would not match `.DOC`
    # and the copy would target the file itself.
    stored = storage.put("ABC.DOC", b"zip")
    doc = _file_document(file_path=stored, file_type="application/zip")
    with patch(
        f"{MODULE}.convert_docx", new=AsyncMock(return_value=("# Reply", None))
    ) as docx_mock:
        await convert_file_document_to_markdown(doc, role=FileRole.REVIEWER_MEMO)

    assert _converted(docx_mock) == "ABC.docx"


# --- concurrent conversions of one stored .doc ---


async def _convert_twice_with_overlap(doc: FileDocument) -> list[str]:
    """Run two conversions of ``doc`` so the first finishes while the second reads.

    Uploads are deduplicated by content, so two projects holding the same .doc
    share one stored path and can convert it at the same time.
    """
    first_entered, release_first = asyncio.Event(), asyncio.Event()
    calls = 0
    read_paths: list[str] = []

    async def fake_convert_docx(path: str, keep: bool) -> tuple[str, None]:
        nonlocal calls
        calls += 1
        if calls == 1:
            first_entered.set()
            await release_first.wait()
        else:
            # The second run reads only once the first has finished.
            release_first.set()
            await asyncio.sleep(0.05)
        with open(path, "rb") as f:
            read_paths.append(path)
            return f.read().decode(), None

    async def fake_doc_to_docx(path: str, scratch_dir: str) -> str:
        return shutil.copy(path, os.path.join(scratch_dir, "main.docx"))

    preprocessor = MagicMock()
    preprocessor.convert_doc_to_docx = AsyncMock(side_effect=fake_doc_to_docx)

    async def second() -> FileDocument:
        await first_entered.wait()
        return await convert_file_document_to_markdown(doc, role=FileRole.SUPPORT)

    with (
        patch(f"{MODULE}.docx_preprocessor", preprocessor),
        patch(f"{MODULE}.convert_docx", new=fake_convert_docx),
    ):
        results = await asyncio.gather(
            convert_file_document_to_markdown(doc, role=FileRole.SUPPORT), second()
        )
    assert [r.markdown for r in results] == ["legacy body", "legacy body"]
    return read_paths


@pytest.mark.asyncio
@pytest.mark.parametrize("file_type", ["application/msword", "application/zip"])
async def test_concurrent_conversions_of_one_stored_doc_do_not_collide(
    storage: MemoryStorage, file_type: str
):
    stored = storage.put("abc123.doc", b"legacy body")
    doc = _file_document(file_path=stored, file_type=file_type)

    read_paths = await _convert_twice_with_overlap(doc)

    assert len(set(read_paths)) == 2  # each run read its own copy
