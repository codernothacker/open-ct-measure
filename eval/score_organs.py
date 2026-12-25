"""Steps 4.2 to 4.4: score liver and spleen volume and density, and list the liver-fat flag.

    uv run python eval/score_organs.py

Rules, fixed before any result was seen:
- Volume and Dice are compared on MSD. Volume leaves out scans where the label reaches the end of
  the scan, because part of the organ is missing; Dice and density keep them.
- Density is the mean HU of the organ without its outer 3 mm, model mask against label mask.
  MSD is all portal venous phase, so this checks the measurement and says nothing about fat.
- The liver-fat flag is listed for SAROS scans without contrast only. There is no ground truth, so
  nothing about its accuracy can be said.

Writes results/organs/: volume_agreement.csv (summary), msd_cases.csv, liver_fat.csv and
bland_altman_volume.png.
"""

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from ctmeasure.bodycomp.metrics import bland_altman, bootstrap_ci
from ctmeasure.organs.measure import liver_fat_flag

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/organs"
OUT = ROOT / "results/organs"


def read(name: str) -> list[dict]:
    return [json.loads(p.read_text()) for p in sorted((DATA / name).glob("*.json"))]


def msd_table(cases: list[dict]) -> pd.DataFrame:
    rows = []
    for case in cases:
        organ, label = case["labelled"], case["label"]
        model = case[organ]
        rows.append({
            "id": case["id"], "organ": organ, "dice": case["dice"],
            "slice_mm": case["voxel_mm"][0], "cut_off": label["cut_off"],
            "volume_model": model["volume_ml"], "volume_label": label["volume_ml"],
            "volume_error_pct": 100 * (model["volume_ml"] / label["volume_ml"] - 1),
            "hu_model": model["hu"], "hu_label": label["hu"], "seconds": case["seconds"],
        })  # fmt: skip
    return pd.DataFrame(rows)


def summarise(group: pd.DataFrame) -> dict:
    whole = group[~group.cut_off]
    model, label = whole.volume_model.to_numpy(), whole.volume_label.to_numpy()
    percent, gap = whole.volume_error_pct, (group.hu_model - group.hu_label).dropna()
    result = {"cases": len(group), "cases_volume": len(whole)}
    for name, statistic, values in (
        ("dice_mean", np.mean, group.dice),
        ("volume_error_pct_mean", np.mean, percent),
        ("volume_abs_error_pct_mean", np.mean, percent.abs()),
        ("volume_abs_error_pct_median", np.median, percent.abs()),
        ("hu_gap_mean", np.mean, gap),
        ("hu_abs_gap_mean", np.mean, gap.abs()),
    ):
        result[name] = statistic(values)
        result[f"{name}_ci_low"], result[f"{name}_ci_high"] = bootstrap_ci(statistic, values)
    result |= {"dice_min": group.dice.min(), "volume_label_mean": label.mean()}
    for key, value in bland_altman(model, label).items():
        result[f"volume_{key}_ml"] = value
        result[f"volume_{key}_ml_ci_low"], result[f"volume_{key}_ml_ci_high"] = bootstrap_ci(
            lambda m, r, key=key: bland_altman(m, r)[key], model, label
        )
    return result


def plot(rows: pd.DataFrame) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.5))
    for ax, organ in zip(axes, ("liver", "spleen"), strict=True):
        group = rows[(rows.organ == organ) & ~rows.cut_off]
        difference = group.volume_model - group.volume_label
        ax.scatter((group.volume_model + group.volume_label) / 2, difference, s=16, alpha=0.7)
        for value, style in zip(
            bland_altman(group.volume_model, group.volume_label).values(), ("-", "--", "--"),
            strict=True,
        ):  # fmt: skip
            ax.axhline(value, color="black", ls=style, lw=1)
        ax.axhline(0, color="grey", lw=0.5)
        ax.set(title=f"{organ}, n = {len(group)}", xlabel="mean of model and label (ml)")
    axes[0].set_ylabel("model minus label (ml)")
    fig.tight_layout()
    fig.savefig(OUT / "bland_altman_volume.png", dpi=110)
    plt.close(fig)


def fat_table(cases: list[dict]) -> pd.DataFrame:
    contrast = pd.read_csv(ROOT / "manifests/saros_aorta.csv").set_index("id").contrast_measured
    rows = []
    for case in cases:
        liver, spleen = case["liver"], case["spleen"]
        rows.append({
            "id": case["id"], "contrast": contrast[case["id"]],
            "liver_hu": liver["hu"], "spleen_hu": spleen["hu"],
            "liver_minus_spleen": liver["hu"] - spleen["hu"],
            "liver_cut_off": liver["cut_off"],
            "flag": liver_fat_flag(liver["hu"], contrast[case["id"]]),
        })  # fmt: skip
    return pd.DataFrame(rows)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    msd, plain = read("msd"), read("saros")
    if msd:
        rows = msd_table(msd)
        rows.round(3).to_csv(OUT / "msd_cases.csv", index=False)
        summary = pd.DataFrame([{"organ": o, **summarise(g)} for o, g in rows.groupby("organ")])
        summary.round(3).to_csv(OUT / "volume_agreement.csv", index=False)
        plot(rows)
        print(summary.set_index("organ").T.round(3).to_string())
    if plain:
        fat = fat_table(plain)
        fat.round(1).to_csv(OUT / "liver_fat.csv", index=False)
        print(fat.flag.value_counts().to_dict())
        print(fat[["liver_hu", "spleen_hu", "liver_minus_spleen"]].describe().round(1))


if __name__ == "__main__":
    main()
