"""Step 3.1: download the key slices of the DeepLesion test split, about 1 GB instead of 238 GB.

    uv run python eval/download_deeplesion.py [--compare-with-nih 40]

Single images come from a third-party copy on Hugging Face, pinned to one commit, and each file is
checked against the checksum that server publishes. --compare-with-nih reads the same images out
of NIH's own zip files, a few pieces at a time, and compares every pixel. Finished files are kept.
Writes data/deeplesion/ and manifests/deeplesion.csv.
"""

import argparse
import hashlib
import io
import random
import time
import urllib.error
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
from skimage.io import imread

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/deeplesion"
COMMIT = "949d51d28ce34c598f1146c50a4c304a88cd4a28"  # branch Images_png
BASE = f"https://huggingface.co/datasets/farrell236/DeepLesion/resolve/{COMMIT}"
TEST = 3  # value of Train_Val_Test
# Links are in NIH's batch_download_zips.py. Pass their file names with --nih-zips.
NIH = "https://nihcc.box.com/shared/static/"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def published_checksum(url: str) -> str:
    """The server names the file's SHA-256 in the header of its redirect."""
    request = urllib.request.Request(url, method="HEAD")
    try:
        response = urllib.request.build_opener(NoRedirect).open(request, timeout=60)
    except urllib.error.HTTPError as redirect:
        if redirect.code not in (301, 302, 307, 308):
            raise
        response = redirect
    return (response.headers.get("X-Linked-Etag") or "").strip('"')


def local_path(name: str) -> Path:
    """000001_01_01_109.png is stored as 000001_01_01/109.png."""
    series, image = name.rsplit("_", 1)
    return OUT / "Images_png" / series / image


def fetch(name: str) -> tuple[str, str]:
    """(name, problem), with an empty problem if the file is there and verified."""
    path = local_path(name)
    if path.exists():
        return name, ""
    url = f"{BASE}/{path.relative_to(OUT)}"
    for attempt in range(6):
        try:
            expected = published_checksum(url)
            with urllib.request.urlopen(url, timeout=60) as response:
                content = response.read()
            if hashlib.sha256(content).hexdigest() != expected:
                raise OSError("checksum does not match")
            path.parent.mkdir(parents=True, exist_ok=True)
            partial = path.with_suffix(".partial")
            partial.write_bytes(content)
            partial.replace(path)
            return name, ""
        except urllib.error.HTTPError as error:
            problem = f"{error} (attempt {attempt + 1})"
            if error.code == 429:  # too many requests: wait as long as the server asks
                wait = error.headers.get("Retry-After", "")
                time.sleep(int(wait) + 1 if wait.isdigit() else 60)
        except OSError as error:
            problem = f"{error} (attempt {attempt + 1})"
    return name, problem


class RemoteFile(io.RawIOBase):
    """Read-only file over HTTP range requests, so zipfile can open a zip without the download."""

    def __init__(self, url: str):
        with self._get(url, "bytes=0-0") as response:
            self.url = response.url  # after redirects
            self.size = int(response.headers["Content-Range"].split("/")[1])
        self.position = 0

    @staticmethod
    def _get(url, span):
        return urllib.request.urlopen(
            urllib.request.Request(url, headers={"Range": span}), timeout=60
        )

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.position

    def seek(self, offset, whence=io.SEEK_SET):
        self.position = {0: 0, 1: self.position, 2: self.size}[whence] + offset
        return self.position

    def readinto(self, buffer):
        end = min(self.position + len(buffer), self.size)
        if end <= self.position:
            return 0
        with self._get(self.url, f"bytes={self.position}-{end - 1}") as response:
            if response.status != 206:
                raise OSError("server ignored the range request")
            data = response.read()
        buffer[: len(data)] = data
        self.position += len(data)
        return len(data)


def compare_zip(link: str, names: set[str], count: int) -> list[tuple[str, bool]]:
    with zipfile.ZipFile(io.BufferedReader(RemoteFile(NIH + link), 1 << 20)) as archive:
        members = {"_".join(Path(m).parts[-2:]): m for m in archive.namelist() if m.endswith("png")}
        shared = sorted(names & set(members))
        result = []
        for name in random.Random(0).sample(shared, min(count, len(shared))):
            original = imread(io.BytesIO(archive.read(members[name])))
            copy = imread(local_path(name))
            result.append((name, original.dtype == copy.dtype and np.array_equal(original, copy)))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compare-with-nih", type=int, metavar="N", help="compare N images")
    parser.add_argument("--nih-zips", nargs="+", default=[], help="file names of NIH's zip links")
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    info = OUT / "DL_info.csv"
    if not info.exists():
        main_branch = "https://huggingface.co/datasets/farrell236/DeepLesion/resolve/main"
        with urllib.request.urlopen(f"{main_branch}/DL_info.csv", timeout=60) as response:
            info.write_bytes(response.read())
    table = pd.read_csv(info)
    table = table[(table.Train_Val_Test == TEST) & (table.Possibly_noisy == 0)]
    names = sorted(table.File_name.unique())

    if args.compare_with_nih:
        each = -(-args.compare_with_nih // len(args.nih_zips))
        with ThreadPoolExecutor(4) as pool:
            jobs = pool.map(lambda z: compare_zip(z, set(names), each), args.nih_zips)
            results = [r for job in jobs for r in job]
        different = [name for name, same in results if not same]
        print(f"{len(results)} images compared with NIH's zips, different: {different}")
        return

    failed = []
    with ThreadPoolExecutor(4) as pool:
        for number, (name, problem) in enumerate(pool.map(fetch, names), 1):
            if problem:
                failed.append(name)
                print(name, "FAILED:", problem, flush=True)
            if number % 500 == 0:
                print(f"{number}/{len(names)}", flush=True)
    table.sort_values("File_name").to_csv(ROOT / "manifests/deeplesion.csv", index=False)
    print(f"{len(names) - len(failed)} of {len(names)} images here, {len(failed)} failed")
    if failed:
        raise SystemExit("rerun to retry")


if __name__ == "__main__":
    main()
