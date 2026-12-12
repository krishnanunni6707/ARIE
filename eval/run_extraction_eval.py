import argparse
import asyncio
import json
import re
import sys
from pathlib import Path
from typing import Any
from uuid import UUID

BACKEND_ROOT = Path(__file__).resolve().parents[1] / "backend"
if BACKEND_ROOT.is_dir():
    sys.path.insert(0, str(BACKEND_ROOT))
elif (Path.cwd() / "app").is_dir():
    sys.path.insert(0, str(Path.cwd()))

from sqlalchemy import select

from app.db import get_session_factory
from app.models import Document, PaperExtraction

GOLD_FILE = Path(__file__).with_name("extraction_gold.json")
FIELDS = (
    "objective",
    "method",
    "datasets",
    "metrics",
    "results",
    "limitations",
    "future_work",
)


def _value_text(value: Any) -> str:
    if isinstance(value, dict):
        return str(value.get("value", ""))
    return str(value)


def field_values(field: str, value: Any) -> list[str]:
    if value is None:
        return []
    if field == "results":
        rows = value if isinstance(value, list) else [value]
        return [
            " | ".join(
                _value_text(row.get(key))
                for key in ("model", "dataset", "metric", "value")
            )
            for row in rows
            if isinstance(row, dict)
        ]
    values = value if isinstance(value, list) else [value]
    return [_value_text(item) for item in values]


def _tokens(value: str) -> set[str]:
    normalized = re.sub(r"(?<=\w)\s*-\s*(?=\w)", "-", value.casefold())
    normalized = re.sub(r"(?<=\d)\s*\.\s*(?=\d)", ".", normalized)
    return set(re.findall(r"\w+(?:\.\w+)?", normalized))


def _canonical_match(value: str) -> str:
    normalized = re.sub(r"(?<=\w)\s*-\s*(?=\w)", "-", value.casefold())
    normalized = re.sub(r"(?<=\d)\s*\.\s*(?=\d)", ".", normalized)
    return " ".join(normalized.split())


def _partial_recall(expected: list[str], actual: list[str]) -> float:
    if not expected:
        return 1.0 if not actual else 0.0
    predicted_tokens = [_tokens(value) for value in actual]
    scores = []
    for expected_value in expected:
        tokens = _tokens(expected_value)
        best = max(
            (
                len(tokens & predicted) / len(tokens)
                for predicted in predicted_tokens
            ),
            default=0.0,
        )
        scores.append(best)
    return sum(scores) / len(scores)


def count_extracted_values(fields: dict[str, Any]) -> int:
    count = 0
    for field in FIELDS:
        value = fields.get(field)
        if field == "results" and isinstance(value, list):
            count += 4 * len(value)
        elif isinstance(value, list):
            count += len(value)
        elif value is not None:
            count += 1
    return count


def build_report(
    gold_fields: dict[str, Any],
    actual_fields: dict[str, Any],
    dropped_count: int,
) -> dict[str, Any]:
    field_report: dict[str, dict[str, Any]] = {}
    for field in FIELDS:
        expected = field_values(field, gold_fields.get(field))
        actual = field_values(field, actual_fields.get(field))
        if gold_fields.get(field) is None:
            exact = None
            partial = None
        else:
            expected_values = [_canonical_match(value) for value in expected]
            actual_values = [_canonical_match(value) for value in actual]
            if field != "results":
                expected_values = sorted(set(expected_values))
                actual_values = sorted(set(actual_values))
            exact = sorted(expected_values) == sorted(actual_values)
            partial = round(_partial_recall(expected, actual), 4)
        field_report[field] = {
            "exact_match": exact,
            "partial_match": partial,
            "expected_values": len(expected),
            "extracted_values": len(actual),
        }

    extracted_count = count_extracted_values(actual_fields)
    denominator = dropped_count + extracted_count
    return {
        "fields": field_report,
        "dropped_values": dropped_count,
        "accepted_values": extracted_count,
        "dropped_value_rate": (
            round(dropped_count / denominator, 4) if denominator else 0.0
        ),
    }


async def evaluate_document(document_id: UUID) -> dict[str, Any]:
    async with get_session_factory()() as session:
        document = await session.get(Document, document_id)
        extraction = await session.scalar(
            select(PaperExtraction).where(
                PaperExtraction.document_id == document_id,
                PaperExtraction.status == "ready",
            )
        )
        if document is None:
            raise ValueError(f"Document {document_id} does not exist.")
        if extraction is None or extraction.fields is None:
            raise ValueError(f"Document {document_id} has no completed extraction.")
        return {
            "paper": document.filename,
            "model": extraction.model,
            **build_report(
                json.loads(GOLD_FILE.read_text(encoding="utf-8"))["fields"],
                extraction.fields,
                extraction.dropped_count,
            ),
        }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Evaluate one paper extraction against the hand-written gold."
    )
    parser.add_argument("--document-id", required=True, type=UUID)
    args = parser.parse_args()
    report = asyncio.run(evaluate_document(args.document_id))
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
