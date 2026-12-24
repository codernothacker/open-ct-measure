"""Step 2.8: one figure with six examples of how the models fail.

    uv run python eval/failure_gallery.py

Examples were picked by eye after the failure review, one per kind of failure, so they show what
goes wrong and not how often. The figure contains CT images: it goes to data/saros/failures/ and is
never committed. The case list below is enough to make it again.
"""

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from review_failures import ROOT

from ctmeasure.bodycomp.metrics import area_cm2
from ctmeasure.bodycomp.reference import reference_masks

NAMES = {"c2c": "Comp2Comp", "totalseg": "TotalSegmentator"}
EXAMPLES = [
    ("case_742", "c2c", "muscle", "Fat between fibres is in the label"),
    ("case_879", "c2c", "muscle", "Psoas missed, streaks from the arms"),
    ("case_621", "c2c", "muscle", "Psoas missed, no arms in view"),
    ("case_897", "totalseg", "muscle", "Quadratus lumborum and inner wall missed"),
    ("case_779", "totalseg", "muscle", "Arms counted as muscle"),
    ("case_656", "totalseg", "sat", "Very thin patient, fat hardly found"),
]


def main():
    fig, axes = plt.subplots(6, 2, figsize=(9, 19))
    for line, (case, model, tissue, title) in zip(axes, EXAMPLES, strict=True):
        with np.load(ROOT / "data/saros/bodycomp" / case / "masks.npz") as file:
            saved = dict(file)
        pixel_mm = tuple(saved["pixel_mm"])
        reference = reference_masks(saved["hu"], saved["regions"], saved["parts"], pixel_mm)
        label, output = reference.tissues[tissue], saved[f"{model}_{tissue}"] & reference.valid
        rows, columns = np.nonzero(reference.torso | reference.arms)
        window = (slice(rows.min(), rows.max() + 1), slice(columns.min(), columns.max() + 1))
        for ax in line:
            ax.imshow(saved["hu"][window], cmap="gray", vmin=-160, vmax=240)
            ax.axis("off")
        for mask, colour in (
            (label & output, "lime"),
            (output & ~label, "red"),
            (label & ~output, "deepskyblue"),
        ):
            shown = np.ma.masked_equal(mask[window].astype(int), 0)
            cmap = matplotlib.colors.ListedColormap([colour])
            line[1].imshow(shown, cmap=cmap, alpha=0.55, interpolation="nearest")
        error = area_cm2(output, pixel_mm) - area_cm2(label, pixel_mm)
        line[0].set_title(f"{title}\n{case}", fontsize=9)
        line[1].set_title(f"{NAMES[model]}, {tissue}: {error:+.0f} cm²", fontsize=9)
    fig.suptitle("green: agrees with SAROS, red: extra, blue: missed", y=0.995)
    fig.tight_layout()
    out = ROOT / "data/saros/failures/failure_gallery.png"
    fig.savefig(out, dpi=90)
    print(out)


if __name__ == "__main__":
    main()
