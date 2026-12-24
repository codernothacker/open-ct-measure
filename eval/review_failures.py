"""Step 2.8: pictures of the worst cases of each model, and a table to tag their cause.

    uv run python eval/review_failures.py [--tissue muscle] [--worst 20]

Cases are sorted by absolute area error. In the error column, red is counted by the model but not
in the label, blue is in the label but missed. Pictures contain CT images, so they go to
data/saros/failures/ and are never committed. results/bodycomp/failures.csv lists the cases: fill
in the tag column by looking at the pictures. Tags already there are kept when this runs again.

Tags: wrong_level, arms_in_view, body_cut_off, metal, ascites_or_edema, label_error, other
Added after looking at the first pictures, because the planned tags did not cover the main causes:
- fat_in_label: most of the missed area is below -29 HU, fat that SAROS counts as muscle
- missed_muscle: most of the missed area is -29 to 150 HU, real muscle the model left out

Sorting by area hides arm errors, because muscle counted on an arm cancels muscle missed in the
torso. The area_on_arms column of metrics.csv shows those cases.
"""

import argparse

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from score_bodycomp import OUT, PAIRS, ROOT

from ctmeasure.bodycomp.metrics import area_cm2
from ctmeasure.bodycomp.reference import reference_masks

PER_PAGE = 5
KEY = ["model", "tissue", "id"]


def worst_cases(rows: pd.DataFrame, tissue: str, count: int) -> pd.DataFrame:
    rows = rows[(rows.tissue == tissue) & (rows.scope == "whole")].copy()
    rows["area_error"] = rows.area_model - rows.area_label
    rows["abs_error"] = rows.area_error.abs()
    rows = rows.sort_values(["model", "abs_error"], ascending=[True, False])
    rows["rank"] = rows.groupby("model").cumcount() + 1
    return rows[rows["rank"] <= count]


def hints(saved, reference) -> str:
    """Things the computer can see. They suggest a tag; a person decides."""
    found = []
    arms = area_cm2(reference.arms, tuple(saved["pixel_mm"]))
    if arms > 1:
        found.append(f"arms {arms:.0f} cm2")
    edge = np.ones_like(reference.torso)
    edge[1:-1, 1:-1] = False
    if (reference.torso & edge).any():
        found.append("body reaches image edge")
    metal = area_cm2((saved["hu"] > 2000) & reference.torso, tuple(saved["pixel_mm"]))
    if metal > 0.1:
        found.append(f"above 2000 HU {metal:.1f} cm2")
    return "; ".join(found)


def draw(axes, row, saved, reference) -> None:
    label = reference.tissues[row.tissue]
    output = saved[f"{row.model}_{dict(PAIRS)[row.tissue]}"] & reference.valid
    rows, columns = np.nonzero(reference.torso | reference.arms | output)
    window = (slice(rows.min(), rows.max() + 1), slice(columns.min(), columns.max() + 1))
    layers = [
        ("", []),
        ("SAROS label", [(label, "lime")]),
        ("model", [(output, "orange")]),
        ("error", [(output & ~label, "red"), (label & ~output, "deepskyblue")]),
    ]
    for ax, (title, masks) in zip(axes, layers, strict=True):
        ax.imshow(saved["hu"][window], cmap="gray", vmin=-160, vmax=240)
        for mask, colour in masks:
            cmap = matplotlib.colors.ListedColormap([colour])
            shown = np.ma.masked_equal(mask[window].astype(int), 0)
            ax.imshow(shown, cmap=cmap, alpha=0.55, interpolation="nearest")
        ax.set_title(title, fontsize=9)
        ax.axis("off")
    axes[0].set_title(
        f"#{row.rank} {row.id}: {row.area_error:+.0f} cm² (Dice {row.dice:.2f})", fontsize=9
    )


def keep_tags(new: pd.DataFrame, path) -> pd.DataFrame:
    """Add empty tag and note columns, filled from an earlier table where one exists."""
    if not path.exists():
        return new.assign(tag="", note="")
    old = pd.read_csv(path, keep_default_na=False)
    merged = new.merge(old[[*KEY, "tag", "note"]], on=KEY, how="left")
    merged[["tag", "note"]] = merged[["tag", "note"]].fillna("")
    # Keep tagged cases that are no longer among the worst, and other tissues.
    seen = set(map(tuple, new[KEY].to_numpy()))
    rest = old[[tuple(k) not in seen for k in old[KEY].to_numpy()]]
    rest = rest[(rest.tag != "") | (~rest.tissue.isin(new.tissue.unique()))]
    return pd.concat([merged, rest], ignore_index=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tissue", default="muscle", choices=[t for t, _ in PAIRS])
    parser.add_argument("--worst", type=int, default=20)
    args = parser.parse_args()
    pictures = ROOT / "data/saros/failures"
    pictures.mkdir(parents=True, exist_ok=True)

    worst = worst_cases(pd.read_csv(OUT / "metrics.csv"), args.tissue, args.worst)
    notes = []
    for model, group in worst.groupby("model"):
        for first in range(0, len(group), PER_PAGE):
            page = group.iloc[first : first + PER_PAGE]
            fig, axes = plt.subplots(len(page), 4, figsize=(15, 3 * len(page)), squeeze=False)
            for line, row in zip(axes, page.itertuples(), strict=True):
                with np.load(ROOT / "data/saros/bodycomp" / row.id / "masks.npz") as file:
                    saved = dict(file)
                reference = reference_masks(
                    saved["hu"], saved["regions"], saved["parts"], tuple(saved["pixel_mm"])
                )
                draw(line, row, saved, reference)
                notes.append(hints(saved, reference))
            fig.tight_layout()
            name = f"{model}_{args.tissue}_{first // PER_PAGE + 1:02d}.png"
            fig.savefig(pictures / name, dpi=80)
            plt.close(fig)
    columns = [*KEY, "rank", "area_error", "area_model", "area_label", "dice", "area_on_arms"]
    table = keep_tags(worst[columns].round(2).assign(hints=notes), OUT / "failures.csv")
    table.to_csv(OUT / "failures.csv", index=False)
    print(f"{len(worst)} cases to tag in {OUT / 'failures.csv'}, pictures in {pictures}")


if __name__ == "__main__":
    main()
