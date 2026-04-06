from fastapi import APIRouter
from src.schemas.ask import AskRequest, AskResponse, PaperSource

router = APIRouter()


@router.post("/ask", response_model=AskResponse)
async def ask_question(request: AskRequest) -> AskResponse:
    """ Mock implementation for question answering endpoint. """

    # Mock response
    mock_sources = [
        PaperSource(
            arxiv_id="2401.00001",
            title="Mock Paper: 1",
            authors=["Author1", "Author2"],
            abstract_preview="This is a mock abstract for testing purposes",
        ),
        PaperSource(
            arxiv_id="2401.00002",
            title="Mock Paper: 2",
            authors=["Author3", "Author4"],
            abstract_preview="This is a mock abstract for testing purposes",
        ),
    ]

    return AskResponse(
        answer="This is a mock response",
        sources=mock_sources,
    )
