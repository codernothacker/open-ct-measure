"""Box prompts for a segmentation model, as (x0, y0, x1, y1) in pixels."""

import numpy as np

EXPAND = (0.10, 0.30)  # each side moves out by this share of the box's width or height
SHIFT = 0.10  # then the whole box moves by up to this share, either way


def jitter_box(box, image_shape: tuple[int, int], rng: np.random.Generator) -> np.ndarray:
    """A looser, off-centre box, like one a radiologist would drag. It always contains ``box``
    unless the image edge is in the way, because the shift is never more than the expansion."""
    x0, y0, x1, y1 = np.asarray(box, float)
    size = np.array([x1 - x0, y1 - y0])
    if not (size > 0).all():
        raise ValueError(f"box is empty: {box}")
    low = np.array([x0, y0]) - rng.uniform(*EXPAND, 2) * size
    high = np.array([x1, y1]) + rng.uniform(*EXPAND, 2) * size
    move = rng.uniform(-SHIFT, SHIFT, 2) * size
    return clip_box([*(low + move), *(high + move)], image_shape)


def clip_box(box, image_shape: tuple[int, int]) -> np.ndarray:
    height, width = image_shape
    return np.clip(np.asarray(box, float), 0, [width, height, width, height])
