"""Download the selected SAROS CTs from NCI's public S3 buckets.

    uv run python eval/download_saros.py [--limit N]

Safe to stop and rerun: finished files are kept. Each file is checked against its S3 checksum and
each case against the slice count in the manifest. Cases download in a fixed random order, so a
partial download is still a fair sample.
"""

import argparse
import hashlib
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote
from urllib.request import urlopen

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
NS = {"s3": "http://s3.amazonaws.com/doc/2006-03-01/"}


def fetch(url: str, attempts: int = 4) -> bytes:
    for attempt in range(attempts):
        try:
            with urlopen(url, timeout=30) as response:
                return response.read()
        except OSError:
            if attempt == attempts - 1:
                raise
            time.sleep(2**attempt)


def list_objects(bucket: str, prefix: str) -> list[tuple[str, int, str]]:
    """(key, size, ETag) of every object under a prefix."""
    base = f"https://{bucket}.s3.amazonaws.com/?list-type=2&prefix={quote(prefix)}"
    objects, token = [], None
    while True:
        url = base + (f"&continuation-token={quote(token, safe='')}" if token else "")
        page = ET.fromstring(fetch(url))
        for item in page.findall("s3:Contents", NS):
            key, size, etag = (item.findtext(f"s3:{t}", None, NS) for t in ("Key", "Size", "ETag"))
            objects.append((key, int(size), etag.strip('"')))
        token = page.findtext("s3:NextContinuationToken", None, NS)
        if not token:
            return objects


def download_file(bucket: str, key: str, size: int, etag: str, folder: Path) -> int:
    path = folder / Path(key).name
    if path.exists() and path.stat().st_size == size:
        return 0
    data = fetch(f"https://{bucket}.s3.amazonaws.com/{quote(key)}")
    # The ETag is the MD5 unless the object was uploaded in parts, when it contains a dash.
    if len(data) != size or ("-" not in etag and hashlib.md5(data).hexdigest() != etag):
        raise OSError(f"{key}: download does not match S3 size or checksum")
    partial = path.with_suffix(".part")
    partial.write_bytes(data)
    partial.replace(path)
    return size


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", default=ROOT / "manifests/saros.csv")
    parser.add_argument("--out", type=Path, default=ROOT / "data/saros/ct")
    parser.add_argument("--limit", type=int, help="only the first N cases of the random order")
    parser.add_argument("--workers", type=int, default=32)
    args = parser.parse_args()

    cases = pd.read_csv(args.manifest).query("selected").sample(frac=1, random_state=0)
    cases = cases.head(args.limit) if args.limit else cases
    failed, total, start = [], 0, time.monotonic()
    with ThreadPoolExecutor(args.workers) as pool:
        for number, case in enumerate(cases.itertuples(), 1):
            folder = args.out / case.id
            folder.mkdir(parents=True, exist_ok=True)
            try:
                objects = list_objects(case.aws_bucket, f"{case.crdc_series_uuid}/")
                if len(objects) != case.instanceCount:
                    raise OSError(f"{len(objects)} files on S3, expected {case.instanceCount}")
                jobs = [pool.submit(download_file, case.aws_bucket, *o, folder) for o in objects]
                total += sum(job.result() for job in jobs)
            except OSError as error:
                failed.append(case.id)
                print(f"{case.id} FAILED: {error}", flush=True)
                continue
            rate = total / 1e6 / (time.monotonic() - start)
            print(
                f"{number}/{len(cases)} {case.id} {len(objects)} files, {rate:.1f} MB/s", flush=True
            )
    if failed:
        raise SystemExit(f"{len(failed)} cases failed, rerun to retry: {failed}")
    print("all complete")


if __name__ == "__main__":
    main()
