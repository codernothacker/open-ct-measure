"""Steps 3.11 and 3.12: is MedSAM as close to the readers as they are to each other?

    uv run python eval/lidc_model.py [--score-only]

Needs eval/lidc_readers.py and eval/download_lidc_slices.py first. Rules, fixed before any result
was seen:
- MedSAM gets the box around the area at least half of the readers agree on, jittered as for
  DeepLesion. That box comes from the same readers it is compared with, which helps the model.
- Window -1500 to 500 HU, the one DeepLesion stores for most lung lesions.
- Both comparisons use the same nodules, and leave out readers with no outline on the slice.
- Each nodule counts once: its pairs are averaged first. Intervals resample patients.
- An empty model mask counts as Dice 0 and has no diameter.

Added after seeing the first results: "oval", a baseline without a model. It is an oval in the
middle of the same box, 1 / 1.4 of its size, because jittering makes a box 1.4 times bigger on
average.

Writes results/lesions/lidc_model_vs_readers.csv, lidc_summary.csv and lidc_reader_vs_model.png.
"""

import argparse

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from lidc_readers import MASKS, long_axis
from run_lesions import ROOT, SEED, read_masks, run_medsam
from score_lesions import OUT, resample

from ctmeasure.bodycomp.metrics import dice
from ctmeasure.lesions.prompts import EXPAND, jitter_box

SLICES = ROOT / "data/lidc/slices"
RESULT = ROOT / "data/lidc/medsam"
WINDOW = [-1500, 500]


def tight_box(mask: np.ndarray) -> list[int]:
    rows, columns = np.nonzero(mask)
    return [columns.min(), rows.min(), columns.max() + 1, rows.max() + 1]


def oval(box, shape) -> np.ndarray:
    x0, y0, x1, y1 = box
    y, x = np.mgrid[: shape[0], : shape[1]] + 0.5
    across, down = (x - (x0 + x1) / 2) / (x1 - x0), (y - (y0 + y1) / 2) / (y1 - y0)
    return across**2 + down**2 <= (0.5 / (1 + 2 * np.mean(EXPAND))) ** 2


def compare(nodules: pd.DataFrame, boxes: dict, use_oval: bool) -> pd.DataFrame:
    """One row per nodule and reader."""
    rows = []
    for n in nodules.itertuples():
        with np.load(MASKS / f"{n.nodule}.npz") as saved:
            readers = saved["readers"]
        if use_oval:
            model = oval(boxes[n.nodule], readers.shape[1:])
        else:
            model = read_masks(RESULT / f"{n.nodule}.npz")[0]
        size = long_axis(model, n.pixel_mm)
        for mask in readers[readers.any(axis=(1, 2))]:
            rows.append({
                "nodule": n.nodule, "patient": n.patient, "dice": dice(model, mask),
                "long_model": size, "long_reader": long_axis(mask, n.pixel_mm),
            })  # fmt: skip
    return pd.DataFrame(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--score-only", action="store_true")
    args = parser.parse_args()
    nodules = pd.read_csv(ROOT / "manifests/lidc_nodules.csv")
    nodules = nodules[[(SLICES / f"{name}.npz").exists() for name in nodules.nodule]]
    jobs = []
    for n in nodules.itertuples():
        with np.load(MASKS / f"{n.nodule}.npz") as saved:
            agreed = saved["agreed"]
        rng = np.random.default_rng([SEED, n.Index])
        jobs.append({
            "image": str(SLICES / f"{n.nodule}.npz"), "out": str(RESULT / f"{n.nodule}.npz"),
            "window": WINDOW,
            "boxes": [jitter_box(tight_box(agreed), agreed.shape, rng).round(3).tolist()],
        })  # fmt: skip
    if not args.score_only:
        run_medsam(jobs, "mps")

    boxes = {name: job["boxes"][0] for name, job in zip(nodules.nodule, jobs, strict=True)}
    model, ovals = (compare(nodules, boxes, use_oval) for use_oval in (False, True))
    model.round(4).to_csv(OUT / "lidc_model_vs_readers.csv", index=False)
    for rows in (model, ovals):
        rows["difference"] = (rows.long_model - rows.long_reader).abs()
    readers = pd.read_csv(OUT / "lidc_reader_pairs.csv")
    readers = readers[readers.nodule.isin(nodules.nodule)].dropna(subset=["long_a", "long_b"])
    readers["difference"] = (readers.long_a - readers.long_b).abs()
    columns = ["dice", "difference"]
    each = pd.concat(
        {name: rows.groupby("nodule")[columns].mean()
         for name, rows in (("reader", readers), ("model", model), ("oval", ovals))}, axis=1,
    ).dropna()  # fmt: skip
    patient = nodules.set_index("nodule").patient[each.index]
    members = list(pd.Series(range(len(each))).groupby(patient.to_numpy()).indices.values())
    rng = np.random.default_rng(0)
    picks = [resample(members, rng) for _ in range(1000)]
    summary = []
    for column in columns:
        reader, ours, plain = (each[n, column].to_numpy() for n in ("reader", "model", "oval"))
        for name, values in (
            ("reader vs reader", reader), ("model vs reader", ours),
            ("model minus readers", ours - reader), ("oval vs reader", plain),
            ("model minus oval", ours - plain),
        ):  # fmt: skip
            low, high = np.quantile([values[p].mean() for p in picks], [0.025, 0.975])
            summary.append({
                "measure": {"dice": "dice", "difference": "long_axis_difference_mm"}[column],
                "comparison": name, "nodules": len(each), "patients": len(members),
                "mean": values.mean(), "median": np.median(values), "ci_low": low, "ci_high": high,
            })  # fmt: skip
    pd.DataFrame(summary).round(3).to_csv(OUT / "lidc_summary.csv", index=False)
    empty = int(model.groupby("nodule").long_model.first().isna().sum())

    fig, axes = plt.subplots(1, 2, figsize=(9, 4.5))
    titles = ("Dice (higher is closer)", "Long axis difference in mm (lower is closer)")
    for ax, column, title in zip(axes, columns, titles, strict=True):
        labels = ["reader vs reader", "MedSAM vs reader", "oval, no model"]
        groups = [each[name, column] for name in ("reader", "model", "oval")]
        ax.boxplot(groups, tick_labels=labels)
        ax.tick_params(axis="x", labelsize=8)
        ax.set_title(title, fontsize=10)
        ax.set_ylim(bottom=0)
    fig.suptitle(f"LIDC-IDRI, {len(each)} nodules, averaged per nodule")
    fig.tight_layout()
    fig.savefig(OUT / "lidc_reader_vs_model.png", dpi=110)
    print(f"{len(nodules)} nodules, {empty} with an empty model mask")
    print(pd.DataFrame(summary).round(3).to_string(index=False))


if __name__ == "__main__":
    main()
