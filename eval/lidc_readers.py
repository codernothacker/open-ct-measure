"""Steps 3.8 to 3.10: how much do radiologists differ from each other on LIDC-IDRI nodules?

    uv run python eval/lidc_readers.py [--limit N]

Uses only the readers' outlines, which come with pylidc, so no images are needed.
- Nodules: pylidc's own grouping, keeping groups of 3 or 4 outlines from different readers.
- Slice: the one with the largest area that at least half of the readers outlined.
- Scans whose outlines pylidc cannot sort into nodules are skipped and counted.
- A reader who did not outline the nodule on that slice counts as Dice 0 and has no diameter.

Writes manifests/lidc_nodules.csv (one row per nodule), results/lesions/lidc_reader_pairs.csv and
data/lidc/readers/<nodule>.npz (each reader's mask on that slice, on the full image grid).
"""

import argparse
import warnings
from concurrent.futures import ProcessPoolExecutor
from importlib import import_module
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd

from ctmeasure.bodycomp.metrics import dice
from ctmeasure.lesions.recist import measure_recist

ROOT = Path(__file__).resolve().parents[1]
MASKS = ROOT / "data/lidc/readers"
SHAPE = (512, 512)


def long_axis(mask: np.ndarray, pixel_mm: float) -> float:
    return measure_recist(mask, (pixel_mm, pixel_mm)).long_axis_mm if mask.any() else np.nan


def read_scan(scan_id: int) -> tuple[list[dict], list[dict]]:
    """(nodules, reader pairs) of one scan."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # pylidc uses the old pkg_resources
        import pylidc
        from pylidc.utils import consensus

    # pylidc.Scan is the class; the exception lives in the module of the same name.
    cluster_error = import_module("pylidc.Scan").ClusterError
    scan = pylidc.query(pylidc.Scan).filter(pylidc.Scan.id == scan_id).one()
    nodules, pairs = [], []
    try:
        clusters = scan.cluster_annotations(verbose=False)
    except cluster_error:  # over four outlines that cannot be split into nodules
        return None, []
    for number, outlines in enumerate(clusters):
        if len(outlines) not in (3, 4):
            continue
        agreed, box, masks = consensus(outlines, clevel=0.5)
        areas = agreed.sum(axis=(0, 1))
        if not areas.any():
            continue
        k = int(areas.argmax())
        # pylidc's axes are image row, image column and slice number in the scan.
        rows, columns, slices = box
        z_mm = float(scan.slice_zvals[slices.start + k])
        name = f"{scan.patient_id}_{scan.id}_{number}"
        full = np.zeros((len(outlines), *SHAPE), bool)
        full[:, rows, columns] = np.stack([mask[:, :, k] for mask in masks])
        agreed_full = np.zeros(SHAPE, bool)
        agreed_full[rows, columns] = agreed[:, :, k]
        MASKS.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(MASKS / f"{name}.npz", readers=full, agreed=agreed_full)
        axes = [long_axis(mask, scan.pixel_spacing) for mask in full]
        nodules.append({
            "nodule": name, "patient": scan.patient_id, "series_uid": scan.series_instance_uid,
            "z_mm": z_mm, "pixel_mm": scan.pixel_spacing, "slice_mm": scan.slice_thickness,
            "readers": len(outlines), "readers_on_slice": int(np.isfinite(axes).sum()),
            "agreed_long_mm": long_axis(agreed_full, scan.pixel_spacing),
        })  # fmt: skip
        for a, b in combinations(range(len(outlines)), 2):
            pairs.append({
                "nodule": name, "patient": scan.patient_id, "dice": dice(full[a], full[b]),
                "long_a": axes[a], "long_b": axes[b],
            })  # fmt: skip
    return nodules, pairs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, help="only the first N scans")
    args = parser.parse_args()
    import pylidc

    scans = [i for (i,) in pylidc.query(pylidc.Scan.id).order_by(pylidc.Scan.id)][: args.limit]
    nodules, pairs, skipped = [], [], 0
    with ProcessPoolExecutor(3) as pool:
        for found, compared in pool.map(read_scan, scans, chunksize=10):
            if found is None:
                skipped += 1
                continue
            nodules += found
            pairs += compared
    out = ROOT / "results/lesions"
    out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(nodules).round(4).to_csv(ROOT / "manifests/lidc_nodules.csv", index=False)
    pd.DataFrame(pairs).round(4).to_csv(out / "lidc_reader_pairs.csv", index=False)
    patients = {nodule["patient"] for nodule in nodules}
    print(f"{len(nodules)} nodules from {len(patients)} patients, {skipped} scans skipped")


if __name__ == "__main__":
    main()
