"""Phase 0 smoke test: run all three models on one public CT and save an overlay to look at.

    uv run python eval/smoke_test.py data/smoke/PANCREAS_0002

This shows that the models run and the geometry lines up. It is not an accuracy evaluation.
Existing TotalSegmentator output is reused; pass --rerun to compute it again.
"""

import argparse
import json
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import SimpleITK as sitk

from ctmeasure.lesions.recist import measure_recist

ROOT = Path(__file__).resolve().parents[1]
TOTALSEG_HOME = ROOT / "weights/totalseg"
ROIS = ["vertebrae_L3", "liver", "spleen"]


def read(path):
    """Volume as (z, y, x) in LPS: rows run front to back, columns run patient right to left."""
    image = sitk.DICOMOrient(sitk.ReadImage(str(path)), "LPS")
    return sitk.GetArrayFromImage(image), image.GetSpacing()


def run(env, *args):
    command = [str(ROOT / "envs" / env / ".venv/bin" / args[0]), *map(str, args[1:])]
    environ = {**os.environ, "TOTALSEG_HOME_DIR": str(TOTALSEG_HOME)}
    done = subprocess.run(command, capture_output=True, text=True, env=environ)
    if done.returncode:
        raise RuntimeError(f"{env} failed:\n{done.stdout[-2000:]}\n{done.stderr[-4000:]}")
    return done.stdout.strip()


def disable_totalseg_stats():
    """TotalSegmentator reports every run to its server unless its config says otherwise."""
    TOTALSEG_HOME.mkdir(parents=True, exist_ok=True)
    path = TOTALSEG_HOME / "config.json"
    config = {"totalseg_id": "disabled", "prediction_counter": 0}
    if path.exists():
        config = json.loads(path.read_text())  # keeps the license number
    config["send_usage_stats"] = False
    path.write_text(json.dumps(config, indent=4))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", type=Path)
    parser.add_argument("--device", default="mps", help="cpu, mps or gpu")
    parser.add_argument("--rerun", action="store_true")
    args = parser.parse_args()
    case = args.case
    seg = case / "totalseg"
    disable_totalseg_stats()

    if args.rerun or not all((seg / f"{roi}.nii.gz").exists() for roi in ROIS):
        run(
            "totalseg", "TotalSegmentator", "-i", case / "ct.nii.gz", "-o", seg,
            "--roi_subset", *ROIS, "--statistics", "-d", args.device,
        )  # fmt: skip

    ct, (sx, sy, sz) = read(case / "ct.nii.gz")
    masks = {roi: read(seg / f"{roi}.nii.gz")[0] > 0 for roi in ROIS}
    for roi, mask in masks.items():
        if mask.shape != ct.shape:
            raise RuntimeError(f"{roi} mask {mask.shape} does not match CT {ct.shape}")
        print(f"totalseg {roi}: {mask.sum() * sx * sy * sz / 1000:.0f} ml")
        if not mask.any():
            raise RuntimeError(f"{roi} not found: choose a CT that covers it")

    l3_slices = np.flatnonzero(masks["vertebrae_L3"].any(axis=(1, 2)))
    if l3_slices[0] == 0 or l3_slices[-1] == ct.shape[0] - 1:
        print("warning: L3 touches the edge of the scan and may be cut off")
    l3 = int(l3_slices[len(l3_slices) // 2])

    # MedSAM: box around the spleen on its largest slice, 5 px margin.
    organ = int(masks["spleen"].sum(axis=(1, 2)).argmax())
    spleen = masks["spleen"][organ]
    rows, cols = np.nonzero(spleen)
    height, width = spleen.shape
    box = [
        max(cols.min() - 5, 0),
        max(rows.min() - 5, 0),
        min(cols.max() + 5, width - 1),
        min(rows.max() + 5, height - 1),
    ]

    np.savez(case / "c2c_in.npz", hu=ct[l3].astype(np.float32))
    np.savez(case / "medsam_in.npz", hu=ct[organ].astype(np.float32), box=box, window=(400.0, 40.0))
    torch_device = "cuda" if args.device == "gpu" else args.device
    with ThreadPoolExecutor() as pool:
        c2c = pool.submit(
            run, "c2c", "python", ROOT / "envs/c2c/run.py", case / "c2c_in.npz",
            case / "c2c_out.npz", "--weights-dir", ROOT / "weights/c2c",
        )  # fmt: skip
        medsam = pool.submit(
            run, "medsam", "python", ROOT / "envs/medsam/run.py", case / "medsam_in.npz",
            case / "medsam_out.npz", "--weights", ROOT / "weights/medsam/medsam_vit_b.pth",
            "--device", torch_device,
        )  # fmt: skip
        print("c2c:", c2c.result())
        print("medsam:", medsam.result())

    tissue = np.load(case / "c2c_out.npz")
    for name in ("muscle", "sat", "vat", "imat"):
        area = tissue[name].sum() * sx * sy / 100
        hu = ct[l3][tissue[name] > 0].mean() if tissue[name].any() else float("nan")
        print(f"c2c {name}: {area:.1f} cm2, mean {hu:.0f} HU")

    lesion = np.load(case / "medsam_out.npz")["mask"] > 0
    dice = 2 * (lesion & spleen).sum() / (lesion.sum() + spleen.sum())
    print(f"medsam vs totalseg spleen, Dice: {dice:.3f}")
    print("spleen slice axes:", measure_recist(lesion, (sy, sx)))

    fig, axes = plt.subplots(1, 3, figsize=(16, 5.5))
    middle = int(np.median(np.nonzero(masks["vertebrae_L3"])[2]))
    axes[0].imshow(
        ct[:, :, middle], cmap="gray", vmin=-160, vmax=240, aspect=sz / sy, origin="lower"
    )
    axes[0].contour(masks["vertebrae_L3"][:, :, middle], [0.5], colors="cyan")
    axes[0].axhline(l3, color="yellow", lw=1)
    axes[0].set_title(f"TotalSegmentator L3, slice {l3}")
    for ax, z in ((axes[1], l3), (axes[2], organ)):
        ax.imshow(ct[z], cmap="gray", vmin=-160, vmax=240, aspect=sy / sx)
    for name, colour in (("muscle", "red"), ("sat", "yellow"), ("vat", "cyan")):
        layer = np.ma.masked_equal(tissue[name], 0)
        cmap = matplotlib.colors.ListedColormap([colour])
        axes[1].imshow(layer, cmap=cmap, alpha=0.45, aspect=sy / sx)
    axes[1].set_title("Comp2Comp: muscle red, SAT yellow, VAT cyan")
    axes[2].contour(spleen, [0.5], colors="cyan", linewidths=1)
    axes[2].contour(lesion, [0.5], colors="red", linewidths=1)
    x0, y0, x1, y1 = box
    axes[2].add_patch(plt.Rectangle((x0, y0), x1 - x0, y1 - y0, fill=False, color="yellow"))
    axes[2].set_title("Spleen: MedSAM red, TotalSegmentator cyan")
    for ax in axes:
        ax.axis("off")
    fig.tight_layout()
    fig.savefig(case / "smoke.png", dpi=90)
    print("overlay:", case / "smoke.png")


if __name__ == "__main__":
    main()
