"""Liver and spleen: volume, density, and a liver-fat flag for CT without contrast."""

import numpy as np
from scipy import ndimage

SHRINK_MM = 3
# Outside this range is not organ tissue: gas and fat below, calcium, metal or dense vessels above.
TISSUE_HU = (-50, 250)
MIN_CORE_ML = 5  # less than this is too little to give a density
# Liver below 40 HU without contrast: at least moderate steatosis, estimated liver fat above 15%.
# Used as the reference in Pickhardt et al., AJR 2023, doi 10.2214/AJR.23.29651.
FATTY_LIVER_HU = 40


def volume_ml(mask: np.ndarray, voxel_mm) -> float:
    return np.count_nonzero(mask) * float(np.prod(voxel_mm)) / 1000


def touches_end(mask: np.ndarray) -> bool:
    """True if the organ reaches the first or last slice (axis 0), so part of it may be missing."""
    return bool(mask[0].any() or mask[-1].any())


def core(mask: np.ndarray, voxel_mm, shrink_mm: float = SHRINK_MM) -> np.ndarray:
    """The mask without its outer shrink_mm, in 3D. The scan's border counts as organ edge."""
    result = np.zeros_like(mask, bool)
    if not mask.any():
        return result
    box = ndimage.find_objects(mask.astype(np.uint8))[0]
    padded = np.pad(mask[box], 1)
    distance = ndimage.distance_transform_edt(padded, sampling=voxel_mm)
    result[box] = (distance > shrink_mm)[1:-1, 1:-1, 1:-1]
    return result


def density(hu: np.ndarray, mask: np.ndarray, voxel_mm) -> dict[str, float]:
    """Mean HU of the core within the tissue range, and how much of the core that leaves."""
    values = hu[core(mask, voxel_mm)]
    kept = values[(values >= TISSUE_HU[0]) & (values <= TISSUE_HU[1])]
    enough = len(kept) * float(np.prod(voxel_mm)) / 1000 >= MIN_CORE_ML
    return {
        "hu": float(kept.mean()) if enough else float("nan"),
        "hu_sd": float(kept.std()) if enough else float("nan"),
        "kept": len(kept) / len(values) if len(values) else float("nan"),
    }


def liver_fat_flag(liver_hu: float, contrast: str) -> str:
    """ "below 40 HU", "not below 40 HU" or "not assessed". A measurement, not a diagnosis.

    Contrast raises liver HU and hides fat, so anything but a clear "no" is not assessed.
    """
    if contrast != "no" or not np.isfinite(liver_hu):
        return "not assessed"
    return "below 40 HU" if liver_hu < FATTY_LIVER_HU else "not below 40 HU"
