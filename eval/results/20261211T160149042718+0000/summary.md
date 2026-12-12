# ARIE Evaluation Summary

- Project: Test1 (`acaaf682-e5a8-492f-b010-23689e4c7b93`)
- Questions: 16; modes: dense, hybrid, hybrid_rerank
- Run type: retrieval and answers
- Evidence quotes verified as exact source substrings: 14
- Evidence annotations remain marked `needs_review` in the dataset.
- Retrieval relevance matches evidence text against retrieved chunk text after case, punctuation-spacing, and whitespace normalization; chunk IDs are not used to determine relevance.
- A refusal is counted from the answer service's `insufficient_evidence` flag.
- P95 latency uses nearest-rank percentile. Retrieval relevance denominators exclude questions without evidence.

> The indexed source labels itself synthetic and says “Do not cite.” These are pipeline evaluation results, not scientific findings.

## Retrieval, refusal, and citation metrics

| Group | Mode | Questions | Retrieval N | Hit@1 | Hit@5 | MRR | Correct refusals | False refusals | Valid citation number rate | Cited chunk contains evidence |
|---|---|---|---|---|---|---|---|---|---|---|
| all | dense | 16 | 14 | 71.4% | 71.4% | 0.756 | 2 | 2 | 75.0% | 78.6% |
| all | hybrid | 16 | 14 | 64.3% | 92.9% | 0.765 | 2 | 2 | 75.0% | 78.6% |
| all | hybrid_rerank | 16 | 14 | 92.9% | 92.9% | 0.929 | 2 | 2 | 75.0% | 78.6% |
| exact | dense | 2 | 2 | 50.0% | 50.0% | 0.583 | 0 | 0 | 100.0% | 100.0% |
| exact | hybrid | 2 | 2 | 50.0% | 100.0% | 0.625 | 0 | 0 | 100.0% | 100.0% |
| exact | hybrid_rerank | 2 | 2 | 100.0% | 100.0% | 1.000 | 0 | 0 | 100.0% | 100.0% |
| explanation | dense | 4 | 4 | 75.0% | 75.0% | 0.792 | 0 | 1 | 75.0% | 75.0% |
| explanation | hybrid | 4 | 4 | 50.0% | 100.0% | 0.750 | 0 | 1 | 75.0% | 75.0% |
| explanation | hybrid_rerank | 4 | 4 | 100.0% | 100.0% | 1.000 | 0 | 1 | 75.0% | 75.0% |
| fact | dense | 4 | 4 | 75.0% | 75.0% | 0.786 | 0 | 0 | 100.0% | 100.0% |
| fact | hybrid | 4 | 4 | 75.0% | 100.0% | 0.833 | 0 | 0 | 100.0% | 100.0% |
| fact | hybrid_rerank | 4 | 4 | 100.0% | 100.0% | 1.000 | 0 | 0 | 100.0% | 100.0% |
| table | dense | 2 | 2 | 100.0% | 100.0% | 1.000 | 0 | 0 | 100.0% | 100.0% |
| table | hybrid | 2 | 2 | 100.0% | 100.0% | 1.000 | 0 | 0 | 100.0% | 100.0% |
| table | hybrid_rerank | 2 | 2 | 100.0% | 100.0% | 1.000 | 0 | 0 | 100.0% | 100.0% |
| trap | dense | 1 | 1 | 100.0% | 100.0% | 1.000 | 0 | 1 | 0.0% | 0.0% |
| trap | hybrid | 1 | 1 | 100.0% | 100.0% | 1.000 | 0 | 1 | 0.0% | 0.0% |
| trap | hybrid_rerank | 1 | 1 | 100.0% | 100.0% | 1.000 | 0 | 1 | 0.0% | 0.0% |
| unanswerable | dense | 3 | 1 | 0.0% | 0.0% | 0.111 | 2 | 0 | 33.3% | 0.0% |
| unanswerable | hybrid | 3 | 1 | 0.0% | 0.0% | 0.125 | 2 | 0 | 33.3% | 0.0% |
| unanswerable | hybrid_rerank | 3 | 1 | 0.0% | 0.0% | 0.000 | 2 | 0 | 33.3% | 0.0% |

## Latency by step

| Group | Mode | Step | N | Median ms | P95 ms |
|---|---|---|---|---|---|
| all | dense | retrieval | 16 | 51.67 | 157.49 |
| all | dense | rerank | 16 | 405.03 | 5074.84 |
| all | dense | generation | 16 | 2921.82 | 19757.63 |
| all | dense | total | 16 | 3423.22 | 26671.23 |
| all | hybrid | retrieval | 16 | 53.25 | 222.89 |
| all | hybrid | rerank | 16 | 397.55 | 432.72 |
| all | hybrid | generation | 16 | 3003.65 | 5013.39 |
| all | hybrid | total | 16 | 3568.98 | 5529.62 |
| all | hybrid_rerank | retrieval | 16 | 43.65 | 83.75 |
| all | hybrid_rerank | rerank | 16 | 425.43 | 560.05 |
| all | hybrid_rerank | generation | 16 | 2764.76 | 4063.74 |
| all | hybrid_rerank | total | 16 | 3319.14 | 4590.04 |
| exact | dense | retrieval | 2 | 64.33 | 79.22 |
| exact | dense | rerank | 2 | 397.43 | 420.35 |
| exact | dense | generation | 2 | 3362.22 | 3841.97 |
| exact | dense | total | 2 | 3869.11 | 4388.89 |
| exact | hybrid | retrieval | 2 | 52.64 | 57.05 |
| exact | hybrid | rerank | 2 | 387.30 | 409.75 |
| exact | hybrid | generation | 2 | 3281.23 | 3407.70 |
| exact | hybrid | total | 2 | 3764.47 | 3907.37 |
| exact | hybrid_rerank | retrieval | 2 | 43.65 | 44.51 |
| exact | hybrid_rerank | rerank | 2 | 409.48 | 424.27 |
| exact | hybrid_rerank | generation | 2 | 2764.76 | 2843.39 |
| exact | hybrid_rerank | total | 2 | 3264.71 | 3357.90 |
| explanation | dense | retrieval | 4 | 55.88 | 73.98 |
| explanation | dense | rerank | 4 | 403.00 | 428.55 |
| explanation | dense | generation | 4 | 2036.07 | 3095.44 |
| explanation | dense | total | 4 | 2529.11 | 3571.05 |
| explanation | hybrid | retrieval | 4 | 50.66 | 53.38 |
| explanation | hybrid | rerank | 4 | 399.31 | 410.55 |
| explanation | hybrid | generation | 4 | 1974.60 | 4696.74 |
| explanation | hybrid | total | 4 | 2460.01 | 5174.32 |
| explanation | hybrid_rerank | retrieval | 4 | 40.86 | 50.71 |
| explanation | hybrid_rerank | rerank | 4 | 424.93 | 483.55 |
| explanation | hybrid_rerank | generation | 4 | 1891.60 | 3258.27 |
| explanation | hybrid_rerank | total | 4 | 2394.18 | 3818.39 |
| fact | dense | retrieval | 4 | 60.23 | 157.49 |
| fact | dense | rerank | 4 | 416.47 | 5074.84 |
| fact | dense | generation | 4 | 3736.91 | 19757.63 |
| fact | dense | total | 4 | 4244.65 | 26671.23 |
| fact | hybrid | retrieval | 4 | 61.93 | 222.89 |
| fact | hybrid | rerank | 4 | 411.31 | 432.72 |
| fact | hybrid | generation | 4 | 3116.12 | 3899.35 |
| fact | hybrid | total | 4 | 3712.45 | 4427.33 |
| fact | hybrid_rerank | retrieval | 4 | 45.34 | 51.54 |
| fact | hybrid_rerank | rerank | 4 | 427.50 | 458.02 |
| fact | hybrid_rerank | generation | 4 | 3620.80 | 4063.74 |
| fact | hybrid_rerank | total | 4 | 4116.59 | 4590.04 |
| table | dense | retrieval | 2 | 57.67 | 62.59 |
| table | dense | rerank | 2 | 389.53 | 391.88 |
| table | dense | generation | 2 | 4582.11 | 5091.51 |
| table | dense | total | 2 | 5074.52 | 5585.30 |
| table | hybrid | retrieval | 2 | 54.91 | 56.60 |
| table | hybrid | rerank | 2 | 391.78 | 397.77 |
| table | hybrid | generation | 2 | 2880.52 | 3461.93 |
| table | hybrid | total | 2 | 3375.14 | 3965.58 |
| table | hybrid_rerank | retrieval | 2 | 41.20 | 41.87 |
| table | hybrid_rerank | rerank | 2 | 415.88 | 425.74 |
| table | hybrid_rerank | generation | 2 | 2719.65 | 3350.64 |
| table | hybrid_rerank | total | 2 | 3228.36 | 3848.28 |
| trap | dense | retrieval | 1 | 41.94 | 41.94 |
| trap | dense | rerank | 1 | 406.09 | 406.09 |
| trap | dense | generation | 1 | 0.00 | 0.00 |
| trap | dense | total | 1 | 448.05 | 448.05 |
| trap | hybrid | retrieval | 1 | 40.33 | 40.33 |
| trap | hybrid | rerank | 1 | 397.34 | 397.34 |
| trap | hybrid | generation | 1 | 0.00 | 0.00 |
| trap | hybrid | total | 1 | 437.69 | 437.69 |
| trap | hybrid_rerank | retrieval | 1 | 59.37 | 59.37 |
| trap | hybrid_rerank | rerank | 1 | 371.20 | 371.20 |
| trap | hybrid_rerank | generation | 1 | 0.00 | 0.00 |
| trap | hybrid_rerank | total | 1 | 430.58 | 430.58 |
| unanswerable | dense | retrieval | 3 | 47.27 | 50.59 |
| unanswerable | dense | rerank | 3 | 405.93 | 416.62 |
| unanswerable | dense | generation | 3 | 0.00 | 2961.17 |
| unanswerable | dense | total | 3 | 446.89 | 3474.39 |
| unanswerable | hybrid | retrieval | 3 | 43.59 | 57.95 |
| unanswerable | hybrid | rerank | 3 | 389.40 | 408.85 |
| unanswerable | hybrid | generation | 3 | 0.00 | 5013.39 |
| unanswerable | hybrid | total | 3 | 431.96 | 5529.62 |
| unanswerable | hybrid_rerank | retrieval | 3 | 68.81 | 83.75 |
| unanswerable | hybrid_rerank | rerank | 3 | 493.68 | 560.05 |
| unanswerable | hybrid_rerank | generation | 3 | 0.00 | 2574.58 |
| unanswerable | hybrid_rerank | total | 3 | 562.50 | 3280.37 |
