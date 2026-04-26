# split-screen

Public scaffolding for a research project on **split-order detection** for DNA synthesis security.

## What this project is about

Synthesis providers screen each oligonucleotide they manufacture against
databases of hazardous sequences. An adversary can attempt to evade per-oligo
screening by **splitting** a hazardous gene into many short oligos and
ordering the pool — possibly mixed with decoys. Each oligo on its own looks
benign; assembled, the pool reconstructs a Sequence of Concern (SOC).

The project's goal is to detect this **at the pool level**: given the complete
oligo set for a single synthesis order plus a curated database of SOCs,
predict whether the pool can reconstruct any SOC.

## Why this repo is small

The full implementation — the data generator, the detection methods, the
interactive demo, and the eval scenarios — is **kept in a private repository
due to dual-use / infohazard concerns**. Publishing the obfuscation pipeline
or the specific evaluation scenarios in source form would lower the bar for
the very attacks the work is trying to detect.

This public companion repo is intentionally narrow: it documents the
**architecture** and **interface contract** that detection methods plug
into, and ships the eval **plumbing** (CSV aggregation) that downstream
analysis builds on. There are no detection methods, no obfuscation logic,
and no SOC data in this repo.

## What's in this repo

```
.
├── README.md                  ← this file
├── ARCHITECTURE.md            ← high-level pipeline overview
├── CONTRIBUTING.md            ← how to request access, how to add a method
├── LICENSE                    ← MIT
├── requirements.txt           ← pandas + scikit-learn (for evals/aggregate.py)
├── docs/
│   ├── result-schema.md       ← standardised JSON contract every method emits
│   └── eval-csv-schema.md     ← columns of per_pool.csv + summary.csv
├── methods/
│   └── _base.py               ← interface contract + screen-frac helper + JSON writer
└── evals/
    └── aggregate.py           ← joins result JSONs against manifests → tidy CSVs
```

## What's deliberately NOT in this repo

- **Detection methods** (`exact_kmer`, `sourmash`, `blast`, `minimap2`, `mmseqs2`).
- **Pool generator** (the script that builds synthetic split-order pools, including obfuscation).
- **SOC databases** (FASTA inputs).
- **Eval results** (CSVs, per-pool JSONs).
- **Interactive demo** (the Next.js red-team / blue-team walkthrough).

## Requesting access to the full code

If you're a researcher, biosecurity professional, or synthesis provider and
want access to the private repo, please open an issue using the **Access
request** template:

> [github.com/PhilPalmer/split-screen/issues/new?template=access-request.md](https://github.com/PhilPalmer/split-screen/issues/new?template=access-request.md)

Include:
1. Your role / affiliation.
2. What you intend to do with the code.
3. A way to reach you (GitHub handle is fine).

I'll triage requests and reply on the issue. There's no fixed turnaround;
this is a small project, not a service.

## Status

Hackathon project, last refreshed 2026. Not actively maintained as a
product. The architecture doc here represents the design as of that
snapshot.

## License

MIT. See [LICENSE](LICENSE).
