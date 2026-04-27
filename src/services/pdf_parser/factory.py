from functools import lru_cache

from src.config import get_settings

from .parser import PDFParserService


@lru_cache(maxsize=1)
def make_pdf_parser_service() -> PDFParserService:
    # Get settings from centralized config
    settings = get_settings()

    # Create PDF parser with settings
    return PDFParserService(
        parser_backend=settings.pdf_parser.parser_backend,
        grobid_host=settings.pdf_parser.grobid_host,
        max_pages=settings.pdf_parser.max_pages,
        max_file_size_mb=settings.pdf_parser.max_file_size_mb,
        do_ocr=settings.pdf_parser.do_ocr,
        max_timeout_sec=settings.pdf_parser.max_timeout_sec,
    )
