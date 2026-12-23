"""Contact sheet of the L3 picks to look at: sagittal view with levels, and the chosen slice.

    uv run python eval/review_l3.py [case ids ...]

Cyan is the L3 body, green and orange are L2 and L4, and the yellow line is the chosen annotated
slice. Without ids it shows every finished case, 12 to a page, in data/saros/l3/review_*.png.
"""

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

OUT = Path(__file__).resolve().parents[1] / "data/saros/l3"
PER_PAGE = 12


def draw(axes, folder):
    row, view = json.loads((folder / "l3.json").read_text()), None
    view = np.load(folder / "view.npz")
    axes[0].set_title(f"{row['id']} {row['exclusion']}", fontsize=8)
    if "sagittal" not in view:
        return
    z, dy = view["z_mm"], float(view["y_mm"])
    extent = (0, view["sagittal"].shape[1] * dy, z[0], z[-1])
    style = {"extent": extent, "origin": "lower", "aspect": "equal", "interpolation": "nearest"}
    axes[0].imshow(view["sagittal"], cmap="gray", vmin=-160, vmax=400, **style)
    for value, colour in ((28, "orange"), (30, "lime")):
        if (view["sagittal_levels"] == value).any():
            axes[0].contour(
                view["sagittal_levels"] == value, [0.5], colors=colour, linewidths=0.8,
                extent=extent, origin="lower",
            )  # fmt: skip
    if view["sagittal_body"].any():
        axes[0].contour(
            view["sagittal_body"], [0.5], colors="cyan", linewidths=0.8, extent=extent,
            origin="lower",
        )  # fmt: skip
    columns = np.flatnonzero((view["sagittal_levels"] > 0).any(axis=0))
    if len(columns):
        axes[0].set_xlim(columns[0] * dy - 60, columns[-1] * dy + 50)
        axes[0].set_ylim(row["l3_middle_mm"] - 170, row["l3_middle_mm"] + 110)
    if "label_slice_mm" in row:
        axes[0].axhline(row["label_slice_mm"], color="yellow", lw=0.8)
        axes[1].imshow(view["axial"], cmap="gray", vmin=-160, vmax=240)
        axes[1].set_title(f"offset {row['offset_mm']:.1f} mm", fontsize=8)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    folders = [OUT / c for c in args.cases] or sorted(p.parent for p in OUT.glob("*/l3.json"))
    for page, first in enumerate(range(0, len(folders), PER_PAGE), 1):
        group = folders[first : first + PER_PAGE]
        fig, axes = plt.subplots(2, PER_PAGE, figsize=(26, 9), squeeze=False)
        for ax in axes.flat:
            ax.axis("off")
        for column, folder in enumerate(group):
            draw(axes[:, column], folder)
        fig.tight_layout()
        fig.savefig(OUT / f"review_{page:02d}.png", dpi=75)
        plt.close(fig)


if __name__ == "__main__":
    main()
