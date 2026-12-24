"""Steps 3.2 and 3.5 to 3.7: lesion diameters against the radiologist's, and what the error does
to a RECIST call.

    uv run python eval/score_lesions.py

Rules, fixed before any result was seen:
- Reference: the pixel diameters in DeepLesion times the pixel spacing. One radiologist, so the
  reference has its own error.
- Main result: MedSAM with the jittered box. The dataset box leaks the answer: upper bound only.
- "box_only" uses no model: the long and short side of the same box. MedSAM has to beat it.
- An empty mask is a failure. It is counted, and left out of the errors.
- Confidence intervals resample patients, because one patient can have many lesions.
- The simulation uses lesions of at least 10 mm, RECIST's limit for a target. RECIST measures
  lymph nodes by the short axis; the simulation uses the long axis for all, a simplification.
  Errors come from lesions of the same type and size. Types with under 20 lesions of a size are
  pooled for that size.
- Sensitivity: without mediastinum and abdomen, where lymph nodes are, because MedSAM was trained
  on an NIH lymph node collection that may share patients with DeepLesion.

Added after seeing the first results:
- "medsam_corrected" and "box_corrected": the same two sizes after a linear correction, learned on
  one half of the patients and applied to the other. A loose box is too big by a predictable
  amount, so without this the box is too easy to beat.

Writes results/lesions/: diameter_metrics.csv, by_group.csv, recist_flips.csv and charts.
"""

from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from download_deeplesion import OUT as DATA
from run_lesions import BOXES, ROOT, numbers, read_masks

from ctmeasure.bodycomp.metrics import bland_altman
from ctmeasure.lesions.recist import measure_recist
from ctmeasure.lesions.response import simulate_unchanged

OUT = ROOT / "results/lesions"
TYPES = {1: "bone", 2: "abdomen", 3: "mediastinum", 4: "liver", 5: "lung", 6: "kidney",
         7: "soft tissue", 8: "pelvis"}  # fmt: skip
SIZES = {"<10": 10, "10-20": 20, "20-50": 50, ">50": np.inf}  # long axis in mm, upper limit
MIN_GROUP = 20
TRIALS = 100_000
RESAMPLES = 1000


def measure_all(
    table: pd.DataFrame, boxes: pd.DataFrame, folder: Path = DATA / "medsam"
) -> pd.DataFrame:
    truth, spacing = numbers(table.Lesion_diameters_Pixel_), numbers(table.Spacing_mm_px_)
    rows = []
    for image, group in boxes.groupby("image"):
        path = (folder / image).with_suffix(".npz")
        if not path.exists():
            continue
        masks = read_masks(path)
        for mask, box in zip(masks, group.itertuples(), strict=True):
            col_mm, row_mm = spacing[box.lesion][:2]
            sides = (box.x1 - box.x0) * col_mm, (box.y1 - box.y0) * row_mm
            row = {
                "lesion": box.lesion, "image": image, "prompt": box.prompt,
                "patient": table.Patient_index[box.lesion],
                "type": TYPES[table.Coarse_lesion_type[box.lesion]],
                "long_label": truth[box.lesion][0] * col_mm,
                "short_label": truth[box.lesion][1] * col_mm,
            }  # fmt: skip
            found = measure_recist(mask, (row_mm, col_mm)) if mask.any() else None
            sizes = (found.long_axis_mm, found.short_axis_mm) if found else (np.nan, np.nan)
            rows.append(row | {"method": "medsam", "long": sizes[0], "short": sizes[1]})
            rows.append(row | {"method": "box_only", "long": max(sides), "short": min(sides)})
    rows = pd.DataFrame(rows)
    rows["size"] = pd.cut(rows.long_label, [0, *SIZES.values()], right=False, labels=list(SIZES))
    return rows


def add_corrected(rows: pd.DataFrame) -> pd.DataFrame:
    """Append both methods with their predictable size error removed, per prompt."""
    patients = np.random.default_rng(0).permutation(np.sort(rows.patient.unique()))
    first_half = rows.patient.isin(patients[: len(patients) // 2]).to_numpy()
    names = {"medsam": "medsam_corrected", "box_only": "box_corrected"}
    added = []
    for _, group in rows.groupby(["method", "prompt"]):
        half = first_half[group.index]
        inputs = np.column_stack([np.ones(len(group)), group.long, group.short])
        ok = np.isfinite(inputs).all(axis=1)
        corrected = group.copy()
        for axis in ("long", "short"):
            label = group[f"{axis}_label"].to_numpy()
            values = np.full(len(group), np.nan)
            for learn, use in ((half, ~half), (~half, half)):
                learn = learn & ok
                # Dividing by the label makes the fit minimise the relative error.
                scaled = inputs[learn] / label[learn, None]
                weights = np.linalg.lstsq(scaled, np.ones(learn.sum()), rcond=None)[0]
                values[use] = inputs[use] @ weights
            corrected[axis] = values
        corrected["method"] = corrected.method.map(names)
        added.append(corrected)
    return pd.concat([rows, *added], ignore_index=True)


def resample(members: list, rng: np.random.Generator) -> np.ndarray:
    """Row numbers of a random draw of patients, with replacement."""
    return np.concatenate([members[i] for i in rng.integers(len(members), size=len(members))])


def numbers_for(measured: np.ndarray, label: np.ndarray) -> dict:
    error = measured - label
    agreement = bland_altman(measured, label)
    return {
        "abs_error_mean": np.abs(error).mean(),
        "abs_error_median": np.median(np.abs(error)),
        "rel_error_median_pct": 100 * np.median(np.abs(error) / label),
        "bias": agreement["bias"],
        "loa_low": agreement["low"],
        "loa_high": agreement["high"],
    }


def summarise(rows: pd.DataFrame, axis: str) -> dict:
    ok = rows[rows[axis].notna()]
    result = {
        "lesions": len(rows), "patients": rows.patient.nunique(), "no_mask": len(rows) - len(ok),
    }  # fmt: skip
    measured, label = ok[axis].to_numpy(), ok[f"{axis}_label"].to_numpy()
    values = numbers_for(measured, label)
    members = list(ok.groupby("patient").indices.values())
    rng = np.random.default_rng(0)
    samples = []
    for _ in range(RESAMPLES):
        pick = resample(members, rng)
        samples.append(numbers_for(measured[pick], label[pick]))
    low, high = pd.DataFrame(samples).quantile([0.025, 0.975]).to_numpy()
    for (name, value), a, b in zip(values.items(), low, high, strict=True):
        result |= {name: value, f"{name}_ci_low": a, f"{name}_ci_high": b}
    return result


def flips(rows: pd.DataFrame) -> list[dict]:
    """Flip rates of one method for 1, 2, 3 and 5 lesions, intervals from resampling patients."""
    results = []
    for (method, prompt), group in rows.groupby(["method", "prompt"]):
        group = group[group.long.notna() & (group.long_label >= 10)].reset_index(drop=True)
        ratio = (group.long / group.long_label).to_numpy()
        label, size = group.long_label.to_numpy(), group["size"].astype(str)
        members = list(group.groupby("patient").indices.values())
        cell = (group.type + " " + size).to_numpy()

        def rates(index, trials, rng, n, ratio=ratio, label=label, size=size, cell=cell):
            cells = pd.Series(cell[index])
            enough = cells.map(cells.value_counts()) >= MIN_GROUP
            names = np.where(enough, cells, size.to_numpy()[index])
            return simulate_unchanged(label[index], ratio[index], names, n, trials, rng)

        for n in (1, 2, 3, 5):
            rng = np.random.default_rng(n)
            value = rates(np.arange(len(group)), TRIALS, rng, n)
            samples = [rates(resample(members, rng), 5000, rng, n) for _ in range(200)]
            low, high = np.quantile(samples, [0.025, 0.975], axis=0)
            for i, call in enumerate(("progression", "partial_response")):
                results.append({
                    "method": method, "prompt": prompt, "target_lesions": n, "call": call,
                    "rate": value[i], "ci_low": low[i], "ci_high": high[i],
                    "lesions_used": len(group),
                })  # fmt: skip
    return results


def plot(rows: pd.DataFrame, rates: pd.DataFrame) -> None:
    main = rows[(rows.method == "medsam") & (rows.prompt == "jittered") & rows.long.notna()]
    fig, ax = plt.subplots(figsize=(7, 4.5))
    ax.scatter((main.long + main.long_label) / 2, main.long - main.long_label, s=6, alpha=0.25)
    agreement = bland_altman(main.long.to_numpy(), main.long_label.to_numpy())
    for key, style in (("bias", "-"), ("low", "--"), ("high", "--")):
        ax.axhline(agreement[key], color="black", ls=style, lw=1)
    ax.axhline(0, color="grey", lw=0.5)
    ax.set(xlabel="mean of MedSAM and radiologist (mm)", ylabel="MedSAM minus radiologist (mm)",
           title=f"Long axis, jittered box, n = {len(main)}")  # fmt: skip
    fig.tight_layout()
    fig.savefig(OUT / "bland_altman_long_axis.png", dpi=110)

    fig, axes = plt.subplots(1, 2, figsize=(13, 4.5), sharey=True)
    error = 100 * (main.long / main.long_label - 1)
    for ax, column, order in zip(axes, ("size", "type"), (SIZES, TYPES.values()), strict=True):
        groups = [error[main[column] == name] for name in order]
        labels = [f"{name}\nn = {len(g)}" for name, g in zip(order, groups, strict=True)]
        ax.boxplot(groups, tick_labels=labels, showfliers=False)
        ax.axhline(0, color="grey", lw=0.5)
        ax.tick_params(axis="x", labelsize=8)
    axes[0].set(ylabel="long axis error (%)", xlabel="long axis (mm)")
    axes[1].set(xlabel="lesion type")
    fig.tight_layout()
    fig.savefig(OUT / "error_by_size_type.png", dpi=110)

    fig, ax = plt.subplots(figsize=(7, 4.5))
    names = {"progression": "called progression", "partial_response": "called partial response"}
    styles = {"medsam": ("MedSAM", "-"), "box_corrected": ("size-corrected box, no model", ":")}
    for method, (source, style) in styles.items():
        for (call, name), colour in zip(names.items(), ("tab:blue", "tab:orange"), strict=True):
            line = rates[(rates.method == method) & (rates.prompt == "jittered")]
            line = line[line.call == call]
            spread = 100 * np.abs(line[["ci_low", "ci_high"]].to_numpy().T - line.rate.to_numpy())
            ax.errorbar(line.target_lesions, 100 * line.rate, spread, marker="o", capsize=3,
                        ls=style, color=colour, label=f"{source}: {name}")  # fmt: skip
    ax.set(xlabel="number of target lesions", ylabel="false calls (%)", xticks=[1, 2, 3, 5],
           title="Nothing changed, but each lesion was measured twice")  # fmt: skip
    ax.set_ylim(bottom=0)
    ax.legend()
    fig.tight_layout()
    fig.savefig(OUT / "recist_flip_simulation.png", dpi=110)
    plt.close("all")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    rows = measure_all(pd.read_csv(ROOT / "manifests/deeplesion.csv"), pd.read_csv(BOXES))
    rows = add_corrected(rows)
    rows.round(3).to_csv(OUT / "diameters.csv", index=False)
    jittered = rows[rows.prompt == "jittered"]
    no_nodes = rows[~rows.type.isin(["mediastinum", "abdomen"])]
    tables = {"diameter_metrics": [], "by_group": []}
    with ProcessPoolExecutor(4) as pool:
        for name, subset in (("all", rows), ("without_node_regions", no_nodes)):
            for (method, prompt), group in subset.groupby(["method", "prompt"]):
                for axis in ("long", "short"):
                    row = {"subset": name, "method": method, "prompt": prompt, "axis": axis}
                    tables["diameter_metrics"].append((row, pool.submit(summarise, group, axis)))
        for column in ("size", "type"):
            for (value, method), group in jittered.groupby([column, "method"], observed=True):
                row = {"group": column, "value": value, "method": method}
                row["too_small"] = len(group) < MIN_GROUP
                tables["by_group"].append((row, pool.submit(summarise, group, "long")))
        parts = [pool.submit(flips, group) for _, group in rows.groupby(["method", "prompt"])]
        for name, jobs in tables.items():
            table = pd.DataFrame([row | job.result() for row, job in jobs])
            table.round(3).to_csv(OUT / f"{name}.csv", index=False)
        rates = pd.DataFrame([row for part in parts for row in part.result()])
    rates.round(4).to_csv(OUT / "recist_flips.csv", index=False)
    plot(rows, rates)
    print(f"{rows.lesion.nunique()} lesions scored, see {OUT}")


if __name__ == "__main__":
    main()
