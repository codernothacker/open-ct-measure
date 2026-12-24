"""Segment one CT slice with MedSAM from a box prompt. Runs inside envs/medsam.

Input .npz:  hu (H, W) float, box (x0, y0, x1, y1) in pixels, window (width, level) in HU
Output .npz: mask (H, W) uint8, seconds (inference only, without model loading)

Preprocessing follows MedSAM's own inference script: window to 0-255, resize to 1024 x 1024,
scale to 0-1, and threshold the upsampled probability at 0.5.
"""

import argparse
import time

import numpy as np
import torch
import torch.nn.functional as F
from segment_anything import sam_model_registry
from skimage.transform import resize

SIZE = 1024


def prepare(hu, window):
    """Slice in HU to the (1, 3, SIZE, SIZE) tensor MedSAM expects."""
    width, level = window
    low = level - width / 2
    image = np.clip((hu - low) / width, 0, 1) * 255
    image = resize(
        image.astype(np.uint8), (SIZE, SIZE), order=3, preserve_range=True, anti_aliasing=True
    ).astype(np.uint8)
    image = image.astype(np.float32)
    image = (image - image.min()) / max(image.max() - image.min(), 1e-8)
    return torch.from_numpy(image)[None, None].repeat(1, 3, 1, 1)


def predict(model, embedding, box, shape, device):
    """Mask (H, W) for one box on an encoded image."""
    h, w = shape
    scaled = np.asarray(box, np.float32) / [w, h, w, h] * SIZE
    boxes = torch.as_tensor(scaled, dtype=torch.float32, device=device)[None, None]
    with torch.no_grad():
        sparse, dense = model.prompt_encoder(points=None, boxes=boxes, masks=None)
        logits, _ = model.mask_decoder(
            image_embeddings=embedding,
            image_pe=model.prompt_encoder.get_dense_pe(),
            sparse_prompt_embeddings=sparse,
            dense_prompt_embeddings=dense,
            multimask_output=False,
        )
        prob = F.interpolate(
            torch.sigmoid(logits), size=(h, w), mode="bilinear", align_corners=False
        )
    return (prob[0, 0].cpu().numpy() > 0.5).astype(np.uint8)


def segment(model, hu, box, window, device):
    with torch.no_grad():
        embedding = model.image_encoder(prepare(hu, window).to(device))
    return predict(model, embedding, box, hu.shape, device)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input")
    parser.add_argument("output")
    parser.add_argument("--weights", required=True)
    parser.add_argument("--device", default="cpu")
    args = parser.parse_args()

    model = sam_model_registry["vit_b"](checkpoint=None)
    model.load_state_dict(torch.load(args.weights, map_location="cpu", weights_only=True))
    model = model.to(args.device).eval()

    data = np.load(args.input)
    start = time.perf_counter()
    mask = segment(model, data["hu"], data["box"], data["window"], args.device)
    seconds = time.perf_counter() - start
    np.savez_compressed(args.output, mask=mask, seconds=seconds)
    print(f"mask pixels: {int(mask.sum())}, inference: {seconds:.2f} s on {args.device}")


if __name__ == "__main__":
    main()
