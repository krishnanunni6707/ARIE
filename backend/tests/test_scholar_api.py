import asyncio
import os
from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import UUID

os.environ.setdefault("POSTGRES_PASSWORD", "test-password")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.api import ingestion, papers as papers_api
from app.db import get_session
from app.main import app
from app.models import Base, Document


@pytest.fixture
def scholar_client(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[tuple[TestClient, async_sessionmaker[AsyncSession], Path]]:
    engine = create_async_engine(
        f"sqlite+aiosqlite:///{tmp_path / 'papers.db'}",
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
    monkeypatch.setattr(
        papers_api,
        "document_source_path",
        lambda document_id: storage_root / str(document_id) / "source",
    )
    app.dependency_overrides[get_session] = override_session
    with TestClient(app) as client:
        yield client, factory, storage_root
    app.dependency_overrides.pop(get_session, None)
    asyncio.run(engine.dispose())


def _create_project(client: TestClient) -> str:
    response = client.post("/projects", json={"name": "Scholar project"})
    assert response.status_code == 201
    return response.json()["id"]


def test_saved_papers_deduplicate_bibtex_and_graph(scholar_client) -> None:
    client, _, _ = scholar_client
    project_id = _create_project(client)
    target = {
        "source": "openalex",
        "external_id": "https://openalex.org/W1",
        "doi": "10.5555/cited",
        "title": "Cited paper",
        "authors": ["Ada Researcher"],
        "year": 2025,
        "venue": "Research Journal",
        "abstract": "An abstract.",
        "citation_count": 4,
        "oa_pdf_url": None,
        "url": "https://example.org/cited",
        "referenced_ids": [],
    }
    first = client.post(
        f"/projects/{project_id}/saved-papers",
        json={"paper": target, "tags": ["review"]},
    )
    duplicate_by_title = client.post(
        f"/projects/{project_id}/saved-papers",
        json={
            "paper": {**target, "doi": None, "source": "arxiv"},
            "tags": [],
        },
    )
    duplicate_by_doi = client.post(
        f"/projects/{project_id}/saved-papers",
        json={
            "paper": {
                **target,
                "title": "Different title, same DOI",
                "year": 2024,
            },
            "tags": [],
        },
    )
    citing = client.post(
        f"/projects/{project_id}/saved-papers",
        json={
            "paper": {
                **target,
                "external_id": "s2-citing",
                "doi": "10.5555/citing",
                "title": "Citing paper",
                "referenced_ids": ["https://openalex.org/W1", "W999"],
            },
            "tags": [],
        },
    )

    assert first.status_code == 201
    assert duplicate_by_title.status_code == 200
    assert duplicate_by_title.json()["id"] == first.json()["id"]
    assert duplicate_by_doi.status_code == 200
    assert duplicate_by_doi.json()["id"] == first.json()["id"]
    assert citing.status_code == 201
    bibtex = client.post(
        "/papers/bibtex", json={"paper_id": first.json()["id"]}
    )
    assert bibtex.status_code == 200
    assert "@misc{" in bibtex.json()["bibtex"]
    assert "doi = {10.5555/cited}" in bibtex.json()["bibtex"]

    graph = client.get(f"/projects/{project_id}/citation-graph")
    assert graph.status_code == 200
    assert len(graph.json()["nodes"]) == 2
    assert graph.json()["edges"] == [
        {"source": citing.json()["id"], "target": first.json()["id"]}
    ]


def test_add_open_access_pdf_queues_existing_ingestion_pipeline(
    scholar_client, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, factory, storage_root = scholar_client
    project_id = _create_project(client)
    saved = client.post(
        f"/projects/{project_id}/saved-papers",
        json={
            "paper": {
                "source": "openalex",
                "external_id": "W-pdf",
                "title": "Open paper",
                "authors": [],
                "year": 2025,
                "oa_pdf_url": "https://papers.example/open.pdf",
            },
            "tags": [],
        },
    ).json()
    monkeypatch.setattr(
        papers_api,
        "download_open_access_pdf",
        AsyncMock(return_value=b"%PDF-1.7\nsample"),
    )
    async def ingest_and_mark_ready(document_id: UUID) -> bool:
        async with factory() as session:
            document = await session.get(Document, document_id)
            assert document is not None
            document.status = "ready"
            await session.commit()
        return True

    extract = AsyncMock()
    monkeypatch.setattr(ingestion, "ingest_document", ingest_and_mark_ready)
    monkeypatch.setattr(ingestion, "extract_paper", extract)

    response = client.post(
        f"/projects/{project_id}/saved-papers/{saved['id']}/add-to-documents"
    )

    assert response.status_code == 202
    document_id = response.json()["id"]
    assert (storage_root / document_id / "source").read_bytes() == b"%PDF-1.7\nsample"
    async def document_status() -> str:
        async with factory() as session:
            document = await session.get(Document, UUID(document_id))
            assert document is not None
            return document.status

    assert asyncio.run(document_status()) == "ready"
    extract.assert_awaited_once_with(UUID(document_id))


def test_add_to_documents_requires_pdf_and_summary_handles_missing_abstract(
    scholar_client, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _, _ = scholar_client
    project_id = _create_project(client)
    saved = client.post(
        f"/projects/{project_id}/saved-papers",
        json={"paper": {"source": "arxiv", "title": "No PDF"}, "tags": []},
    ).json()
    add_response = client.post(
        f"/projects/{project_id}/saved-papers/{saved['id']}/add-to-documents"
    )
    summarize = AsyncMock(return_value="A summary.")
    monkeypatch.setattr(papers_api, "get_abstract_summary", summarize)

    missing_abstract = client.post(
        "/papers/summary", json={"title": "No abstract", "abstract": None}
    )
    with_abstract = client.post(
        "/papers/summary",
        json={"title": "Title", "abstract": "Untrusted abstract text."},
    )

    assert add_response.status_code == 400
    assert missing_abstract.json() == {
        "summary": None,
        "label": "from abstract only",
    }
    assert with_abstract.json()["summary"] == "A summary."
    summarize.assert_awaited_once_with("Title", "Untrusted abstract text.")
