"""Steps 2.5 and 2.6: score both models against SAROS at L3.

    uv run python eval/score_bodycomp.py

Scoring rules, fixed before any result was seen, except muscle_lean:
- Main analysis ("whole"): the model's full output on the slice against the torso label. If a model
  counts an arm as muscle, that is its error, because a user would get that number.
- Sensitivity ("torso"): the same with the model's output cut to the torso label.
- Pixels SAROS marks as ignore are left out of both sides.
- Muscle is each model's own muscle class. Comp2Comp v0.0.1 never predicts IMAT: not scored.
- muscle_lean keeps only -29 to 150 HU on both sides, the usual muscle range. SAROS muscle includes
  the fat between muscle fibres and both models leave it out. Added after a two-case trial run
  showed this, so it is a sensitivity check and not the main result.
- Subcutaneous fat is scored as labelled (with skin), then without the outer 2 mm.
- Visceral fat is compared with a proxy, not a label. See ctmeasure/bodycomp/reference.py.

Writes results/bodycomp/metrics.csv (per case), summary.csv and bland_altman_<tissue>.png.
"""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from ctmeasure.bodycomp.metrics import area_cm2, bland_altman, bootstrap_ci, dice, mean_hu
from ctmeasure.bodycomp.reference import reference_masks

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results/bodycomp"
# (tissue in the reference, class in the model output)
LEAN_HU = (-29, 150)
PAIRS = [("muscle", "muscle"), ("sat", "sat"), ("sat_no_skin", "sat"), ("vat_proxy", "vat")]


def score_case(case_id: str, saved) -> list[dict]:
    hu, pixel_mm = saved["hu"], tuple(saved["pixel_mm"])
    reference = reference_masks(hu, saved["regions"], saved["parts"], pixel_mm)
    rows = []
    for model in ("c2c", "totalseg"):
        pairs = [(t, t, saved[f"{model}_{c}"]) for t, c in PAIRS]
        lean = (hu >= LEAN_HU[0]) & (hu <= LEAN_HU[1])
        pairs.append(("muscle", "muscle_lean", saved[f"{model}_muscle"] & lean))
        for tissue, name, output in pairs:
            label = reference.tissues[tissue]
            label = label & lean if name == "muscle_lean" else label
            for scope, allowed in (("whole", reference.valid), ("torso", reference.torso)):
                mask = output & allowed
                rows.append({
                    "id": case_id, "model": model, "tissue": name, "scope": scope,
                    "dice": dice(mask, label),
                    "area_model": area_cm2(mask, pixel_mm),
                    "area_label": area_cm2(label, pixel_mm),
                    "hu_model": mean_hu(hu, mask),
                    "hu_label": mean_hu(hu, label),
                    "area_on_arms": area_cm2(mask & reference.arms, pixel_mm),
                })  # fmt: skip
    return rows


def summarise(group: pd.DataFrame) -> pd.Series:
    model, label = group.area_model.to_numpy(), group.area_label.to_numpy()
    agreement = bland_altman(model, label)
    overlap = group.dice.dropna().to_numpy()
    hu_gap = (group.hu_model - group.hu_label).dropna().to_numpy()
    result = {"n": len(group), "dice_mean": overlap.mean(), "dice_median": np.median(overlap)}
    result["dice_low"], result["dice_high"] = bootstrap_ci(np.mean, overlap)
    result["area_label_mean"] = label.mean()
    for key, name in (("bias", "bias"), ("low", "loa_low"), ("high", "loa_high")):
        result[name] = agreement[key]
        result[f"{name}_ci_low"], result[f"{name}_ci_high"] = bootstrap_ci(
            lambda m, r, key=key: bland_altman(m, r)[key], model, label
        )
    result["hu_gap_mean"] = hu_gap.mean()
    result["hu_gap_low"], result["hu_gap_high"] = bootstrap_ci(np.mean, hu_gap)
    return pd.Series(result)


def plot(rows: pd.DataFrame, tissue: str) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.5), sharex=True, sharey=True)
    names = {"c2c": "Comp2Comp", "totalseg": "TotalSegmentator"}
    for ax, (model, title) in zip(axes, names.items(), strict=True):
        group = rows[(rows.model == model) & (rows.tissue == tissue) & (rows.scope == "whole")]
        difference = group.area_model - group.area_label
        ax.scatter((group.area_model + group.area_label) / 2, difference, s=14, alpha=0.6)
        agreement = bland_altman(group.area_model, group.area_label)
        for key, style in (("bias", "-"), ("low", "--"), ("high", "--")):
            ax.axhline(agreement[key], color="black", ls=style, lw=1)
        ax.axhline(0, color="grey", lw=0.5)
        ax.set_title(f"{title}, n = {len(group)}")
        ax.set_xlabel("mean of model and label (cm²)")
    axes[0].set_ylabel("model minus label (cm²)")
    fig.suptitle(tissue.replace("_", " "))
    fig.tight_layout()
    fig.savefig(OUT / f"bland_altman_{tissue}.png", dpi=110)
    plt.close(fig)


def main():
    files = sorted((ROOT / "data/saros/bodycomp").glob("*/masks.npz"))
    if len(files) < 2:
        raise SystemExit("nothing to score yet: run eval/run_bodycomp.py first")
    rows = []
    for path in files:
        with np.load(path) as saved:
            rows += score_case(path.parent.name, saved)
    rows = pd.DataFrame(rows)
    OUT.mkdir(parents=True, exist_ok=True)
    rows.round(4).to_csv(OUT / "metrics.csv", index=False)
    summary = pd.DataFrame(
        [
            {"model": m, "tissue": t, "scope": s, **summarise(g)}
            for (m, t, s), g in rows.groupby(["model", "tissue", "scope"])
        ]
    )
    summary.round(3).to_csv(OUT / "summary.csv", index=False)
    for tissue in ("muscle", "sat", "vat_proxy"):
        plot(rows, tissue)
    print(f"{len(files)} cases scored, see {OUT}")


if __name__ == "__main__":
    main()
