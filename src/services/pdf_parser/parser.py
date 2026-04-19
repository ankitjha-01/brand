import logging
from pathlib import Path
from typing import Optional

from src.exceptions import PDFParsingException, PDFValidationError
from src.schemas.pdf_parser.models import PdfContent

from .pymupdf_parser import PyMuPDFParser

logger = logging.getLogger(__name__)


class PDFParserService:
    """Main PDF parsing service using PyMuPDF only."""

    def __init__(self, max_pages: int = 30, max_file_size_mb: int = 20, do_ocr: bool = False, max_timeout_sec: int = 60):
        self.pymupdf_parser = PyMuPDFParser(
            max_pages=max_pages, max_file_size_mb=max_file_size_mb, do_ocr=do_ocr, max_timeout_sec=max_timeout_sec
        )

    async def parse_pdf(self, pdf_path: Path) -> Optional[PdfContent]:
        if not pdf_path.exists():
            logger.error(f"PDF file not found: {pdf_path}")
            raise PDFValidationError(f"PDF file not found: {pdf_path}")

        try:
            result = await self.pymupdf_parser.parse_pdf(pdf_path)
            if result:
                logger.info(f"Parsed {pdf_path.name}")
                return result
            else:
                logger.error(f"PyMuPDF parsing returned no result for {pdf_path.name}")
                raise PDFParsingException(f"PyMuPDF parsing returned no result for {pdf_path.name}")

        except (PDFValidationError, PDFParsingException):
            raise
        except Exception as e:
            logger.error(f"PyMuPDF parsing error for {pdf_path.name}: {e}")
            raise PDFParsingException(f"PyMuPDF parsing error for {pdf_path.name}: {e}")
