from collections.abc import Iterator
from datetime import datetime
import re
from typing import Any
from xml.etree.ElementTree import Element

from defusedxml import ElementTree

from app.services.scholar.http import request
from app.services.scholar.models import Paper, PaperSearchFilters
from app.services.scholar.text import (
    clean_provider_text,
    clean_provider_url,
    normalize_doi,
)

API_URL = "https://export.arxiv.org/api/query"
ATOM_NS = "http://www.w3.org/2005/Atom"
ARXIV_NS = "http://arxiv.org/schemas/atom"


def _text(element: Element | None) -> str | None:
    return clean_provider_text(element.text if element is not None else None)


def _iter_entries(document: Element) -> Iterator[Element]:
    return iter(document.findall(f"{{{ATOM_NS}}}entry"))


def _year(published: str | None) -> int | None:
    if published is None:
        return None
    try:
        return datetime.fromisoformat(published.replace("Z", "+00:00")).year
    except ValueError:
        return None


def _identifier(identifier: str | None) -> str | None:
    if identifier is None:
        return None
    value = identifier.rsplit("/", 1)[-1]
    return re.sub(r"v\d+$", "", value)


def normalize_entry(entry: Element) -> Paper:
    identifier = _text(entry.find(f"{{{ATOM_NS}}}id"))
    authors = [
        name
        for author in entry.findall(f"{{{ATOM_NS}}}author")
        if (name := _text(author.find(f"{{{ATOM_NS}}}name")))
    ]
    pdf_url = next(
        (
            link.get("href")
            for link in entry.findall(f"{{{ATOM_NS}}}link")
            if link.get("title") == "pdf"
            and link.get("type") == "application/pdf"
        ),
        None,
    )
    doi = _text(entry.find(f"{{{ARXIV_NS}}}doi"))
    venue = _text(entry.find(f"{{{ARXIV_NS}}}journal_ref"))
    published = _text(entry.find(f"{{{ATOM_NS}}}published"))
    return Paper(
        source="arxiv",
        external_id=_identifier(identifier),
        doi=normalize_doi(doi),
        title=_text(entry.find(f"{{{ATOM_NS}}}title")),
        authors=authors or None,
        year=_year(published),
        venue=venue,
        abstract=_text(entry.find(f"{{{ATOM_NS}}}summary")),
        oa_pdf_url=clean_provider_url(pdf_url, https_only=True),
        url=clean_provider_url(identifier),
    )


async def search(query: str, filters: PaperSearchFilters) -> list[Paper]:
    query_parts = [part for part in query.split() if part]
    search_query = " AND ".join(f"all:{part}" for part in query_parts)
    response = await request(
        "arxiv",
        "GET",
        API_URL,
        params={
            "search_query": search_query,
            "start": 0,
            "max_results": 25,
        },
    )
    document: Any = ElementTree.fromstring(response.content)
    papers: list[Paper] = []
    for entry in _iter_entries(document):
        paper = normalize_entry(entry)
        if filters.year_from is not None and (
            paper.year is None or paper.year < filters.year_from
        ):
            continue
        if filters.year_to is not None and (
            paper.year is None or paper.year > filters.year_to
        ):
            continue
        if filters.open_access and paper.oa_pdf_url is None:
            continue
        if filters.min_citations is not None and filters.min_citations > 0:
            continue
        papers.append(paper)
    return papers
