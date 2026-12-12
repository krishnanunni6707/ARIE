from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.ingestion import ChunkRead
from app.db import get_session
from app.models import Project
from app.services.answer import AnswerResult, answer_question
from app.services.llm import LLMUnavailableError
from app.services.retrieval import RetrievedChunk, SearchMode, search

router = APIRouter()


class RetrievalRequest(BaseModel):
    query: str = Field(min_length=1, max_length=4000)
    mode: Literal["dense", "hybrid", "hybrid_rerank"] = "hybrid"


class SearchChunkRead(ChunkRead):
    filename: str
    score: float
    rerank_score: float | None = None


class SearchResponse(BaseModel):
    chunks: list[SearchChunkRead]


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    mode: Literal["dense", "hybrid", "hybrid_rerank"] = "hybrid_rerank"


class CitationRead(BaseModel):
    number: int
    chunk_id: UUID
    document_id: UUID
    filename: str
    section: str
    page_start: int | None
    page_end: int | None
    text: str


class TimingsRead(BaseModel):
    retrieval_ms: float
    rerank_ms: float
    generation_ms: float
    total_ms: float


class AskResponse(BaseModel):
    answer: str
    citations: list[CitationRead]
    has_valid_citation: bool
    insufficient_evidence: bool
    timings: TimingsRead


def _search_chunk(chunk: RetrievedChunk) -> SearchChunkRead:
    return SearchChunkRead(
        id=chunk.id,
        project_id=chunk.project_id,
        document_id=chunk.document_id,
        chunk_index=chunk.chunk_index,
        section=chunk.section,
        page_start=chunk.page_start,
        page_end=chunk.page_end,
        text=chunk.text,
        token_count=chunk.token_count,
        filename=chunk.filename,
        score=chunk.score,
        rerank_score=chunk.rerank_score,
    )


@router.post("/projects/{project_id}/search", response_model=SearchResponse)
async def project_search(
    project_id: UUID,
    request: RetrievalRequest,
    session: AsyncSession = Depends(get_session),
) -> SearchResponse:
    if await session.get(Project, project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    chunks = await search(project_id, request.query, request.mode)
    return SearchResponse(chunks=[_search_chunk(chunk) for chunk in chunks])


@router.post("/projects/{project_id}/ask", response_model=AskResponse)
async def project_ask(
    project_id: UUID,
    request: AskRequest,
    session: AsyncSession = Depends(get_session),
) -> AskResponse:
    if await session.get(Project, project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    try:
        answer: AnswerResult = await answer_question(
            project_id, request.question, request.mode
        )
    except LLMUnavailableError as error:
        raise HTTPException(
            status_code=503,
            detail=(
                "Ollama is unreachable. Start Ollama on the host and verify "
                "that it is listening on port 11434."
            ),
        ) from error
    return AskResponse(
        answer=answer.answer,
        citations=[
            CitationRead(
                number=citation.number,
                chunk_id=citation.chunk_id,
                document_id=citation.document_id,
                filename=citation.filename,
                section=citation.section,
                page_start=citation.page_start,
                page_end=citation.page_end,
                text=citation.text,
            )
            for citation in answer.citations
        ],
        has_valid_citation=answer.has_valid_citation,
        insufficient_evidence=answer.insufficient_evidence,
        timings=TimingsRead(**answer.timings),
    )
