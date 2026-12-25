"""Download the weights the service needs, and check them against docs/VERSIONS.md.

    make weights

About 1.5 GB. None of them needs a licence key. Finished files are kept.
"""

import hashlib
import os
import shutil
import subprocess
from pathlib import Path

import requests

from ctmeasure.service.models import HOME, disable_usage_statistics

FILES = {
    "c2c/stanford_v0.0.1.h5": (
        "https://huggingface.co/stanfordmimi/stanford_abct_v0.0.1/resolve/main/stanford_v0.0.1.h5",
        "5b49c0f215865476ac6e4511e582fd48d3d6216a7c49c2b996ba216bf6f9e29f",
    ),
    "medsam/medsam_vit_b.pth": (
        "https://zenodo.org/records/10689643/files/medsam_vit_b.pth",
        "34b34b78c1d18cb8c6bf84cf9c00e135d6d6c965699f3c0e31ef1bc9dcb5be74",
    ),
}
# TotalSegmentator tasks: organs, vertebrae, aorta, 6 mm crop, vertebral bodies.
TASKS = {
    291: "98c429f89fd9b3b08890fbb2b4c08c365ad4655fdcadb45efaa29380129fd890",
    292: "7022f71829ef00aa14d790a7667bc18eb1691f2fe5b0a38c475862abc84c2457",
    293: "189010ac67fec3f1704df7547306d0067eabaaf620e0a46a1bdd183afa0800e4",
    298: "3489323a4b759506ab46b489eb78b72142f2143aea6e6d828604d754bd7a9270",
    305: "dfa728d147ef64c531be3eea21ef06c8bd1bedeba8d33146ac3bd7a03c73d968",
}


def check(path: Path, expected: str) -> None:
    with path.open("rb") as file:
        found = hashlib.file_digest(file, "sha256").hexdigest()
    if found != expected:
        raise SystemExit(f"{path} has the wrong checksum: {found}. Delete it and try again.")
    print(f"ok  {path.relative_to(HOME)}", flush=True)


def main():
    disable_usage_statistics()
    for name, (url, expected) in FILES.items():
        path = HOME / "weights" / name
        if not path.exists():
            print(f"downloading {name}", flush=True)
            path.parent.mkdir(parents=True, exist_ok=True)
            partial = path.with_name(path.name + ".part")
            with requests.get(url, stream=True, timeout=60) as response:
                response.raise_for_status()
                with partial.open("wb") as file:
                    shutil.copyfileobj(response.raw, file, 2**20)
            partial.replace(path)
        check(path, expected)
    results = HOME / "weights/totalseg/nnunet/results"
    python = HOME / "envs/totalseg/.venv/bin/python"
    environ = {**os.environ, "TOTALSEG_HOME_DIR": str(HOME / "weights/totalseg")}
    for task, expected in TASKS.items():
        code = f"from totalsegmentator.libs import download_pretrained_weights as d; d({task})"
        subprocess.run([str(python), "-c", code], check=True, env=environ)
        (path,) = results.glob(f"Dataset{task}_*/*/fold_0/checkpoint_final.pth")
        check(path, expected)


if __name__ == "__main__":
    main()
