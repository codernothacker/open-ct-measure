"""Choose the evaluation slice at L3 from a mask of the L3 vertebral body."""

from dataclasses import dataclass

import numpy as np

# A tilted body shows only a sliver of itself on its first and last slices. A slice counts as
# inside L3 when it shows at least this share of the body's largest cross-section.
MIN_AREA_SHARE = 0.5
# Plausible distance between the middles of neighbouring lumbar bodies.
LEVEL_GAP_MM = (20.0, 55.0)
# Plausible height of the L3 body, and the least share of vertebral body on the middle slice that
# must be labelled L3. Both catch a label that spans two vertebrae or shares one with a neighbour.
BODY_HEIGHT_MM = (18.0, 40.0)
MIN_PURITY = 0.8


@dataclass(frozen=True)
class L3Slice:
    """``index`` points into the annotated slices given. Positive ``offset_mm`` is headward."""

    middle_mm: float
    low_mm: float
    high_mm: float
    index: int | None
    offset_mm: float | None


def pick_l3_slice(body: np.ndarray, z_mm: np.ndarray, annotated_mm: np.ndarray) -> L3Slice:
    """Nearest annotated slice to the middle of L3, or index None if none lies inside it.

    ``body`` is (z, y, x), ``z_mm`` the position of each of its slices and ``annotated_mm`` the
    position of each annotated slice, both along the same axis and in the same frame.
    """
    area = body.sum(axis=(1, 2)).astype(float)
    if not area.any():
        raise ValueError("empty L3 body mask")
    middle = float(np.average(z_mm, weights=area))
    inside = np.asarray(z_mm)[area >= MIN_AREA_SHARE * area.max()]
    half_slice = abs(z_mm[1] - z_mm[0]) / 2
    # These limits assume one solid body. body_problem() rejects masks where that is false.
    low, high = float(inside.min() - half_slice), float(inside.max() + half_slice)
    annotated_mm = np.asarray(annotated_mm, dtype=float)
    candidates = np.flatnonzero((annotated_mm >= low) & (annotated_mm <= high))
    if not len(candidates):
        return L3Slice(middle, low, high, None, None)
    best = int(candidates[np.abs(annotated_mm[candidates] - middle).argmin()])
    return L3Slice(middle, low, high, best, float(annotated_mm[best] - middle))


def levels_plausible(middles_mm: dict[str, float]) -> bool:
    """Whether the lumbar levels found run in order with normal gaps around L3.

    This catches skipped or swapped labels. It can't catch a spine numbered one level off
    throughout, which needs the ribs or sacrum and a person looking.
    """
    levels = ["L4", "L3", "L2"]
    found = [middles_mm[name] for name in levels if name in middles_mm]
    if "L3" not in middles_mm or len(found) < 2:
        return False
    low, high = LEVEL_GAP_MM
    return all(low <= gap <= high for gap in np.diff(found))


def body_problem(levels: np.ndarray, bodies: np.ndarray, l3: int, pick: L3Slice, z_mm) -> str:
    """Why the L3 body can't be trusted, or an empty string.

    ``levels`` holds a level id per voxel and ``bodies`` marks every vertebral body, whatever its
    level. ``l3`` is the id of L3 in ``levels``.
    """
    height = pick.high_mm - pick.low_mm
    if not BODY_HEIGHT_MM[0] <= height <= BODY_HEIGHT_MM[1]:
        return f"L3 body is {height:.0f} mm tall"
    middle = int(np.abs(np.asarray(z_mm) - pick.middle_mm).argmin())
    on_slice = bodies[middle]
    share = (levels[middle][on_slice] == l3).mean() if on_slice.any() else 0.0
    if share < MIN_PURITY:
        return f"only {share:.0%} of the body on the middle slice is labelled L3"
    return ""
