from src.config import get_settings

from .client import ArxivClient


def make_arxiv_client() -> ArxivClient:
    # Get settings from centralized config
    settings = get_settings()

    # Create arXiv client with explicit settings
    client = ArxivClient(settings=settings.arxiv)

    return client
