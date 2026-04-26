# Contributing

## Requesting access to the private repo

The full implementation lives in a private repository. If you'd like access:

1. Open an **Access request** issue on this repo:
   [github.com/PhilPalmer/split-screen/issues/new?template=access-request.md](https://github.com/PhilPalmer/split-screen/issues/new?template=access-request.md)
2. Include:
   - Your role / affiliation.
   - What you intend to do with the code.
   - A way to reach you (GitHub handle is fine).

I'll triage requests and reply on the issue. There's no fixed turnaround;
this is a small project, not a service.

## Reporting an issue with this repo

If something in the public docs or plumbing is broken or wrong, open a
regular issue describing what you saw vs. what you expected. PRs are welcome
for the docs (typo fixes, clarifications) and for `evals/aggregate.py`
(bugs, schema-compatible improvements).

## Adding a detection method (conceptually)

The interface contract is the only thing in the public repo about methods,
on purpose. If you have access to the private repo and want to add a method,
the contract is:

```python
# methods/<your_method>.py
from methods._base import (
    add_common_args,
    read_fasta,
    run_method_over_batch,
)

def make_run_pool(**method_params):
    def run_pool(records, socs):
        # records: list[(id, sequence)] for the (possibly screened) pool
        # socs:    list[(id, sequence)] for the SOC database
        # Return: dict mapping soc_id -> float score in [0, 1].
        ...
    return run_pool

def main():
    parser = argparse.ArgumentParser()
    add_common_args(parser)
    # add any method-specific args here
    args = parser.parse_args()
    run_method_over_batch(
        args,
        method="<your_method>",
        method_params={...},
        run_pool_fn=make_run_pool(...),
        method_version="0.1",
    )
```

`run_method_over_batch` handles the iteration, optional blue-team screening
subsample, runtime / memory measurement, and standardised JSON output for
you. See [docs/result-schema.md](docs/result-schema.md) for the exact JSON
shape you'll inherit by using the helper.

The downstream eval pipeline ([evals/aggregate.py](evals/aggregate.py))
will pick up your method automatically once result JSONs land in
`results/<batch>/<method_run>/`.
