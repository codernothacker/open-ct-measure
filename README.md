# open-ct-measure

> **Research use only. Not for diagnosis.**

An open-source pipeline that takes a CT study (DICOM) and returns a structured report with
body composition at L3, RECIST lesion diameters from a box prompt, and liver/spleen volume and
density. The focus is the evaluation of existing open models on public labelled data: how well
they work, where they fail, and how they run as a service.

See [PLAN.md](PLAN.md) for the full plan.

## Setup

Requires [uv](https://docs.astral.sh/uv/).

```bash
uv sync            # creates .venv with the shared tools, dev and eval groups
uv run pytest      # run the unit tests
```

Each model (Comp2Comp, TotalSegmentator, MedSAM) gets its own environment under `envs/`
because they pin conflicting library versions.

```bash
uv sync --project envs/totalseg
uv sync --project envs/medsam
./envs/c2c/setup.sh
```

Weights go in `weights/` (not committed). Sources and checksums are in
[docs/VERSIONS.md](docs/VERSIONS.md).
