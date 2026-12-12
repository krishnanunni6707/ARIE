from collections.abc import Mapping
from typing import Any
from urllib.parse import quote

from app.services.scholar.http import request_json
from app.services.scholar.models import Paper, PaperSearchFilters
from app.services.scholar.text import (
    clean_provider_text,
    clean_provider_url,
    normalize_doi,
)

SEARCH_URL = "https://api.semanticscholar.org/graph/v1/paper/search"
RECOMMENDATION_URL = "https://api.semanticscholar.org/recommendations/v1/papers/forpaper"
PAPER_FIELDS = (
    "paperId,title,year,authors,venue,abstract,citationCount,openAccessPdf,"
    "url,externalIds,references"
)


def normalize_paper(record: Mapping[str, Any]) -> Paper:
    external_ids = record.get("externalIds")
    if not isinstance(external_ids, Mapping):
        external_ids = {}
    authors_payload = record.get("authors")
    authors = (
        [
            name
            for author in authors_payload
            if isinstance(author, Mapping)
            if (name := clean_provider_text(author.get("name")))
        ]
        if isinstance(authors_payload, list)
        else None
    )
    open_access_pdf = record.get("openAccessPdf")
    if not isinstance(open_access_pdf, Mapping):
        open_access_pdf = {}
    references = record.get("references")
    return Paper(
        source="semantic_scholar",
        external_id=clean_provider_text(record.get("paperId")),
        doi=normalize_doi(external_ids.get("DOI")),
        title=clean_provider_text(record.get("title")),
        authors=authors,
        year=record.get("year") if isinstance(record.get("year"), int) else None,
        venue=clean_provider_text(record.get("venue")),
        abstract=clean_provider_text(record.get("abstract")),
        citation_count=record.get("citationCount")
        if isinstance(record.get("citationCount"), int)
        else None,
        oa_pdf_url=clean_provider_url(open_access_pdf.get("url"), https_only=True),
        url=clean_provider_url(record.get("url")),
        referenced_ids=[
            paper_id
            for reference in references
            if isinstance(reference, Mapping)
            if (paper_id := reference.get("paperId"))
            and isinstance(paper_id, str)
        ]
        if isinstance(references, list)
        else None,
    )


async def search(query: str, filters: PaperSearchFilters) -> list[Paper]:
    params: dict[str, str | int | bool] = {
        "query": query,
        "limit": 25,
        "fields": PAPER_FIELDS,
    }
    if filters.year_from is not None or filters.year_to is not None:
        start = filters.year_from or ""
        end = filters.year_to or ""
        params["year"] = f"{start}-{end}"
    if filters.open_access:
        params["openAccessPdf"] = ""
    payload = await request_json("semantic_scholar", SEARCH_URL, params=params)
    records = payload.get("data")
    if not isinstance(records, list):
        raise ValueError("Semantic Scholar returned an unexpected search response.")
    papers = [
        normalize_paper(item)
        for item in records
        if isinstance(item, Mapping)
    ]
    return [
        paper
        for paper in papers
        if (filters.min_citations is None or filters.min_citations == 0)
        or (
            paper.citation_count is not None
            and paper.citation_count >= filters.min_citations
        )
    ]


async def recommendations(doi: str) -> list[Paper]:
    response_id = quote(doi, safe="")
    url = f"{RECOMMENDATION_URL}/{response_id}"
    payload = await request_json(
        "semantic_scholar",
        url,
        params={"limit": 20, "fields": PAPER_FIELDS},
    )
    records = payload.get("recommendedPapers")
    if not isinstance(records, list):
        raise ValueError("Semantic Scholar returned an unexpected recommendation response.")
    return [
        normalize_paper(item)
        for item in records
        if isinstance(item, Mapping)
    ]
