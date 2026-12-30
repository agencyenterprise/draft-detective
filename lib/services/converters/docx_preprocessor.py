import asyncio
import logging
import shutil
import tempfile
from pathlib import Path

from lib.services.converters.libreoffice_profile import run_soffice

logger = logging.getLogger(__name__)


class DocxPreprocessor:
    """Converts legacy DOC files to DOCX using LibreOffice headless mode"""

    CONVERSION_TIMEOUT = 60

    def _find_libreoffice(self) -> str:
        """Find LibreOffice executable path"""
        libreoffice_cmd = shutil.which("soffice") or shutil.which("libreoffice")
        if not libreoffice_cmd:
            raise RuntimeError(
                "LibreOffice not found. Install with: brew install --cask libreoffice"
            )
        return libreoffice_cmd

    async def convert_doc_to_docx(self, file_path: str, scratch_dir: str) -> str:
        """Convert a Word 97 document, whatever its extension, to a .docx.

        Everything is written to ``scratch_dir``, a folder of the caller's own, and
        nothing beside ``file_path``: that may be a stored upload, which several
        conversions can read at once. LibreOffice opens a copy, since it writes lock
        files next to what it opens.

        Returns:
            Path to the .docx, in ``scratch_dir``

        Raises:
            RuntimeError: If LibreOffice is not found or conversion fails
        """
        libreoffice_cmd = self._find_libreoffice()
        source = Path(scratch_dir) / f"{Path(file_path).stem}.doc"
        await asyncio.to_thread(shutil.copyfile, file_path, source)
        output_file = source.with_suffix(".docx")

        logger.info(f"Converting {source.name} to DOCX...")

        # A private user profile per invocation: concurrent soffice instances
        # sharing the default profile exit 0 without writing their output.
        profile_dir = Path(tempfile.mkdtemp(prefix="lo-profile-"))
        try:
            returncode, stderr = await run_soffice(
                libreoffice_cmd,
                profile_dir,
                ["--convert-to", "docx", "--outdir", scratch_dir, str(source)],
                timeout=self.CONVERSION_TIMEOUT,
            )
        except TimeoutError as err:
            raise RuntimeError(
                f"Conversion timed out after {self.CONVERSION_TIMEOUT}s"
            ) from err
        finally:
            shutil.rmtree(profile_dir, ignore_errors=True)

        if returncode != 0:
            error_msg = stderr.decode() if stderr else "Unknown error"
            raise RuntimeError(f"LibreOffice failed: {error_msg}")
        if not output_file.exists():
            raise RuntimeError("DOCX not created")
        return str(output_file)


docx_preprocessor = DocxPreprocessor()
