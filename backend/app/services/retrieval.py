import asyncio
import logging
import time
from dataclasses import dataclass, replace
from typing import Literal
from uuid import UUID

from qdrant_client import models
from sqlalchemy import select

from app.config import get_settings
from app.db import get_session_factory
from app.models import Chunk, Document
from app.services.embeddings import embed_query, embed_sparse_query, rerank_texts
from app.services.vector_store import (
    COLLECTION_NAME,
    DENSE_VECTOR_NAME,
    SPARSE_VECTOR_NAME,
    ensure_collection,
)

logger = logging.getLogger(__name__)
SearchMode = Literal["dense", "hybrid", "hybrid_rerank"]
SEARCH_LIMIT = 20
RERANK_LIMIT = 5


@dataclass(frozen=True, slots=True)
class RetrievedChunk:
    id: UUID
    project_id: UUID
    document_id: UUID
    filename: str
    chunk_index: int
    section: str
    page_start: int | None
    page_end: int | None
    text: str
    token_count: int
    score: float
    rerank_score: float | None = None


def _project_filter(
    project_id: UUID, document_id: UUID | None = None
) -> models.Filter:
    conditions = [
        models.FieldCondition(
            key="project_id",
            match=models.MatchValue(value=str(project_id)),
        )
    ]
    if document_id is not None:
        conditions.append(
            models.FieldCondition(
                key="document_id",
                match=models.MatchValue(value=str(document_id)),
            )
        )
    return models.Filter(
        must=conditions
    )


def reciprocal_rank_fusion(
    rankings: list[list[tuple[str, float]]], k: int = 60
) -> list[tuple[str, float]]:
    scores: dict[str, float] = {}
    for ranking in rankings:
        seen: set[str] = set()
        for rank, (point_id, _) in enumerate(ranking):
            if point_id in seen:
                continue
            seen.add(point_id)
            scores[point_id] = scores.get(point_id, 0.0) + 1.0 / (k + rank + 1)
    return sorted(scores.items(), key=lambda item: item[1], reverse=True)


async def search_candidates(
    project_id: UUID,
    query: str,
    mode: SearchMode,
    *,
    document_id: UUID | None = None,
    limit: int = SEARCH_LIMIT,
) -> list[RetrievedChunk]:
    if limit <= 0:
        raise ValueError("Search limit must be positive.")
    if not query.strip():
        return []

    dense_started = time.perf_counter()
    settings = get_settings()
    dense_vector = await asyncio.to_thread(
        embed_query, query, settings.hf_home
    )
    dense_embedding_ms = (time.perf_counter() - dense_started) * 1000

    sparse_vector = None
    sparse_embedding_ms = 0.0
    if mode != "dense":
        sparse_started = time.perf_counter()
        sparse_vector = await asyncio.to_thread(
            embed_sparse_query, query, settings.hf_home
        )
        sparse_embedding_ms = (time.perf_counter() - sparse_started) * 1000

    client = await ensure_collection()
    project_filter = _project_filter(project_id, document_id)
    query_started = time.perf_counter()
    if mode == "dense" or (
        sparse_vector is not None and len(sparse_vector.indices) == 0
    ):
        response = await client.query_points(
            collection_name=COLLECTION_NAME,
            query=dense_vector,
            using=DENSE_VECTOR_NAME,
            query_filter=project_filter,
            limit=limit,
            with_payload=True,
        )
    else:
        assert sparse_vector is not None
        response = await client.query_points(
            collection_name=COLLECTION_NAME,
            prefetch=[
                models.Prefetch(
                    query=dense_vector,
                    using=DENSE_VECTOR_NAME,
                    filter=project_filter,
                    limit=limit,
                ),
                models.Prefetch(
                    query=models.SparseVector(
                        indices=[int(index) for index in sparse_vector.indices],
                        values=[float(value) for value in sparse_vector.values],
                    ),
                    using=SPARSE_VECTOR_NAME,
                    filter=project_filter,
                    limit=limit,
                ),
            ],
            query=models.FusionQuery(fusion=models.Fusion.RRF),
            limit=limit,
            with_payload=True,
        )
    qdrant_ms = (time.perf_counter() - query_started) * 1000

    ordered_points: list[tuple[UUID, float]] = []
    seen_ids: set[UUID] = set()
    for point in response.points:
        point_id = UUID(str(point.id))
        if point_id in seen_ids:
            continue
        seen_ids.add(point_id)
        ordered_points.append((point_id, float(point.score)))
    if not ordered_points:
        _log_search(
            project_id,
            query,
            mode,
            [],
            dense_embedding_ms,
            sparse_embedding_ms,
            qdrant_ms,
            0.0,
        )
        return []

    lookup_started = time.perf_counter()
    ids = [point_id for point_id, _ in ordered_points]
    async with get_session_factory()() as session:
        result = await session.execute(
            select(Chunk, Document.filename)
            .join(Document, Document.id == Chunk.document_id)
            .where(
                Chunk.id.in_(ids),
                Chunk.project_id == project_id,
                *([Chunk.document_id == document_id] if document_id else []),
                Document.status == "ready",
            )
        )
        records = {chunk.id: (chunk, filename) for chunk, filename in result}
    lookup_ms = (time.perf_counter() - lookup_started) * 1000
    chunks = [
        RetrievedChunk(
            id=point_id,
            project_id=records[point_id][0].project_id,
            document_id=records[point_id][0].document_id,
            filename=records[point_id][1],
            chunk_index=records[point_id][0].chunk_index,
            section=records[point_id][0].section,
            page_start=records[point_id][0].page_start,
            page_end=records[point_id][0].page_end,
            text=records[point_id][0].text,
            token_count=records[point_id][0].token_count,
            score=score,
        )
        for point_id, score in ordered_points
        if point_id in records
    ]
    _log_search(
        project_id,
        query,
        mode,
        chunks,
        dense_embedding_ms,
        sparse_embedding_ms,
        qdrant_ms,
        lookup_ms,
    )
    return chunks


def _log_search(
    project_id: UUID,
    query: str,
    mode: SearchMode,
    chunks: list[RetrievedChunk],
    dense_embedding_ms: float,
    sparse_embedding_ms: float,
    qdrant_ms: float,
    lookup_ms: float,
) -> None:
    logger.info(
        "retrieval project_id=%s query=%r mode=%s chunk_ids=%s scores=%s "
        "dense_embedding_ms=%.2f sparse_embedding_ms=%.2f qdrant_ms=%.2f "
        "database_lookup_ms=%.2f",
        project_id,
        query,
        mode,
        [str(chunk.id) for chunk in chunks],
        [chunk.score for chunk in chunks],
        dense_embedding_ms,
        sparse_embedding_ms,
        qdrant_ms,
        lookup_ms,
    )


async def rerank_chunks(
    query: str, chunks: list[RetrievedChunk]
) -> list[RetrievedChunk]:
    scores = await asyncio.to_thread(
        rerank_texts,
        query,
        [chunk.text for chunk in chunks],
        get_settings().hf_home,
    )
    reranked = [
        replace(chunk, rerank_score=score)
        for chunk, score in zip(chunks, scores)
    ]
    return sorted(
        reranked,
        key=lambda chunk: (
            chunk.rerank_score
            if chunk.rerank_score is not None
            else float("-inf")
        ),
        reverse=True,
    )[:RERANK_LIMIT]


async def search(
    project_id: UUID, query: str, mode: SearchMode = "hybrid"
) -> list[RetrievedChunk]:
    started = time.perf_counter()
    chunks = await search_candidates(project_id, query, mode)
    if mode == "hybrid_rerank":
        rerank_started = time.perf_counter()
        chunks = await rerank_chunks(query, chunks)
        logger.info(
            "retrieval_rerank project_id=%s query=%r mode=%s chunk_ids=%s "
            "scores=%s rerank_ms=%.2f",
            project_id,
            query,
            mode,
            [str(chunk.id) for chunk in chunks],
            [chunk.rerank_score for chunk in chunks],
            (time.perf_counter() - rerank_started) * 1000,
        )
    logger.info(
        "retrieval_total project_id=%s query=%r mode=%s latency_ms=%.2f",
        project_id,
        query,
        mode,
        (time.perf_counter() - started) * 1000,
    )
    return chunks
