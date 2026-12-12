import asyncio
import hashlib
import re
from datetime import datetime
from typing import Annotated
from uuid import UUID, uuid4

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.ingestion import DocumentRead, ingest_and_extract
from app.db import get_session
from app.models import Document, Project, SavedPaper
from app.services.scholar.models import Paper
from app.services.scholar.papers import (
    InvalidPdf,
    PdfDownloadFailed,
    PdfTooLarge,
    UnsafePdfUrl,
    build_bibtex,
    download_open_access_pdf,
)
from app.services.ingestion import document_source_path
from app.services.llm import LLMUnavailableError, get_abstract_summary
from app.services.scholar.text import normalize_doi, normalize_title

router = APIRouter()
Tag = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]


class SavedPaperCreate(BaseModel):
    paper: Paper
    tags: list[Tag] = Field(default_factory=list, max_length=20)


class SavedPaperRead(Paper):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    tags: list[str]
    created_at: datetime


class BibtexRequest(BaseModel):
    paper_id: UUID


class BibtexResponse(BaseModel):
    bibtex: str


class SummaryRequest(BaseModel):
    title: Annotated[str | None, Field(max_length=500)] = None
    abstract: Annotated[str | None, Field(max_length=30000)] = None


class SummaryResponse(BaseModel):
    summary: str | None
    label: str = "from abstract only"


class CitationEdge(BaseModel):
    source: UUID
    target: UUID


class CitationGraphResponse(BaseModel):
    nodes: list[SavedPaperRead]
    edges: list[CitationEdge]


def _paper_identity_keys(paper: Paper) -> tuple[str | None, str | None]:
    doi = normalize_doi(paper.doi)
    title = normalize_title(paper.title)
    doi_key = doi.casefold() if doi else None
    title_year_key = (
        hashlib.sha256(f"{title}:{paper.year}".encode("utf-8")).hexdigest()
        if title and paper.year is not None
        else None
    )
    return doi_key, title_year_key


def _to_saved_paper(
    paper: Paper,
    project_id: UUID,
    tags: list[str],
    doi_key: str | None,
    title_year_key: str | None,
) -> SavedPaper:
    return SavedPaper(
        project_id=project_id,
        source=paper.source,
        external_id=paper.external_id,
        doi=normalize_doi(paper.doi),
        title=paper.title,
        authors=paper.authors,
        year=paper.year,
        venue=paper.venue,
        abstract=paper.abstract,
        citation_count=paper.citation_count,
        oa_pdf_url=paper.oa_pdf_url,
        url=paper.url,
        referenced_ids=paper.referenced_ids,
        tags=tags,
        doi_key=doi_key,
        title_year_key=title_year_key,
    )


async def _saved_duplicate(
    session: AsyncSession,
    project_id: UUID,
    doi_key: str | None,
    title_year_key: str | None,
) -> SavedPaper | None:
    identity_filters = []
    if doi_key is not None:
        identity_filters.append(SavedPaper.doi_key == doi_key)
    if title_year_key is not None:
        identity_filters.append(SavedPaper.title_year_key == title_year_key)
    if not identity_filters:
        return None
    return await session.scalar(
        select(SavedPaper).where(
            SavedPaper.project_id == project_id,
            or_(*identity_filters),
        )
    )


def _safe_pdf_filename(title: str | None, document_id: UUID) -> str:
    normalized = re.sub(r"[\x00-\x1f\x7f<>:\"/\\|?*]", " ", title or "")
    normalized = " ".join(normalized.split()).strip(" .")
    return f"{normalized[:220] or f'paper-{document_id}'}.pdf"


def _write_pdf(document_id: UUID, data: bytes) -> None:
    destination = document_source_path(document_id)
    destination.parent.mkdir(parents=True, exist_ok=False)
    try:
        with destination.open("xb") as file:
            file.write(data)
    except OSError:
        _remove_pdf(document_id)
        raise


def _remove_pdf(document_id: UUID) -> None:
    directory = document_source_path(document_id).parent
    source = directory / "source"
    if source.exists():
        source.unlink()
    if directory.exists():
        directory.rmdir()


def _identifier_key(value: str) -> str:
    doi = normalize_doi(value)
    if doi:
        return f"doi:{doi.casefold()}"
    return value.rstrip("/").casefold()


def citation_edges(papers: list[SavedPaper]) -> list[CitationEdge]:
    identifiers: dict[str, UUID] = {}
    for paper in papers:
        if paper.external_id:
            identifiers[_identifier_key(paper.external_id)] = paper.id
        if paper.doi:
            identifiers[_identifier_key(paper.doi)] = paper.id
    edges: set[tuple[UUID, UUID]] = set()
    for paper in papers:
        for referenced_id in paper.referenced_ids or []:
            target_id = identifiers.get(_identifier_key(referenced_id))
            if target_id is not None and target_id != paper.id:
                edges.add((paper.id, target_id))
    return [
        CitationEdge(source=source, target=target)
        for source, target in sorted(edges, key=lambda edge: (str(edge[0]), str(edge[1])))
    ]


@router.post(
    "/projects/{project_id}/saved-papers",
    response_model=SavedPaperRead,
    status_code=201,
)
async def save_paper(
    project_id: UUID,
    request: SavedPaperCreate,
    response: Response,
    session: AsyncSession = Depends(get_session),
) -> SavedPaper:
    if await session.get(Project, project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    doi_key, title_year_key = _paper_identity_keys(request.paper)
    existing = await _saved_duplicate(
        session, project_id, doi_key, title_year_key
    )
    if existing is not None:
        response.status_code = 200
        return existing
    paper = _to_saved_paper(
        request.paper, project_id, request.tags, doi_key, title_year_key
    )
    session.add(paper)
    try:
        await session.commit()
        await session.refresh(paper)
    except IntegrityError:
        await session.rollback()
        existing = await _saved_duplicate(
            session, project_id, doi_key, title_year_key
        )
        if existing is not None:
            response.status_code = 200
            return existing
        raise
    return paper


@router.get(
    "/projects/{project_id}/saved-papers", response_model=list[SavedPaperRead]
)
async def list_saved_papers(
    project_id: UUID, session: AsyncSession = Depends(get_session)
) -> list[SavedPaper]:
    if await session.get(Project, project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    result = await session.scalars(
        select(SavedPaper)
        .where(SavedPaper.project_id == project_id)
        .order_by(SavedPaper.created_at.desc())
    )
    return list(result)


@router.delete("/projects/{project_id}/saved-papers/{paper_id}", status_code=204)
async def delete_saved_paper(
    project_id: UUID,
    paper_id: UUID,
    session: AsyncSession = Depends(get_session),
) -> Response:
    paper = await session.scalar(
        select(SavedPaper).where(
            SavedPaper.id == paper_id,
            SavedPaper.project_id == project_id,
        )
    )
    if paper is None:
        raise HTTPException(status_code=404, detail="Saved paper not found.")
    await session.delete(paper)
    await session.commit()
    return Response(status_code=204)


@router.post(
    "/projects/{project_id}/saved-papers/{paper_id}/add-to-documents",
    response_model=DocumentRead,
    status_code=202,
)
async def add_paper_to_documents(
    project_id: UUID,
    paper_id: UUID,
    background_tasks: BackgroundTasks,
    session: AsyncSession = Depends(get_session),
) -> Document:
    if await session.get(Project, project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    paper = await session.scalar(
        select(SavedPaper).where(
            SavedPaper.id == paper_id,
            SavedPaper.project_id == project_id,
        )
    )
    if paper is None:
        raise HTTPException(status_code=404, detail="Saved paper not found.")
    if not paper.oa_pdf_url:
        raise HTTPException(
            status_code=400, detail="This paper does not have an open-access PDF."
        )
    try:
        pdf = await download_open_access_pdf(paper.oa_pdf_url)
    except UnsafePdfUrl as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except PdfTooLarge as error:
        raise HTTPException(status_code=413, detail=str(error)) from error
    except InvalidPdf as error:
        raise HTTPException(status_code=415, detail=str(error)) from error
    except PdfDownloadFailed as error:
        raise HTTPException(status_code=502, detail=str(error)) from error
    except httpx.HTTPError as error:
        raise HTTPException(
            status_code=502, detail="The open-access PDF host could not be reached."
        ) from error

    sha256 = hashlib.sha256(pdf).hexdigest()
    duplicate_id = await session.scalar(
        select(Document.id).where(
            Document.project_id == project_id,
            Document.sha256 == sha256,
        )
    )
    if duplicate_id is not None:
        raise HTTPException(
            status_code=409, detail="This PDF already exists in the project."
        )
    document_id = uuid4()
    document = Document(
        id=document_id,
        project_id=project_id,
        filename=_safe_pdf_filename(paper.title, document_id),
        sha256=sha256,
        status="queued",
    )
    await asyncio.to_thread(_write_pdf, document_id, pdf)
    try:
        session.add(document)
        await session.commit()
        await session.refresh(document)
    except Exception:
        await session.rollback()
        await asyncio.to_thread(_remove_pdf, document_id)
        raise
    background_tasks.add_task(ingest_and_extract, document_id)
    return document


@router.post("/papers/bibtex", response_model=BibtexResponse)
async def export_bibtex(
    request: BibtexRequest,
    session: AsyncSession = Depends(get_session),
) -> BibtexResponse:
    paper = await session.get(SavedPaper, request.paper_id)
    if paper is None:
        raise HTTPException(status_code=404, detail="Saved paper not found.")
    return BibtexResponse(bibtex=build_bibtex(paper))


@router.post("/papers/summary", response_model=SummaryResponse)
async def summarize_paper(request: SummaryRequest) -> SummaryResponse:
    if request.abstract is None or not request.abstract.strip():
        return SummaryResponse(summary=None)
    try:
        summary = await get_abstract_summary(
            request.title or "", request.abstract
        )
    except LLMUnavailableError as error:
        raise HTTPException(
            status_code=503,
            detail="Ollama is unreachable. Start Ollama on the host and verify port 11434.",
        ) from error
    return SummaryResponse(summary=summary.strip() or None)


@router.get(
    "/projects/{project_id}/citation-graph", response_model=CitationGraphResponse
)
async def project_citation_graph(
    project_id: UUID, session: AsyncSession = Depends(get_session)
) -> CitationGraphResponse:
    if await session.get(Project, project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    rows = await session.scalars(
        select(SavedPaper)
        .where(SavedPaper.project_id == project_id)
        .order_by(SavedPaper.created_at)
    )
    papers = list(rows)
    return CitationGraphResponse(
        nodes=[SavedPaperRead.model_validate(paper) for paper in papers],
        edges=citation_edges(papers),
    )
