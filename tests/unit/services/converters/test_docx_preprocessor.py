import shutil
from pathlib import Path

import pytest

from lib.services.converters import docx_preprocessor as module
from lib.services.converters.docx_preprocessor import docx_preprocessor


@pytest.mark.asyncio
async def test_a_conversion_writes_only_to_the_scratch_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The source may be a stored upload that other conversions are reading."""
    doc_file = tmp_path / "stored" / "abc.DOC"
    scratch = tmp_path / "scratch"
    doc_file.parent.mkdir()
    scratch.mkdir()
    doc_file.write_bytes(b"word 97")

    async def soffice(
        command: str, profile: Path, arguments: list[str], timeout: float
    ) -> tuple[int, bytes]:
        source = Path(arguments[-1])
        assert source.parent == scratch
        assert source.read_bytes() == b"word 97"
        outdir = Path(arguments[arguments.index("--outdir") + 1])
        (outdir / f"{source.stem}.docx").write_bytes(b"converted")
        return 0, b""

    monkeypatch.setattr(shutil, "which", lambda cmd: "/usr/bin/soffice")
    monkeypatch.setattr(module, "run_soffice", soffice)

    result = await docx_preprocessor.convert_doc_to_docx(str(doc_file), str(scratch))

    assert result == str(scratch / "abc.docx")
    assert Path(result).read_bytes() == b"converted"
    assert list(doc_file.parent.iterdir()) == [doc_file]


@pytest.mark.asyncio
async def test_convert_doc_to_docx_libreoffice_not_found(tmp_path, monkeypatch):
    """Test that missing LibreOffice is properly handled for DOC to DOCX conversion"""
    doc_file = tmp_path / "test.doc"
    doc_file.write_text("dummy content")

    # Mock shutil.which to return None (command not found)
    monkeypatch.setattr(shutil, "which", lambda cmd: None)

    with pytest.raises(RuntimeError, match="LibreOffice not found"):
        await docx_preprocessor.convert_doc_to_docx(str(doc_file), str(tmp_path))
