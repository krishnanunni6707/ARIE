import argparse
import asyncio
import csv
import inspect
import json
import math
import re
import statistics
import subprocess
import sys
import time
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import UUID

BACKEND_ROOT = Path(__file__).resolve().parents[1] / "backend"
if BACKEND_ROOT.is_dir():
    sys.path.insert(0, str(BACKEND_ROOT))
elif (Path.cwd() / "app").is_dir():
    sys.path.insert(0, str(Path.cwd()))

from sqlalchemy import select

from app.config import get_settings
from app.db import get_session_factory
from app.models import Document, Project
from app.services.answer import Citation, answer_question
from app.services.chunking import chunk_segments
from app.services.embeddings import BM25_MODEL_NAME, MODEL_NAME
from app.services.parsing import parse_document
from app.services.retrieval import (
    RERANK_LIMIT,
    SEARCH_LIMIT,
    RetrievedChunk,
    SearchMode,
    rerank_chunks,
    search,
    search_candidates,
)

ALL_MODES: tuple[SearchMode, ...] = ("dense", "hybrid", "hybrid_rerank")
QUESTION_FILE = Path(__file__).with_name("questions.csv")
MODELS = {
    "dense": MODEL_NAME,
    "sparse": BM25_MODEL_NAME,
    "reranker": "cross-encoder/ms-marco-MiniLM-L-6-v2",
}


def parse_modes(value: str) -> tuple[SearchMode, ...]:
    modes = tuple(part.strip() for part in value.split(",") if part.strip())
    invalid = set(modes) - set(ALL_MODES)
    if not modes or invalid:
        raise argparse.ArgumentTypeError(
            f"Choose one or more comma-separated modes from {', '.join(ALL_MODES)}."
        )
    if len(set(modes)) != len(modes):
        raise argparse.ArgumentTypeError("A retrieval mode may only be specified once.")
    return modes  # type: ignore[return-value]


def normalize_match_text(text: str) -> str:
    tokens = re.findall(r"\w+|[^\w\s]", text.casefold())
    return " ".join(tokens)


def contains_evidence(text: str, evidence: str) -> bool:
    if not evidence.strip():
        return False
    normalized_text = f" {normalize_match_text(text)} "
    normalized_evidence = f" {normalize_match_text(evidence)} "
    return normalized_evidence in normalized_text


def retrieval_metrics(
    chunks: list[RetrievedChunk], evidence: str
) -> dict[str, float | int | None]:
    if not evidence.strip():
        return {"hit_at_1": None, "hit_at_5": None, "mrr": None}
    ranks = [
        rank
        for rank, chunk in enumerate(chunks, start=1)
        if contains_evidence(chunk.text, evidence)
    ]
    first_rank = min(ranks) if ranks else None
    return {
        "hit_at_1": int(first_rank == 1),
        "hit_at_5": int(first_rank is not None and first_rank <= 5),
        "mrr": 1.0 / first_rank if first_rank is not None else 0.0,
    }


def refusal_metrics(
    answerable: bool, insufficient_evidence: bool
) -> dict[str, int]:
    return {
        "correct_refusal": int(not answerable and insufficient_evidence),
        "false_refusal": int(answerable and insufficient_evidence),
    }


def citation_metrics(
    answer: str, citations: list[Citation], evidence: str
) -> dict[str, float | bool | None]:
    citation_numbers = {citation.number for citation in citations}
    cited_numbers = [int(value) for value in re.findall(r"\[(\d+)\]", answer)]
    valid_rate = (
        sum(number in citation_numbers for number in cited_numbers) / len(cited_numbers)
        if cited_numbers
        else 0.0
    )
    cited_evidence = (
        any(contains_evidence(citation.text, evidence) for citation in citations)
        if evidence.strip()
        else None
    )
    return {
        "valid_number_rate": valid_rate,
        "cited_chunk_contains_evidence": cited_evidence,
    }


def percentile(values: list[float], percentile_value: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    rank = max(1, math.ceil(percentile_value * len(ordered)))
    return ordered[rank - 1]


def read_questions(path: Path = QUESTION_FILE) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        required = {
            "id",
            "type",
            "question",
            "expected_answer",
            "paper",
            "section",
            "evidence",
            "answerable",
        }
        missing = required - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"Dataset is missing required columns: {sorted(missing)}")
        questions = list(reader)
    if not questions:
        raise ValueError(f"No evaluation questions found in {path}.")
    for row in questions:
        answerable = row["answerable"].strip().casefold()
        if answerable not in {"true", "false"}:
            raise ValueError(
                f"Question {row['id']} has invalid answerable value "
                f"{row['answerable']!r}; expected true or false."
            )
        if answerable == "true" and not row["evidence"].strip():
            raise ValueError(f"Answerable question {row['id']} needs evidence.")
    return questions


async def load_project_sources(
    project_id: UUID,
) -> tuple[Project, dict[str, list[str]]]:
    async with get_session_factory()() as session:
        project = await session.get(Project, project_id)
        if project is None:
            raise ValueError(f"Project {project_id} does not exist.")
        documents = list(
            await session.scalars(
                select(Document).where(
                    Document.project_id == project_id,
                    Document.status == "ready",
                )
            )
        )

    sources: dict[str, list[str]] = defaultdict(list)
    for document in documents:
        source_path = get_settings().upload_dir / str(document.id) / "source"
        if not source_path.is_file():
            raise FileNotFoundError(
                f"Source file for document {document.id} is missing: {source_path}"
            )
        if source_path.suffix.casefold() == ".txt" or document.filename.casefold().endswith(
            ".txt"
        ):
            source = source_path.read_text(encoding="utf-8-sig")
        else:
            parsed = parse_document(source_path, document.filename)
            source = "\n".join(segment.text for segment in parsed.segments)
        sources[document.filename].append(source)
    return project, sources


def verify_evidence(
    questions: list[dict[str, str]], sources: dict[str, list[str]]
) -> int:
    verified = 0
    for row in questions:
        evidence = row["evidence"]
        if not evidence:
            continue
        matching_sources = sources.get(row["paper"], [])
        if not matching_sources:
            raise ValueError(
                f"Question {row['id']} references paper {row['paper']!r}, "
                "which is not a ready document in this project."
            )
        if not any(evidence in source for source in matching_sources):
            raise ValueError(
                f"Question {row['id']} evidence is not an exact source substring: "
                f"{evidence!r}"
            )
        verified += 1
    return verified


def _citation_json(citation: Citation) -> dict[str, Any]:
    return {
        "number": citation.number,
        "chunk_id": str(citation.chunk_id),
        "document_id": str(citation.document_id),
        "filename": citation.filename,
        "section": citation.section,
        "page_start": citation.page_start,
        "page_end": citation.page_end,
        "text": citation.text,
    }


async def evaluate_one(
    project_id: UUID,
    question: dict[str, str],
    mode: SearchMode,
    no_llm: bool,
) -> dict[str, Any]:
    question_text = question["question"]
    evidence = question["evidence"]
    answerable = question["answerable"].strip().casefold() == "true"
    answer_result: AnswerResult | None = None

    if no_llm:
        started = time.perf_counter()
        retrieval_started = time.perf_counter()
        candidates = await search_candidates(project_id, question_text, mode)
        retrieval_ms = (time.perf_counter() - retrieval_started) * 1000
        rerank_ms: float | None = None
        if mode == "hybrid_rerank":
            rerank_started = time.perf_counter()
            retrieved = await rerank_chunks(question_text, candidates)
            rerank_ms = (time.perf_counter() - rerank_started) * 1000
        else:
            retrieved = candidates
        timings: dict[str, float | None] = {
            "retrieval_ms": retrieval_ms,
            "rerank_ms": rerank_ms,
            "generation_ms": None,
            "total_ms": (time.perf_counter() - started) * 1000,
        }
        answer_text = ""
        citations: list[Citation] = []
        insufficient_evidence: bool | None = None
        refusal = {"correct_refusal": None, "false_refusal": None}
        citation_results: dict[str, float | bool | None] = {
            "valid_number_rate": None,
            "cited_chunk_contains_evidence": None,
        }
    else:
        retrieved = await search(project_id, question_text, mode)
        answer_result = await answer_question(project_id, question_text, mode)
        timings = answer_result.timings
        answer_text = answer_result.answer
        citations = answer_result.citations
        insufficient_evidence = answer_result.insufficient_evidence
        refusal = refusal_metrics(answerable, insufficient_evidence)
        citation_results = citation_metrics(answer_text, citations, evidence)

    retrieval_result = retrieval_metrics(retrieved, evidence)
    metrics: dict[str, Any] = {
        **retrieval_result,
        **refusal,
        **citation_results,
        "insufficient_evidence": insufficient_evidence,
        "latency_ms": {
            key: round(value, 2) if value is not None else None
            for key, value in timings.items()
        },
    }
    return {
        "question_id": question["id"],
        "type": question["type"],
        "question": question_text,
        "expected_answer": question["expected_answer"],
        "evidence": evidence,
        "answerable": answerable,
        "mode": mode,
        "retrieved_ids": [str(chunk.id) for chunk in retrieved],
        "answer": answer_text,
        "citations": [_citation_json(citation) for citation in citations],
        "metrics": metrics,
        "manual_correct": "",
    }


def _mean(values: list[float]) -> float | None:
    return statistics.fmean(values) if values else None


def _format_rate(value: float | None) -> str:
    return "n/a" if value is None else f"{value * 100:.1f}%"


def _format_number(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.3f}"


def _format_ms(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.2f}"


def _group_metrics(rows: list[dict[str, Any]]) -> list[str]:
    headers = [
        "Group",
        "Mode",
        "Questions",
        "Retrieval N",
        "Hit@1",
        "Hit@5",
        "MRR",
        "Correct refusals",
        "False refusals",
        "Valid citation number rate",
        "Cited chunk contains evidence",
    ]
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    groups: list[tuple[str, list[dict[str, Any]]]] = [("all", rows)]
    groups.extend(
        (question_type, [row for row in rows if row["type"] == question_type])
        for question_type in sorted({row["type"] for row in rows})
    )
    for group_name, group_rows in groups:
        for mode in ALL_MODES:
            selected = [row for row in group_rows if row["mode"] == mode]
            if not selected:
                continue
            metrics = [row["metrics"] for row in selected]
            relevance = [
                metric
                for metric in metrics
                if metric["hit_at_1"] is not None
            ]
            refusals = [
                metric
                for metric in metrics
                if metric["correct_refusal"] is not None
            ]
            citation_rows = [
                metric
                for metric in metrics
                if metric["valid_number_rate"] is not None
            ]
            cited_evidence_rows = [
                metric
                for metric in metrics
                if metric["cited_chunk_contains_evidence"] is not None
            ]
            values = [
                group_name,
                mode,
                str(len(selected)),
                str(len(relevance)),
                _format_rate(_mean([metric["hit_at_1"] for metric in relevance])),
                _format_rate(_mean([metric["hit_at_5"] for metric in relevance])),
                _format_number(_mean([metric["mrr"] for metric in relevance])),
                str(sum(metric["correct_refusal"] for metric in refusals))
                if refusals
                else "n/a",
                str(sum(metric["false_refusal"] for metric in refusals))
                if refusals
                else "n/a",
                _format_rate(
                    _mean([metric["valid_number_rate"] for metric in citation_rows])
                ),
                _format_rate(
                    _mean(
                        [
                            float(metric["cited_chunk_contains_evidence"])
                            for metric in cited_evidence_rows
                        ]
                    )
                ),
            ]
            lines.append("| " + " | ".join(values) + " |")
    return lines


def _latency_metrics(rows: list[dict[str, Any]]) -> list[str]:
    headers = ["Group", "Mode", "Step", "N", "Median ms", "P95 ms"]
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    groups: list[tuple[str, list[dict[str, Any]]]] = [("all", rows)]
    groups.extend(
        (question_type, [row for row in rows if row["type"] == question_type])
        for question_type in sorted({row["type"] for row in rows})
    )
    for group_name, group_rows in groups:
        for mode in ALL_MODES:
            selected = [row for row in group_rows if row["mode"] == mode]
            for step in ("retrieval_ms", "rerank_ms", "generation_ms", "total_ms"):
                values = [
                    row["metrics"]["latency_ms"][step]
                    for row in selected
                    if row["metrics"]["latency_ms"][step] is not None
                ]
                if not values:
                    continue
                lines.append(
                    "| "
                    + " | ".join(
                        [
                            group_name,
                            mode,
                            step.removesuffix("_ms"),
                            str(len(values)),
                            _format_ms(statistics.median(values)),
                            _format_ms(percentile(values, 0.95)),
                        ]
                    )
                    + " |"
                )
    return lines


def _write_details(path: Path, rows: list[dict[str, Any]]) -> None:
    fields = [
        "question_id",
        "type",
        "question",
        "expected_answer",
        "evidence",
        "answerable",
        "mode",
        "retrieved_ids",
        "answer",
        "citations",
        "metrics",
        "manual_correct",
    ]
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    **row,
                    "retrieved_ids": json.dumps(row["retrieved_ids"]),
                    "citations": json.dumps(row["citations"], ensure_ascii=False),
                    "metrics": json.dumps(row["metrics"], ensure_ascii=False),
                }
            )


def _config(project_id: UUID, modes: tuple[SearchMode, ...], no_llm: bool) -> dict[str, Any]:
    settings = get_settings()
    try:
        commit = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=Path.cwd(),
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        commit = None
    chunk_parameters = inspect.signature(chunk_segments).parameters
    return {
        "project_id": str(project_id),
        "modes": list(modes),
        "no_llm": no_llm,
        "models": {
            **MODELS,
            "llm": settings.ollama_model,
        },
        "chunk_size": chunk_parameters["chunk_size"].default,
        "chunk_overlap": chunk_parameters["overlap"].default,
        "retrieval_top_k": SEARCH_LIMIT,
        "rerank_top_k": RERANK_LIMIT,
        "rerank_score_threshold": settings.rerank_score_threshold,
        "git_commit": commit,
        "generated_at": datetime.now().astimezone().isoformat(),
    }


async def run(
    project_id: UUID, modes: tuple[SearchMode, ...], no_llm: bool
) -> Path:
    questions = read_questions()
    project, sources = await load_project_sources(project_id)
    verified_evidence_count = verify_evidence(questions, sources)
    rows = [
        await evaluate_one(project_id, question, mode, no_llm)
        for mode in modes
        for question in questions
    ]

    timestamp = datetime.now().astimezone().strftime("%Y%m%dT%H%M%S%f%z")
    output_dir = Path(__file__).with_name("results") / timestamp
    output_dir.mkdir(parents=True, exist_ok=False)
    _write_details(output_dir / "details.csv", rows)
    config = _config(project_id, modes, no_llm)
    (output_dir / "config.json").write_text(
        json.dumps(config, indent=2) + "\n", encoding="utf-8"
    )

    summary = [
        "# ARIE Evaluation Summary",
        "",
        f"- Project: {project.name} (`{project_id}`)",
        f"- Questions: {len(questions)}; modes: {', '.join(modes)}",
        f"- Run type: {'retrieval-only (--no-llm)' if no_llm else 'retrieval and answers'}",
        f"- Evidence quotes verified as exact source substrings: {verified_evidence_count}",
        "- Evidence annotations remain marked `needs_review` in the dataset.",
        "- Retrieval relevance matches evidence text against retrieved chunk text "
        "after case, punctuation-spacing, and whitespace normalization; chunk IDs "
        "are not used to determine relevance.",
        "- A refusal is counted from the answer service's `insufficient_evidence` flag.",
        "- P95 latency uses nearest-rank percentile. Retrieval relevance denominators "
        "exclude questions without evidence.",
        "",
    ]
    if any("SYNTHETIC TEST DOCUMENT" in source for docs in sources.values() for source in docs):
        summary.extend(
            [
                "> The indexed source labels itself synthetic and says “Do not cite.” "
                "These are pipeline evaluation results, not scientific findings.",
                "",
            ]
        )
    summary.extend(
        [
            "## Retrieval, refusal, and citation metrics",
            "",
            *_group_metrics(rows),
            "",
            "## Latency by step",
            "",
            *_latency_metrics(rows),
            "",
        ]
    )
    (output_dir / "summary.md").write_text("\n".join(summary), encoding="utf-8")
    return output_dir


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate ARIE retrieval and answers.")
    parser.add_argument("--project-id", required=True, type=UUID)
    parser.add_argument(
        "--modes",
        type=parse_modes,
        default=ALL_MODES,
        metavar="MODE[,MODE...]",
        help=f"Comma-separated modes (default: {','.join(ALL_MODES)}).",
    )
    parser.add_argument(
        "--no-llm",
        action="store_true",
        help="Run retrieval metrics only without generating answers.",
    )
    args = parser.parse_args()
    try:
        output_dir = asyncio.run(run(args.project_id, args.modes, args.no_llm))
    except (FileNotFoundError, ValueError) as error:
        parser.error(str(error))
    print(f"Evaluation results written to {output_dir}")
    print((output_dir / "summary.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
