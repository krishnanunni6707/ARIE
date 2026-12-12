import asyncio
from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from unittest.mock import AsyncMock
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.api import ingestion
from app.db import get_session
from app.main import app
from app.models import Base, Chunk, Document


@pytest.fixture
def api_client(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[tuple[TestClient, async_sessionmaker[AsyncSession], Path, AsyncMock]]:
    database_path = tmp_path / "ingestion-test.db"
    engine = create_async_engine(
        f"sqlite+aiosqlite:///{database_path}",
        poolclass=NullPool,
    )
    factory = async_sessionmaker(engine, expire_on_commit=False)

    async def create_tables() -> None:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)

    asyncio.run(create_tables())

    async def override_session() -> AsyncIterator[AsyncSession]:
        async with factory() as session:
            yield session

    storage_root = tmp_path / "uploads"

    def source_path(document_id: UUID) -> Path:
        return storage_root / str(document_id) / "source"

    def remove_document_file(document_id: UUID) -> None:
        directory = storage_root / str(document_id)
        source = directory / "source"
        if source.exists():
            source.unlink()
        if directory.exists():
            directory.rmdir()

    async def skip_ingestion(document_id: UUID) -> None:
        return None

    vector_delete = AsyncMock()
    monkeypatch.setattr(ingestion, "document_source_path", source_path)
    monkeypatch.setattr(ingestion, "_remove_document_file", remove_document_file)
    monkeypatch.setattr(ingestion, "ingest_document", skip_ingestion)
    monkeypatch.setattr(ingestion, "delete_vectors", vector_delete)
    app.dependency_overrides[get_session] = override_session

    with TestClient(app) as client:
        yield client, factory, storage_root, vector_delete

    app.dependency_overrides.pop(get_session, None)
    asyncio.run(engine.dispose())


def create_project(client: TestClient) -> str:
    response = client.post("/projects", json={"name": "Research"})
    assert response.status_code == 201
    return response.json()["id"]


def test_upload_rejects_unsupported_extension(api_client) -> None:
    client, _, _, _ = api_client
    project_id = create_project(client)

    response = client.post(
        f"/projects/{project_id}/documents",
        files={"file": ("sample.exe", b"not executable", "application/octet-stream")},
    )

    assert response.status_code == 415


def test_upload_rejects_invalid_pdf_content(api_client) -> None:
    client, _, _, _ = api_client
    project_id = create_project(client)

    response = client.post(
        f"/projects/{project_id}/documents",
        files={"file": ("sample.pdf", b"not a PDF", "application/pdf")},
    )

    assert response.status_code == 415


def test_upload_rejects_files_over_25_mib(api_client) -> None:
    client, _, _, _ = api_client
    project_id = create_project(client)

    response = client.post(
        f"/projects/{project_id}/documents",
        files={
            "file": (
                "large.txt",
                b"a" * (25 * 1024 * 1024 + 1),
                "text/plain",
            )
        },
    )

    assert response.status_code == 413


def test_upload_rejects_duplicate_sha256_in_project(api_client) -> None:
    client, _, _, _ = api_client
    project_id = create_project(client)
    uploaded_file = {"file": ("notes.txt", b"same content", "text/plain")}

    first = client.post(
        f"/projects/{project_id}/documents", files=uploaded_file
    )
    second = client.post(
        f"/projects/{project_id}/documents",
        files={"file": ("renamed.txt", b"same content", "text/plain")},
    )

    assert first.status_code == 202
    assert second.status_code == 409


def test_client_filename_is_not_used_as_storage_path(api_client) -> None:
    client, _, storage_root, _ = api_client
    project_id = create_project(client)

    response = client.post(
        f"/projects/{project_id}/documents",
        files={"file": ("../../outside.txt", b"research notes", "text/plain")},
    )
    document_id = response.json()["id"]

    assert response.status_code == 202
    assert response.json()["filename"] == "outside.txt"
    assert (storage_root / document_id / "source").exists()
    assert not (storage_root / "outside.txt").exists()


def test_delete_removes_document_chunks_file_and_vectors(api_client) -> None:
    client, factory, storage_root, vector_delete = api_client
    project_id = create_project(client)
    response = client.post(
        f"/projects/{project_id}/documents",
        files={"file": ("notes.txt", b"research notes", "text/plain")},
    )
    document_id = UUID(response.json()["id"])
    chunk_id = uuid4()

    async def add_chunk() -> None:
        async with factory() as session:
            session.add(
                Chunk(
                    id=chunk_id,
                    document_id=document_id,
                    project_id=UUID(project_id),
                    chunk_index=0,
                    section="General",
                    page_start=None,
                    page_end=None,
                    text="research notes",
                    token_count=2,
                )
            )
            await session.commit()

    asyncio.run(add_chunk())

    deleted = client.delete(f"/documents/{document_id}")

    async def count_rows() -> tuple[int, int]:
        async with factory() as session:
            documents = await session.scalar(select(func.count()).select_from(Document))
            chunks = await session.scalar(select(func.count()).select_from(Chunk))
            return documents or 0, chunks or 0

    assert deleted.status_code == 204
    assert asyncio.run(count_rows()) == (0, 0)
    assert not (storage_root / str(document_id) / "source").exists()
    vector_delete.assert_awaited_once_with([chunk_id])


def test_ingestion_failure_marks_document_failed_without_chunks(
    api_client, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, factory, storage_root, _ = api_client
    project_id = create_project(client)
    response = client.post(
        f"/projects/{project_id}/documents",
        files={"file": ("notes.txt", b"research notes", "text/plain")},
    )
    document_id = UUID(response.json()["id"])

    import app.services.ingestion as ingestion_service

    def fail_to_parse(*args) -> None:
        raise ValueError("No extractable text.")

    monkeypatch.setattr(ingestion_service, "get_session_factory", lambda: factory)
    monkeypatch.setattr(
        ingestion_service,
        "document_source_path",
        lambda value: storage_root / str(value) / "source",
    )
    monkeypatch.setattr(ingestion_service, "build_chunks_and_embeddings", fail_to_parse)
    monkeypatch.setattr(
        ingestion_service,
        "get_settings",
        lambda: type("Settings", (), {"hf_home": storage_root})(),
    )

    asyncio.run(ingestion_service.ingest_document(document_id))

    async def read_result() -> tuple[str | None, int]:
        async with factory() as session:
            document = await session.get(Document, document_id)
            chunk_count = await session.scalar(
                select(func.count()).select_from(Chunk)
            )
            return (document.status if document else None, chunk_count or 0)

    assert asyncio.run(read_result()) == ("failed", 0)
