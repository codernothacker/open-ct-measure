"""Step 2.7: was contrast in the blood? Measured from the aorta, because headers rarely say.

    uv run python eval/measure_aorta.py [--cases ID ...] [--workers 2] [--full-resolution]

TotalSegmentator's fast model finds the aorta within 100 mm of the evaluated slice. The value is
the median HU of the aorta within 10 mm of that slice, without its outer 3 mm (wall, calcium).
The cutoffs are in ctmeasure.bodycomp.subgroups and were fixed before any case was measured.

The fast model misses the aorta near the slice in some scans where it is plainly visible.
--full-resolution runs the normal model on those, and on 6 random others to check that both
models give the same value. The fast value is used where there is one.

Finished cases are kept. Writes data/saros/aorta/<case>.json and manifests/saros_aorta.csv.
"""

import argparse
import json
import tempfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import numpy as np
import pandas as pd
import SimpleITK as sitk
from find_l3 import read_lps, z_positions
from scipy import ndimage
from smoke_test import disable_totalseg_stats, run

from ctmeasure.bodycomp.subgroups import contrast_from_aorta
from ctmeasure.io import saros

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/saros/aorta"
FULL = ROOT / "data/saros/aorta_full"
AORTA = 52  # id in TotalSegmentator's "total" task
MARGIN_MM, NEAR_MM, WALL_MM = 100, 10, 3


def measure(hu: np.ndarray, aorta: np.ndarray, near: np.ndarray, pixel_mm) -> dict:
    """Median HU inside the aorta on the slices marked near. NaN if too little is found."""
    inside = np.zeros_like(aorta)
    for z in np.flatnonzero(near):
        inside[z] = ndimage.distance_transform_edt(aorta[z], sampling=pixel_mm) > WALL_MM
    values = hu[inside]
    enough = len(values) * np.prod(pixel_mm) >= 100  # mm2, about one slice of a normal aorta
    return {
        "aorta_hu": float(np.median(values)) if enough else float("nan"),
        "aorta_pixels": len(values),
    }


def folder(full: bool) -> Path:
    return FULL if full else OUT


def read(full: bool) -> pd.DataFrame:
    rows = [json.loads(p.read_text()) for p in sorted(folder(full).glob("*.json"))]
    return pd.DataFrame(rows, columns=["id", "aorta_hu", "aorta_pixels"])


def process(row, full: bool) -> None:
    ct = sitk.DICOMOrient(saros.read_dicom_series(ROOT / "data/saros/ct" / row.id), "LPS")
    distance = np.abs(z_positions(ct) - row.label_slice_mm)
    keep = np.flatnonzero(distance <= MARGIN_MM)
    crop = ct[:, :, int(keep[0]) : int(keep[-1]) + 1]
    with tempfile.TemporaryDirectory() as name:
        tmp = Path(name)
        sitk.WriteImage(crop, str(tmp / "ct.nii"))
        run("totalseg", "TotalSegmentator", "-i", tmp / "ct.nii", "-o", tmp / "aorta.nii", "--ml",
            *([] if full else ["--fast"]), "-rs", "aorta", "-d", "mps")  # fmt: skip
        aorta = sitk.GetArrayFromImage(read_lps(tmp / "aorta.nii")) == AORTA
    hu = sitk.GetArrayFromImage(crop)
    if aorta.shape != hu.shape:
        raise ValueError(f"mask {aorta.shape} does not match the cropped CT {hu.shape}")
    result = measure(hu, aorta, distance[keep] <= NEAR_MM, ct.GetSpacing()[1::-1])
    (folder(full) / f"{row.id}.json").write_text(json.dumps({"id": row.id, **result}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", nargs="+", help="only these cases")
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--full-resolution", action="store_true")
    args = parser.parse_args()
    full = args.full_resolution
    disable_totalseg_stats()
    folder(full).mkdir(parents=True, exist_ok=True)
    table = pd.read_csv(ROOT / "manifests/saros_l3.csv")
    table = table[table.exclusion.isna()]
    table = table[table.id.isin(args.cases)] if args.cases else table
    if full and not args.cases:
        fast = read(full=False)
        missed, measured = fast[fast.aorta_hu.isna()], fast[fast.aorta_hu.notna()]
        table = table[table.id.isin([*missed.id, *measured.sample(6, random_state=0).id])]
    todo = [r for r in table.itertuples() if not (folder(full) / f"{r.id}.json").exists()]
    failed = []
    with ThreadPoolExecutor(args.workers) as pool:
        jobs = {pool.submit(process, r, full): r.id for r in todo}
        for number, job in enumerate(as_completed(jobs), 1):
            try:
                job.result()
                print(f"{number}/{len(todo)} {jobs[job]}", flush=True)
            except (RuntimeError, ValueError) as error:
                failed.append(jobs[job])
                print(f"{number}/{len(todo)} {jobs[job]} FAILED: {error}", flush=True)
    rows = read(full=False).merge(read(full=True), on="id", how="left", suffixes=("_fast", "_full"))
    rows["aorta_hu"] = rows.aorta_hu_fast.fillna(rows.aorta_hu_full)
    rows["contrast_measured"] = rows.aorta_hu.map(contrast_from_aorta)
    rows.round(1).to_csv(ROOT / "manifests/saros_aorta.csv", index=False)
    print(rows.contrast_measured.value_counts().to_dict())
    if failed:
        raise SystemExit(f"{len(failed)} cases failed, rerun to retry: {failed}")


if __name__ == "__main__":
    main()
