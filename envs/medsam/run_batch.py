"""Segment many CT slices with MedSAM. Runs inside envs/medsam.

Input: a JSON list of {"image", "out", "window": [low, high], "boxes": [[x0, y0, x1, y1], ...]}.
Each "out" .npz gets masks (boxes, H, W) as packed bits, and shape. Finished files are kept.
"image" is a DeepLesion PNG or an .npz with hu, encoded once for all its boxes. Preprocessing is
the same as in run.py.
"""

import argparse
import json
import time
from pathlib import Path

import numpy as np
import torch
from run import predict, prepare
from segment_anything import sam_model_registry
from skimage.io import imread


def read_hu(path):
    if path.endswith(".npz"):
        with np.load(path) as saved:
            return saved["hu"].astype(np.float32)
    return imread(path).astype(np.float32) - 32768  # DeepLesion stores HU + 32768


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("jobs")
    parser.add_argument("--weights", required=True)
    parser.add_argument("--device", default="mps")
    args = parser.parse_args()
    model = sam_model_registry["vit_b"](checkpoint=None)
    model.load_state_dict(torch.load(args.weights, map_location="cpu", weights_only=True))
    model = model.to(args.device).eval()

    jobs = json.loads(Path(args.jobs).read_text())
    jobs = [job for job in jobs if not Path(job["out"]).exists()]
    start = time.monotonic()
    for number, job in enumerate(jobs, 1):
        hu = read_hu(job["image"])
        low, high = job["window"]
        with torch.no_grad():
            image = prepare(hu, (high - low, (low + high) / 2)).to(args.device)
            embedding = model.image_encoder(image)
        masks = [predict(model, embedding, box, hu.shape, args.device) for box in job["boxes"]]
        out = Path(job["out"])
        out.parent.mkdir(parents=True, exist_ok=True)
        partial = out.with_name("partial_" + out.name)
        np.savez_compressed(
            partial, bits=np.packbits(np.stack(masks)), shape=(len(masks), *hu.shape)
        )
        partial.replace(out)
        if number % 100 == 0 or number == len(jobs):
            rate = (time.monotonic() - start) / number
            print(f"{number}/{len(jobs)}, {rate:.2f} s per image", flush=True)


if __name__ == "__main__":
    main()
