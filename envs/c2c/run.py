"""Segment muscle and fat on one axial CT slice with Comp2Comp. Runs inside envs/c2c.

Input .npz:  hu (H, W) float
Output .npz: muscle, vat, sat, imat (H, W) uint8, seconds (inference and post-processing)

Uses Comp2Comp's own windowing, model and post-processing. The slice is passed as HU instead of
through Comp2Comp's DICOM reader, which applies RescaleIntercept but ignores RescaleSlope.
"""

import argparse
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent / "src"))

from comp2comp.models.models import Models
from comp2comp.muscle_adipose_tissue.data import _window, parse_windows, postprocess
from comp2comp.muscle_adipose_tissue.muscle_adipose_tissue import MuscleAdiposeTissuePostProcessing


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input")
    parser.add_argument("output")
    parser.add_argument("--weights-dir", required=True)
    parser.add_argument("--model", default="stanford_v0.0.1")
    args = parser.parse_args()

    model_type = Models.model_from_name(args.model)
    model = model_type.load_model(args.weights_dir)

    hu = np.load(args.input)["hu"].astype("float32")
    start = time.perf_counter()
    batch = _window(hu[None], parse_windows(model_type.windows))
    prediction = postprocess(hu[None], model.predict(batch, verbose=0))

    post = MuscleAdiposeTissuePostProcessing()
    post.model_type = model_type
    post.use_softmax = model_type.use_softmax
    # At the pinned commit, post_process() reads tissues by position without first selecting the
    # category channels, so for v0.0.1 "muscle" would be channel 0 (background). Select them here.
    # The v0.0.2 name makes post_process() accept ready-made masks instead of probabilities.
    channels = list(model_type.categories.values())
    selected = post.preds_to_mask(prediction[0])[..., channels].astype(np.uint8)
    post.model_name = "stanford_v0.0.2"
    result = post.post_process([hu], [selected], [None])
    seconds = time.perf_counter() - start

    mask = result["masks"][0]
    print("raw output:", prediction.shape, "category channels:", model_type.categories)
    names = list(model_type.categories)
    masks = {name: (mask[..., i] > 0).astype(np.uint8) for i, name in enumerate(names)}
    np.savez_compressed(args.output, seconds=seconds, **masks)
    print({name: int(m.sum()) for name, m in masks.items()}, f"{seconds:.2f} s")


if __name__ == "__main__":
    main()
