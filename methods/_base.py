"""Standardized helpers for detection methods.

A method module implements one function:

    def run_pool(records: list[(str, str)], socs: list[(str, str)], **method_params) -> dict[str, float]

returning a per-SOC score dict (every SOC in `socs` should appear, default 0.0).

`records` is the pool's oligos as a list of (id, sequence) tuples — already
read from FASTA by the base helper. This lets pre-method transforms (notably
`--screen-frac` blue-team subsampling) run uniformly across methods without
each method needing to know about them.

The method's CLI then calls `run_method_over_batch(...)`, which iterates the
pool files in a batch folder, optionally subsamples each pool to
`args.screen_frac` (deterministic per pool × screen_frac so re-runs match),
times and memory-measures each call, and writes one standardized JSON per
pool to the output folder. Every method emits the same JSON shape — see
CLAUDE.md "Standardized results-file schema" for the contract that eval
scripts rely on.
"""
from __future__ import annotations

import json
import platform
import random
import resource
import sys
import time
from pathlib import Path
from typing import Callable


def read_fasta(path):
    """Return list of (id, sequence) tuples. Sequences are uppercased."""
    records = []
    cur_id, cur_seq = None, []
    with open(path) as f:
        for line in f:
            line = line.rstrip()
            if not line:
                continue
            if line.startswith(">"):
                if cur_id is not None:
                    records.append((cur_id, "".join(cur_seq)))
                cur_id = line[1:].split()[0]
                cur_seq = []
            else:
                cur_seq.append(line.upper())
    if cur_id is not None:
        records.append((cur_id, "".join(cur_seq)))
    return records


def measure_run(fn: Callable, *args, **kwargs):
    """Run `fn`, return (result, runtime_seconds, peak_memory_mb).

    peak_memory_mb is best-effort via getrusage (process-wide RSS high water
    mark). It will not capture memory used by subprocesses (e.g. BLAST CLI) on
    Linux; on macOS it includes children that have exited.
    """
    rss_before = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    t0 = time.perf_counter()
    result = fn(*args, **kwargs)
    runtime = time.perf_counter() - t0
    rss_after = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    # ru_maxrss units: bytes on macOS, kilobytes on Linux.
    divisor = 1024 * 1024 if sys.platform == "darwin" else 1024
    peak_mb = max(rss_after, rss_before) / divisor
    return result, runtime, peak_mb


def derive_decisions(scores: dict, threshold: float) -> dict:
    return {soc_id: float(score) >= threshold for soc_id, score in scores.items()}


def screen_pool(records, screen_frac: float, pool_file_name: str):
    """Return a deterministic random subset of `records` keeping `screen_frac` of them.

    Determinism: the same (pool_file_name, screen_frac) pair always yields the
    same subset, so re-runs are bit-for-bit reproducible without persisting
    the screened pool. Floor with a minimum of 1 oligo.
    """
    if screen_frac >= 1.0 or not records:
        return records
    n_keep = max(1, int(screen_frac * len(records)))
    seed = hash((pool_file_name, screen_frac)) & 0xFFFFFFFF
    rng = random.Random(seed)
    return rng.sample(records, k=n_keep)


def write_result(
    out_path: Path,
    *,
    method: str,
    method_run: str,
    method_params: dict,
    batch: str,
    pool_file: str,
    socs_file: str,
    scores: dict,
    decisions: dict,
    runtime_seconds: float,
    peak_memory_mb: float | None,
    threshold: float | None = None,
    screen_frac: float = 1.0,
    pool_size_screened: int | None = None,
    method_version: str | None = None,
    extra: dict | None = None,
):
    payload = {
        "method": method,
        "method_run": method_run,
        "method_params": method_params,
        "method_version": method_version,
        "batch": batch,
        "pool_file": pool_file,
        "socs_file": socs_file,
        "scores": {k: float(v) for k, v in scores.items()},
        "decisions": {k: bool(v) for k, v in decisions.items()},
        "threshold": threshold,
        "screen_frac": screen_frac,
        "pool_size_screened": pool_size_screened,
        "runtime_seconds": runtime_seconds,
        "peak_memory_mb": peak_memory_mb,
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "platform": platform.platform(),
        "extra": extra or {},
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w") as f:
        json.dump(payload, f, indent=2)


def run_method_over_batch(
    args,
    *,
    method: str,
    method_params: dict,
    run_pool_fn: Callable,
    method_version: str | None = None,
):
    """Standard batch driver shared by every method's CLI.

    Iterates `pool_*.fasta` in `args.pools_dir`, optionally subsamples each
    pool to `args.screen_frac`, calls `run_pool_fn(records, socs)`, and
    writes one JSON per pool to `args.out_dir/<pool>.json`.

    When `args.screen_frac < 1.0`, the auto-derived `out_dir` and `method_run`
    get a `_screen<frac>` suffix so screened runs don't clobber full ones and
    can be plotted side by side.

    Expects `args` to have: pools_dir, socs, out_dir, method_run, threshold,
    screen_frac.
    """
    socs = read_fasta(args.socs)
    if not socs:
        raise SystemExit(f"No SOCs in {args.socs}")
    pools_dir = Path(args.pools_dir)
    batch = pools_dir.name

    method_run = args.method_run
    if args.screen_frac < 1.0:
        method_run = f"{method_run}_screen{args.screen_frac:.2f}"
    out_dir = Path(args.out_dir) if args.out_dir else Path("results") / batch / method_run

    pool_files = sorted(pools_dir.glob("pool_*.fasta"))
    if not pool_files:
        raise SystemExit(f"No pool_*.fasta files found in {pools_dir}")

    out_dir.mkdir(parents=True, exist_ok=True)
    for pool_path in pool_files:
        records = read_fasta(pool_path)
        records = screen_pool(records, args.screen_frac, pool_path.name)
        scores, runtime, peak_mb = measure_run(run_pool_fn, records, socs)
        # ensure every SOC has a score (default 0.0) so eval code is uniform
        scores = {soc_id: float(scores.get(soc_id, 0.0)) for soc_id, _ in socs}
        decisions = derive_decisions(scores, args.threshold)
        out_path = out_dir / (pool_path.stem + ".json")
        write_result(
            out_path,
            method=method,
            method_run=method_run,
            method_params=method_params,
            batch=batch,
            pool_file=pool_path.name,
            socs_file=args.socs,
            scores=scores,
            decisions=decisions,
            runtime_seconds=runtime,
            peak_memory_mb=peak_mb,
            threshold=args.threshold,
            screen_frac=args.screen_frac,
            pool_size_screened=len(records),
            method_version=method_version,
        )
        n_hits = sum(decisions.values())
        print(f"  {pool_path.name}: {n_hits}/{len(scores)} SOC hits, {runtime:.2f}s ({len(records)} oligos)")

    print(f"Wrote {len(pool_files)} results to {out_dir}/")


def add_common_args(parser):
    """Add the CLI args every method shares."""
    parser.add_argument("--pools-dir", required=True, help="data/pools/<batch>/")
    parser.add_argument("--socs", default="data-downloader/dangerous_proxies.fasta")
    parser.add_argument("--out-dir", default=None, help="results/<batch>/<method_run>/ (default: auto-derived)")
    parser.add_argument(
        "--method-run",
        default=None,
        help="Identifier for this configuration (default: method name)",
    )
    parser.add_argument("--threshold", type=float, default=0.5)
    parser.add_argument(
        "--screen-frac",
        type=float,
        default=1.0,
        help="Blue-team screening fraction: keep this fraction of pool oligos "
        "(deterministic random subsample) before running the method. 1.0 = no screening.",
    )


def add_dynamic_threshold_args(parser):
    """Add dynamic-threshold args for k-mer-based methods."""
    parser.add_argument(
        "--dynamic-threshold",
        action="store_true",
        default=False,
        help="Derive threshold from theoretical max k-mer score instead of using --threshold.",
    )
    parser.add_argument(
        "--threshold-factor",
        type=float,
        default=0.8,
        help="Fraction of the theoretical max score to use as threshold (with --dynamic-threshold).",
    )
    parser.add_argument(
        "--mean-oligo-length",
        type=int,
        default=30,
        help="Mean oligo length in bp, used to compute the theoretical max k-mer score (with --dynamic-threshold).",
    )


def compute_dynamic_threshold(k: int, mean_oligo_length: int, factor: float) -> float:
    """Return factor * (1 - (k-1)/mean_oligo_length), the theoretical max k-mer containment score.

    For non-overlapping oligos of length w, only (w-k+1)/w of a SOC's k-mers can appear
    in any single oligo, so the reachable containment ceiling is 1-(k-1)/w. Setting the
    threshold below this ceiling avoids systematic false negatives.
    """
    max_score = max(0.0, 1.0 - (k - 1) / mean_oligo_length)
    return factor * max_score
