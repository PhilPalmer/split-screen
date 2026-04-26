# Architecture

A high-level overview of the split-order detection pipeline. Specific
parameter surfaces and method implementations are kept in the private repo
(see [README](README.md) for context). What follows is the public-safe
design.

## Problem framing

**Input:** the complete set of oligonucleotides ("oligos") for a single
synthesis order, plus a curated database of Sequences of Concern (SOCs).

**Output:** a per-SOC score and binary decision indicating whether the pool
can reconstruct that SOC. A pool counts as `FLAGGED` when at least one
SOC's score crosses the decision threshold.

**Out of scope:** cross-vendor correlation. We assume the order has already
been gathered into a single pool; this is a per-pool detection problem, not
a vendor-coordination problem.

## Four loosely-coupled sections

The codebase is organised as four sections with narrow, written contracts
between them. Each section can be developed and replaced independently of
the others.

```
data/        # synthetic split-order pool generator (private)
methods/     # detection methods — one per implementation (private; _base.py public)
evals/       # aggregation pipeline — joins results to ground truth (public)
demo/        # interactive walkthrough (private)
```

### 1. `data/` — pool generator

A parametric script generates batches of synthetic synthesis orders.

- A **pool** is one synthesis order — a FASTA of oligo sequences.
- A **batch** is a set of pools generated together with the same parameters
  — typically tens to hundreds of pools per batch so that downstream
  precision/recall numbers are statistically meaningful.
- Ground truth (which SOCs are in each pool, scenario parameters) lives
  in a per-batch `manifest.csv` alongside the pools. Result files never
  carry ground truth; it's joined in at eval time.

The generator's specific parameter surface (scenario dimensions, attack
mechanics) is **not documented publicly** to limit dual-use exposure.

### 2. `methods/` — detection methods

Each detection method is a CLI-runnable Python module that operates on a
batch folder. It iterates every `pool_*.fasta` in the input directory and
writes one standardised JSON result file per pool to an output directory.

A method only implements one function:

```python
def run_pool(records, socs, **method_params) -> dict[str, float]:
    """Return a per-SOC score dict; every SOC in `socs` should appear."""
```

Everything else — argument parsing, FASTA reading, optional blue-team
screening subsample, runtime / memory measurement, JSON writing — is
provided by [`methods/_base.py`](methods/_base.py). Every method emits the
same JSON shape (see [docs/result-schema.md](docs/result-schema.md)) so
downstream eval is method-agnostic.

The specific methods implemented (k-mer / sketch / alignment / embedding
families) are **kept in the private repo**. The interface contract lives
here.

### 3. `evals/` — aggregation pipeline

Eval scripts only read from `results/` plus per-batch `manifest.csv` files;
they never re-run methods. This separation lets visualisations be edited
freely without touching the methods.

[`evals/aggregate.py`](evals/aggregate.py) walks
`results/<batch>/<method_run>/pool_*.json`, joins each on the batch's
manifest, and emits two CSVs:

- `per_pool.csv` — one row per pool×SOC, the rich raw input.
- `summary.csv` — one row per (method × batch), with TP/FP/TN/FN at the
  run-time threshold, precision/recall/F1, AUPRC over raw scores, mean
  runtime, peak memory.

Column documentation: [docs/eval-csv-schema.md](docs/eval-csv-schema.md).

### 4. `demo/` — interactive walkthrough

The demo (private) is a Next.js application that lets a non-specialist
audience step through the threat model interactively. It's not part of the
research pipeline — it consumes the same CSVs `evals/aggregate.py`
produces. The demo lives in the private repo because it visualises specific
attack mechanics in a way that wouldn't be appropriate to publish.

## Why the four-section split

Three benefits drive the layout:

1. **Adding a method requires no changes to data, evals, or demo** — only a
   new file in `methods/` that satisfies the contract.
2. **Re-plotting requires no method runs** — the eval layer reads CSVs only.
3. **Swapping the data generator** (e.g. to use real synthesis-order traces
   under NDA) leaves methods and evals unchanged, because the only contract
   between them is `pool_*.fasta` + `manifest.csv` files on disk.

## Reading further

- [docs/result-schema.md](docs/result-schema.md) — the JSON contract every
  method emits.
- [docs/eval-csv-schema.md](docs/eval-csv-schema.md) — column-level
  documentation for the two aggregated CSVs.
- [CONTRIBUTING.md](CONTRIBUTING.md) — how to request access, how to
  add a new method conceptually.
