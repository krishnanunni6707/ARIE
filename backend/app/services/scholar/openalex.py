from collections.abc import Mapping
from typing import Any

from app.config import get_settings
from app.services.scholar.http import request_json
from app.services.scholar.models import Paper, PaperSearchFilters
from app.services.scholar.text import (
    clean_provider_text,
    clean_provider_url,
    normalize_doi,
)

API_URL = "https://api.openalex.org/works"


def reconstruct_abstract(inverted_index: object) -> str | None:
    if not isinstance(inverted_index, Mapping):
        return None
    indexed_words: dict[int, str] = {}
    for word, positions in inverted_index.items():
        if not isinstance(word, str) or not isinstance(positions, list):
            continue
        for position in positions:
            if isinstance(position, int) and position >= 0:
                indexed_words.setdefault(position, word)
    if not indexed_words:
        return None
    return clean_provider_text(
        " ".join(indexed_words[index] for index in sorted(indexed_words))
    )


def normalize_work(work: Mapping[str, Any]) -> Paper:
    authorships = work.get("authorships")
    authors = (
        [
            name
            for authorship in authorships
            if isinstance(authorship, Mapping)
            and isinstance(authorship.get("author"), Mapping)
            if (name := clean_provider_text(authorship["author"].get("display_name")))
        ]
        if isinstance(authorships, list)
        else None
    )
    primary_location = work.get("primary_location")
    if not isinstance(primary_location, Mapping):
        primary_location = {}
    source = primary_location.get("source")
    if not isinstance(source, Mapping):
        source = {}
    best_location = work.get("best_oa_location")
    if not isinstance(best_location, Mapping):
        best_location = {}
    referenced_works = work.get("referenced_works")
    return Paper(
        source="openalex",
        external_id=clean_provider_text(work.get("id")),
        doi=normalize_doi(work.get("doi")),
        title=clean_provider_text(work.get("title")),
        authors=authors,
        year=work.get("publication_year")
        if isinstance(work.get("publication_year"), int)
        else None,
        venue=clean_provider_text(source.get("display_name")),
        abstract=reconstruct_abstract(work.get("abstract_inverted_index")),
        citation_count=work.get("cited_by_count")
        if isinstance(work.get("cited_by_count"), int)
        else None,
        oa_pdf_url=clean_provider_url(
            best_location.get("pdf_url")
            or primary_location.get("pdf_url"),
            https_only=True,
        ),
        url=clean_provider_url(
            primary_location.get("landing_page_url") or work.get("id")
        ),
        referenced_ids=[
            item for item in referenced_works if isinstance(item, str)
        ]
        if isinstance(referenced_works, list)
        else None,
    )


async def search(query: str, filters: PaperSearchFilters) -> list[Paper]:
    settings = get_settings()
    if (
        settings.openalex_api_key is None
        or not settings.openalex_api_key.get_secret_value().strip()
    ):
        raise RuntimeError("OpenAlex is disabled because OPENALEX_API_KEY is missing.")
    filter_values: list[str] = []
    if filters.year_from is not None:
        filter_values.append(f"from_publication_date:{filters.year_from}-01-01")
    if filters.year_to is not None:
        filter_values.append(f"to_publication_date:{filters.year_to}-12-31")
    if filters.min_citations is not None and filters.min_citations > 0:
        filter_values.append(f"cited_by_count:>{filters.min_citations - 1}")
    if filters.open_access:
        filter_values.append("is_oa:true")
    params: dict[str, str | int | bool] = {
        "search": query,
        "per_page": 25,
        "api_key": settings.openalex_api_key.get_secret_value().strip(),
    }
    if filter_values:
        params["filter"] = ",".join(filter_values)
    if settings.openalex_mailto:
        params["mailto"] = settings.openalex_mailto
    payload = await request_json("openalex", API_URL, params=params)
    results = payload.get("results")
    if not isinstance(results, list):
        raise ValueError("OpenAlex returned an unexpected works response.")
    return [
        normalize_work(item)
        for item in results
        if isinstance(item, Mapping)
    ]
