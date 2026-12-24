"""Step 3.11: download only the CT slice of each LIDC-IDRI nodule, from NCI's public S3 bucket.

    uv run python eval/download_lidc_slices.py [--patients 125]

File names say nothing about the position, so the first 16 KB of every file in a scan is read to
find the slice at the nodule's height, and only that file is downloaded in full. The patients are
a fixed random sample. Finished slices are kept. Writes data/lidc/slices/<nodule>.npz (HU).
"""

import argparse
import io
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote

import numpy as np
import pandas as pd
import pydicom
import requests
from download_saros import list_objects

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/lidc/slices"
SEED = 2026
HEADER_BYTES = 16_384
TOLERANCE_MM = 0.05
local = threading.local()


def get(bucket: str, key: str, size: int | None = None) -> bytes:
    if not hasattr(local, "session"):
        local.session = requests.Session()  # keeps the connection open between files
        retry = requests.adapters.HTTPAdapter(max_retries=4)
        local.session.mount("https://", retry)
    headers = {"Range": f"bytes=0-{size - 1}"} if size else {}
    url = f"https://{bucket}.s3.amazonaws.com/{quote(key)}"
    response = local.session.get(url, headers=headers, timeout=30)
    response.raise_for_status()
    return response.content


def height(bucket: str, key: str) -> float:
    header = pydicom.dcmread(
        io.BytesIO(get(bucket, key, HEADER_BYTES)), stop_before_pixels=True,
        specific_tags=["ImagePositionPatient"], force=True,
    )  # fmt: skip
    return float(header.ImagePositionPatient[2])


def save_slice(bucket: str, key: str, nodule) -> None:
    ds = pydicom.dcmread(io.BytesIO(get(bucket, key)))
    if ds.SeriesInstanceUID != nodule.series_uid:
        raise ValueError(f"{nodule.nodule}: wrong series")
    if not np.allclose(ds.PixelSpacing, nodule.pixel_mm, atol=1e-3):
        raise ValueError(f"{nodule.nodule}: pixel spacing differs from pylidc")
    # Face down turns the image by 180 degrees. The outlines are in image pixels, so they still fit.
    if not np.allclose(np.abs(ds.ImageOrientationPatient), [1, 0, 0, 0, 1, 0], atol=1e-3):
        raise ValueError(f"{nodule.nodule}: image is tilted")
    hu = ds.pixel_array * float(ds.RescaleSlope) + float(ds.RescaleIntercept)
    np.savez_compressed(OUT / f"{nodule.nodule}.npz", hu=hu.astype(np.float32))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--patients", type=int, default=125)
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    nodules = pd.read_csv(ROOT / "manifests/lidc_nodules.csv")
    patients = np.random.default_rng(SEED).permutation(np.sort(nodules.patient.unique()))
    nodules = nodules[nodules.patient.isin(patients[: args.patients])]
    index = pd.read_parquet(
        ROOT / "data/idc/idc_index_26.0.0.parquet",
        columns=["SeriesInstanceUID", "series_aws_url", "license_short_name"],
    ).set_index("SeriesInstanceUID")
    problems = []
    with ThreadPoolExecutor(32) as pool:
        for number, (series, group) in enumerate(nodules.groupby("series_uid"), 1):
            group = [n for n in group.itertuples() if not (OUT / f"{n.nodule}.npz").exists()]
            if not group:
                continue
            bucket, prefix = index.series_aws_url[series].removeprefix("s3://").split("/", 1)
            keys = [key for key, _, _ in list_objects(bucket, prefix.rstrip("*"))]
            z_mm = np.array(list(pool.map(lambda key, b=bucket: height(b, key), keys)))
            for nodule in group:
                match = np.flatnonzero(np.abs(z_mm - nodule.z_mm) < TOLERANCE_MM)
                if len(match) != 1:
                    problems.append(f"{nodule.nodule}: {len(match)} slices at {nodule.z_mm} mm")
                    continue
                try:
                    save_slice(bucket, keys[match[0]], nodule)
                except ValueError as error:
                    problems.append(str(error))
            if number % 10 == 0:
                print(f"{number} scans", flush=True)
    found = sum((OUT / f"{name}.npz").exists() for name in nodules.nodule)
    print(f"{found} of {len(nodules)} slices here. Problems: {problems}")
    print(
        "licenses:", index.license_short_name[nodules.series_uid.unique()].value_counts().to_dict()
    )


if __name__ == "__main__":
    main()
