"""RECIST long and short axis of a 2D lesion mask, in millimetres.

Pixels are treated as rectangles, not points: distances run between the outer corners of the
mask's pixels, so a single 1 mm pixel has a non-zero size. Everything is computed in physical
space, so anisotropic in-plane spacing is handled correctly.
"""

from dataclasses import dataclass

import numpy as np
from scipy.ndimage import label
from scipy.spatial import ConvexHull
from scipy.spatial.distance import cdist


@dataclass(frozen=True)
class RecistMeasurement:
    """Axis lengths in mm. ``angle_deg`` is the long axis direction, from +x towards +y (down).

    ``long_axis_ends`` are its two ends as (x, y) in mm from the centre of the first pixel.
    """

    long_axis_mm: float
    short_axis_mm: float
    angle_deg: float
    long_axis_ends: tuple[tuple[float, float], tuple[float, float]]


def largest_component(mask: np.ndarray) -> np.ndarray:
    """Keep only the largest 8-connected component of a 2D mask."""
    mask = _as_2d_bool(mask)
    labels, count = label(mask, structure=np.ones((3, 3)))
    if count <= 1:
        return mask
    sizes = np.bincount(labels.ravel())
    sizes[0] = 0
    return labels == sizes.argmax()


def measure_recist(mask: np.ndarray, spacing_mm: tuple[float, float]) -> RecistMeasurement:
    """Measure the largest component of ``mask``.

    ``spacing_mm`` is (row spacing, column spacing), the order of DICOM ``PixelSpacing``.

    The long axis is the maximum Feret diameter. The short axis is the longest chord
    perpendicular to it. For a concave lesion the chord spans from the first to the last mask
    point on its line, so it can cross background, as a caliper would.

    Raises ``ValueError`` if the mask is empty or the spacing is invalid.
    """
    row_mm, col_mm = (float(s) for s in spacing_mm)
    if not (np.isfinite([row_mm, col_mm]).all() and row_mm > 0 and col_mm > 0):
        raise ValueError(f"spacing must be positive and finite, got {spacing_mm}")
    mask = largest_component(mask)
    if not mask.any():
        raise ValueError("mask is empty")

    rows, cols = np.nonzero(mask)
    centres = np.column_stack([cols * col_mm, rows * row_mm])  # (x, y) in mm
    half = np.array([col_mm, row_mm]) / 2
    signs = np.array([[-1, -1], [1, -1], [1, 1], [-1, 1]])
    corners = (centres[:, None, :] + signs * half).reshape(-1, 2)

    hull = corners[ConvexHull(corners).vertices]
    distances = cdist(hull, hull)
    i, j = np.unravel_index(distances.argmax(), distances.shape)
    long_axis = float(distances[i, j])
    along = (hull[j] - hull[i]) / long_axis
    across = np.array([-along[1], along[0]])

    short_axis = _longest_chord(centres @ along, centres @ across, along, half)
    angle = float(np.degrees(np.arctan2(along[1], along[0])) % 180)
    ends = (tuple(hull[i].tolist()), tuple(hull[j].tolist()))
    return RecistMeasurement(long_axis, short_axis, angle, ends)


def _longest_chord(
    u: np.ndarray, v: np.ndarray, along: np.ndarray, half: np.ndarray, samples_per_pixel: int = 4
) -> float:
    """Longest extent in v over lines of constant u.

    (u, v) are pixel centres rotated so the long axis lies along u. Each line is intersected
    exactly with every pixel rectangle; only the position of the lines is sampled.
    """
    c, s = np.abs(along)
    hx, hy = half
    reach = hx * c + hy * s  # half-width of a pixel along u
    step = 2 * min(hx, hy) / samples_per_pixel
    lines = np.arange(u.min() - reach + step / 2, u.max() + reach, step)

    top = np.full(lines.size, -np.inf)
    bottom = np.full(lines.size, np.inf)
    ax, ay = along
    # A point on the line is du*along + dv*across from the pixel centre, across = (-ay, ax).
    # It is inside the pixel when |du*ax - dv*ay| <= hx and |du*ay + dv*ax| <= hy.
    first = np.searchsorted(lines, u - reach)
    for offset in range(int(np.ceil(2 * reach / step)) + 1):
        k = first + offset
        ok = k < lines.size
        k, vk = k[ok], v[ok]
        du = lines[k] - u[ok]
        low = np.full(du.shape, -np.inf)
        high = np.full(du.shape, np.inf)
        inside = np.ones(du.shape, dtype=bool)
        for slope, fixed, h in ((-ay, du * ax, hx), (ax, du * ay, hy)):
            if abs(slope) < 1e-12:
                inside &= np.abs(fixed) <= h
                continue
            a, b = (-h - fixed) / slope, (h - fixed) / slope
            low = np.maximum(low, np.minimum(a, b))
            high = np.minimum(high, np.maximum(a, b))
        inside &= low <= high
        np.maximum.at(top, k[inside], (vk + high)[inside])
        np.minimum.at(bottom, k[inside], (vk + low)[inside])

    hit = top > bottom
    return float((top[hit] - bottom[hit]).max())


def _as_2d_bool(mask: np.ndarray) -> np.ndarray:
    mask = np.asarray(mask)
    if mask.ndim != 2:
        raise ValueError(f"expected a 2D mask, got shape {mask.shape}")
    return mask.astype(bool)
