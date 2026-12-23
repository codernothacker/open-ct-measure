"""Reference tissue masks on one annotated SAROS slice.

SAROS has no visceral fat label, so ``vat_proxy`` is every fat-density pixel in its abdominal
cavity label. That includes fat inside bowel walls and contents, which is not visceral fat.
"""

from dataclasses import dataclass

import numpy as np
from scipy import ndimage

from ctmeasure.io import saros

FAT_HU = (-190, -30)
SKIN_RIM_MM = 2.0


@dataclass(frozen=True)
class Reference:
    """Boolean (y, x) masks. ``tissues`` covers the torso only, because arms at the patient's
    sides are not part of an L3 measurement. ``valid`` is False where SAROS says to ignore."""

    tissues: dict[str, np.ndarray]
    torso: np.ndarray
    arms: np.ndarray
    valid: np.ndarray


def reference_masks(hu, regions, parts, pixel_mm: tuple[float, float]) -> Reference:
    valid = (regions != saros.IGNORE) & (parts != saros.IGNORE)
    torso = (parts == saros.TORSO) & valid
    arms = np.isin(parts, [saros.ARM_RIGHT, saros.ARM_LEFT]) & valid
    sat = (regions == saros.SUBCUTANEOUS) & torso
    fat = (hu >= FAT_HU[0]) & (hu <= FAT_HU[1])
    outline = ndimage.binary_fill_holes(torso)
    # Pad so that a body cut off by the image edge still counts the edge as outside.
    depth = ndimage.distance_transform_edt(np.pad(outline, 1), sampling=pixel_mm)[1:-1, 1:-1]
    tissues = {
        "muscle": (regions == saros.MUSCLE) & torso,
        "sat": sat,
        "sat_no_skin": sat & (depth > SKIN_RIM_MM),
        "vat_proxy": (regions == saros.ABDOMINAL_CAVITY) & torso & fat,
    }
    return Reference(tissues, torso, arms, valid)
