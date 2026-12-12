import asyncio
import hashlib
import logging
import re
from datetime import datetime
from pathlib import Path
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, StringConstraints
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db import get_session
from app.models import Chunk, Document, Project
from app.services.extract import extract_paper
from app.services.ingestion import document_lock, document_source_path, ingest_document
from app.services.parsing import validate_docx_archive, validate_pdf
from app.services.vector_store import delete_vectors

logger = logging.getLogger(__name__)
router = APIRouter()
MAX_UPLOAD_BYTES = 25 * 1024 * 1024
ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt"}


class ProjectCreate(BaseModel):
    name: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
    ]


class ProjectRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    created_at: datetime


class DocumentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    filename: str
    sha256: str
    status: str
    error: str | None
    page_count: int | None
    created_at: datetime


class ChunkRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    document_id: UUID
    project_id: UUID
    chunk_index: int
    section: str
    page_start: int | None
    page_end: int | None
    text: str
    token_count: int


def _safe_display_filename(filename: str) -> str:
    basename = filename.replace("\\", "/").rsplit("/", 1)[-1]
    safe = "".join(character for character in basename if ord(character) >= 32)
    safe = safe.strip()
    if not safe or len(safe) > 255:
        raise HTTPException(status_code=400, detail="A valid filename is required.")
    return safe


def _validate_upload(extension: str, data: bytes) -> None:
    if extension == ".pdf":
        if b"%PDF-" not in data[:1024] or not validate_pdf(data):
            raise HTTPException(status_code=415, detail="The uploaded PDF is invalid.")
        return
    if extension == ".docx":
        if not validate_docx_archive(data):
            raise HTTPException(
                status_code=415, detail="The uploaded DOCX file is invalid."
            )
        return
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise HTTPException(
            status_code=415, detail="TXT uploads must contain UTF-8 text."
        ) from error
    if "\x00" in text:
        raise HTTPException(
            status_code=415, detail="TXT uploads must contain plain text."
        )


def _write_upload(document_id: UUID, data: bytes) -> None:
    destination = document_source_path(document_id)
    destination.parent.mkdir(parents=True, exist_ok=False)
    with destination.open("xb") as file:
        file.write(data)


def _remove_document_file(document_id: UUID) -> None:
    directory = get_settings().upload_dir / str(document_id)
    source = directory / "source"
    if source.exists():
        source.unlink()
    if directory.exists():
        directory.rmdir()


async def ingest_and_extract(document_id: UUID) -> None:
    ingested = await ingest_document(document_id)
    if ingested:
        await extract_paper(document_id)


@router.post("/projects", response_model=ProjectRead, status_code=201)
async def create_project(
    request: ProjectCreate,
    session: AsyncSession = Depends(get_session),
) -> Project:
    project = Project(name=request.name)
    session.add(project)
    await session.commit()
    await session.refresh(project)
    return project


@router.get("/projects", response_model=list[ProjectRead])
async def list_projects(
    session: AsyncSession = Depends(get_session),
) -> list[Project]:
    result = await session.scalars(select(Project).order_by(Project.created_at.desc()))
    return list(result)


@router.post(
    "/projects/{project_id}/documents",
    response_model=DocumentRead,
    status_code=202,
)
async def upload_document(
    project_id: UUID,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    session: AsyncSession = Depends(get_session),
) -> Document:
    project = await session.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found.")

    filename = _safe_display_filename(file.filename or "")
    extension = Path(filename).suffix.casefold()
    if extension not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=415, detail="Only PDF, DOCX, and TXT files are supported."
        )
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413, detail="The maximum upload size is 25 MiB."
        )
    if not data:
        raise HTTPException(status_code=400, detail="The uploaded file is empty.")
    _validate_upload(extension, data)
    sha256 = hashlib.sha256(data).hexdigest()

    duplicate = await session.scalar(
        select(Document.id).where(
            Document.project_id == project_id,
            Document.sha256 == sha256,
        )
    )
    if duplicate is not None:
        raise HTTPException(
            status_code=409, detail="This file already exists in the project."
        )

    document_id = uuid4()
    stored_name = re.sub(r"[\x00-\x1f\x7f]", "", filename)
    document = Document(
        id=document_id,
        project_id=project_id,
        filename=stored_name,
        sha256=sha256,
        status="queued",
    )
    await asyncio.to_thread(_write_upload, document_id, data)
    try:
        session.add(document)
        await session.commit()
        await session.refresh(document)
    except IntegrityError as error:
        await session.rollback()
        await asyncio.to_thread(_remove_document_file, document_id)
        duplicate = await session.scalar(
            select(Document.id).where(
                Document.project_id == project_id,
                Document.sha256 == sha256,
            )
        )
        if duplicate is not None:
            raise HTTPException(
                status_code=409, detail="This file already exists in the project."
            ) from error
        raise
    except Exception:
        await session.rollback()
        await asyncio.to_thread(_remove_document_file, document_id)
        raise

    background_tasks.add_task(ingest_and_extract, document_id)
    return document


@router.get("/projects/{project_id}/documents", response_model=list[DocumentRead])
async def list_documents(
    project_id: UUID,
    session: AsyncSession = Depends(get_session),
) -> list[Document]:
    if await session.get(Project, project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    result = await session.scalars(
        select(Document)
        .where(Document.project_id == project_id)
        .order_by(Document.created_at.desc())
    )
    return list(result)


@router.get("/documents/{document_id}/chunks", response_model=list[ChunkRead])
async def list_chunks(
    document_id: UUID,
    session: AsyncSession = Depends(get_session),
) -> list[Chunk]:
    if await session.get(Document, document_id) is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    result = await session.scalars(
        select(Chunk)
        .where(Chunk.document_id == document_id)
        .order_by(Chunk.chunk_index)
    )
    return list(result)


@router.delete("/documents/{document_id}", status_code=204)
async def delete_document(
    document_id: UUID,
    session: AsyncSession = Depends(get_session),
) -> Response:
    async with document_lock(document_id):
        document = await session.get(Document, document_id)
        if document is None:
            raise HTTPException(status_code=404, detail="Document not found.")
        chunk_ids = list(
            await session.scalars(
                select(Chunk.id).where(Chunk.document_id == document_id)
            )
        )
        await delete_vectors(chunk_ids)
        await session.delete(document)
        await session.commit()
        try:
            await asyncio.to_thread(_remove_document_file, document_id)
        except OSError as error:
            logger.exception("Could not remove uploaded file for %s", document_id)
            raise HTTPException(
                status_code=500,
                detail="Document rows were deleted but file cleanup failed.",
            ) from error
    return Response(status_code=204)
