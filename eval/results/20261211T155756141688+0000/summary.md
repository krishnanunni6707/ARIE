# ARIE Evaluation Summary

- Project: Test1 (`acaaf682-e5a8-492f-b010-23689e4c7b93`)
- Questions: 16; modes: dense, hybrid, hybrid_rerank
- Run type: retrieval-only (--no-llm)
- Evidence quotes verified as exact source substrings: 14
- Evidence annotations remain marked `needs_review` in the dataset.
- Retrieval relevance matches evidence text against retrieved chunk text after case, punctuation-spacing, and whitespace normalization; chunk IDs are not used to determine relevance.
- A refusal is counted from the answer service's `insufficient_evidence` flag.
- P95 latency uses nearest-rank percentile. Retrieval relevance denominators exclude questions without evidence.

> The indexed source labels itself synthetic and says “Do not cite.” These are pipeline evaluation results, not scientific findings.

## Retrieval, refusal, and citation metrics

| Group | Mode | Questions | Retrieval N | Hit@1 | Hit@5 | MRR | Correct refusals | False refusals | Valid citation number rate | Cited chunk contains evidence |
|---|---|---|---|---|---|---|---|---|---|---|
| all | dense | 16 | 14 | 71.4% | 71.4% | 0.756 | n/a | n/a | n/a | n/a |
| all | hybrid | 16 | 14 | 64.3% | 92.9% | 0.765 | n/a | n/a | n/a | n/a |
| all | hybrid_rerank | 16 | 14 | 92.9% | 92.9% | 0.929 | n/a | n/a | n/a | n/a |
| exact | dense | 2 | 2 | 50.0% | 50.0% | 0.583 | n/a | n/a | n/a | n/a |
| exact | hybrid | 2 | 2 | 50.0% | 100.0% | 0.625 | n/a | n/a | n/a | n/a |
| exact | hybrid_rerank | 2 | 2 | 100.0% | 100.0% | 1.000 | n/a | n/a | n/a | n/a |
| explanation | dense | 4 | 4 | 75.0% | 75.0% | 0.792 | n/a | n/a | n/a | n/a |
| explanation | hybrid | 4 | 4 | 50.0% | 100.0% | 0.750 | n/a | n/a | n/a | n/a |
| explanation | hybrid_rerank | 4 | 4 | 100.0% | 100.0% | 1.000 | n/a | n/a | n/a | n/a |
| fact | dense | 4 | 4 | 75.0% | 75.0% | 0.786 | n/a | n/a | n/a | n/a |
| fact | hybrid | 4 | 4 | 75.0% | 100.0% | 0.833 | n/a | n/a | n/a | n/a |
| fact | hybrid_rerank | 4 | 4 | 100.0% | 100.0% | 1.000 | n/a | n/a | n/a | n/a |
| table | dense | 2 | 2 | 100.0% | 100.0% | 1.000 | n/a | n/a | n/a | n/a |
| table | hybrid | 2 | 2 | 100.0% | 100.0% | 1.000 | n/a | n/a | n/a | n/a |
| table | hybrid_rerank | 2 | 2 | 100.0% | 100.0% | 1.000 | n/a | n/a | n/a | n/a |
| trap | dense | 1 | 1 | 100.0% | 100.0% | 1.000 | n/a | n/a | n/a | n/a |
| trap | hybrid | 1 | 1 | 100.0% | 100.0% | 1.000 | n/a | n/a | n/a | n/a |
| trap | hybrid_rerank | 1 | 1 | 100.0% | 100.0% | 1.000 | n/a | n/a | n/a | n/a |
| unanswerable | dense | 3 | 1 | 0.0% | 0.0% | 0.111 | n/a | n/a | n/a | n/a |
| unanswerable | hybrid | 3 | 1 | 0.0% | 0.0% | 0.125 | n/a | n/a | n/a | n/a |
| unanswerable | hybrid_rerank | 3 | 1 | 0.0% | 0.0% | 0.000 | n/a | n/a | n/a | n/a |

## Latency by step

| Group | Mode | Step | N | Median ms | P95 ms |
|---|---|---|---|---|---|
| all | dense | retrieval | 16 | 57.88 | 16038.41 |
| all | dense | total | 16 | 57.88 | 16038.42 |
| all | hybrid | retrieval | 16 | 50.94 | 259.61 |
| all | hybrid | total | 16 | 50.94 | 259.61 |
| all | hybrid_rerank | retrieval | 16 | 43.39 | 69.23 |
| all | hybrid_rerank | rerank | 16 | 414.06 | 7086.01 |
| all | hybrid_rerank | total | 16 | 456.07 | 7127.91 |
| exact | dense | retrieval | 2 | 104.02 | 149.51 |
| exact | dense | total | 2 | 104.02 | 149.51 |
| exact | hybrid | retrieval | 2 | 47.00 | 50.22 |
| exact | hybrid | total | 2 | 47.00 | 50.22 |
| exact | hybrid_rerank | retrieval | 2 | 41.85 | 42.95 |
| exact | hybrid_rerank | rerank | 2 | 431.94 | 447.68 |
| exact | hybrid_rerank | total | 2 | 473.81 | 490.64 |
| explanation | dense | retrieval | 4 | 55.86 | 60.23 |
| explanation | dense | total | 4 | 55.86 | 60.23 |
| explanation | hybrid | retrieval | 4 | 53.35 | 58.48 |
| explanation | hybrid | total | 4 | 53.35 | 58.48 |
| explanation | hybrid_rerank | retrieval | 4 | 41.81 | 46.58 |
| explanation | hybrid_rerank | rerank | 4 | 393.04 | 415.46 |
| explanation | hybrid_rerank | total | 4 | 437.18 | 456.58 |
| fact | dense | retrieval | 4 | 83.72 | 16038.41 |
| fact | dense | total | 4 | 83.72 | 16038.42 |
| fact | hybrid | retrieval | 4 | 106.49 | 259.61 |
| fact | hybrid | total | 4 | 106.49 | 259.61 |
| fact | hybrid_rerank | retrieval | 4 | 43.95 | 69.23 |
| fact | hybrid_rerank | rerank | 4 | 411.24 | 7086.01 |
| fact | hybrid_rerank | total | 4 | 455.19 | 7127.91 |
| table | dense | retrieval | 2 | 52.78 | 56.64 |
| table | dense | total | 2 | 52.78 | 56.64 |
| table | hybrid | retrieval | 2 | 51.74 | 53.86 |
| table | hybrid | total | 2 | 51.74 | 53.86 |
| table | hybrid_rerank | retrieval | 2 | 44.00 | 44.57 |
| table | hybrid_rerank | rerank | 2 | 388.99 | 398.24 |
| table | hybrid_rerank | total | 2 | 433.00 | 442.81 |
| trap | dense | retrieval | 1 | 46.38 | 46.38 |
| trap | dense | total | 1 | 46.38 | 46.38 |
| trap | hybrid | retrieval | 1 | 105.92 | 105.92 |
| trap | hybrid | total | 1 | 105.92 | 105.92 |
| trap | hybrid_rerank | retrieval | 1 | 48.87 | 48.87 |
| trap | hybrid_rerank | rerank | 1 | 424.92 | 424.92 |
| trap | hybrid_rerank | total | 1 | 473.79 | 473.79 |
| unanswerable | dense | retrieval | 3 | 51.80 | 68.94 |
| unanswerable | dense | total | 3 | 51.80 | 68.94 |
| unanswerable | hybrid | retrieval | 3 | 46.48 | 46.51 |
| unanswerable | hybrid | total | 3 | 46.48 | 46.51 |
| unanswerable | hybrid_rerank | retrieval | 3 | 45.97 | 47.91 |
| unanswerable | hybrid_rerank | rerank | 3 | 438.82 | 450.68 |
| unanswerable | hybrid_rerank | total | 3 | 484.79 | 494.04 |
