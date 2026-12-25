"""Step 5.6: seconds and peak memory of the service's models on a rented GPU and on CPU cores.

    MODAL_PROFILE=<your profile> modal run eval/modal_speed.py [--cases case_690] [--kinds t4,cpu]
    uv run python eval/modal_speed.py        # only recompute results/service/cost.csv

Needs the modal package and an account. Everything is ephemeral: nothing stays deployed. Three
public SAROS scans go up without names or headers. Package versions come from envs/*/uv.lock and
weights are checked against docs/VERSIONS.md.
- totalseg_total: one call for L2 to L4, liver, spleen and aorta on the whole CT.
- totalseg_body: the vertebral body model on 60 mm either side of the L3 slice, full width.
- comp2comp: one slice, always on the CPU, because it is that small.
- medsam: one slice with a 50 mm box in the middle; only the time matters, not the mask.
TotalSegmentator's tissue_types is not measured here: it needs a personal license key, which stays
on the owner's machine. Times are for the whole command, with starting it and loading weights, one
command at a time. Run 1 is the first in its container for that model, run 2 the same again. On
the CPU only the smallest scan is repeated. Every scan gets a fresh container. Memory is the rise
in the container's use while the command runs, without file cache; pages that helper processes
share count once. GPU memory is the peak of the whole GPU.
Writes results/service/speed_modal.csv (replacing it) and cost.csv.
"""

import io
import json
import os
import subprocess
import tempfile
import threading
import time
from pathlib import Path

try:
    import modal
except ImportError:  # the cost table needs no modal
    modal = None

ROOT = Path(__file__).resolve().parents[1] if len(Path(__file__).parents) > 1 else Path("/")
OUT = ROOT / "results/service"
CASES = "case_619,case_690,case_749"
CPU_REPEAT = "case_690"  # the smallest scan; repeating the others would only cost money
CORES = {"t4": 4, "a10": 4, "cpu": 8}  # physical cores; Modal counts one as two vCPU
MEMORY_GB = 16
# USD per second, https://modal.com/pricing, read 2026-12-25.
PRICE_PAGE, PRICE_DATE = "https://modal.com/pricing", "2026-12-25"
PRICE = {"t4": 0.000150, "a10": 0.000275, "cpu": 0.0, "core": 0.0000131, "gib": 0.00000222}
HASHES = {
    "291": "98c429f89fd9b3b08890fbb2b4c08c365ad4655fdcadb45efaa29380129fd890",
    "292": "7022f71829ef00aa14d790a7667bc18eb1691f2fe5b0a38c475862abc84c2457",
    "298": "3489323a4b759506ab46b489eb78b72142f2143aea6e6d828604d754bd7a9270",
    "305": "dfa728d147ef64c531be3eea21ef06c8bd1bedeba8d33146ac3bd7a03c73d968",
}
C2C_SHA = "5b49c0f215865476ac6e4511e582fd48d3d6216a7c49c2b996ba216bf6f9e29f"
MEDSAM_SHA = "34b34b78c1d18cb8c6bf84cf9c00e135d6d6c965699f3c0e31ef1bc9dcb5be74"
C2C_URL = "https://huggingface.co/stanfordmimi/stanford_abct_v0.0.1/resolve/main/stanford_v0.0.1.h5"
MEDSAM_URL = "https://zenodo.org/records/10689643/files/medsam_vit_b.pth?download=1"
CONFIG = json.dumps({"totalseg_id": "disabled", "prediction_counter": 0, "send_usage_stats": False})


def build_image():
    check = "".join(
        f"echo '{sha}  '$(ls /weights/totalseg/nnunet/results/Dataset{i}_*/*/fold_0/"
        "checkpoint_final.pth) | sha256sum -c && "
        for i, sha in HASHES.items()
    )
    image = (
        modal.Image.debian_slim(python_version="3.12")
        .apt_install("git", "curl", "build-essential", "libgomp1", "libglib2.0-0", "libgl1")
        .pip_install("uv", "psutil==7.0.0")
        .env({"TOTALSEG_HOME_DIR": "/weights/totalseg", "PYTHONUNBUFFERED": "1"})
    )
    for env in ("totalseg", "medsam", "c2c"):
        for name in ("pyproject.toml", "uv.lock"):
            image = image.add_local_file(
                ROOT / "envs" / env / name, f"/envs/{env}/{name}", copy=True
            )
    image = image.add_local_file(ROOT / "envs/c2c/setup.sh", "/envs/c2c/setup.sh", copy=True)
    return (
        image.run_commands(
            "uv sync --frozen --project /envs/totalseg",
            "uv sync --frozen --project /envs/medsam",
            "sh /envs/c2c/setup.sh",
            f"mkdir -p /weights/totalseg /weights/c2c && echo '{CONFIG}' > "
            "/weights/totalseg/config.json",
            "cd /envs/totalseg && .venv/bin/totalseg_download_weights -t total && "
            ".venv/bin/totalseg_download_weights -t vertebrae_body",
            check + "true",
            f"curl -sSfL -o /weights/c2c/stanford_v0.0.1.h5 '{C2C_URL}' && "
            f"echo '{C2C_SHA}  /weights/c2c/stanford_v0.0.1.h5' | sha256sum -c",
            f"curl -sSfL -o /weights/medsam.pth '{MEDSAM_URL}' && "
            f"echo '{MEDSAM_SHA}  /weights/medsam.pth' | sha256sum -c",
        )
        .add_local_file(ROOT / "envs/c2c/run.py", "/envs/c2c/run.py")
        .add_local_file(ROOT / "envs/medsam/run.py", "/envs/medsam/run.py")
    )


def timed(command: list[str]) -> dict:
    """Run a command and watch the container's memory four times a second."""
    import psutil

    peak = {"ram": 0, "gpu": 0}
    has_gpu = subprocess.run("nvidia-smi", shell=True, capture_output=True).returncode == 0
    log = tempfile.TemporaryFile("w+")
    start = time.monotonic()
    process = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT)
    done = threading.Event()

    def in_use() -> int:
        memory = psutil.virtual_memory()  # of this container only
        return memory.total - memory.free - getattr(memory, "cached", 0)

    before = in_use()

    def watch_ram():
        while not done.wait(0.25):
            peak["ram"] = max(peak["ram"], in_use() - before)

    def watch_gpu():
        query = "nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits"
        while not done.wait(0.5):
            text = subprocess.run(query, shell=True, capture_output=True, text=True).stdout
            peak["gpu"] = max(peak["gpu"], int(text.strip() or 0))

    watchers = [threading.Thread(target=watch_ram)]
    if has_gpu:
        watchers.append(threading.Thread(target=watch_gpu))
    for watcher in watchers:
        watcher.start()
    code = process.wait()
    seconds = time.monotonic() - start
    done.set()
    for watcher in watchers:
        watcher.join()
    if code:
        log.seek(0)
        raise RuntimeError(f"{command[0]} failed:\n{log.read()[-3000:]}")
    return {
        "seconds": round(seconds, 1),
        "peak_ram_gb": round(peak["ram"] / 1e9, 2),
        "peak_gpu_gb": round(peak["gpu"] * 2**20 / 1e9, 2) if has_gpu else None,
    }


def measure(kind: str, cases: dict[str, dict]) -> list[dict]:
    os.environ["OMP_NUM_THREADS"] = str(CORES[kind])
    seg, sam = ("cpu", "cpu") if kind == "cpu" else ("gpu", "cuda")
    ts = "/envs/totalseg/.venv/bin/TotalSegmentator"
    rows = []
    for case, data in cases.items():
        tmp = Path(tempfile.mkdtemp())
        for name in ("ct.nii.gz", "crop.nii.gz", "slice.npz"):
            (tmp / name).write_bytes(data[name])
        commands = {
            "totalseg_total": [ts, "-i", f"{tmp}/ct.nii.gz", "-o", f"{tmp}/total.nii", "--ml",
                               "-d", seg, "-rs", "vertebrae_L2", "vertebrae_L3", "vertebrae_L4",
                               "liver", "spleen", "aorta"],
            "totalseg_body": [ts, "-i", f"{tmp}/crop.nii.gz", "-o", f"{tmp}/body.nii", "--ml",
                              "-d", seg, "-ta", "vertebrae_body"],
            "comp2comp": ["/envs/c2c/.venv/bin/python", "/envs/c2c/run.py", f"{tmp}/slice.npz",
                          f"{tmp}/c2c.npz", "--weights-dir", "/weights/c2c"],
            "medsam": ["/envs/medsam/.venv/bin/python", "/envs/medsam/run.py", f"{tmp}/slice.npz",
                       f"{tmp}/sam.npz", "--weights", "/weights/medsam.pth", "--device", sam],
        }  # fmt: skip
        for repeat in (1, 2):
            if repeat == 2 and kind == "cpu" and case != CPU_REPEAT:
                continue
            for model, command in commands.items():
                row = {"machine": kind, "cores": CORES[kind], "id": case, "slices": data["slices"],
                       "model": model, "device": "cpu" if model == "comp2comp" else seg,
                       "run": repeat}  # fmt: skip
                try:
                    row |= timed(command)
                except RuntimeError as error:
                    row["error"] = str(error)[-1500:]
                print(row, flush=True)
                rows.append(row)
    return rows


def prepare(case: str) -> dict:
    """The CT as int16 without any header, a crop around L3, and the L3 slice. Local only."""
    import numpy as np
    import pandas as pd
    import SimpleITK as sitk

    from ctmeasure.io import saros

    table = pd.read_csv(ROOT / "manifests/saros_l3.csv").set_index("id")
    ct = sitk.DICOMOrient(saros.read_dicom_series(ROOT / "data/saros/ct" / case), "LPS")
    z_mm = ct.GetOrigin()[2] + ct.GetSpacing()[2] * np.arange(ct.GetSize()[2])
    middle = int(np.abs(z_mm - table.label_slice_mm[case]).argmin())
    near = np.flatnonzero(np.abs(z_mm - z_mm[middle]) <= 60)
    array = np.clip(sitk.GetArrayFromImage(ct), -32768, 32767).astype(np.int16)
    plain = sitk.GetImageFromArray(array)
    plain.CopyInformation(ct)
    data = {"slices": len(z_mm)}
    with tempfile.TemporaryDirectory() as tmp:
        parts = {"ct.nii.gz": plain, "crop.nii.gz": plain[:, :, int(near[0]) : int(near[-1]) + 1]}
        for name, image in parts.items():
            sitk.WriteImage(image, f"{tmp}/{name}", True, 1)
            data[name] = Path(tmp, name).read_bytes()
    height, width = array.shape[1:]
    half = 25 / ct.GetSpacing()[0]
    box = [width / 2 - half, height / 2 - half, width / 2 + half, height / 2 + half]
    buffer = io.BytesIO()
    np.savez(buffer, hu=array[middle].astype(np.float32), box=np.array(box), window=[400.0, 40.0])
    data["slice.npz"] = buffer.getvalue()
    return data


def price_per_second(kind: str) -> float:
    return PRICE[kind] + CORES[kind] * PRICE["core"] + MEMORY_GB * PRICE["gib"]


def write_cost() -> None:
    """Cost of 1,000 studies: the four models one after another, first runs, mean over cases."""
    import pandas as pd

    speed = pd.read_csv(OUT / "speed_modal.csv")
    rows = []
    for kind, group in speed[speed.run == 1].groupby("machine"):
        per_model = group.groupby("model").seconds.mean()
        if per_model.isna().any() or len(per_model) < 4:
            continue
        seconds = per_model.sum()
        rows.append({
            "machine": kind, "cores": CORES[kind], "memory_gib": MEMORY_GB,
            "cases": group.id.nunique(), "seconds_per_study": round(seconds, 1),
            "usd_per_hour": round(3600 * price_per_second(kind), 3),
            "usd_per_1000_studies": round(1000 * seconds * price_per_second(kind), 2),
            "price_source": PRICE_PAGE, "price_date": PRICE_DATE,
            "assumes": "one lesion, one study at a time; no container start, transfer or report",
        })  # fmt: skip
    pd.DataFrame(rows).to_csv(OUT / "cost.csv", index=False)
    print(pd.DataFrame(rows).iloc[:, :7].to_string(index=False))


if modal and (modal.is_local() is False or __name__ != "__main__"):
    app = modal.App("ct-speed-test")
    image = build_image() if modal.is_local() else None
    # A fixed cap on cores, so the numbers belong to the cores that are paid for.
    shared = {
        "image": image,
        "memory": MEMORY_GB * 1024,
        "max_containers": 2,
        "retries": 0,
        "single_use_containers": True,
    }

    @app.function(gpu="T4", cpu=(CORES["t4"], CORES["t4"]), timeout=3000, **shared)
    def on_t4(cases: dict) -> list[dict]:
        return measure("t4", cases)

    @app.function(gpu="A10G", cpu=(CORES["a10"], CORES["a10"]), timeout=3000, **shared)
    def on_a10(cases: dict) -> list[dict]:
        return measure("a10", cases)

    @app.function(cpu=(CORES["cpu"], CORES["cpu"]), timeout=3600, **shared)
    def on_cpu(cases: dict) -> list[dict]:
        return measure("cpu", cases)

    @app.local_entrypoint()
    def modal_main(cases: str = CASES, kinds: str = "t4,a10,cpu"):
        import csv
        import pickle

        cache = ROOT / "data/interim/modal_speed.pkl"  # made in the project's own environment
        subprocess.run(
            ["uv", "run", "python", __file__, "--prepare", cases, str(cache)], check=True, cwd=ROOT
        )
        data = pickle.loads(cache.read_bytes())
        cache.unlink()
        functions = {"t4": on_t4, "a10": on_a10, "cpu": on_cpu}
        calls = [functions[k].spawn({c: d}) for k in kinds.split(",") for c, d in data.items()]
        rows = [row for call in calls for row in call.get()]
        OUT.mkdir(parents=True, exist_ok=True)
        fields = ["machine", "cores", "id", "slices", "model", "device", "run", "seconds",
                  "peak_ram_gb", "peak_gpu_gb", "error"]  # fmt: skip
        with (OUT / "speed_modal.csv").open("w", newline="") as file:
            writer = csv.DictWriter(file, fields)
            writer.writeheader()
            writer.writerows(rows)
        subprocess.run(["uv", "run", "python", __file__], check=True, cwd=ROOT)


if __name__ == "__main__":
    import pickle
    import sys

    if "--prepare" in sys.argv:
        names, target = sys.argv[-2:]
        Path(target).write_bytes(pickle.dumps({c: prepare(c) for c in names.split(",")}))
    else:
        write_cost()
