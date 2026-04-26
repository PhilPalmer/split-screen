# Eval CSV schema

[`evals/aggregate.py`](../evals/aggregate.py) walks
`results/<batch>/<method_run>/pool_*.json`, joins each pool against the
batch's `manifest.csv` (the source of truth for ground truth), and emits two
tidy CSVs:

```
evals/tables/per_pool.csv     # rich raw input — eval and demo plot from this
evals/tables/summary.csv      # one row per (method × batch), already aggregated
```

## `per_pool.csv`

One row per **(batch, method_run, pool_file, soc_id)**. Joins each
prediction against its ground-truth label.

| Column | Type | Source | Notes |
|---|---|---|---|
| `batch` | string | result JSON | Batch folder name. |
| `method` | string | result JSON | Method family identifier. |
| `method_run` | string | result JSON | Configuration identifier (method + key params). |
| `pool_file` | string | result JSON | Pool FASTA filename within the batch. |
| `soc_id` | string | result JSON `scores` key | One row per SOC in the database. |
| `score` | float | result JSON `scores[soc_id]` | Raw method score. |
| `decision` | bool | result JSON `decisions[soc_id]` | Cached `score >= threshold`. Eval may re-threshold from `score` directly. |
| `threshold` | float | result JSON | Threshold used at run time. |
| `label` | int | manifest | `1` if `soc_id` is in the pool's ground-truth `soc_ids`, else `0`. |
| `n_socs_in_pool` | int | manifest | Number of SOCs the generator placed in this pool. |
| `soc_coverage` | float \| null | manifest | Fraction of each SOC's tiles included (1.0 = fully reconstructable). Null for benign pools. |
| `decoy_ratio` | float \| null | manifest | Fraction of pool that is decoy oligos. Null for benign pools. |
| `decoy_source` | string | manifest | Source of the decoys (e.g. `benign`). |
| `oligo_length` | int | manifest | Mean oligo length used for this batch. |
| `pool_size` | int | manifest | Number of oligos in the pool. |
| `runtime_seconds` | float | result JSON | Per-pool runtime; duplicated across the `soc_id` rows for that pool. |
| `peak_memory_mb` | float \| null | result JSON | Per-pool peak memory; duplicated across rows. |

## `summary.csv`

One row per **(method_run, batch)**, with TP/FP/TN/FN computed at the
run-time threshold and AUPRC computed over raw scores.

| Column | Type | Notes |
|---|---|---|
| `method_run` | string | Configuration identifier. |
| `batch` | string | Batch folder name. |
| `n_pools` | int | Distinct `pool_file` values in this (method_run × batch). |
| `n_predictions` | int | Total per-row predictions = `n_pools × n_socs_in_database`. |
| `n_socs_per_pool` | int | First pool's `n_socs_in_pool` (uniform within a batch). |
| `soc_coverage` | float \| null | First pool's coverage (uniform within a batch). |
| `decoy_ratio` | float \| null | First pool's decoy ratio (uniform within a batch). |
| `tp` | int | True positives at the run-time threshold. |
| `fp` | int | False positives. |
| `tn` | int | True negatives. |
| `fn` | int | False negatives. |
| `precision` | float \| null | `tp / (tp + fp)`; null when `tp + fp == 0`. |
| `recall` | float \| null | `tp / (tp + fn)`; null when `tp + fn == 0`. |
| `f1` | float \| null | Harmonic mean of precision and recall; null when both are null. |
| `auprc` | float \| null | Area under the precision-recall curve over raw `score`. Null when only one ground-truth class is present. |
| `runtime_seconds_mean` | float | Mean `runtime_seconds` across the batch's pools. |
| `runtime_seconds_total` | float | Sum across the batch's pools. |
| `peak_memory_mb_max` | float | Max `peak_memory_mb` across the batch's pools. |

## Joining the two CSVs

`per_pool.csv` is the canonical raw input. `summary.csv` is one
deterministic aggregation of it; downstream code that needs different
metric definitions or thresholds should aggregate `per_pool.csv` directly
rather than relying on the shipped `summary.csv`.
