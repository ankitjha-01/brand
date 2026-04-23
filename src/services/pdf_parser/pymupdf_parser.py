import asyncio
import logging
from pathlib import Path
from typing import Optional

import re
import pypdfium2 as pdfium
import pymupdf4llm
from src.exceptions import PDFParsingException, PDFValidationError
from src.schemas.pdf_parser.models import PaperSection, ParserType, PdfContent

logger = logging.getLogger(__name__)


class PyMuPDFParser:
    """PDF parsing using PyMuPDF (fitz) and pymupdf4llm."""

    def __init__(
        self,
        max_pages: int = 20,
        max_file_size_mb: int = 20,
        do_ocr: bool = False,
        max_timeout_sec: int = 60,
    ):
        self.max_pages = max_pages
        self.max_file_size_bytes = max_file_size_mb * 1024 * 1024
        self.do_ocr = do_ocr
        self.max_timeout_sec = max_timeout_sec

    def _validate_pdf(self, pdf_path: Path) -> bool:
        """Comprehensive PDF validation including size and page limits."""
        try:
            # Check file exists and is not empty
            if pdf_path.stat().st_size == 0:
                logger.error(f"PDF file is empty: {pdf_path}")
                raise PDFValidationError(f"PDF file is empty: {pdf_path}")

            # Check file size limit
            file_size = pdf_path.stat().st_size
            if file_size > self.max_file_size_bytes:
                logger.warning(
                    f"PDF file size ({file_size / 1024 / 1024:.1f}MB) exceeds limit ({self.max_file_size_bytes / 1024 / 1024:.1f}MB), skipping processing"
                )
                raise PDFValidationError(
                    f"PDF file too large: {file_size / 1024 / 1024:.1f}MB > {self.max_file_size_bytes / 1024 / 1024:.1f}MB"
                )

            # Check if file starts with PDF header
            with open(pdf_path, "rb") as f:
                header = f.read(8)
                if not header.startswith(b"%PDF-"):
                    logger.error(f"File does not have PDF header: {pdf_path}")
                    raise PDFValidationError(f"File does not have PDF header: {pdf_path}")

            # Check page count limit
            pdf_doc = pdfium.PdfDocument(str(pdf_path))
            actual_pages = len(pdf_doc)
            pdf_doc.close()

            if actual_pages > self.max_pages:
                logger.warning(
                    f"PDF has {actual_pages} pages, exceeding limit of {self.max_pages} pages. Skipping processing to avoid performance issues."
                )
                raise PDFValidationError(f"PDF has too many pages: {actual_pages} > {self.max_pages}")

            return True

        except PDFValidationError:
            raise
        except Exception as e:
            logger.error(f"Error validating PDF {pdf_path}: {e}")
            raise PDFValidationError(f"Error validating PDF {pdf_path}: {e}")

    async def parse_pdf(self, pdf_path: Path) -> Optional[PdfContent]:
        # Async parse — CPU-bound work runs in a thread pool to keep event loop responsive.
        try:
            # Validate PDF first (includes size and page limits)
            self._validate_pdf(pdf_path)

            # TO-DO: Optimise it.
            def _do_parse():
                # Convert PDF to Markdown, disabling OCR and images for speed
                raw_text = pymupdf4llm.to_markdown(
                    str(pdf_path),
                    page_chunks=False,
                    use_ocr=self.do_ocr,
                    ignore_images=True
                )
                
                # Parse markdown into sections by splitting on headings
                sections = []
                current_title = "Introduction"
                current_level = 1
                current_content: list[str] = []

                # Regex to clean markdown formatting like **, *, _ from titles
                clean_md_pattern = re.compile(r"[\*\_]")

                for line in raw_text.splitlines():
                    stripped = line.strip()
                    # check if the line is a heading
                    if stripped.startswith("#"):
                        content = "\n".join(current_content).strip()
                        if content:
                            sections.append(PaperSection(title=current_title, content=content, level=current_level))
                        
                        # Calculate heading level based on number of '#'
                        heading_level = len(stripped) - len(stripped.lstrip("#"))
                        current_level = heading_level
                        
                        raw_title = stripped.lstrip("#").strip()
                        clean_title = clean_md_pattern.sub("", raw_title).strip()
                        current_title = clean_title or "Untitled"
                        current_content = []
                    else:
                        current_content.append(line)

                content = "\n".join(current_content).strip()
                if content:
                    sections.append(PaperSection(title=current_title, content=content, level=current_level))

                return sections, raw_text
    
            # Offload PyMuPDF work to a separate OS thread so the async event loop isn't blocked.
            try:
                sections, raw_text = await asyncio.wait_for(
                    asyncio.to_thread(_do_parse),
                    timeout=self.max_timeout_sec,
                )
            except asyncio.TimeoutError:
                raise PDFParsingException(
                    f"PDF conversion timed out after {self.max_timeout_sec}s: {pdf_path.name}"
                )

            return PdfContent(
                sections=sections,
                figures=[],
                tables=[],
                raw_text=raw_text,
                references=[],
                parser_used=ParserType.PYMUPDF,
                metadata={
                    "source": "pymupdf4llm",
                    "ocr_enabled": self.do_ocr,
                    "note": "Content extracted from PDF, metadata comes from arXiv API",
                },
            )

        except PDFValidationError as e:
            # Handle size/page limit validation errors gracefully by returning None
            error_msg = str(e).lower()
            if "too large" in error_msg or "too many pages" in error_msg:
                logger.info(f"Skipping PDF processing due to size/page limits: {e}")
                return None
            else:
                # Re-raise other validation errors (corrupted files, etc.)
                raise
            
        except Exception as e:
            logger.error(f"Failed to parse PDF with PyMuPDF: {e}")
            logger.error(f"PDF path: {pdf_path}")
            logger.error(f"PDF size: {pdf_path.stat().st_size} bytes")
            logger.error(f"Error type: {type(e).__name__}")

            # Add specific handling for common issues
            error_msg = str(e).lower()

            if "not valid" in error_msg:
                logger.error("PDF appears to be corrupted or not a valid PDF file")
                raise PDFParsingException(f"PDF appears to be corrupted or invalid: {pdf_path}")
            elif "timeout" in error_msg:
                logger.error("PDF processing timed out - file may be too complex")
                raise PDFParsingException(f"PDF processing timed out: {pdf_path}")
            elif "memory" in error_msg or "ram" in error_msg:
                logger.error("Out of memory - PDF may be too large or complex")
                raise PDFParsingException(f"Out of memory processing PDF: {pdf_path}")
            elif "max_num_pages" in error_msg or "page" in error_msg:
                logger.error(f"PDF processing issue likely related to page limits (current limit: {self.max_pages} pages)")
                raise PDFParsingException(f"PDF processing failed, possibly due to page limit ({self.max_pages} pages). Error: {e}")
            else:
                raise PDFParsingException(f"Failed to parse PDF with PyMuPDF: {e}")
