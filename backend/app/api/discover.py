from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.services.scholar.discovery import (
    PaperSearchResponse,
    RelatedPapersResponse,
    related_papers,
    search_papers,
)
from app.services.scholar.models import PaperSearchFilters, PaperSource

router = APIRouter()
AVAILABLE_SOURCES: tuple[PaperSource, ...] = (
    "openalex",
    "arxiv",
    "semantic_scholar",
)


@router.get("/discover/search", response_model=PaperSearchResponse)
async def discover_search(
    q: Annotated[str, Query(min_length=1, max_length=300)],
    year_from: Annotated[int | None, Query(ge=1900, le=2100)] = None,
    year_to: Annotated[int | None, Query(ge=1900, le=2100)] = None,
    min_citations: Annotated[int | None, Query(ge=0, le=10000000)] = None,
    open_access: bool = False,
    sources: Annotated[str | None, Query(max_length=100)] = None,
    session: AsyncSession = Depends(get_session),
) -> PaperSearchResponse:
    query = " ".join(q.split())
    if not query:
        raise HTTPException(status_code=422, detail="A non-empty query is required.")
    if year_from is not None and year_to is not None and year_from > year_to:
        raise HTTPException(
            status_code=422, detail="year_from must be less than or equal to year_to."
        )
    requested_sources = AVAILABLE_SOURCES
    if sources is not None:
        selected = [source.strip() for source in sources.split(",") if source.strip()]
        if not selected or any(source not in AVAILABLE_SOURCES for source in selected):
            raise HTTPException(
                status_code=422,
                detail="sources must contain openalex, arxiv, or semantic_scholar.",
            )
        requested_sources = tuple(
            source for source in AVAILABLE_SOURCES if source in selected
        )
    return await search_papers(
        query,
        PaperSearchFilters(
            year_from=year_from,
            year_to=year_to,
            min_citations=min_citations,
            open_access=open_access,
        ),
        requested_sources,
        session,
    )


@router.get("/discover/related", response_model=RelatedPapersResponse)
async def discover_related(
    doi: Annotated[str, Query(min_length=3, max_length=300)],
) -> RelatedPapersResponse:
    return await related_papers(doi)
