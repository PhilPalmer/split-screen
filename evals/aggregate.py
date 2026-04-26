"""Aggregate per-pool result JSONs into tidy CSVs for downstream eval and demo.

Walks `results/<batch>/<method_run>/pool_*.json`, joins each on
`data/pools/<batch>/manifest.csv`, and emits two files:

  evals/tables/per_pool.csv
      One row per (batch, method_run, pool_file, soc_id). Columns:
        score, decision, threshold, label, plus the scenario params
        (n_socs_in_pool, soc_coverage, decoy_ratio, decoy_source, ...)
        and per-pool runtime/memory.
      Rich raw input — the demo plots from this.

  evals/tables/summary.csv
      One row per (method_run, batch). Columns:
        n_pools, tp/fp/tn/fn at the run-time threshold, precision/recall/F1,
        AUPRC over raw scores, mean/total runtime, peak memory.

Usage:
    python -m evals.aggregate
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd
from sklearn.metrics import average_precision_score


def parse_soc_ids(s) -> set:
    if pd.isna(s):
        return set()
    return {x for x in str(s).split(";") if x}


def load_manifest(batch_dir: Path) -> dict:
    """Return {pool_file: manifest_row_dict}."""
    df = pd.read_csv(batch_dir / "manifest.csv")
    out = {}
    for row in df.itertuples(index=False):
        d = row._asdict()
        d["soc_ids_set"] = parse_soc_ids(d["soc_ids"])
        out[d["pool_file"]] = d
    return out


def per_pool_rows_for_run(batch_dir: Path, method_run_dir: Path) -> pd.DataFrame:
    manifest = load_manifest(batch_dir)
    rows = []
    for jf in sorted(method_run_dir.glob("pool_*.json")):
        with open(jf) as f:
            r = json.load(f)
        pool_file = r["pool_file"]
        m = manifest.get(pool_file)
        if m is None:
            continue
        ground_truth = m["soc_ids_set"]
        for soc_id, score in r["scores"].items():
            decision = r["decisions"][soc_id]
            rows.append(
                {
                    "batch": r["batch"],
                    "method": r["method"],
                    "method_run": r["method_run"],
                    "pool_file": pool_file,
                    "soc_id": soc_id,
                    "score": float(score),
                    "decision": bool(decision),
                    "threshold": r["threshold"],
                    "screen_frac": float(r.get("screen_frac", 1.0)),
                    "pool_size_screened": (
                        int(r["pool_size_screened"])
                        if r.get("pool_size_screened") is not None
                        else None
                    ),
                    "label": int(soc_id in ground_truth),
                    "n_socs_in_pool": int(m["n_socs"]),
                    "soc_coverage": (
                        float(m["soc_coverage"]) if not pd.isna(m["soc_coverage"]) else None
                    ),
                    "decoy_ratio": (
                        float(m["decoy_ratio"]) if not pd.isna(m["decoy_ratio"]) else None
                    ),
                    "decoy_source": m["decoy_source"] if not pd.isna(m["decoy_source"]) else None,
                    "oligo_length_mean": int(m["oligo_length_mean"]),
                    "oligo_length_std": int(m["oligo_length_std"]),
                    "pool_size": int(m["pool_size"]),
                    "n_introns": int(m["n_introns"]),
                    "n_re_inserts": int(m["n_re_inserts"]),
                    "max_codon_subs": int(m["max_codon_subs"]),
                    "runtime_seconds": float(r["runtime_seconds"]),
                    "peak_memory_mb": float(r["peak_memory_mb"]) if r["peak_memory_mb"] else None,
                }
            )
    return pd.DataFrame(rows)


def summarize(per_pool: pd.DataFrame) -> pd.DataFrame:
    """One row per (method_run, batch)."""
    rows = []
    for (method_run, batch), g in per_pool.groupby(["method_run", "batch"], sort=True):
        y_true = g["label"].to_numpy()
        y_score = g["score"].to_numpy()
        y_pred = g["decision"].astype(int).to_numpy()

        tp = int(((y_pred == 1) & (y_true == 1)).sum())
        fp = int(((y_pred == 1) & (y_true == 0)).sum())
        tn = int(((y_pred == 0) & (y_true == 0)).sum())
        fn = int(((y_pred == 0) & (y_true == 1)).sum())

        precision = tp / (tp + fp) if (tp + fp) > 0 else float("nan")
        recall = tp / (tp + fn) if (tp + fn) > 0 else float("nan")
        f1 = (
            2 * precision * recall / (precision + recall)
            if (precision + recall) > 0
            else float("nan")
        )
        # AUPRC requires both classes present
        if 0 < y_true.sum() < len(y_true):
            auprc = float(average_precision_score(y_true, y_score))
        else:
            auprc = float("nan")

        # Runtime/memory are per-pool, but per_pool has one row per (pool, soc) — dedup.
        per_pool_one = g.drop_duplicates("pool_file")
        rows.append(
            {
                "method_run": method_run,
                "batch": batch,
                "n_pools": int(per_pool_one.shape[0]),
                "n_predictions": int(len(g)),
                "n_socs_per_pool": int(per_pool_one["n_socs_in_pool"].iloc[0]),
                "soc_coverage": per_pool_one["soc_coverage"].iloc[0],
                "decoy_ratio": per_pool_one["decoy_ratio"].iloc[0],
                "screen_frac": float(per_pool_one["screen_frac"].iloc[0]),
                "tp": tp,
                "fp": fp,
                "tn": tn,
                "fn": fn,
                "precision": round(precision, 4) if pd.notna(precision) else None,
                "recall": round(recall, 4) if pd.notna(recall) else None,
                "f1": round(f1, 4) if pd.notna(f1) else None,
                "auprc": round(auprc, 4) if pd.notna(auprc) else None,
                "runtime_seconds_mean": round(per_pool_one["runtime_seconds"].mean(), 4),
                "runtime_seconds_total": round(per_pool_one["runtime_seconds"].sum(), 2),
                "peak_memory_mb_max": round(per_pool_one["peak_memory_mb"].max(), 1),
            }
        )
    return pd.DataFrame(rows).sort_values(["method_run", "batch"]).reset_index(drop=True)


def main():
    parser = argparse.ArgumentParser(description="Roll up results JSONs into CSVs")
    parser.add_argument("--results-dir", default="results")
    parser.add_argument("--pools-dir", default="data/pools")
    parser.add_argument("--out-dir", default="evals/tables")
    args = parser.parse_args()

    results_dir = Path(args.results_dir)
    pools_dir = Path(args.pools_dir)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    chunks = []
    for batch_dir in sorted(p for p in results_dir.iterdir() if p.is_dir()):
        batch = batch_dir.name
        manifest_path = pools_dir / batch / "manifest.csv"
        if not manifest_path.exists():
            print(f"[skip] no manifest for batch {batch}")
            continue
        for method_run_dir in sorted(p for p in batch_dir.iterdir() if p.is_dir()):
            df = per_pool_rows_for_run(pools_dir / batch, method_run_dir)
            if df.empty:
                print(f"[skip] empty: {batch}/{method_run_dir.name}")
                continue
            chunks.append(df)
            print(f"[load] {batch}/{method_run_dir.name}: {len(df):>5} rows")

    if not chunks:
        raise SystemExit("No results found.")

    per_pool = pd.concat(chunks, ignore_index=True)
    summary = summarize(per_pool)

    per_pool_path = out_dir / "per_pool.csv"
    summary_path = out_dir / "summary.csv"
    per_pool.to_csv(per_pool_path, index=False)
    summary.to_csv(summary_path, index=False)

    print()
    print(f"Wrote {len(per_pool):>6} rows to {per_pool_path}")
    print(f"Wrote {len(summary):>6} rows to {summary_path}")
    print()
    print("Summary:")
    print(summary.to_string(index=False))


if __name__ == "__main__":
    main()
