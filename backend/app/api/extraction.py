from datetime import datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.models import Document, PaperExtraction, Project
from app.services.extract import ExtractionOutputError, extract_paper
from app.services.llm import LLMUnavailableError

router = APIRouter()


class ExtractionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    document_id: UUID
    status: str
    fields: dict[str, Any] | None
    model: str | None
    dropped_count: int
    created_at: datetime | None


class CompareRequest(BaseModel):
    document_ids: list[UUID] = Field(min_length=2, max_length=8)

    @field_validator("document_ids")
    @classmethod
    def document_ids_are_unique(cls, value: list[UUID]) -> list[UUID]:
        if len(set(value)) != len(value):
            raise ValueError("Document IDs must be unique.")
        return value


class CompareColumn(BaseModel):
    document_id: UUID
    filename: str


class CompareRow(BaseModel):
    field: str
    values: dict[str, Any]


class CompareResponse(BaseModel):
    columns: list[CompareColumn]
    rows: list[CompareRow]


@router.get(
    "/documents/{document_id}/extraction",
    response_model=ExtractionRead,
)
async def get_document_extraction(
    document_id: UUID,
    session: AsyncSession = Depends(get_session),
) -> ExtractionRead:
    document = await session.get(Document, document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    extraction = await session.get(PaperExtraction, document_id)
    if extraction is not None:
        return ExtractionRead.model_validate(extraction)
    return ExtractionRead(
        document_id=document_id,
        status="pending",
        fields=None,
        model=None,
        dropped_count=0,
        created_at=None,
    )


@router.post(
    "/documents/{document_id}/extraction",
    response_model=ExtractionRead,
)
async def reextract_document(
    document_id: UUID,
    session: AsyncSession = Depends(get_session),
) -> ExtractionRead:
    document = await session.get(Document, document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    if document.status != "ready":
        raise HTTPException(
            status_code=409, detail="Document must be ready before extraction."
        )
    try:
        extraction = await extract_paper(document_id)
    except LLMUnavailableError as error:
        raise HTTPException(
            status_code=503, detail="Ollama is unreachable."
        ) from error
    except ExtractionOutputError as error:
        raise HTTPException(
            status_code=502, detail="Ollama returned an invalid extraction."
        ) from error
    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    return ExtractionRead.model_validate(extraction)


@router.post(
    "/projects/{project_id}/compare",
    response_model=CompareResponse,
)
async def compare_papers(
    project_id: UUID,
    request: CompareRequest,
    session: AsyncSession = Depends(get_session),
) -> CompareResponse:
    if await session.get(Project, project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    documents = list(
        await session.scalars(
            select(Document).where(
                Document.project_id == project_id,
                Document.id.in_(request.document_ids),
            )
        )
    )
    if len(documents) != len(request.document_ids):
        raise HTTPException(
            status_code=404, detail="One or more documents were not found in project."
        )
    if any(document.status != "ready" for document in documents):
        raise HTTPException(
            status_code=409, detail="All documents must be ready before comparison."
        )

    extraction_records = list(
        await session.scalars(
            select(PaperExtraction).where(
                PaperExtraction.document_id.in_(request.document_ids),
                PaperExtraction.status == "ready",
            )
        )
    )
    extractions = {item.document_id: item for item in extraction_records}
    if len(extractions) != len(request.document_ids):
        raise HTTPException(
            status_code=409, detail="All documents need a completed extraction."
        )

    field_names = (
        "objective",
        "method",
        "datasets",
        "metrics",
        "results",
        "limitations",
        "future_work",
    )
    return CompareResponse(
        columns=[
            CompareColumn(document_id=document.id, filename=document.filename)
            for document in sorted(
                documents, key=lambda item: request.document_ids.index(item.id)
            )
        ],
        rows=[
            CompareRow(
                field=field,
                values={
                    str(document_id): extractions[document_id].fields.get(field)
                    for document_id in request.document_ids
                },
            )
            for field in field_names
        ],
    )
