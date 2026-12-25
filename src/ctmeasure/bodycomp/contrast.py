"""Is there contrast in the blood? Median HU of the aorta near a slice."""

import numpy as np
from scipy import ndimage

NEAR_MM, WALL_MM = 10, 3
MIN_AREA_MM2 = 100  # about one slice of a normal aorta


def aorta_hu(hu: np.ndarray, aorta: np.ndarray, near: np.ndarray, pixel_mm) -> tuple[float, int]:
    """(median HU, pixels used) without the outer 3 mm, on the slices marked near.

    NaN if too little of the aorta is found.
    """
    inside = np.zeros(aorta.shape, bool)
    for z in np.flatnonzero(near):
        inside[z] = ndimage.distance_transform_edt(aorta[z], sampling=pixel_mm) > WALL_MM
    values = hu[inside]
    enough = len(values) * np.prod(pixel_mm) >= MIN_AREA_MM2
    return float(np.median(values)) if enough else float("nan"), len(values)
