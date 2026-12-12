import asyncio
import os
import zipfile
from collections.abc import AsyncIterator
from io import BytesIO
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

os.environ.setdefault("POSTGRES_PASSWORD", "test-password")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.db import get_session
from app.main import app
from app.models import Base


@pytest.fixture
def stage6_client(
    tmp_path: Path,
) -> AsyncIterator[tuple[TestClient, str]]:
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'stage6.db'}")
    factory = async_sessionmaker(engine, expire_on_commit=False)

    async def create_tables() -> None:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)

    asyncio.run(create_tables())

    async def override_session() -> AsyncIterator[AsyncSession]:
        async with factory() as session:
            yield session

    app.dependency_overrides[get_session] = override_session
    try:
        with TestClient(app) as client:
            project = client.post("/projects", json={"name": "Stage 6"})
            assert project.status_code == 201
            yield client, project.json()["id"]
    finally:
        app.dependency_overrides.pop(get_session, None)
        asyncio.run(engine.dispose())


def _draft_content(paper_id: str) -> dict[str, Any]:
    return {
        "type": "doc",
        "content": [
            {
                "type": "heading",
                "attrs": {"level": 1},
                "content": [{"type": "text", "text": "Evidence and results"}],
            },
            {
                "type": "paragraph",
                "content": [
                    {"type": "text", "text": "A formatted claim "},
                    {
                        "type": "text",
                        "text": "[1]",
                        "marks": [
                            {"type": "bold"},
                            {
                                "type": "citation",
                                "attrs": {
                                    "sourceType": "paper",
                                    "sourceId": paper_id,
                                },
                            },
                        ],
                    },
                ],
            },
        ],
    }


def test_draft_crud_and_docx_pdf_exports_resolve_saved_references(
    stage6_client: tuple[TestClient, str],
) -> None:
    client, project_id = stage6_client
    empty = client.get(f"/projects/{project_id}/draft")
    assert empty.status_code == 200
    assert empty.json()["content"]["type"] == "doc"
    assert empty.json()["updated_at"] is None

    saved = client.post(
        f"/projects/{project_id}/saved-papers",
        json={
            "paper": {
                "source": "openalex",
                "external_id": "W-stage6",
                "title": "Known source title",
                "authors": ["Ada Researcher"],
                "year": 2025,
                "doi": "10.5555/stage6",
            },
            "tags": [],
        },
    )
    assert saved.status_code == 201
    paper_id = saved.json()["id"]
    content = _draft_content(paper_id)
    response = client.put(
        f"/projects/{project_id}/draft",
        json={"title": "Stage 6 Draft", "content": content},
    )
    assert response.status_code == 200
    assert response.json()["title"] == "Stage 6 Draft"
    assert response.json()["content"] == content

    docx = client.post(f"/projects/{project_id}/draft/export/docx")
    assert docx.status_code == 200
    assert docx.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument"
    )
    with zipfile.ZipFile(BytesIO(docx.content)) as archive:
        document_xml = archive.read("word/document.xml")
        assert b"Evidence and results" in document_xml
        assert b"Known source title" in document_xml

    pdf = client.post(f"/projects/{project_id}/draft/export/pdf")
    assert pdf.status_code == 200
    assert pdf.content.startswith(b"%PDF-")
    assert "Stage-6-Draft.pdf" in pdf.headers["content-disposition"]


def test_planning_crud_tracks_task_progress_and_project_scope(
    stage6_client: tuple[TestClient, str],
) -> None:
    client, project_id = stage6_client
    stage = client.post(
        f"/projects/{project_id}/plan/stages", json={"title": "Literature review"}
    )
    assert stage.status_code == 201
    stage_id = stage.json()["id"]
    assert stage.json()["owner"] == "You"

    task = client.post(
        f"/projects/{project_id}/plan/tasks",
        json={"title": "Read the source", "stage_id": stage_id},
    )
    assert task.status_code == 201
    assert task.json()["progress"] == 0
    task_id = task.json()["id"]

    complete = client.put(
        f"/projects/{project_id}/plan/tasks/{task_id}",
        json={"status": "done"},
    )
    assert complete.status_code == 200
    assert complete.json()["progress"] == 100

    stage_update = client.put(
        f"/projects/{project_id}/plan/stages/{stage_id}",
        json={"status": "completed"},
    )
    assert stage_update.status_code == 200
    assert stage_update.json()["progress"] == 100

    plan = client.get(f"/projects/{project_id}/plan")
    assert plan.status_code == 200
    assert [item["title"] for item in plan.json()["tasks"]] == ["Read the source"]
    assert plan.json()["stages"][0]["progress"] == 100

    other_project_id = str(uuid4())
    cross_project = client.put(
        f"/projects/{other_project_id}/plan/tasks/{task_id}",
        json={"title": "Do not move this task"},
    )
    assert cross_project.status_code == 404

    assert client.delete(
        f"/projects/{project_id}/plan/tasks/{task_id}"
    ).status_code == 204
    assert client.delete(
        f"/projects/{project_id}/plan/stages/{stage_id}"
    ).status_code == 204
