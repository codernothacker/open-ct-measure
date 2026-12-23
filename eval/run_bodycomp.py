"""Step 2.4: run both body composition models on the chosen L3 slice of each SAROS case.

    uv run python eval/run_bodycomp.py [--cases ID ...] [--workers 2] [--full-ct]

Comp2Comp gets the annotated 5 mm slice itself. TotalSegmentator tissue_types is a 3D model, so it
gets the original CT within 150 mm of the slice, and its result is read at that position. That is
more than its 192 mm patch; --full-ct runs the whole CT instead, to check the crop is harmless.
Finished cases are kept. Writes data/saros/bodycomp/<case>/masks.npz.
"""

import argparse
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import numpy as np
import pandas as pd
import SimpleITK as sitk
from find_l3 import read_lps, z_positions
from smoke_test import disable_totalseg_stats, run

from ctmeasure.io import saros

ROOT = Path(__file__).resolve().parents[1]
MARGIN_MM = 150
TISSUES = {"sat": 1, "vat": 2, "muscle": 3}  # ids in TotalSegmentator's "tissue_types" task


def totalseg_slice(ct: sitk.Image, slice_mm: float, tmp: Path, full: bool) -> dict:
    z_mm = z_positions(ct)
    keep = np.flatnonzero(np.abs(z_mm - slice_mm) <= (np.inf if full else MARGIN_MM))
    first, last = int(keep[0]), int(keep[-1])
    sitk.WriteImage(ct[:, :, first : last + 1], str(tmp / "ct.nii"))
    start = time.monotonic()
    run("totalseg", "TotalSegmentator", "-i", tmp / "ct.nii", "-o", tmp / "tissue.nii", "--ml",
        "-ta", "tissue_types", "-d", "mps")  # fmt: skip
    seconds = time.monotonic() - start
    labels = sitk.GetArrayFromImage(read_lps(tmp / "tissue.nii"))
    if labels.shape != (last - first + 1, *ct.GetSize()[1::-1]):
        raise ValueError(f"mask {labels.shape} does not match the cropped CT")
    at_slice = labels[int(np.abs(z_mm[keep] - slice_mm).argmin())]
    masks = {f"totalseg_{name}": at_slice == value for name, value in TISSUES.items()}
    return masks | {"totalseg_seconds": seconds}


def comp2comp_slice(hu: np.ndarray, tmp: Path) -> dict:
    np.savez(tmp / "in.npz", hu=hu.astype(np.float32))
    start = time.monotonic()
    run("c2c", "python", ROOT / "envs/c2c/run.py", tmp / "in.npz", tmp / "out.npz",
        "--weights-dir", ROOT / "weights/c2c")  # fmt: skip
    seconds = time.monotonic() - start
    with np.load(tmp / "out.npz") as out:
        masks = {f"c2c_{name}": out[name] > 0 for name in ("muscle", "sat", "vat", "imat")}
    return masks | {"c2c_seconds": seconds}


def process(row, labels: Path, out: Path, full: bool) -> None:
    folder = ROOT / "data/saros/ct" / row.id
    case = saros.load_case(folder, labels)
    z = int(row.label_slice)
    ct = sitk.DICOMOrient(saros.read_dicom_series(folder), "LPS")
    with tempfile.TemporaryDirectory() as name:
        tmp = Path(name)
        result = comp2comp_slice(case.hu[z], tmp) | totalseg_slice(
            ct, row.label_slice_mm, tmp, full
        )
    out.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        out / "partial.npz", hu=case.hu[z].astype(np.float32), regions=case.regions[z],
        parts=case.parts[z], pixel_mm=case.spacing_mm[1:], **result,
    )  # fmt: skip
    (out / "partial.npz").replace(out / "masks.npz")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", nargs="+", help="only these cases")
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--full-ct", action="store_true", help="write to bodycomp_full instead")
    args = parser.parse_args()
    disable_totalseg_stats()
    out = ROOT / "data/saros" / ("bodycomp_full" if args.full_ct else "bodycomp")
    labels = {
        p.parent.name: p.parent for p in (ROOT / "data/saros/labels").rglob("body-parts.nii.gz")
    }
    table = pd.read_csv(ROOT / "manifests/saros_l3.csv")
    table = table[table.exclusion.isna()]
    table = table[table.id.isin(args.cases)] if args.cases else table
    todo = [r for r in table.itertuples() if not (out / r.id / "masks.npz").exists()]
    failed = []
    with ThreadPoolExecutor(args.workers) as pool:
        jobs = {pool.submit(process, r, labels[r.id], out / r.id, args.full_ct): r.id for r in todo}
        for number, job in enumerate(as_completed(jobs), 1):
            try:
                job.result()
                print(f"{number}/{len(todo)} {jobs[job]}", flush=True)
            except (RuntimeError, ValueError) as error:
                failed.append(jobs[job])
                print(f"{number}/{len(todo)} {jobs[job]} FAILED: {error}", flush=True)
    if failed:
        raise SystemExit(f"{len(failed)} cases failed, rerun to retry: {failed}")


if __name__ == "__main__":
    main()
