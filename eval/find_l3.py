"""Step 2.2 and 2.3: find L3 in each downloaded SAROS CT and pick the annotated slice to evaluate.

    uv run python eval/find_l3.py [--limit N] [--full-body-check CASE]

TotalSegmentator labels L2 to L4 on the original CT, then its vertebral body model runs on a crop
around L3. The middle of the body picks the slice, because the middle of the whole vertebra is
pulled down by the spinous process. Safe to stop and rerun: finished cases are kept, and cases
that are still downloading are left for the next run. Masks are cached, so after a rule change
delete the l3.json files and rerun: only the decision is computed again.

Writes data/saros/l3/<case>/ and manifests/saros_l3.csv.
"""

import argparse
import json
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import numpy as np
import pandas as pd
import SimpleITK as sitk
from smoke_test import disable_totalseg_stats, run

from ctmeasure.bodycomp.l3 import body_problem, levels_plausible, pick_l3_slice
from ctmeasure.io import saros

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/saros/l3"
LEVELS = {"L4": 28, "L3": 29, "L2": 30}  # ids in TotalSegmentator's "total" task
BODY = 1  # id in its "vertebrae_body" task
MARGIN_MM = 60
EDGE_MM = 5
MAX_GAP_RATIO = 1.5  # more than this between two slices means some are missing


def z_positions(image: sitk.Image) -> np.ndarray:
    """Position of each slice along the patient axis. Refuses tilted volumes."""
    direction = np.reshape(image.GetDirection(), (3, 3))
    if not np.allclose(direction, np.eye(3), atol=1e-3):
        raise ValueError(f"volume is not axis-aligned: {direction.round(3).tolist()}")
    return image.GetOrigin()[2] + image.GetSpacing()[2] * np.arange(image.GetSize()[2])


def read_lps(path: Path) -> sitk.Image:
    return sitk.DICOMOrient(sitk.ReadImage(str(path)), "LPS")


def segment_body(ct: sitk.Image, l3: np.ndarray, margin_mm: float | None, tmp: Path) -> np.ndarray:
    """Vertebral body mask on the CT grid, from a crop around L3 (or the whole CT if None)."""
    crop = tuple(slice(0, n) for n in l3.shape)
    if margin_mm is not None:
        spacing = ct.GetSpacing()[::-1]
        crop = tuple(
            slice(max(int(i.min() - margin_mm / s), 0), min(int(i.max() + margin_mm / s) + 1, n))
            for i, s, n in zip(np.nonzero(l3), spacing, l3.shape, strict=True)
        )
    z, y, x = crop
    sitk.WriteImage(ct[x, y, z], str(tmp / "crop.nii"))
    run("totalseg", "TotalSegmentator", "-i", tmp / "crop.nii", "-o", tmp / "body.nii",
        "-ta", "vertebrae_body", "--ml", "-d", "mps")  # fmt: skip
    body = np.zeros(l3.shape, bool)
    body[crop] = sitk.GetArrayFromImage(read_lps(tmp / "body.nii")) == BODY
    return body


def segment(case_id: str, ct: sitk.Image, margin_mm: float | None) -> tuple:
    """(level ids, all vertebral bodies near L3) on the CT grid, cached for the normal margin."""
    cache = OUT / case_id / "masks.npz"
    if margin_mm == MARGIN_MM and cache.exists():
        with np.load(cache) as saved:
            return saved["levels"], saved["bodies"]
    with tempfile.TemporaryDirectory() as name:
        tmp = Path(name)
        sitk.WriteImage(ct, str(tmp / "ct.nii"))
        run("totalseg", "TotalSegmentator", "-i", tmp / "ct.nii", "-o", tmp / "levels.nii", "--ml",
            "-rs", *(f"vertebrae_{level}" for level in LEVELS), "-d", "mps")  # fmt: skip
        levels = sitk.GetArrayFromImage(read_lps(tmp / "levels.nii")).astype(np.uint8)
        if levels.shape != ct.GetSize()[::-1]:
            raise ValueError(f"mask {levels.shape} does not match CT {ct.GetSize()[::-1]}")
        l3 = levels == LEVELS["L3"]
        bodies = segment_body(ct, l3, margin_mm, tmp) if l3.any() else l3
    if margin_mm == MARGIN_MM:
        cache.parent.mkdir(parents=True, exist_ok=True)
        partial = cache.with_name("partial.npz")
        np.savez_compressed(partial, levels=levels, bodies=bodies)
        partial.replace(cache)
    return levels, bodies


def whole_in_scan(body: np.ndarray, z_mm: np.ndarray) -> bool:
    """False if the body is absent or cut off, when its middle says nothing about the gaps.

    TotalSegmentator often leaves the last slices of a scan empty, so close to the edge counts.
    """
    found = z_mm[body.any(axis=(1, 2))]
    if not len(found):
        return False
    return bool(found.min() - z_mm.min() > EDGE_MM and z_mm.max() - found.max() > EDGE_MM)


def process(case_id: str, labels: Path, margin_mm: float | None = MARGIN_MM) -> tuple[dict, dict]:
    """(result row, arrays for the review picture)."""
    start = time.monotonic()
    ct = sitk.DICOMOrient(saros.read_dicom_series(ROOT / "data/saros/ct" / case_id), "LPS")
    row = {"id": case_id, "exclusion": "", "slice_mm": ct.GetSpacing()[2]}
    row["largest_gap_ratio"] = saros.largest_gap_ratio(ROOT / "data/saros/ct" / case_id)
    if row["largest_gap_ratio"] > MAX_GAP_RATIO:
        return {**row, "exclusion": "MISSING_SLICES"}, {}
    z_mm = z_positions(ct)
    levels, bodies = segment(case_id, ct, margin_mm)
    l3 = levels == LEVELS["L3"]
    row["l3_ml"] = l3.sum() * np.prod(ct.GetSpacing()) / 1000
    if not l3.any():
        return {**row, "exclusion": "L3_NOT_FOUND"}, {}
    body = bodies & l3
    if not body.any():
        return {**row, "exclusion": "L3_BODY_NOT_FOUND"}, {}
    middles = {
        name: float(z_mm[np.nonzero((levels == value) & bodies)[0]].mean())
        for name, value in LEVELS.items()
        if whole_in_scan((levels == value) & bodies, z_mm) or name == "L3"
    }
    rows = np.flatnonzero(body.any(axis=(1, 2)))

    case = saros.load_case(ROOT / "data/saros/ct" / case_id, labels)
    label_mm = z_positions(read_lps(labels / "body-regions.nii.gz"))
    pick = pick_l3_slice(body, z_mm, label_mm[case.annotated])
    row |= {
        "l3_body_ml": body.sum() * np.prod(ct.GetSpacing()) / 1000,
        "l3_middle_mm": pick.middle_mm,
        "l3_low_mm": pick.low_mm,
        "l3_high_mm": pick.high_mm,
        "whole_vertebra_shift_mm": float(z_mm[np.nonzero(l3)[0]].mean() - pick.middle_mm),
        "levels_found": " ".join(middles),
        "level_problem": body_problem(levels, bodies, LEVELS["L3"], pick, z_mm)
        or ("" if levels_plausible(middles) else "gaps between L2, L3 and L4 are implausible"),
        "touches_scan_edge": bool(rows[0] == 0 or rows[-1] == len(z_mm) - 1),
    }
    middle = int(np.abs(z_mm - pick.middle_mm).argmin())
    x = int(np.median(np.nonzero(body)[2]))
    view = {
        "sagittal": sitk.GetArrayViewFromImage(ct)[:, :, x].astype(np.int16),
        "sagittal_levels": levels[:, :, x].astype(np.uint8),
        "sagittal_body": body[:, :, x],
        "z_mm": z_mm,
        "y_mm": ct.GetSpacing()[1],
    }
    if pick.index is None:
        row["exclusion"] = "NO_ANNOTATED_L3_SLICE"
    else:
        z = int(case.annotated[pick.index])
        source = int(np.abs(z_mm - label_mm[z]).argmin())
        row |= {
            "label_slice": z,
            "label_slice_mm": float(label_mm[z]),
            "offset_mm": pick.offset_mm,
            # Independent check: the annotators should have called these pixels bone.
            "body_labelled_bone": float((case.regions[z][body[source]] == saros.BONE).mean())
            if body[source].any()
            else 0.0,
        }
        view |= {"axial": case.hu[z].astype(np.int16), "axial_regions": case.regions[z]}
    # The most basic problem wins: a wrong or partial L3 makes the slice choice meaningless.
    if row["touches_scan_edge"]:
        row["exclusion"] = "L3_CUT_OFF"
    elif row["level_problem"]:
        row["exclusion"] = "L3_LEVEL_UNCLEAR"
    row["ct_slice_at_middle"] = middle
    row["seconds"] = time.monotonic() - start
    return row, view


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, help="only the first N cases of the random order")
    parser.add_argument("--cases", nargs="+", help="only these cases")
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--full-body-check", metavar="CASE", help="compare crop with whole CT")
    args = parser.parse_args()
    disable_totalseg_stats()
    labels = {
        p.parent.name: p.parent for p in (ROOT / "data/saros/labels").rglob("body-parts.nii.gz")
    }
    if args.full_body_check:
        case = args.full_body_check
        for margin in (MARGIN_MM, None):
            print(margin, process(case, labels[case], margin)[0], flush=True)
        return

    cases = pd.read_csv(ROOT / "manifests/saros.csv").query("selected")
    cases = cases.sample(frac=1, random_state=0)
    cases = cases.head(args.limit) if args.limit else cases
    cases = cases[cases.id.isin(args.cases)] if args.cases else cases
    failed, waiting, ready = [], [], []
    for case in cases.itertuples():
        if (OUT / case.id / "l3.json").exists():
            continue
        files = list((ROOT / "data/saros/ct" / case.id).glob("*.dcm"))
        (ready if len(files) == case.instanceCount else waiting).append(case.id)
    with ThreadPoolExecutor(args.workers) as pool:
        jobs = {pool.submit(process, case_id, labels[case_id]): case_id for case_id in ready}
        for number, job in enumerate(as_completed(jobs), 1):
            case_id = jobs[job]
            try:
                row, view = job.result()
            except (RuntimeError, ValueError) as error:
                failed.append(case_id)
                print(f"{number}/{len(ready)} {case_id} FAILED: {error}", flush=True)
                continue
            folder = OUT / case_id
            folder.mkdir(parents=True, exist_ok=True)
            np.savez_compressed(folder / "view.npz", **view)
            (folder / "l3.json").write_text(json.dumps(row, indent=1, default=float))
            print(
                f"{number}/{len(ready)} {case_id} {row['exclusion'] or 'ok'} "
                f"offset {row.get('offset_mm', float('nan')):.1f} mm, "
                f"{row.get('seconds', 0):.0f} s",
                flush=True,
            )

    rows = [json.loads(p.read_text()) for p in sorted(OUT.glob("*/l3.json"))]
    if rows:
        pd.DataFrame(rows).round(3).to_csv(ROOT / "manifests/saros_l3.csv", index=False)
    print(f"{len(rows)} done, {len(waiting)} not downloaded yet, {len(failed)} failed: {failed}")


if __name__ == "__main__":
    main()
