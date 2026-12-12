import asyncio
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.models import Base, Chunk, Document, Project
from app.services import retrieval


def test_rrf_fusion_returns_unique_points_and_combines_ranks() -> None:
    fused = retrieval.reciprocal_rank_fusion(
        [
            [("first", 0.9), ("shared", 0.8), ("first", 0.7)],
            [("shared", 0.95), ("second", 0.7)],
        ],
        k=0,
    )

    assert [point_id for point_id, _ in fused] == ["shared", "first", "second"]
    assert len({point_id for point_id, _ in fused}) == len(fused)
    assert fused[0][1] == pytest.approx(1.5)


def test_hybrid_search_filters_both_prefetches_and_db_results_by_project(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'search.db'}")
    factory = async_sessionmaker(engine, expire_on_commit=False)
    project_id, other_project_id = uuid4(), uuid4()
    document_id, chunk_id = uuid4(), uuid4()

    async def setup() -> None:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        async with factory() as session:
            session.add_all(
                [
                    Project(id=project_id, name="expected"),
                    Project(id=other_project_id, name="other"),
                ]
            )
            session.add(
                Document(
                    id=document_id,
                    project_id=other_project_id,
                    filename="other.txt",
                    sha256="a" * 64,
                    status="ready",
                )
            )
            session.add(
                Chunk(
                    id=chunk_id,
                    project_id=other_project_id,
                    document_id=document_id,
                    chunk_index=0,
                    section="General",
                    page_start=None,
                    page_end=None,
                    text="other project's text",
                    token_count=4,
                )
            )
            await session.commit()

    asyncio.run(setup())
    query_call: dict[str, object] = {}

    class FakeClient:
        async def query_points(self, **kwargs):
            query_call.update(kwargs)
            point = type("Point", (), {"id": str(chunk_id), "score": 0.4})()
            return type("Response", (), {"points": [point]})()

    async def fake_collection():
        return FakeClient()

    monkeypatch.setattr(retrieval, "get_session_factory", lambda: factory)
    monkeypatch.setattr(retrieval, "ensure_collection", fake_collection)
    monkeypatch.setattr(
        retrieval, "get_settings", lambda: SimpleNamespace(hf_home="cache")
    )
    monkeypatch.setattr(
        retrieval, "embed_query", lambda query, hf_home: [0.0] * 384
    )
    monkeypatch.setattr(
        retrieval,
        "embed_sparse_query",
        lambda query, hf_home: type(
            "Sparse", (), {"indices": [1], "values": [1.0]}
        )(),
    )

    try:
        result = asyncio.run(
            retrieval.search_candidates(project_id, "exact model", "hybrid")
        )
    finally:
        asyncio.run(engine.dispose())

    filters = [prefetch.filter for prefetch in query_call["prefetch"]]
    assert len(filters) == 2
    assert all(
        field.match.value == str(project_id)
        for filter_value in filters
        for field in filter_value.must
    )
    assert result == []


def test_dense_search_applies_project_filter_to_query(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project_id = uuid4()
    query_call: dict[str, object] = {}

    class FakeClient:
        async def query_points(self, **kwargs):
            query_call.update(kwargs)
            return type("Response", (), {"points": []})()

    async def fake_collection():
        return FakeClient()

    monkeypatch.setattr(retrieval, "ensure_collection", fake_collection)
    monkeypatch.setattr(
        retrieval, "embed_query", lambda query, hf_home: [0.0] * 384
    )

    asyncio.run(retrieval.search_candidates(project_id, "query", "dense"))

    assert query_call["query_filter"].must[0].match.value == str(project_id)
    assert query_call["using"] == "dense"


def test_document_search_limits_hybrid_fusion_and_filters_to_one_document(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project_id, document_id = uuid4(), uuid4()
    query_call: dict[str, object] = {}

    class FakeClient:
        async def query_points(self, **kwargs):
            query_call.update(kwargs)
            return type("Response", (), {"points": []})()

    async def fake_collection():
        return FakeClient()

    monkeypatch.setattr(retrieval, "ensure_collection", fake_collection)
    monkeypatch.setattr(
        retrieval, "get_settings", lambda: SimpleNamespace(hf_home="cache")
    )
    monkeypatch.setattr(
        retrieval, "embed_query", lambda query, hf_home: [0.0] * 384
    )
    monkeypatch.setattr(
        retrieval,
        "embed_sparse_query",
        lambda query, hf_home: type(
            "Sparse", (), {"indices": [1], "values": [1.0]}
        )(),
    )

    asyncio.run(
        retrieval.search_candidates(
            project_id,
            "results metrics",
            "hybrid",
            document_id=document_id,
            limit=4,
        )
    )

    filters = [item.filter for item in query_call["prefetch"]]
    assert query_call["limit"] == 4
    assert all(
        {field.key: field.match.value for field in filter_value.must}
        == {"project_id": str(project_id), "document_id": str(document_id)}
        for filter_value in filters
    )
