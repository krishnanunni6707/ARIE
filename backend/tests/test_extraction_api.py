import asyncio
from collections.abc import AsyncIterator
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.api import extraction as extraction_api
from app.db import get_session
from app.main import app
from app.models import Base, Document, PaperExtraction, Project


def test_compare_two_papers_returns_rows_with_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'compare.db'}")
    factory = async_sessionmaker(engine, expire_on_commit=False)
    project_id = uuid4()
    document_ids = [uuid4(), uuid4()]
    chunk_ids = [uuid4(), uuid4()]

    async def create_records() -> None:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        async with factory() as session:
            session.add(Project(id=project_id, name="Comparison"))
            for index, document_id in enumerate(document_ids):
                session.add(
                    Document(
                        id=document_id,
                        project_id=project_id,
                        filename=f"paper-{index + 1}.pdf",
                        sha256=str(index) * 64,
                        status="ready",
                    )
                )
                session.add(
                    PaperExtraction(
                        document_id=document_id,
                        status="ready",
                        model="qwen3.5:2b",
                        dropped_count=0,
                        fields={
                            "objective": None,
                            "method": None,
                            "datasets": [
                                {
                                    "value": f"Dataset-{index + 1}",
                                    "quote": f"Dataset-{index + 1} was used.",
                                    "chunk_id": str(chunk_ids[index]),
                                    "page": index + 2,
                                }
                            ],
                            "metrics": None,
                            "results": None,
                            "limitations": None,
                            "future_work": None,
                        },
                    )
                )
            await session.commit()

    asyncio.run(create_records())

    async def override_session() -> AsyncIterator[AsyncSession]:
        async with factory() as session:
            yield session

    app.dependency_overrides[get_session] = override_session
    try:
        with TestClient(app) as client:
            get_response = client.get(
                f"/documents/{document_ids[0]}/extraction"
            )
            response = client.post(
                f"/projects/{project_id}/compare",
                json={"document_ids": [str(value) for value in document_ids]},
            )
            extract_calls: list[UUID] = []

            async def mock_extract(document_id: UUID) -> PaperExtraction | None:
                extract_calls.append(document_id)
                async with factory() as session:
                    record = await session.get(PaperExtraction, document_id)
                    assert record is not None
                    return record

            monkeypatch.setattr(extraction_api, "extract_paper", mock_extract)
            reextract_response = client.post(
                f"/documents/{document_ids[0]}/extraction"
            )
    finally:
        app.dependency_overrides.pop(get_session, None)
        asyncio.run(engine.dispose())

    assert get_response.status_code == 200
    assert get_response.json()["status"] == "ready"
    assert reextract_response.status_code == 200
    assert extract_calls == [document_ids[0]]
    assert response.status_code == 200
    body = response.json()
    assert [column["filename"] for column in body["columns"]] == [
        "paper-1.pdf",
        "paper-2.pdf",
    ]
    datasets = next(row for row in body["rows"] if row["field"] == "datasets")
    assert datasets["values"][str(document_ids[0])][0] == {
        "value": "Dataset-1",
        "quote": "Dataset-1 was used.",
        "chunk_id": str(chunk_ids[0]),
        "page": 2,
    }
    assert datasets["values"][str(document_ids[1])][0]["page"] == 3
