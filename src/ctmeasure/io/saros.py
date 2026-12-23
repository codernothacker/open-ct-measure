"""Load a SAROS case: the CT resampled to the label grid, and its labels."""

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pydicom
import SimpleITK as sitk

IGNORE = 255
SUBCUTANEOUS, MUSCLE, ABDOMINAL_CAVITY, THORACIC_CAVITY, BONE = 1, 2, 3, 4, 5
TORSO, ARM_RIGHT, ARM_LEFT = 1, 5, 6
LABEL_THICKNESS_MM = 5.0


@dataclass(frozen=True)
class SarosCase:
    """Arrays are (z, y, x) in LPS orientation. ``spacing_mm`` is (z, y, x) too."""

    hu: np.ndarray
    regions: np.ndarray
    parts: np.ndarray
    spacing_mm: tuple[float, float, float]

    @property
    def annotated(self) -> np.ndarray:
        """Indices of annotated slices. Every other slice is filled with IGNORE."""
        return np.flatnonzero(~(self.regions == IGNORE).all(axis=(1, 2)))


def read_dicom_series(folder: Path) -> sitk.Image:
    """Read one series in HU (GDCM applies RescaleSlope and RescaleIntercept)."""
    reader = sitk.ImageSeriesReader()
    series = reader.GetGDCMSeriesIDs(str(folder))
    if len(series) != 1:
        raise ValueError(f"{folder}: expected one series, found {len(series)}")
    reader.SetFileNames(reader.GetGDCMSeriesFileNames(str(folder), series[0]))
    return reader.Execute()


def largest_gap_ratio(folder: Path) -> float:
    """Largest distance between neighbouring slices, as a multiple of the usual distance.

    ITK places slices evenly whatever their real positions, so missing slices squash the volume
    without an error. A complete series gives 1.
    """
    tags = ["ImagePositionPatient", "ImageOrientationPatient"]
    headers = [pydicom.dcmread(f, specific_tags=tags) for f in sorted(folder.glob("*.dcm"))]
    row, column = np.reshape(np.array(headers[0].ImageOrientationPatient, float), (2, 3))
    positions = np.array([h.ImagePositionPatient for h in headers], float) @ np.cross(row, column)
    gaps = np.diff(np.sort(positions))
    return float(gaps.max() / np.median(gaps))


def resample_like_saros(image: sitk.Image) -> sitk.Image:
    """Resample to 5 mm slices exactly as the SAROS authors did before annotating."""
    size, spacing = image.GetSize(), image.GetSpacing()
    new_size = (size[0], size[1], round(size[2] * spacing[2] / LABEL_THICKNESS_MM))
    return sitk.Resample(
        image, new_size, sitk.Transform(), sitk.sitkLinear, image.GetOrigin(),
        (spacing[0], spacing[1], LABEL_THICKNESS_MM), image.GetDirection(),
    )  # fmt: skip


def load_case(ct_folder: Path, label_folder: Path) -> SarosCase:
    ct = resample_like_saros(read_dicom_series(ct_folder))
    images = [ct]
    for name in ("body-regions", "body-parts"):
        label = sitk.ReadImage(str(label_folder / f"{name}.nii.gz"))
        check_same_grid(ct, label, f"{label_folder.name}/{name}")
        images.append(label)
    hu, regions, parts = (sitk.GetArrayFromImage(sitk.DICOMOrient(i, "LPS")) for i in images)
    return SarosCase(hu, regions, parts, tuple(ct.GetSpacing()[::-1]))


def check_same_grid(a: sitk.Image, b: sitk.Image, name: str, tolerance_mm: float = 0.1) -> None:
    """Raise unless both images cover the same voxels, by comparing all eight corners."""
    if a.GetSize() != b.GetSize():
        raise ValueError(f"{name}: size {b.GetSize()} does not match CT {a.GetSize()}")
    for corner in np.ndindex(2, 2, 2):
        index = [int(c * (n - 1)) for c, n in zip(corner, a.GetSize(), strict=True)]
        gap = np.subtract(
            a.TransformIndexToPhysicalPoint(index), b.TransformIndexToPhysicalPoint(index)
        )
        if np.linalg.norm(gap) > tolerance_mm:
            raise ValueError(f"{name}: corner {index} is {np.linalg.norm(gap):.2f} mm off")
