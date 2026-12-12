import asyncio
import hashlib
import json
from collections.abc import Awaitable, Callable, Sequence
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Literal

import httpx
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models import SearchCache
from app.services.embeddings import BGE_QUERY_PREFIX, embed_dense_texts
from app.services.scholar import arxiv, openalex, semantic_scholar
from app.services.scholar.models import Paper, PaperSearchFilters, PaperSource
from app.services.scholar.text import normalize_doi, normalize_title

PROVIDER_SEARCHERS: dict[
    PaperSource, Callable[[str, PaperSearchFilters], Awaitable[list[Paper]]]
] = {
    "openalex": openalex.search,
    "arxiv": arxiv.search,
    "semantic_scholar": semantic_scholar.search,
}
PROVIDER_TIMEOUT_SECONDS = 10.0
CACHE_TTL = timedelta(hours=24)


class ProviderStatus(BaseModel):
    source: PaperSource
    status: Literal["ok", "failed", "timeout", "skipped"]
    message: str | None = None
    result_count: int = 0


class PaperSearchResponse(BaseModel):
    results: list[Paper]
    providers: list[ProviderStatus]
    cache_hit: bool = False
    reranked: bool = False
    rerank_error: str | None = None


class RelatedPapersResponse(BaseModel):
    results: list[Paper]
    provider: ProviderStatus


def _normalized_title(title: str) -> str:
    return normalize_title(title) or ""


def _merge_papers(previous: Paper, paper: Paper) -> Paper:
    updates: dict[str, object] = {}
    for field in (
        "external_id",
        "doi",
        "title",
        "authors",
        "year",
        "venue",
        "abstract",
        "citation_count",
        "oa_pdf_url",
        "url",
        "referenced_ids",
    ):
        first = getattr(previous, field)
        incoming = getattr(paper, field)
        if field in {"authors", "referenced_ids"}:
            values = list(dict.fromkeys((first or []) + (incoming or [])))
            updates[field] = values or None
        else:
            updates[field] = first if first is not None else incoming
    return previous.model_copy(update=updates)


def _merge_by(
    papers: Sequence[Paper], identity_for: Callable[[Paper], str | None]
) -> list[Paper]:
    merged: list[Paper] = []
    identity_to_index: dict[str, int] = {}
    for paper in papers:
        identity = identity_for(paper)
        if identity is None or identity not in identity_to_index:
            if identity is not None:
                identity_to_index[identity] = len(merged)
            merged.append(paper)
        else:
            index = identity_to_index[identity]
            merged[index] = _merge_papers(merged[index], paper)
    return merged


def deduplicate_papers(papers: Sequence[Paper]) -> list[Paper]:
    merged = _merge_by(
        papers,
        lambda paper: (
            f"doi:{normalize_doi(paper.doi).casefold()}"
            if normalize_doi(paper.doi)
            else None
        ),
    )
    return _merge_by(
        merged,
        lambda paper: (
            f"title:{_normalized_title(paper.title)}:{paper.year}"
            if paper.title and paper.year is not None
            else None
        ),
    )


def _cache_key(
    query: str, filters: PaperSearchFilters, sources: Sequence[PaperSource]
) -> str:
    settings = get_settings()
    value = {
        "query": query,
        "filters": filters.model_dump(mode="json"),
        "sources": list(sources),
        "openalex_enabled": settings.openalex_api_key is not None
        and bool(settings.openalex_api_key.get_secret_value().strip()),
        "rerank": settings.scholar_rerank_enabled,
    }
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def _cache_expiry_is_future(expires_at: datetime, now: datetime) -> bool:
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    return expires_at > now


async def _cached_response(
    session: AsyncSession, cache_key: str, now: datetime
) -> PaperSearchResponse | None:
    cached = await session.get(SearchCache, cache_key)
    if cached is None:
        return None
    if not _cache_expiry_is_future(cached.expires_at, now):
        await session.delete(cached)
        await session.flush()
        return None
    result = PaperSearchResponse.model_validate(cached.payload)
    return result.model_copy(update={"cache_hit": True})


def _rerank_papers(query: str, papers: list[Paper], hf_home: Path) -> list[Paper]:
    rankable = [
        (index, paper)
        for index, paper in enumerate(papers)
        if paper.title or paper.abstract
    ]
    if not rankable:
        return papers
    texts = [
        " ".join(value for value in (paper.title, paper.abstract) if value)
        for _, paper in rankable
    ]
    documents = embed_dense_texts(texts, hf_home)
    query_embedding = embed_dense_texts([BGE_QUERY_PREFIX + query], hf_home)[0]
    scores = documents @ query_embedding
    score_by_index = {
        index: float(scores[offset]) for offset, (index, _) in enumerate(rankable)
    }
    return [
        paper
        for index, paper in sorted(
            enumerate(papers),
            key=lambda item: score_by_index.get(item[0], float("-inf")),
            reverse=True,
        )
    ]


async def _run_provider(
    source: PaperSource,
    query: str,
    filters: PaperSearchFilters,
) -> tuple[ProviderStatus, list[Paper]]:
    settings = get_settings()
    if source == "openalex" and (
        settings.openalex_api_key is None
        or not settings.openalex_api_key.get_secret_value().strip()
    ):
        return (
            ProviderStatus(
                source=source,
                status="skipped",
                message="OpenAlex skipped: OPENALEX_API_KEY is not configured.",
            ),
            [],
        )
    try:
        results = await asyncio.wait_for(
            PROVIDER_SEARCHERS[source](query, filters),
            timeout=PROVIDER_TIMEOUT_SECONDS,
        )
    except TimeoutError:
        return (
            ProviderStatus(
                source=source,
                status="timeout",
                message="Provider request exceeded 10 seconds.",
            ),
            [],
        )
    except httpx.HTTPStatusError as error:
        return (
            ProviderStatus(
                source=source,
                status="failed",
                message=f"Provider returned HTTP {error.response.status_code}.",
            ),
            [],
        )
    except Exception:
        return (
            ProviderStatus(
                source=source,
                status="failed",
                message="Provider request failed.",
            ),
            [],
        )
    return (
        ProviderStatus(source=source, status="ok", result_count=len(results)),
        results,
    )


async def search_papers(
    query: str,
    filters: PaperSearchFilters,
    sources: Sequence[PaperSource],
    session: AsyncSession,
) -> PaperSearchResponse:
    normalized_query = " ".join(query.split())
    cache_key = _cache_key(normalized_query, filters, sources)
    now = datetime.now(timezone.utc)
    cached = await _cached_response(session, cache_key, now)
    if cached is not None:
        return cached

    provider_results = await asyncio.gather(
        *(_run_provider(source, normalized_query, filters) for source in sources)
    )
    statuses = [status for status, _ in provider_results]
    papers = deduplicate_papers(
        [
            paper
            for _, results in provider_results
            for paper in results
        ]
    )
    reranked = False
    rerank_error = None
    settings = get_settings()
    if settings.scholar_rerank_enabled and papers:
        try:
            papers = await asyncio.to_thread(
                _rerank_papers, normalized_query, papers, settings.hf_home
            )
            reranked = True
        except Exception:
            rerank_error = "Local BGE reranking failed; provider ordering is shown."
    response = PaperSearchResponse(
        results=papers,
        providers=statuses,
        reranked=reranked,
        rerank_error=rerank_error,
    )
    session.add(
        SearchCache(
            key=cache_key,
            payload=response.model_dump(mode="json"),
            expires_at=now + CACHE_TTL,
        )
    )
    await session.commit()
    return response


async def related_papers(doi: str) -> RelatedPapersResponse:
    try:
        results = await asyncio.wait_for(
            semantic_scholar.recommendations(doi),
            timeout=PROVIDER_TIMEOUT_SECONDS,
        )
    except TimeoutError:
        return RelatedPapersResponse(
            results=[],
            provider=ProviderStatus(
                source="semantic_scholar",
                status="timeout",
                message="Provider request exceeded 10 seconds.",
            ),
        )
    except httpx.HTTPStatusError as error:
        return RelatedPapersResponse(
            results=[],
            provider=ProviderStatus(
                source="semantic_scholar",
                status="failed",
                message=f"Provider returned HTTP {error.response.status_code}.",
            ),
        )
    except Exception:
        return RelatedPapersResponse(
            results=[],
            provider=ProviderStatus(
                source="semantic_scholar",
                status="failed",
                message="Provider request failed.",
            ),
        )
    return RelatedPapersResponse(
        results=results,
        provider=ProviderStatus(
            source="semantic_scholar",
            status="ok",
            result_count=len(results),
        ),
    )
