# Standardised result-file schema

Every detection method writes the same JSON shape — **one file per
(method run × oligo pool)**. Eval scripts depend only on this schema, which
keeps them method-agnostic. Changing the schema means rewriting every eval
plot, so it is treated as a stable contract.

## Example

```json
{
  "method":             "exact_kmer",
  "method_run":         "exact_kmer_k21",
  "method_params":      { "k": 21 },
  "method_version":     "0.1",
  "batch":              "full_n50",
  "pool_file":          "pool_0001.fasta",
  "socs_file":          "data-downloader/dangerous_proxies.fasta",
  "scores":             { "soc_1": 0.02, "soc_42": 0.91 },
  "decisions":          { "soc_1": false, "soc_42": true },
  "threshold":          0.5,
  "screen_frac":        1.0,
  "pool_size_screened": 382,
  "runtime_seconds":    12.4,
  "peak_memory_mb":     812.3,
  "timestamp":          "2026-04-25T15:30:00",
  "platform":           "macOS-14.6-arm64",
  "extra":              { }
}
```

## Field reference

| Field | Type | Purpose |
|---|---|---|
| `method` | string | Stable identifier for the method family (e.g. `exact_kmer`, `sourmash`). |
| `method_run` | string | Identifier for this *configuration* of the method. Two runs with different parameter values produce different `method_run` values so they coexist on disk and in plots without colliding. Convention: append parameter tokens like `_k21`, `_s1000`. |
| `method_params` | object | Every knob that affects the output. Two runs with different params should produce reproducible, distinguishable result files. |
| `method_version` | string \| null | Free-form version string for the method module. Useful when re-running an old configuration after a method's algorithm has been updated. |
| `batch` | string | The batch folder name this pool came from (e.g. `full_n50`). Used by eval to join against `data/pools/<batch>/manifest.csv`. |
| `pool_file` | string | The pool FASTA's filename (e.g. `pool_0001.fasta`). The join key against the batch manifest. |
| `socs_file` | string | Path to the SOC database FASTA the method was scored against. |
| `scores` | object | `{soc_id: float}` containing **every SOC in the database** — default `0.0` if no signal. Including every SOC keeps eval code uniform. |
| `decisions` | object | `{soc_id: bool}` derived from `scores` and `threshold` at run time. Eval scripts may **re-threshold from raw scores** without re-running the method. |
| `threshold` | float \| null | The decision threshold applied to produce `decisions`. Null when the method has no notion of a threshold. |
| `screen_frac` | float | Blue-team screening fraction. `1.0` means no screening (the method saw the entire pool). `<1.0` means a deterministic random subsample of the pool was scored. When `screen_frac < 1.0`, `method_run` and the on-disk output directory get a `_screen<frac>` suffix so screened runs don't collide with full runs. |
| `pool_size_screened` | int \| null | The actual number of oligos fed to the method. Equal to the full pool size when `screen_frac == 1.0`. |
| `runtime_seconds` | float | Wall-clock time for `run_pool()`, measured by `time.perf_counter()`. |
| `peak_memory_mb` | float \| null | Best-effort peak RSS during `run_pool()`, via `getrusage`. May be null if the platform doesn't support it. Does not capture memory used by spawned subprocesses on Linux. |
| `timestamp` | string | ISO-8601 timestamp of the run. |
| `platform` | string | `platform.platform()` output. |
| `extra` | object | Free-form bag for method-specific diagnostics (e.g. per-oligo hit counts) that downstream eval doesn't need to parse. |

## Field rules

- **Ground truth is not duplicated here.** The result file is purely "what
  the method said." Ground truth lives only in
  `data/pools/<batch>/manifest.csv` and is joined in by the eval layer.
- **Every SOC must appear in `scores`** (default `0.0`). This invariant
  is what makes eval code uniform across methods.
- `decisions` is a *cached* derivation; eval code is allowed to (and often
  does) re-threshold from raw `scores`.
- `extra` is opaque to eval. Use it for anything you want to keep but
  doesn't need first-class plotting.

## How `_base.py` enforces this

[`methods/_base.py`](../methods/_base.py) provides the
`measure_run`, `write_result`, and `run_method_over_batch` helpers that
implement this schema. New methods only need to define
`run_pool(records, socs, **params) -> {soc_id: score}` and inherit timing,
memory measurement, JSON writing, and the batch loop for free.
