"""Alignment check before any metric: labels over CT for the first cases of the random order.

    uv run python eval/check_saros_alignment.py [--cases 5]

Writes data/saros/alignment.png to look at, and fails if the HU under a label is implausible.
"""

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from ctmeasure.io import saros

ROOT = Path(__file__).resolve().parents[1]
# Plausible median HU per label. A flipped or shifted label falls outside these.
EXPECTED = {
    "subcutaneous": (saros.SUBCUTANEOUS, -130, -50),
    "muscle": (saros.MUSCLE, 0, 90),
    "bone": (saros.BONE, 100, 600),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=int, default=5)
    args = parser.parse_args()

    manifest = pd.read_csv(ROOT / "manifests/saros.csv").query("selected")
    cases = manifest.sample(frac=1, random_state=0).head(args.cases)
    labels = {
        p.parent.name: p.parent for p in (ROOT / "data/saros/labels").rglob("body-parts.nii.gz")
    }

    fig, axes = plt.subplots(2, args.cases, figsize=(4 * args.cases, 7.5), squeeze=False)
    colours = matplotlib.colors.ListedColormap(["yellow", "red", "cyan", "blue", "lime"])
    bad = []
    for column, row in enumerate(cases.itertuples()):
        folder = ROOT / "data/saros/ct" / row.id
        if len(list(folder.glob("*.dcm"))) != row.instanceCount:
            raise SystemExit(f"{row.id} is not fully downloaded yet")
        case = saros.load_case(folder, labels[row.id])
        slices = case.annotated
        hu, regions = case.hu[slices], case.regions[slices]
        medians = {}
        for name, (value, low, high) in EXPECTED.items():
            medians[name] = float(np.median(hu[regions == value]))
            if not low <= medians[name] <= high:
                bad.append(f"{row.id} {name} {medians[name]:.0f}")
        print(row.id, row.tcia_collection, {k: round(v) for k, v in medians.items()})

        # The slice with the most abdominal cavity, and a coronal view of the label stripes.
        z = slices[(regions == saros.ABDOMINAL_CAVITY).sum(axis=(1, 2)).argmax()]
        y = int(np.median(np.nonzero(case.regions[z] == saros.BONE)[0]))
        dz, dy, dx = case.spacing_mm
        views = [(case.hu[z], case.regions[z], dy / dx, "upper")]
        views.append((case.hu[:, y], case.regions[:, y], dz / dx, "lower"))
        for ax, (image, label, aspect, origin) in zip(axes[:, column], views, strict=True):
            style = {"aspect": aspect, "origin": origin, "interpolation": "nearest"}
            ax.imshow(image, cmap="gray", vmin=-160, vmax=240, **style)
            shown = np.ma.masked_where((label == 0) | (label > saros.BONE), label)
            ax.imshow(shown, cmap=colours, vmin=1, vmax=5, alpha=0.4, **style)
            ax.axis("off")
        axes[0, column].set_title(f"{row.id} {row.tcia_collection}", fontsize=9)
    fig.tight_layout()
    fig.savefig(ROOT / "data/saros/alignment.png", dpi=60)
    if bad:
        raise SystemExit(f"implausible HU: {bad}")
    print("all plausible, now look at data/saros/alignment.png")


if __name__ == "__main__":
    main()
