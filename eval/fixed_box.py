"""Follow-up to step 3.3: MedSAM on DeepLesion with boxes that do not give the size away.

    uv run python eval/fixed_box.py [--limit N] [--score-only]

The jittered box is made from the radiologist's measurement, and sizes read from it without a
model beat MedSAM. Here every lesion gets the same square. Rules, fixed before any result was seen:
- Squares of 30, 50 and 100 mm. 50 mm is the main result; the others show how much the choice
  matters. A square still tells MedSAM where the lesion is, as a click would.
- The centre is the lesion's, moved by up to 5 mm in each direction, from a fixed seed.
- All lesions are scored, and lesions up to 80% of the square's side separately, because a larger
  one cannot be expected to fit.
- "constant" is the baseline without a model: the median size of the lesions of the other half of
  the patients. The square says nothing more about size, so MedSAM has to beat this.
- "medsam_corrected" is defined as in eval/score_lesions.py.
- rank_correlation (Spearman) with the radiologist's size shows if MedSAM sees size at all.

Writes results/lesions/fixed_box.csv, fixed_box_diameters.csv and fixed_box.png.
"""

import argparse

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from download_deeplesion import OUT as DATA
from download_deeplesion import local_path
from run_lesions import ROOT, SEED, numbers, run_medsam
from score_lesions import OUT, add_corrected, measure_all, summarise

from ctmeasure.lesions.prompts import clip_box

SIDES_MM = (30, 50, 100)
SHIFT_MM = 5
FITS = 0.8
RESULT = DATA / "medsam_fixed"


def make_boxes(table: pd.DataFrame) -> pd.DataFrame:
    rows = []
    given, spacing = numbers(table.Bounding_boxes), numbers(table.Spacing_mm_px_)
    sizes = numbers(table.Image_size).astype(int)
    for lesion, name in enumerate(table.File_name):
        x0, y0, x1, y1 = given[lesion]
        pixel = spacing[lesion][:2]
        # One shift per lesion, so the three squares differ in size only.
        move = np.random.default_rng([SEED, 1, lesion]).uniform(-SHIFT_MM, SHIFT_MM, 2)
        centre = np.array([x0 + x1, y0 + y1]) / 2 + move / pixel
        for side in SIDES_MM:
            half = side / 2 / pixel
            box = clip_box([*(centre - half), *(centre + half)], tuple(sizes[lesion]))
            rows.append([lesion, name, f"{side} mm", *box.round(3)])
    return pd.DataFrame(rows, columns=["lesion", "image", "prompt", "x0", "y0", "x1", "y1"])


def add_constant(rows: pd.DataFrame) -> pd.DataFrame:
    base = rows[rows.method == "medsam"].copy()
    patients = np.random.default_rng(0).permutation(np.sort(rows.patient.unique()))
    half = base.patient.isin(patients[: len(patients) // 2])
    for axis in ("long", "short"):
        label = base[f"{axis}_label"]
        base[axis] = np.where(half, label[~half].median(), label[half].median())
    return pd.concat([rows, base.assign(method="constant")], ignore_index=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, help="only N randomly chosen images")
    parser.add_argument("--score-only", action="store_true")
    args = parser.parse_args()
    table = pd.read_csv(ROOT / "manifests/deeplesion.csv")
    boxes = make_boxes(table)
    if not args.score_only:
        windows = dict(zip(table.File_name, numbers(table.DICOM_windows).tolist(), strict=True))
        jobs = [
            {
                "image": str(local_path(name)), "window": windows[name],
                "out": str((RESULT / name).with_suffix(".npz")),
                "boxes": rows[["x0", "y0", "x1", "y1"]].to_numpy().tolist(),
            }
            for name, rows in boxes.groupby("image")
        ]  # fmt: skip
        order = np.random.default_rng(SEED).permutation(len(jobs))[: args.limit]
        run_medsam([jobs[i] for i in order], "mps")

    rows = measure_all(table, boxes, RESULT)
    rows = add_constant(add_corrected(rows[rows.method == "medsam"].reset_index(drop=True)))
    rows.round(3).to_csv(OUT / "fixed_box_diameters.csv", index=False)
    summary = []
    for (prompt, method), group in rows.groupby(["prompt", "method"]):
        fits = group.long_label <= FITS * float(prompt.split()[0])
        for name, part in (("all", group), ("fits the square", group[fits])):
            for axis in ("long", "short"):
                rank = part[axis].corr(part[f"{axis}_label"], method="spearman")
                summary.append({"prompt": prompt, "method": method, "lesion_group": name,
                                "axis": axis, "rank_correlation": rank,
                                **summarise(part, axis)})  # fmt: skip
    summary = pd.DataFrame(summary)
    summary.round(3).to_csv(OUT / "fixed_box.csv", index=False)

    fig, axes = plt.subplots(1, 3, figsize=(14, 4.8), sharex=True, sharey=True)
    for ax, side in zip(axes, SIDES_MM, strict=True):
        shown = rows[(rows.prompt == f"{side} mm") & (rows.method == "medsam")]
        ax.scatter(shown.long_label, shown.long, s=5, alpha=0.25)
        ax.axline((1, 1), (100, 100), color="black", lw=1)
        ax.axhline(side, color="grey", ls=":", lw=1)
        ax.set(xscale="log", yscale="log", title=f"{side} mm square (dotted: its side)",
               xlabel="radiologist, long axis (mm)")  # fmt: skip
    axes[0].set_ylabel("MedSAM, long axis (mm)")
    fig.tight_layout()
    fig.savefig(OUT / "fixed_box.png", dpi=110)
    columns = ["prompt", "method", "lesion_group", "lesions", "no_mask", "abs_error_mean",
               "abs_error_median", "rel_error_median_pct", "bias", "rank_correlation"]  # fmt: skip
    print(summary[summary.axis == "long"][columns].round(2).to_string(index=False))


if __name__ == "__main__":
    main()
