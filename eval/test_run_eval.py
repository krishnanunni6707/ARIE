from types import SimpleNamespace
from uuid import uuid4

from run_eval import (
    citation_metrics,
    contains_evidence,
    refusal_metrics,
    retrieval_metrics,
)
from summarize_manual import summarize


def test_retrieval_metrics_use_evidence_not_chunk_ids() -> None:
    chunks = [
        SimpleNamespace(id=uuid4(), text="irrelevant material"),
        SimpleNamespace(id=uuid4(), text="The result was 94.3 percent accurate."),
    ]

    metrics = retrieval_metrics(chunks, "The result was 94.3 percent accurate.")

    assert metrics == {"hit_at_1": 0, "hit_at_5": 1, "mrr": 0.5}


def test_evidence_matching_normalizes_case_punctuation_spacing_and_whitespace() -> None:
    assert contains_evidence(
        "FieldLeaf - 6 contained 8, 400 images.",
        "FieldLeaf-6 contained 8,400 images.",
    )


def test_refusal_and_citation_metrics() -> None:
    assert refusal_metrics(answerable=False, insufficient_evidence=True) == {
        "correct_refusal": 1,
        "false_refusal": 0,
    }
    citation = SimpleNamespace(number=1, text="The dataset had 8, 400 images.")

    metrics = citation_metrics(
        "The dataset had 8,400 images [1] and [9].",
        [citation],
        "The dataset had 8,400 images.",
    )

    assert metrics == {
        "valid_number_rate": 0.5,
        "cited_chunk_contains_evidence": True,
    }


def test_manual_summary_uses_filled_values_and_ignores_blanks(tmp_path) -> None:
    details = tmp_path / "details.csv"
    details.write_text(
        "mode,manual_correct\n"
        "dense,true\n"
        "dense,false\n"
        "hybrid,yes\n"
        "hybrid,\n",
        encoding="utf-8",
    )

    assert summarize(details) == {"dense": (1, 2), "hybrid": (1, 1)}
