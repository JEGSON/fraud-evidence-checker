# Section 4 Evaluation Evidence

## Data and run

Model `ulb-logreg-v1-99c46d36f1a1` was trained locally on 10 December 2026 using seed 7333. The [data audit](data-audit.json) identifies the Kaggle version 3 CSV by SHA-256. There were 284,807 source transactions including 492 frauds, with no missing or non-finite values. There were 1,081 exact duplicate rows beyond the first copy. Grouping by the 29 predictor values, regardless of `Time`, removed 9,144 repeated rows including 19 positives and found zero conflicting label groups. Removing repeated vectors assesses first occurrences and may change the workload relative to raw transaction arrivals.

| Chronological split | Records | Fraud | Non-fraud | Timestamp range in elapsed seconds |
| --- | ---: | ---: | ---: | --- |
| Training | 165,396 | 342 | 165,054 | 0–120,293 |
| Validation | 55,132 | 57 | 55,075 | 120,294–144,950 |
| Test | 55,135 | 74 | 55,061 | 144,951–172,792 |

Source transaction timestamps were kept together. The data has no cardholder identifiers, so repeat cardholders cannot be excluded across splits. The publisher does not describe the underlying PCA fields or when PCA was fitted. Training-only standardisation controls leakage in this implementation, while any upstream use of later transactions or post-decision fields remains unknown. [Dataset and reproduction notes](../../README.md#reproduce-the-scoring-experiment-section-4)

The direct CSV mirror timed out in this run. The compressed original Kaggle release downloaded successfully and passed ZIP integrity checks. SciPy 1.15.3 failed to import on macOS 27.0.1 with a `__DATA/__thread_bss` loader error before training. SciPy 1.17.1 imported and is pinned in the reproduced environment. [SciPy issue](https://github.com/scipy/scipy/issues/25635) · [Actual package versions](environment.json)

The successful training emitted warnings with each of these messages in matrix multiplication:

```text
RuntimeWarning: divide by zero encountered in matmul
RuntimeWarning: overflow encountered in matmul
RuntimeWarning: invalid value encountered in matmul
```

An independent synthetic matrix check reproduced all three warnings while its finite product matched a separate `einsum` calculation to within a relative and absolute tolerance of 10⁻¹². The fitted parameters and all 55,136 saved precision–recall points were finite, and recomputing average precision from those points gave 0.689032311269. The local scorer also reproduced the saved held-out example to floating-point tolerance. These checks used saved outputs and synthetic arithmetic, without refitting or selecting a new threshold. [NumPy issue](https://github.com/numpy/numpy/issues/28687) · [Training stdout](train-output.txt)

## Validation and held-out evaluation

Validation F1 was 0.6891 at the chosen score threshold of 0.1448552403525558. The model sent 62 validation transactions to priority, including 41 of the 57 frauds. The rule was applied to the final test window with the fitted model and threshold fixed.

| Test approach | True negatives | False positives | False negatives | True positives | Precision | Recall | F1 | Average precision |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Constant training prior, all ordinary | 55,061 | 0 | 74 | 0 | 0.0000 | 0.0000 | 0.0000 | 0.001342 |
| Logistic regression | 55,043 | 18 | 23 | 51 | 0.7391 | 0.6892 | 0.7133 | 0.689032 |

The constant baseline's precision is shown as zero by convention because it assigned no priority cases. Its average precision equals the test fraud prevalence of 74 / 55,135 (0.1342%). The fitted model prioritised 69 transactions (51 frauds and 18 non-frauds). Ordinary review retained 55,066 (55,043 non-frauds and 23 frauds). The model substantially improved ranking on this benchmark window, while the 23 missed positives show why ordinary review must remain available. [Exact metrics](metrics.json) · [Precision–recall figure](precision-recall.png) · [Plotting code](../plot_results.py)

## Error rates by transaction amount

The training median of 23.19 source amount units fixes the boundary before test comparison.

| Amount band | Test rows | Fraud | Non-fraud | False positives among non-frauds | Missed frauds |
| --- | ---: | ---: | ---: | ---: | ---: |
| At or below 23.19 | 29,324 | 48 | 29,276 | 16 / 29,276 (0.0547%) | 14 / 48 (29.2%) |
| Above 23.19 | 25,811 | 26 | 25,785 | 2 / 25,785 (0.0078%) | 9 / 26 (34.6%) |

The lower-amount band had a higher observed false-positive rate. The upper band had a higher observed miss rate, based on just 26 frauds. These are descriptive rates with few errors. They cannot establish a stable amount effect, group fairness or causation. The dataset lacks protected and customer attributes to assess differences by age, sex, ethnicity, disability or intersections. Two days from 2013 cannot establish resilience to changing fraud patterns, case mix, delayed outcomes or shifts in prevalence. For a Lloyds trial, evaluate later labelled bank case cohorts, compare review burden and miss rates across approved groups, and report sample sizes and uncertainty.

## Local scoring and proposed Azure integration

The scorer requires the 28 numeric principal components and `Amount`. On the preselected middle test row, it returned score 0.00040006094646670453 with model `ulb-logreg-v1-99c46d36f1a1` and recommended ordinary review. This is an uncalibrated model score. With a missing input or missing model, the CLI returned ordinary review with a null score and a reason. Over 1,000 warmed calls on the same input, in-process scoring took a local median of 0.003875 ms and p95 of 0.003959 ms. This excludes file and JSON handling, network, feature retrieval and cold starts. [Actual terminal output](score-output.txt)

The proposed Section 2 worker takes an eligible case with a reference and version, and retrieves a permitted snapshot of scoring-time predictors under a least-privilege identity. A versioned scorer in Azure Container Apps would have internal ingress. A scoped caller would persist the versioned recommendation for the specialist workspace, preserving the ordinary review entry when retrieval is incomplete or scoring fails. Use the case/evidence version with the model version for idempotent results and reject stale recommendations. Azure is a design only. The Section 3 fields (case ID, amount in pounds, transaction channel and review status) contain no equivalents for the 28 components. A supported bank feature contract and independently trained, validated model are prerequisites. [Editable workflow](section4-scoring-workflow.drawio) · [Workflow PNG](section4-scoring-workflow.png) · [Azure ingress](https://learn.microsoft.com/en-us/azure/container-apps/ingress-overview) · [Azure managed identities](https://learn.microsoft.com/en-us/azure/container-apps/managed-identity)

Only the validated predictors go to the scorer. Case references stay with the authorised worker and restricted result store. The score and recommendation are visible only to assigned specialists and services with explicit case access. Operational logs should record a correlation token, model version, elapsed time and status. Exclude raw feature values, card or account identifiers, case text and individual scores from general logs, and apply access controls and retention to any separately audited result. A cloud load test should measure queue age, end-to-end p50/p95/p99 latency including authentication and feature reads, concurrency, backlog recovery, cold starts, timeout and fallback rates, and sustained throughput under representative bursts. The lab does not establish cloud performance or deployment readiness.
