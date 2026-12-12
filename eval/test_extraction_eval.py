from run_extraction_eval import build_report


def test_extraction_report_includes_exact_partial_and_drop_rates() -> None:
    report = build_report(
        {
            "objective": None,
            "datasets": ["FieldLeaf-6"],
            "results": [
                {
                    "model": "TriGate-Lite",
                    "dataset": "FieldLeaf-6",
                    "metric": "accuracy",
                    "value": "94.3",
                }
            ],
        },
        {
            "objective": None,
            "datasets": [{"value": "FieldLeaf-6", "quote": "", "chunk_id": "x"}],
            "results": [
                {
                    "model": {"value": "TriGate-Lite"},
                    "dataset": {"value": "FieldLeaf-6"},
                    "metric": {"value": "accuracy"},
                    "value": {"value": "94.2"},
                }
            ],
        },
        dropped_count=1,
    )

    assert report["fields"]["objective"]["exact_match"] is None
    assert report["fields"]["datasets"]["exact_match"] is True
    assert report["fields"]["results"]["exact_match"] is False
    assert report["fields"]["results"]["partial_match"] == 0.8333
    assert report["dropped_values"] == 1
    assert report["dropped_value_rate"] == 0.1667
