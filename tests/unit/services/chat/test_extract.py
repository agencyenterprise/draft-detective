"""PDFs attached in the chat, through the converter projects use."""

import pytest

from lib.services.chat.extract import UnreadableDocumentError, extract_markdown
from tests.conftest import TESTS_DIR

PDF = TESTS_DIR / "evals/data/geopolitics-of-agi-minimal-1/ref27.pdf"


@pytest.mark.asyncio
async def test_a_pdf_keeps_its_headings():
    markdown = await extract_markdown("article.PDF", PDF.read_bytes())

    assert "# We Need to Control AI Agents Now" in markdown.splitlines()


@pytest.mark.asyncio
async def test_a_broken_pdf_is_reported_as_unreadable():
    with pytest.raises(UnreadableDocumentError):
        await extract_markdown("notes.pdf", b"not a pdf")
    with pytest.raises(UnreadableDocumentError):
        await extract_markdown("cut.pdf", PDF.read_bytes()[:20_000])
