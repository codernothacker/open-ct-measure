# open-ct-measure

> **Research use only. Not for diagnosis.**

This project measures things on CT scans with free, open AI models, and tests honestly how good those
models are. It measures muscle and fat at the third lumbar vertebra (L3), the size of a lesion, and the
volume and density of the liver and spleen. Every model was tested on public scans that experts had
already labelled. The aim is to show where the models work and where they fail.

## Three main results

1. **Liver and spleen volume: good.** TotalSegmentator is typically (median) **2.1%** off for the
   liver (40 scans) and **2.0%** off for the spleen (40 scans).
2. **Muscle at L3: good, once muscle is defined the same way.** With the fat inside the muscle left
   out on both sides, Comp2Comp overlaps the expert label with a Dice of **0.964** and an area bias of
   **-2.0 cm²** (limits of agreement -12.6 to 8.6; 148 scans). Against the label as drawn, which
   includes that fat, the bias is **-28.3 cm²**. This matching definition was added after a two-scan trial.
3. **Lesion size with MedSAM: fails without a well-drawn box.** With the same 50 mm box around every
   lesion, the long axis is off by **20.0 mm** on average. Always guessing the typical size is off by
   only **13.1 mm** (4,912 lesions).

![MedSAM's lesion size against the radiologist's, for three fixed box sizes](results/lesions/fixed_box.png)

*Each dot is a lesion. A good model would follow the diagonal line. With 50 and 100 mm boxes, MedSAM
mostly returns the size of the box.*

**Read [the limits](docs/VALIDATION.md#limits) before you use any number.** Full tables and failures are in
[RESULTS.md](RESULTS.md).

## Quickstart

You need Docker, about 12 GB of disk space (plus up to 8 GB of Docker build cache) and at least 8 GB of
memory for Docker, better 12 GB. With 7.75 GB the demo finished, but used nearly all of it.

```bash
make weights                                        # download the model weights
docker compose -f docker/docker-compose.yml up -d   # start Orthanc and the worker
make demo                                           # send a public CT scan, print where the report is
```

The service takes a CT study and returns a report as PDF and JSON. The PDF also goes back into Orthanc
next to the scan. If something can't be measured, the report says why, with a reason code.
Lesions are measured only if you supply a box.

The demo scan (215 images) took 18 minutes in Docker on an Apple M4 that was busy with other work; an idle
computer should be faster. On rented machines it takes 2 to 4 minutes per scan, see [RESULTS.md](RESULTS.md).

## Work on the code

You need [uv](https://docs.astral.sh/uv/).

```bash
uv sync            # shared tools
uv run pytest      # unit tests

# One environment per model, because they need conflicting library versions
uv sync --project envs/totalseg
uv sync --project envs/medsam
./envs/c2c/setup.sh
```

## Documents

| File | What it covers |
|---|---|
| [RESULTS.md](RESULTS.md) | Methods, tables, charts and failures |
| [docs/INTENDED_USE.md](docs/INTENDED_USE.md) | What it is for, what it is not for, what input it needs |
| [docs/VALIDATION.md](docs/VALIDATION.md) | What was tested, on whom, and the limits |
| [docs/RISKS.md](docs/RISKS.md) | What can go wrong and what guards against it |
| [docs/DATA.md](docs/DATA.md) | Where the data comes from and how to rebuild the test sets |
| [docs/VERSIONS.md](docs/VERSIONS.md) | Model versions and checksums |
| [docs/LICENSES.md](docs/LICENSES.md) | Licenses and citations |
| [LOG.md](LOG.md) | What was done, what broke, and which rules were set when |

The code is under the [MIT License](LICENSE). The models and data have their own licenses. The
Comp2Comp weights are AGPL-3.0.
