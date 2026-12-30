"""Unit tests for project ZIP archive creation."""

import unicodedata
import uuid
import zipfile
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException

from lib.models.file import File, FileRole
from lib.services.projects.zip import (
    _build_zip_archive,
    _compression_for,
    _entry_name,
    create_project_files_zip,
)
from tests.memory_storage import MemoryStorage

GET_FILES_PATH = "lib.services.projects.zip.get_files_by_project_id"


def make_file(
    file_name: str = "report.pdf",
    file_path: str | None = None,
    role: FileRole = FileRole.MAIN,
    file_id: uuid.UUID | None = None,
) -> File:
    fid = file_id or uuid.uuid4()
    return File(
        id=fid,
        project_id=uuid.uuid4(),
        file_name=file_name,
        file_path=file_path or f"{fid}.pdf",
        file_type="application/pdf",
        file_size=1024,
        content_hash="abc123",
        role=role,
        uploaded_by=uuid.uuid4(),
    )


# --- _compression_for ---


class TestCompressionFor:
    @pytest.mark.parametrize(
        "filename",
        [
            "doc.pdf",
            "image.jpg",
            "image.JPEG",
            "photo.png",
            "anim.gif",
            "pic.webp",
            "archive.zip",
            "archive.gz",
            "archive.bz2",
            "archive.xz",
            "archive.zst",
            "song.mp3",
            "video.mp4",
            "audio.m4a",
            "audio.aac",
            "audio.ogg",
            "video.webm",
            "doc.docx",
            "sheet.xlsx",
            "slides.pptx",
        ],
    )
    def test_compressed_extensions_use_stored(self, filename: str):
        assert _compression_for(filename) == zipfile.ZIP_STORED

    @pytest.mark.parametrize(
        "filename",
        ["notes.txt", "data.csv", "page.html", "code.py", "config.json", "README"],
    )
    def test_uncompressed_extensions_use_deflated(self, filename: str):
        assert _compression_for(filename) == zipfile.ZIP_DEFLATED

    def test_case_insensitive(self):
        assert _compression_for("IMAGE.PNG") == zipfile.ZIP_STORED
        assert _compression_for("Photo.Jpg") == zipfile.ZIP_STORED


# --- _build_zip_archive ---


class TestBuildZipArchive:
    @pytest.fixture(autouse=True)
    def _use_storage(self, storage: MemoryStorage) -> None:
        self.storage = storage

    def _stored(self, file_name: str, content: bytes = b"content") -> File:
        file_id = uuid.uuid4()
        path = self.storage.put(f"{file_id}.bin", content)
        return make_file(file_name=file_name, file_path=path, file_id=file_id)

    async def _names(self, file_names: list[str]) -> list[str]:
        """Entry names, the files uploaded in the order given."""
        files = [self._stored(name) for name in file_names]
        start = datetime.now(UTC)
        for i, f in enumerate(files):
            f.created_at = start + timedelta(seconds=i)
        buf, _ = await _build_zip_archive(files)
        with zipfile.ZipFile(buf, "r") as zf:
            return zf.namelist()

    @pytest.mark.asyncio
    async def test_adds_files_to_zip(self):
        f1 = self._stored("report.pdf", b"the report")
        f2 = self._stored("notes.txt", b"the notes")

        buf, count = await _build_zip_archive([f1, f2])

        assert count == 2
        assert buf.tell() == 0
        with zipfile.ZipFile(buf, "r") as zf:
            assert {n: zf.read(n) for n in zf.namelist()} == {
                "report.pdf": b"the report",
                "notes.txt": b"the notes",
            }

    @pytest.mark.asyncio
    async def test_archive_entries_keep_the_uploaded_names(self):
        assert await self._names(["Report v3.docx"]) == ["Report v3.docx"]

    @pytest.mark.asyncio
    async def test_archive_numbers_only_names_already_taken(self):
        names = ["notes.pdf", "NOTES.pdf", "notes.pdf", "other.pdf"]

        assert await self._names(names) == [
            "notes.pdf",
            "NOTES (2).pdf",
            "notes (3).pdf",
            "other.pdf",
        ]

    @pytest.mark.parametrize("first, second", [("Σ.pdf", "ς.pdf"), ("ς.pdf", "Σ.pdf")])
    @pytest.mark.asyncio
    async def test_numbers_names_that_differ_only_in_unicode_case(
        self, first: str, second: str
    ):
        names = await self._names([first, second])

        assert names == [first, f"{second[:-4]} (2).pdf"]

    @pytest.mark.asyncio
    async def test_numbers_canonically_equivalent_names(self):
        """NFC and NFD spellings extract to one file on macOS."""
        nfc = unicodedata.normalize("NFC", "é.pdf")
        nfd = unicodedata.normalize("NFD", "é.pdf")

        assert await self._names([nfc, nfd]) == [nfc, f"{nfd[:-4]} (2).pdf"]

    @pytest.mark.asyncio
    async def test_numbers_names_windows_reads_as_one(self):
        """Windows drops trailing dots and spaces, so these extract to one file."""
        names = await self._names(["report.pdf", "report.pdf.", "report.pdf "])

        assert names == ["report.pdf", "report (2).pdf", "report (3).pdf"]

    @pytest.mark.parametrize(
        "uploaded, entry",
        [
            ("CON.pdf", "_CON.pdf"),
            ("aux.tar.gz", "_aux.tar.gz"),
            ("COM1", "_COM1"),
            ("console.pdf", "console.pdf"),
            ('a<b>:c"d\\e|f?g*.pdf', "a_b__c_d_e_f_g_.pdf"),
            ("tab\there.pdf", "tab_here.pdf"),
            ("...", "file"),
        ],
    )
    def test_entry_names_are_valid_on_windows(self, uploaded: str, entry: str):
        assert _entry_name(uploaded, set()) == entry

    @pytest.mark.asyncio
    async def test_oldest_upload_keeps_the_plain_name_whatever_the_input_order(self):
        older = self._stored("notes.pdf", b"older")
        newer = self._stored("notes.pdf", b"newer")
        now = datetime.now(UTC)
        older.created_at, newer.created_at = now - timedelta(days=1), now

        for files in ([older, newer], [newer, older]):
            buf, _ = await _build_zip_archive(files)
            with zipfile.ZipFile(buf, "r") as zf:
                assert zf.read("notes.pdf") == b"older"
                assert zf.read("notes (2).pdf") == b"newer"

    @pytest.mark.parametrize("path", ["/etc/passwd", "nonexistent/file.pdf"])
    @pytest.mark.asyncio
    async def test_skips_files_outside_storage_or_missing_from_it(self, path: str):
        kept = self._stored("kept.pdf")

        buf, count = await _build_zip_archive([make_file(file_path=path), kept])

        assert count == 1
        with zipfile.ZipFile(buf, "r") as zf:
            assert zf.namelist() == ["kept.pdf"]

    @pytest.mark.asyncio
    async def test_skips_files_that_raise_on_write(self):
        with patch("zipfile.ZipFile.write", side_effect=OSError("disk error")):
            _, count = await _build_zip_archive([self._stored("bad.txt")])

        assert count == 0

    @pytest.mark.asyncio
    async def test_empty_file_list_returns_empty_zip(self):
        buf, count = await _build_zip_archive([])

        assert count == 0
        assert buf.tell() == 0
        with zipfile.ZipFile(buf, "r") as zf:
            assert zf.namelist() == []

    @pytest.mark.parametrize(
        "file_name, compression",
        [("image.png", zipfile.ZIP_STORED), ("notes.txt", zipfile.ZIP_DEFLATED)],
    )
    @pytest.mark.asyncio
    async def test_only_files_not_yet_compressed_are_compressed(
        self, file_name: str, compression: int
    ):
        buf, _ = await _build_zip_archive([self._stored(file_name)])

        with zipfile.ZipFile(buf, "r") as zf:
            assert zf.infolist()[0].compress_type == compression


# --- create_project_files_zip ---


class TestCreateProjectFilesZip:
    @pytest.mark.asyncio
    @patch(GET_FILES_PATH)
    async def test_returns_zip_with_files(
        self, mock_get_files: AsyncMock, storage: MemoryStorage
    ):
        path = storage.put("doc.txt", b"hello world")
        mock_get_files.return_value = [make_file(file_name="doc.txt", file_path=path)]

        buf, count = await create_project_files_zip(uuid.uuid4())

        assert count == 1
        with zipfile.ZipFile(buf, "r") as zf:
            assert zf.read("doc.txt") == b"hello world"

    @pytest.mark.asyncio
    @patch(GET_FILES_PATH)
    async def test_raises_404_when_no_files(self, mock_get_files: AsyncMock):
        mock_get_files.return_value = []

        with pytest.raises(HTTPException) as exc_info:
            await create_project_files_zip(uuid.uuid4())
        assert exc_info.value.status_code == 404
        assert "No files found" in exc_info.value.detail

    @pytest.mark.asyncio
    @patch(GET_FILES_PATH)
    async def test_raises_404_when_no_accessible_files(self, mock_get_files: AsyncMock):
        f = make_file(file_path="missing/file.pdf")
        mock_get_files.return_value = [f]

        with pytest.raises(HTTPException) as exc_info:
            await create_project_files_zip(uuid.uuid4())
        assert exc_info.value.status_code == 404
        assert "No accessible files" in exc_info.value.detail

    @pytest.mark.asyncio
    @patch(GET_FILES_PATH)
    async def test_default_roles_are_main_and_support(self, mock_get_files: AsyncMock):
        mock_get_files.return_value = []

        try:
            await create_project_files_zip(uuid.uuid4())
        except Exception:
            pass

        mock_get_files.assert_called_once()
        _, kwargs = mock_get_files.call_args
        assert set(kwargs["roles"]) == {FileRole.MAIN, FileRole.SUPPORT}

    @pytest.mark.asyncio
    @patch(GET_FILES_PATH)
    async def test_custom_roles_are_forwarded(self, mock_get_files: AsyncMock):
        mock_get_files.return_value = []

        try:
            await create_project_files_zip(
                uuid.uuid4(), roles=[FileRole.SUPPORTING_CANDIDATE]
            )
        except Exception:
            pass

        _, kwargs = mock_get_files.call_args
        assert kwargs["roles"] == [FileRole.SUPPORTING_CANDIDATE]
