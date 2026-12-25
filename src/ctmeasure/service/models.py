"""Run the three models, each in its own environment, and say exactly which weights were used."""

import hashlib
import json
import os
import signal
import subprocess
import tempfile
from contextlib import suppress
from functools import lru_cache
from pathlib import Path

import numpy as np
import SimpleITK as sitk

HOME = Path(os.environ.get("CTMEASURE_HOME", Path(__file__).resolve().parents[3]))
DEVICE = os.environ.get("CTMEASURE_DEVICE", "cpu")  # cpu, gpu (NVIDIA) or mps (Apple)
TIMEOUT = 3600
VERSIONS = {
    "comp2comp": "fa617e2d0d2d02f59c7d8322e4ffc5375213eb7b, stanford_v0.0.1",
    "totalsegmentator": "2.18.0",
    "medsam": "segment-anything dca509fe793f601edb92606367a655c15ac00fdf, medsam_vit_b",
}
WEIGHTS = {"comp2comp": "c2c", "totalsegmentator": "totalseg", "medsam": "medsam"}
TOTAL = {"spleen": 1, "liver": 5, "vertebrae_L4": 28, "vertebrae_L3": 29, "vertebrae_L2": 30,
         "aorta": 52}  # fmt: skip


def run(env: str, *args) -> str:
    command = [str(HOME / "envs" / env / ".venv/bin" / args[0]), *map(str, args[1:])]
    environ = {**os.environ, "TOTALSEG_HOME_DIR": str(HOME / "weights/totalseg")}
    # Output goes to a file, not a pipe: if the model is killed, helper processes it leaves behind
    # keep a pipe open and we would wait for them instead of reporting the failure.
    with tempfile.TemporaryFile("w+", errors="replace") as log:
        process = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT, env=environ,
                                   start_new_session=True)  # fmt: skip
        try:
            code = process.wait(TIMEOUT)
        finally:
            with suppress(ProcessLookupError, PermissionError):
                os.killpg(process.pid, signal.SIGKILL)
            process.wait()
        log.seek(0)
        output = log.read()
    if code == -signal.SIGKILL:
        raise RuntimeError(f"{env} was killed, most likely out of memory:\n{output[-3000:]}")
    if code:
        raise RuntimeError(f"{env} failed:\n{output[-4000:]}")
    return output


def disable_usage_statistics() -> None:
    """TotalSegmentator reports every run to its server unless its config says otherwise."""
    path = HOME / "weights/totalseg/config.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    config = {"totalseg_id": "disabled", "prediction_counter": 0}
    if path.exists():
        config = json.loads(path.read_text())
    if config.get("send_usage_stats") is not False:
        path.write_text(json.dumps(config | {"send_usage_stats": False}, indent=4))


def total_segmentator(ct: sitk.Image, *options) -> np.ndarray:
    """Label volume on the CT's grid. ``ct`` must be in LPS orientation."""
    with tempfile.TemporaryDirectory() as name:
        source, target = Path(name) / "ct.nii", Path(name) / "out.nii"
        sitk.WriteImage(ct, str(source))
        run("totalseg", "python", HOME / "envs/totalseg/run.py", "-i", source, "-o", target,
            "--ml", "-d", DEVICE, *options)  # fmt: skip
        labels = sitk.GetArrayFromImage(sitk.DICOMOrient(sitk.ReadImage(str(target)), "LPS"))
    if labels.shape != ct.GetSize()[::-1]:
        raise RuntimeError(f"mask {labels.shape} does not match the CT {ct.GetSize()[::-1]}")
    return labels.astype(np.uint8)


def organs_and_levels(ct: sitk.Image) -> np.ndarray:
    return total_segmentator(ct, "-rs", *TOTAL)


def vertebral_bodies(ct: sitk.Image) -> np.ndarray:
    return total_segmentator(ct, "-ta", "vertebrae_body") == 1


def tissues(hu: np.ndarray) -> dict[str, np.ndarray]:
    """Comp2Comp's muscle, sat and vat on one axial slice."""
    with tempfile.TemporaryDirectory() as name:
        source, target = Path(name) / "in.npz", Path(name) / "out.npz"
        np.savez(source, hu=hu.astype(np.float32))
        run("c2c", "python", HOME / "envs/c2c/run.py", source, target,
            "--weights-dir", HOME / "weights/c2c")  # fmt: skip
        with np.load(target) as saved:
            return {key: saved[key] > 0 for key in ("muscle", "sat", "vat")}


def lesion(hu: np.ndarray, box, window) -> np.ndarray:
    with tempfile.TemporaryDirectory() as name:
        source, target = Path(name) / "in.npz", Path(name) / "out.npz"
        np.savez(source, hu=hu.astype(np.float32), box=box, window=window)
        run("medsam", "python", HOME / "envs/medsam/run.py", source, target, "--weights",
            HOME / "weights/medsam/medsam_vit_b.pth", "--device",
            {"gpu": "cuda"}.get(DEVICE, DEVICE))  # fmt: skip
        with np.load(target) as saved:
            return saved["mask"] > 0


@lru_cache(maxsize=256)
def _sha256(path: Path, size: int, modified: int) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def sha256(path: Path) -> str:
    """Hash of a file, computed again only if the file changed."""
    info = path.stat()
    return _sha256(path, info.st_size, info.st_mtime_ns)


def weight_hashes(model: str) -> dict[str, str]:
    folder = HOME / "weights" / WEIGHTS[model]
    files = [p for p in sorted(folder.rglob("*")) if p.suffix in (".h5", ".pth")]
    return {str(p.relative_to(folder)): sha256(p) for p in files}
