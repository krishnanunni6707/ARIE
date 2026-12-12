import asyncio
import json
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.models import Base, Document, PaperExtraction, Project
from app.services import extract, llm
from app.services.retrieval import RetrievedChunk


def _chunk(
    document_id: UUID,
    project_id: UUID,
    text: str,
    page: int,
) -> RetrievedChunk:
    return RetrievedChunk(
        id=uuid4(),
        project_id=project_id,
        document_id=document_id,
        filename="paper.pdf",
        chunk_index=page,
        section="Results",
        page_start=page,
        page_end=page,
        text=text,
        token_count=len(text.split()),
        score=0.8,
    )


def test_quote_validation_normalizes_whitespace_and_requires_numbers() -> None:
    document_id, project_id = uuid4(), uuid4()
    chunk = _chunk(
        document_id,
        project_id,
        "The measured accuracy\nwas 94.3 percent on FieldLeaf-6.",
        3,
    )
    chunks = {chunk.id: chunk}
    supported = extract.EvidenceCandidate(
        value="94.3%",
        quote="measured accuracy was 94.3   percent",
        chunk_id=chunk.id,
    )
    wrong_number = extract.EvidenceCandidate(
        value="95.0%",
        quote="measured accuracy was 94.3 percent",
        chunk_id=chunk.id,
    )
    unquoted_number = extract.EvidenceCandidate(
        value="accuracy 94.3 and 0.1",
        quote="measured accuracy was 94.3 percent",
        chunk_id=chunk.id,
    )
    altered_quote = extract.EvidenceCandidate(
        value="94.3%",
        quote="Measured accuracy was 94.3 percent",
        chunk_id=chunk.id,
    )

    evidence = extract._evidence_value(supported, chunks)

    assert evidence is not None
    assert evidence.page == 3
    identifier = extract.EvidenceCandidate(
        value="FieldLeaf - 6",
        quote="FieldLeaf-6",
        chunk_id=chunk.id,
    )
    identifier_evidence = extract._evidence_value(identifier, chunks)
    assert identifier_evidence is not None
    assert identifier_evidence.value == "FieldLeaf-6"
    assert extract._evidence_value(wrong_number, chunks) is None
    assert extract._evidence_value(unquoted_number, chunks) is None
    assert extract._evidence_value(altered_quote, chunks) is None


def test_null_fields_remain_null_and_invalid_output_fails_schema_validation() -> None:
    group = extract.ObjectiveGroup()
    values, dropped = extract._validate_group(group, ("objective",), {})

    assert values == {"objective": None}
    assert dropped == 0
    with pytest.raises(extract.ExtractionOutputError):
        extract._parse_group(
            json.dumps(
                {
                    "objective": {
                        "quote": "The result was 94.3.",
                        "chunk_id": str(uuid4()),
                    }
                }
            ),
            extract.ObjectiveGroup,
        )
    dataset_schema = extract.DatasetsGroup.model_json_schema()
    dataset_array = dataset_schema["properties"]["datasets"]["anyOf"][0]
    assert dataset_array["maxItems"] == 12


def test_result_evidence_populates_dataset_and_metric_fields_without_guessing() -> None:
    dataset = extract.EvidenceValue(
        value="FieldLeaf-6",
        quote="FieldLeaf-6 was evaluated.",
        chunk_id=uuid4(),
        page=2,
    )
    metric = extract.EvidenceValue(
        value="accuracy",
        quote="accuracy was evaluated.",
        chunk_id=uuid4(),
        page=3,
    )
    fields: dict[str, object] = {
        "datasets": [
            extract.EvidenceValue(
                value="leaf",
                quote="leaf",
                chunk_id=uuid4(),
                page=1,
            )
        ],
        "metrics": [
            extract.EvidenceValue(
                value="94.3",
                quote="94.3 percent accuracy.",
                chunk_id=uuid4(),
                page=3,
            )
        ],
        "results": [
            extract.ResultEvidence(
                model=extract.EvidenceValue(
                    value="TriGate-Lite",
                    quote="TriGate-Lite was evaluated.",
                    chunk_id=uuid4(),
                    page=3,
                ),
                dataset=dataset,
                metric=metric,
                value=extract.EvidenceValue(
                    value="94.3",
                    quote="94.3 percent accuracy.",
                    chunk_id=uuid4(),
                    page=3,
                ),
            )
        ],
    }

    extract._merge_result_dimensions(fields)

    assert fields["datasets"] == [dataset]
    assert fields["metrics"] == [metric]
    extract._merge_result_dimensions(fields)
    assert fields["datasets"] == [dataset]


def test_structured_llm_call_uses_schema_and_fixed_generation_settings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    call: dict[str, object] = {}
    schema = {"type": "object", "properties": {"objective": {"type": "string"}}}

    class FakeClient:
        async def chat(self, **kwargs: object) -> SimpleNamespace:
            call.update(kwargs)
            return SimpleNamespace(message=SimpleNamespace(content="{}"))

        async def close(self) -> None:
            return None

    monkeypatch.setattr(llm, "AsyncClient", lambda host: FakeClient())
    monkeypatch.setattr(
        llm,
        "get_settings",
        lambda: SimpleNamespace(
            ollama_host="http://ollama", ollama_model="test-model"
        ),
    )

    assert asyncio.run(llm.get_structured_reply("prompt", schema)) == "{}"
    options = call["options"]
    assert call["format"] == schema
    assert call["think"] is False
    assert options.num_ctx == 8192
    assert options.num_predict == 4096
    assert options.temperature == 0


def test_extract_paper_uses_scoped_retrieval_and_mocked_llm_sequentially(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project_id, document_id = uuid4(), uuid4()
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'extract.db'}")
    factory = async_sessionmaker(engine, expire_on_commit=False)

    async def create_records() -> None:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        async with factory() as session:
            session.add(Project(id=project_id, name="Research"))
            session.add(
                Document(
                    id=document_id,
                    project_id=project_id,
                    filename="paper.pdf",
                    sha256="a" * 64,
                    status="ready",
                )
            )
            await session.commit()

    asyncio.run(create_records())
    passages = {
        "objective": _chunk(
            document_id, project_id, "The aim is leaf disease classification.", 1
        ),
        "method": _chunk(
            document_id, project_id, "We used a softmax gate for fusion.", 2
        ),
        "datasets": _chunk(
            document_id, project_id, "The FieldLeaf-6 dataset contains 8,400 images.", 3
        ),
        "metrics": _chunk(
            document_id, project_id, "Accuracy and macro F1 were measured.", 4
        ),
        "results": _chunk(
            document_id,
            project_id,
            "TriGate-Lite reached 94.3 percent accuracy.",
            5,
        ),
        "limitations": _chunk(
            document_id, project_id, "Battery consumption was not measured.", 6
        ),
        "future_work": _chunk(
            document_id, project_id, "Future work will test 8-bit quantisation.", 7
        ),
    }
    search_calls: list[tuple[str, UUID | None, int]] = []

    async def fake_search(
        _project_id: UUID,
        query: str,
        _mode: str,
        *,
        document_id: UUID | None,
        limit: int,
    ) -> list[RetrievedChunk]:
        search_calls.append((query, document_id, limit))
        for field in extract._FIELD_QUERIES:
            if query == extract._FIELD_QUERIES[field]:
                if field == "results":
                    return [passages["results"], passages["datasets"]]
                return [passages[field]]
        raise AssertionError(f"Unexpected extraction query: {query}")

    def candidate(field: str, value: str, quote: str) -> dict[str, str]:
        return {
            "value": value,
            "quote": quote,
            "chunk_id": str(passages[field].id),
        }

    llm_responses = [
        json.dumps(
            {
                "objective": candidate(
                    "objective", "leaf disease classification", "leaf disease classification"
                )
            }
        ),
        json.dumps(
            {"method": candidate("method", "softmax gate", "softmax gate for fusion")}
        ),
        json.dumps(
            {
                "datasets": [
                    candidate(
                        "datasets", "FieldLeaf-6", "FieldLeaf-6 dataset contains 8,400 images"
                    ),
                    candidate(
                        "datasets", "FieldLeaf-7", "FieldLeaf-6 dataset contains 8,400 images"
                    ),
                ]
            }
        ),
        json.dumps(
            {
                "metrics": [
                    candidate("metrics", "accuracy", "Accuracy"),
                    candidate("metrics", "macro F1", "macro F1"),
                ]
            }
        ),
        json.dumps(
            {
                "results": [
                    {
                        "model": candidate("results", "TriGate-Lite", "TriGate-Lite"),
                        "dataset": candidate("datasets", "FieldLeaf-6", "FieldLeaf-6"),
                        "metric": candidate("results", "accuracy", "accuracy"),
                        "value": candidate(
                            "results", "94.3 percent", "94.3 percent accuracy"
                        ),
                    }
                ]
            }
        ),
        json.dumps(
            {
                "limitations": [
                    candidate(
                        "limitations",
                        "battery not measured",
                        "Battery consumption was not measured",
                    )
                ]
            }
        ),
        json.dumps(
            {
                "future_work": [
                    candidate(
                        "future_work",
                        "test 8-bit quantisation",
                        "test 8-bit quantisation",
                    )
                ]
            }
        ),
    ]
    llm_calls: list[dict[str, object]] = []

    async def fake_llm(prompt: str, schema: dict[str, object]) -> str:
        llm_calls.append({"prompt": prompt, "schema": schema})
        return llm_responses[len(llm_calls) - 1]

    monkeypatch.setattr(extract, "get_session_factory", lambda: factory)
    monkeypatch.setattr(
        extract, "get_settings", lambda: SimpleNamespace(ollama_model="test-model")
    )
    monkeypatch.setattr(extract, "search_candidates", fake_search)
    monkeypatch.setattr(extract, "get_structured_reply", fake_llm)

    async def run_extraction() -> tuple[str, dict[str, object], int]:
        record = await extract.extract_paper(document_id)
        return record.status, record.fields or {}, record.dropped_count

    try:
        status, fields, dropped_count = asyncio.run(run_extraction())
    finally:
        asyncio.run(engine.dispose())

    assert status == "ready"
    assert fields["datasets"][0]["value"] == "FieldLeaf-6"
    assert fields["datasets"][0]["page"] == 3
    assert fields["results"][0]["value"]["value"] == "94.3 percent"
    assert dropped_count == 1
    assert len(search_calls) == len(extract._FIELD_QUERIES)
    assert all(call[1:] == (document_id, extract.EXTRACTION_LIMIT) for call in search_calls)
    assert len(llm_calls) == len(extract._FIELD_GROUPS)
    assert all("Passages:" in call["prompt"] for call in llm_calls)
