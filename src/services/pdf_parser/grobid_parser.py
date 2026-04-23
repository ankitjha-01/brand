import logging
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import List, Optional
 
import httpx
from src.exceptions import PDFParsingException, PDFValidationError
from src.schemas.pdf_parser.models import PaperSection, ParserType, PdfContent

logger = logging.getLogger(__name__)

# TEI XML namespace
TEI_NS = "http://www.tei-c.org/ns/1.0"


class GrobidParser:
    """PDF parsing using GROBID service (TEI XML extraction)."""

    def __init__(
        self,
        grobid_host: str = "http://grobid:8070",
        max_pages: int = 30,
        max_file_size_mb: int = 20,
        do_ocr: bool = False,
        max_timeout_sec: int = 60,
    ):
        self.grobid_host = grobid_host.rstrip("/")
        self.max_pages = max_pages
        self.max_file_size_bytes = max_file_size_mb * 1024 * 1024
        self.do_ocr = do_ocr  # ocr is not supported by grobid, but we keep the parameter for API consistency
        self.max_timeout_sec = max_timeout_sec

    def _validate_pdf(self, pdf_path: Path) -> bool:
        """Validate PDF file (check file size and header only)."""
        try:
            # Check file exists and is not empty
            if pdf_path.stat().st_size == 0:
                logger.error(f"PDF file is empty: {pdf_path}")
                raise PDFValidationError(f"PDF file is empty: {pdf_path}")

            # Check file size limit
            file_size = pdf_path.stat().st_size
            if file_size > self.max_file_size_bytes:
                logger.warning(
                    f"PDF file size ({file_size / 1024 / 1024:.1f}MB) exceeds limit "
                    f"({self.max_file_size_bytes / 1024 / 1024:.1f}MB), skipping processing"
                )
                raise PDFValidationError(
                    f"PDF file too large: {file_size / 1024 / 1024:.1f}MB > "
                    f"{self.max_file_size_bytes / 1024 / 1024:.1f}MB"
                )

            # Check if file starts with PDF header
            with open(pdf_path, "rb") as f:
                header = f.read(8)
                if not header.startswith(b"%PDF-"):
                    logger.error(f"File does not have PDF header: {pdf_path}")
                    raise PDFValidationError(f"File does not have PDF header: {pdf_path}")

            return True

        except PDFValidationError:
            raise
        except Exception as e:
            logger.error(f"Error validating PDF {pdf_path}: {e}")
            raise PDFValidationError(f"Error validating PDF {pdf_path}: {e}")

    async def parse_pdf(self, pdf_path: Path) -> Optional[PdfContent]:
        """Parse a PDF file using GROBID service."""
        try:
            # Validate PDF first (size + header only, no page count check)
            self._validate_pdf(pdf_path)
        except PDFValidationError as e:
            error_msg = str(e).lower()
            if "too large" in error_msg:
                logger.info(f"Skipping PDF processing due to size limits: {e}")
                return None
            raise

        # Send to GROBID
        endpoint = f"{self.grobid_host}/api/processFulltextDocument"

        try:
            async with httpx.AsyncClient(timeout=self.max_timeout_sec) as client:
                with open(pdf_path, "rb") as f:
                    pdf_bytes = f.read()
                    files = {"input": (pdf_path.name, pdf_bytes, "application/pdf")}
                    data = {"start": 1, "end": self.max_pages}
                    resp = await client.post(endpoint, files=files, data=data)
                    
                    if resp.status_code == 503:
                        raise PDFParsingException(
                            f"GROBID service unavailable (503) — models may still be loading. "
                            f"Try again later. File: {pdf_path.name}"
                        )

                    if resp.status_code != 200:
                        raise PDFParsingException(
                            f"GROBID returned HTTP {resp.status_code} for {pdf_path.name}: {resp.text[:500]}"
                        )

                    tei_xml = resp.text

        except httpx.ConnectError as e:
            raise PDFParsingException(
                f"Cannot connect to GROBID at {self.grobid_host} — is the service running? Error: {e}"
            ) from e
        except httpx.TimeoutException as e:
            raise PDFParsingException(
                f"GROBID request timed out after {self.max_timeout_sec}s for {pdf_path.name}"
            ) from e
        except PDFParsingException:
            raise
        except Exception as e:
            raise PDFParsingException(
                f"GROBID request failed for {pdf_path.name}: {type(e).__name__}: {e}"
            ) from e

        # Parse TEI XML response
        try:
            sections, raw_text = self._parse_tei_xml(tei_xml)
        except ET.ParseError as e:
            raise PDFParsingException(
                f"Failed to parse GROBID TEI XML for {pdf_path.name}: {e}"
            ) from e

        if not sections:
            raise PDFParsingException(
                f"GROBID returned empty sections for {pdf_path.name} — "
                f"the PDF may not contain extractable text"
            )

        return PdfContent(
            sections=sections,
            figures=[],
            tables=[],
            raw_text=raw_text,
            references=[],
            parser_used=ParserType.GROBID,
            metadata={
                "source": "grobid",
                "note": "Content extracted from PDF via GROBID TEI XML, metadata comes from arXiv API",
            },
        )

    def _parse_tei_xml(self, tei_xml: str) -> tuple[List[PaperSection], str]:
        """Parse GROBID TEI XML into sections and raw text."""
        root = ET.fromstring(tei_xml)
        sections: List[PaperSection] = []
        raw_text_parts: List[str] = []

        # Grabs all nested text from an XML element
        def get_full_text(element) -> str:
            return "".join(element.itertext()).strip() if element is not None else ""

        # Extract Abstract
        abstract_el = root.find(f".//{{{TEI_NS}}}profileDesc/{{{TEI_NS}}}abstract")  # {{}} -> {} in f-string
        abstract_text = get_full_text(abstract_el)
        
        if abstract_text:
            sections.append(PaperSection(title="Abstract", content=abstract_text, level=1))
            raw_text_parts.append(f"Abstract\n{abstract_text}")

        # Extract Body Sections
        body = root.find(f".//{{{TEI_NS}}}body")
        if body is not None:
            for div in body.findall(f".//{{{TEI_NS}}}div"):
                
                # Get Title and Level
                head_el = div.find(f"{{{TEI_NS}}}head")
                title = get_full_text(head_el) or "Untitled"
                
                level = 1
                if head_el is not None and head_el.get("n"):
                    # "1.2.1" -> level 3
                    level = len(head_el.get("n").split("."))

                # Get all Paragraphs in this section
                paragraphs = [get_full_text(p) for p in div.findall(f"{{{TEI_NS}}}p")]
                
                # Filter out any empty paragraphs and join them with newlines
                content = "\n".join(p for p in paragraphs if p)

                # Save the section
                if content:
                    sections.append(PaperSection(title=title, content=content, level=level))
                    raw_text_parts.append(f"{title}\n{content}")

        raw_text = "\n\n".join(raw_text_parts)
        return sections, raw_text
