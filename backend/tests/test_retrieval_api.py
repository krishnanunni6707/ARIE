import asyncio
from collections.abc import AsyncIterator
from pathlib import Path
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.api import retrieval as retrieval_api
from app.db import get_session
from app.main import app
from app.models import Base, Project
from app.services.answer import AnswerResult, Citation
from app.services.retrieval import RetrievedChunk


def test_project_search_and_ask_api(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'routes.db'}")
    factory = async_sessionmaker(engine, expire_on_commit=False)
    project_id = uuid4()
    chunk_id, document_id = uuid4(), uuid4()

    async def create_project() -> None:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        async with factory() as session:
            session.add(Project(id=project_id, name="Research"))
            await session.commit()

    asyncio.run(create_project())

    async def override_session() -> AsyncIterator[AsyncSession]:
        async with factory() as session:
            yield session

    chunk = RetrievedChunk(
        id=chunk_id,
        project_id=project_id,
        document_id=document_id,
        filename="paper.pdf",
        chunk_index=3,
        section="Results",
        page_start=2,
        page_end=2,
        text="Evidence text.",
        token_count=4,
        score=0.25,
        rerank_score=1.5,
    )
    citation = Citation(
        number=1,
        chunk_id=chunk_id,
        document_id=document_id,
        filename="paper.pdf",
        section="Results",
        page_start=2,
        page_end=2,
        text="Evidence text.",
    )
    monkeypatch.setattr(retrieval_api, "search", AsyncMock(return_value=[chunk]))
    monkeypatch.setattr(
        retrieval_api,
        "answer_question",
        AsyncMock(
            return_value=AnswerResult(
                answer="Evidence [1].",
                citations=[citation],
                has_valid_citation=True,
                insufficient_evidence=False,
                timings={
                    "retrieval_ms": 1.0,
                    "rerank_ms": 2.0,
                    "generation_ms": 3.0,
                    "total_ms": 6.0,
                },
            )
        ),
    )
    app.dependency_overrides[get_session] = override_session
    try:
        with TestClient(app) as client:
            search_response = client.post(
                f"/projects/{project_id}/search",
                json={"query": "dataset exact name", "mode": "hybrid"},
            )
            ask_response = client.post(
                f"/projects/{project_id}/ask",
                json={"question": "What does it show?", "mode": "hybrid_rerank"},
            )
    finally:
        app.dependency_overrides.pop(get_session, None)
        asyncio.run(engine.dispose())

    assert search_response.status_code == 200
    assert search_response.json()["chunks"][0]["score"] == 0.25
    assert search_response.json()["chunks"][0]["chunk_index"] == 3
    assert ask_response.status_code == 200
    assert ask_response.json()["answer"] == "Evidence [1]."
    assert ask_response.json()["citations"][0]["page_start"] == 2
    assert ask_response.json()["timings"]["generation_ms"] == 3.0
