"""Steps 3.3 and 3.4: MedSAM on the DeepLesion test lesions, with two kinds of box.

    uv run python eval/run_lesions.py [--limit N] [--device mps] [--out FOLDER]

- "dataset": the box in DeepLesion. It is built from the radiologist's own measurement plus 5
  pixels, so it leaks the answer. An upper bound only.
- "jittered": that box with each side moved out by 10 to 30% and shifted by up to 10%, from a
  fixed seed per lesion. This is the main result.
The window is the one stored with the lesion. Writes data/deeplesion/medsam/<image>.npz and
manifests/deeplesion_boxes.csv. Finished images are kept.
"""

import argparse
import json
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd
from download_deeplesion import OUT as DATA
from download_deeplesion import ROOT, local_path

from ctmeasure.lesions.prompts import clip_box, jitter_box

SEED = 2026
PROMPTS = ["dataset", "jittered"]
BOXES = ROOT / "manifests/deeplesion_boxes.csv"


def numbers(column: pd.Series) -> np.ndarray:
    return np.array([[float(x) for x in text.split(",")] for text in column])


def make_boxes(table: pd.DataFrame) -> pd.DataFrame:
    """One row per lesion and prompt. "lesion" is the row number in manifests/deeplesion.csv."""
    rows = []
    given, sizes = numbers(table.Bounding_boxes), numbers(table.Image_size).astype(int)
    for lesion, (name, box, size) in enumerate(zip(table.File_name, given, sizes, strict=True)):
        shape = (int(size[0]), int(size[1]))
        rng = np.random.default_rng([SEED, lesion])
        for prompt, used in (
            ("dataset", clip_box(box, shape)),
            ("jittered", jitter_box(box, shape, rng)),
        ):
            rows.append([lesion, name, prompt, *used.round(3)])
    return pd.DataFrame(rows, columns=["lesion", "image", "prompt", "x0", "y0", "x1", "y1"])


def run_medsam(jobs: list[dict], device: str) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "jobs.json"
        path.write_text(json.dumps(jobs))
        subprocess.run(
            [ROOT / "envs/medsam/.venv/bin/python", ROOT / "envs/medsam/run_batch.py", path,
             "--weights", ROOT / "weights/medsam/medsam_vit_b.pth", "--device", device],
            check=True,
        )  # fmt: skip


def read_masks(path: Path) -> np.ndarray:
    """(boxes, H, W) masks written by run_batch.py."""
    with np.load(path) as saved:
        shape = tuple(saved["shape"])
        return np.unpackbits(saved["bits"], count=int(np.prod(shape))).reshape(shape).astype(bool)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, help="only N randomly chosen images")
    parser.add_argument("--device", default="mps")
    parser.add_argument("--out", type=Path, default=DATA / "medsam")
    args = parser.parse_args()
    table = pd.read_csv(ROOT / "manifests/deeplesion.csv")
    boxes = make_boxes(table)
    boxes.to_csv(BOXES, index=False)
    windows = dict(zip(table.File_name, numbers(table.DICOM_windows).tolist(), strict=True))
    jobs = [
        {
            "image": str(local_path(name)),
            "out": str((args.out / name).with_suffix(".npz").resolve()),
            "window": windows[name],
            "boxes": rows[["x0", "y0", "x1", "y1"]].to_numpy().tolist(),
        }
        for name, rows in boxes.groupby("image")
        if local_path(name).exists()
    ]
    # Random order, so that an unfinished run is still a fair sample.
    order = np.random.default_rng(SEED).permutation(len(jobs))[: args.limit]
    run_medsam([jobs[i] for i in order], args.device)


if __name__ == "__main__":
    main()
