"""Step 4.2: labelled liver and spleen scans from the Medical Segmentation Decathlon.

    uv run python eval/download_msd.py [--list]

The liver archive is 29 GB, but a tar file is a plain list of files, so single scans can be read
out of it. --list walks through both archives and writes manifests/msd.csv: every labelled scan,
where it sits in the archive, and if it is selected. All 41 spleen scans are used and 40 random
liver scans (fixed seed, drawn before any result). Finished files are kept.
Writes data/msd/<organ>/{images,labels}/<case>.nii.gz.
"""

import argparse
import gzip
import shutil
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd
import requests
from urllib3.util.retry import Retry

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/msd"
MANIFEST = ROOT / "manifests/msd.csv"
URL = "https://msd-for-monai.s3-us-west-2.amazonaws.com/{}.tar"
TASKS = {"liver": "Task03_Liver", "spleen": "Task09_Spleen"}
LIVER_CASES, SEED = 40, 2026
CHUNK = 4 * 2**20
MIN_FREE_GB = 8
local = threading.local()


def get(url: str, start: int, size: int) -> bytes:
    if not hasattr(local, "session"):
        local.session = requests.Session()
        retry = Retry(8, backoff_factor=0.5, status_forcelist=(500, 502, 503))
        local.session.mount("https://", requests.adapters.HTTPAdapter(max_retries=retry))
    for attempt in range(5):
        try:
            headers = {"Range": f"bytes={start}-{start + size - 1}"}
            response = local.session.get(url, headers=headers, timeout=60)
            response.raise_for_status()
            if response.status_code != 206:
                raise RuntimeError("the server ignored the byte range")
            return response.content
        except (
            requests.ConnectionError,
            requests.Timeout,
            requests.exceptions.ChunkedEncodingError,
        ):
            if attempt == 4:
                raise


def parse_headers(block: bytes) -> tuple[list[tuple[str, int, int]], int, bool]:
    """Files whose headers are in this block, where the next header starts, and if it is the end."""
    found, at = [], 0
    while at + 512 <= len(block):
        header = block[at : at + 512]
        if header[0] == 0:
            return found, at, True
        name, field = header[:100].rstrip(b"\0").decode(), header[124:136]
        # Sizes are octal text, or binary with the top bit set for very large files.
        big = field[0] & 0x80
        size = int.from_bytes(field[1:], "big") if big else int(field.strip(b"\0 ") or b"0", 8)
        found.append((name, at + 512, size))
        at += 512 + -(-size // 512) * 512
    return found, at, False


def list_archive(organ: str) -> pd.DataFrame:
    url, files, start, end = URL.format(TASKS[organ]), {}, 0, False
    while not end:
        found, step, end = parse_headers(get(url, start, 4096))
        files |= {name.removeprefix("./"): (start + at, size) for name, at, size in found}
        start += step
    rows = []
    for name, (at, size) in files.items():
        folder, _, file = name.rpartition("/")
        if not folder.endswith("labelsTr") or file.startswith(".") or not file.endswith(".nii.gz"):
            continue
        image = files[f"{TASKS[organ]}/imagesTr/{file}"]
        rows.append([organ, file.removesuffix(".nii.gz"), *image, at, size])
    columns = ["organ", "id", "image_start", "image_bytes", "label_start", "label_bytes"]
    table = pd.DataFrame(rows, columns=columns).sort_values("id").reset_index(drop=True)
    count = LIVER_CASES if organ == "liver" else len(table)
    table["selected"] = table.index.isin(table.sample(count, random_state=SEED).index)
    return table


def download(url: str, start: int, size: int, path: Path, pool: ThreadPoolExecutor) -> None:
    if path.exists():
        return
    if shutil.disk_usage(ROOT).free < MIN_FREE_GB * 1e9 + size:
        raise SystemExit(f"stopped: less than {MIN_FREE_GB} GB of disk space would be left")
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + ".part")
    parts = pool.map(lambda at: get(url, start + at, min(CHUNK, size - at)), range(0, size, CHUNK))
    with partial.open("wb") as file:
        for part in parts:
            file.write(part)
    with gzip.open(partial) as file:  # reads to the end, which checks the file's own checksum
        while file.read(2**24):
            pass
    partial.replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--list", action="store_true", help="write the manifest again")
    args = parser.parse_args()
    if args.list or not MANIFEST.exists():
        with ThreadPoolExecutor(2) as pool:
            pd.concat(pool.map(list_archive, TASKS)).to_csv(MANIFEST, index=False)
    table = pd.read_csv(MANIFEST)
    table = table[table.selected].sort_values("organ", ascending=False)  # spleen first, it is small
    with ThreadPoolExecutor(8) as pool:
        for number, row in enumerate(table.itertuples(), 1):
            url, folder = URL.format(TASKS[row.organ]), OUT / row.organ
            name = f"{row.id}.nii.gz"
            download(url, row.label_start, row.label_bytes, folder / "labels" / name, pool)
            download(url, row.image_start, row.image_bytes, folder / "images" / name, pool)
            print(f"{number}/{len(table)} {row.id}", flush=True)


if __name__ == "__main__":
    main()
