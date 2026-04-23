import logging
from pathlib import Path
from typing import Optional

from src.config import ParserBackend
from src.exceptions import PDFParsingException, PDFValidationError
from src.schemas.pdf_parser.models import PdfContent
from .pymupdf_parser import PyMuPDFParser
from .grobid_parser import GrobidParser

logger = logging.getLogger(__name__)


class PDFParserService:
    """Main PDF parsing service using ParserBackend."""

    def __init__(
        self,
        parser_backend: ParserBackend = ParserBackend.GROBID,
        grobid_host: str = "http://grobid:8070",
        max_pages: int = 30,
        max_file_size_mb: int = 20,
        do_ocr: bool = False,
        max_timeout_sec: int = 60,
    ):
        self.backend = parser_backend

        if parser_backend == ParserBackend.PYMUPDF:
            self._parser = PyMuPDFParser(
                max_pages=max_pages,
                max_file_size_mb=max_file_size_mb,
                do_ocr=do_ocr,
                max_timeout_sec=max_timeout_sec,
            )
        elif parser_backend == ParserBackend.GROBID:
            self._parser = GrobidParser(
                grobid_host=grobid_host,
                max_pages=max_pages,
                max_file_size_mb=max_file_size_mb,
                do_ocr=do_ocr,
                max_timeout_sec=max_timeout_sec,
            )
        else:
            raise ValueError(
                f"Unknown parser backend: {parser_backend!r}. "
                f"Supported: {[b.value for b in ParserBackend]}"
            )

        logger.info(f"PDF parser backend: {parser_backend.value}")

    async def parse_pdf(self, pdf_path: Path) -> Optional[PdfContent]:
        if not pdf_path.exists():
            logger.error(f"PDF file not found: {pdf_path}")
            raise PDFValidationError(f"PDF file not found: {pdf_path}")

        try:
            pdf_content = await self._parser.parse_pdf(pdf_path)
            if not pdf_content:
                raise PDFParsingException(f"PDF parsing failed for {pdf_path.name}")
            return pdf_content
        except (PDFValidationError, PDFParsingException):
            raise
        except Exception as e:
            logger.error(f"{self.backend.value} parsing error for {pdf_path.name}: {e}")
            raise PDFParsingException(
                f"{self.backend.value} parsing error for {pdf_path.name}: {e}"
            )
