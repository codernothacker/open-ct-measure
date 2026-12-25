"""Step 4.1: liver and spleen with TotalSegmentator, on MSD and on SAROS scans without contrast.

    uv run python eval/run_organs.py {msd,saros} [--cases ID ...]

Runs the normal 1.5 mm model. The numbers are taken from the masks here and not with its own
--statistics, because the density needs the shrunk mask. Rules, fixed before any result was seen:
- MSD liver: the reference is liver and tumour together, because the liver's volume includes them.
- Volumes are not used when the organ reaches the end of the scan; density still is.
- SAROS: only scans with measured contrast "no" (step 2.7). There is no organ label there.
Finished cases are kept. Writes data/organs/<set>/<case>.json.
"""

import argparse
import json
import tempfile
import time
from pathlib import Path

import numpy as np
import pandas as pd
import SimpleITK as sitk
from find_l3 import read_lps
from smoke_test import disable_totalseg_stats, run

from ctmeasure.bodycomp.metrics import dice
from ctmeasure.io import saros
from ctmeasure.organs.measure import density, touches_end, volume_ml

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/organs"
MSD = ROOT / "data/msd"
ORGANS = {"spleen": 1, "liver": 5}  # ids in TotalSegmentator's "total" task


def segment(ct: sitk.Image) -> np.ndarray:
    with tempfile.TemporaryDirectory() as name:
        tmp = Path(name)
        sitk.WriteImage(ct, str(tmp / "ct.nii"))
        run("totalseg", "TotalSegmentator", "-i", tmp / "ct.nii", "-o", tmp / "out.nii", "--ml",
            "-rs", *ORGANS, "-d", "mps")  # fmt: skip
        masks = sitk.GetArrayFromImage(read_lps(tmp / "out.nii"))
    if masks.shape != ct.GetSize()[::-1]:
        raise ValueError(f"mask {masks.shape} does not match the CT {ct.GetSize()[::-1]}")
    return masks


def measure(hu: np.ndarray, mask: np.ndarray, voxel_mm) -> dict:
    return {
        "volume_ml": volume_ml(mask, voxel_mm),
        "cut_off": touches_end(mask),
        **density(hu, mask, voxel_mm),
    }


def process(ct: sitk.Image, label: np.ndarray | None, labelled: str | None) -> dict:
    hu, voxel_mm = sitk.GetArrayFromImage(ct), ct.GetSpacing()[::-1]
    started = time.perf_counter()
    masks = segment(ct)
    result = {"seconds": round(time.perf_counter() - started, 1), "voxel_mm": voxel_mm}
    for organ, value in ORGANS.items():
        result[organ] = measure(hu, masks == value, voxel_mm)
    if label is not None:
        result["labelled"] = labelled
        result["label"] = measure(hu, label, voxel_mm)
        result["dice"] = dice(masks == ORGANS[labelled], label)
    return result


def msd_jobs():
    table = pd.read_csv(ROOT / "manifests/msd.csv")
    for row in table[table.selected].sort_values("organ", ascending=False).itertuples():
        yield row.id, (MSD / row.organ, row.organ)


def saros_jobs():
    table = pd.read_csv(ROOT / "manifests/saros_aorta.csv")
    for case in table[table.contrast_measured == "no"].id:
        yield case, None


def load(case: str, source):
    if source is None:
        folder = ROOT / "data/saros/ct" / case
        return sitk.DICOMOrient(saros.read_dicom_series(folder), "LPS"), None, None
    folder, organ = source
    ct, label = (read_lps(folder / part / f"{case}.nii.gz") for part in ("images", "labels"))
    same = ct.GetSize() == label.GetSize() and np.allclose(
        ct.GetOrigin(), label.GetOrigin(), atol=0.1
    )
    if not same:
        raise ValueError("the label is not on the CT's grid")
    return ct, sitk.GetArrayFromImage(label) > 0, organ


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("set", choices=["msd", "saros"])
    parser.add_argument("--cases", nargs="+", help="only these cases")
    args = parser.parse_args()
    disable_totalseg_stats()
    out = OUT / args.set
    out.mkdir(parents=True, exist_ok=True)
    jobs = list(msd_jobs() if args.set == "msd" else saros_jobs())
    jobs = [j for j in jobs if not args.cases or j[0] in args.cases]
    failed = []
    for number, (case, source) in enumerate(jobs, 1):
        path = out / f"{case}.json"
        if path.exists():
            continue
        try:
            result = {"id": case, **process(*load(case, source))}
            path.write_text(json.dumps(result))
            print(f"{number}/{len(jobs)} {case} {result['seconds']} s", flush=True)
        except (RuntimeError, ValueError) as error:
            failed.append(case)
            print(f"{number}/{len(jobs)} {case} FAILED: {error}", flush=True)
    if failed:
        raise SystemExit(f"{len(failed)} cases failed, rerun to retry: {failed}")


if __name__ == "__main__":
    main()
