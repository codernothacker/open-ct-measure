"""Which CT series of a study to measure, and why the others were refused."""

import re
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pydicom
from pydicom.errors import InvalidDicomError

CT_IMAGE = "1.2.840.10008.5.1.4.1.1.2"
ENHANCED_CT = "1.2.840.10008.5.1.4.1.1.2.1"
MAX_SLICE_MM = 5.0
MIN_SLICES = 30
TOLERANCE_MM = 0.05
TAGS = [
    "SOPClassUID", "SOPInstanceUID", "StudyInstanceUID", "SeriesInstanceUID", "Modality",
    "ImageType", "ImageOrientationPatient", "ImagePositionPatient", "SliceThickness",
    "ConvolutionKernel", "PatientAge", "PatientBirthDate", "StudyDate", "SeriesDescription",
    "PixelSpacing",
]  # fmt: skip


@dataclass
class Series:
    uid: str
    files: list[Path] = field(default_factory=list)
    headers: list[pydicom.Dataset] = field(default_factory=list)

    @property
    def description(self) -> str:
        return str(self.headers[0].get("SeriesDescription", ""))


def read_study(folder: Path) -> list[Series]:
    """Every series under a folder. Files that are not DICOM are ignored."""
    found: dict[str, Series] = {}
    for path in sorted(p for p in folder.rglob("*") if p.is_file()):
        try:
            header = pydicom.dcmread(path, specific_tags=TAGS, stop_before_pixels=True)
        except InvalidDicomError:
            continue
        uid = str(header.get("SeriesInstanceUID", ""))
        if not uid:
            continue
        series = found.setdefault(uid, Series(uid))
        series.files.append(path)
        series.headers.append(header)
    studies = {str(h.get("StudyInstanceUID", "")) for s in found.values() for h in s.headers}
    if len(studies) > 1:
        raise ValueError(f"files from {len(studies)} studies are mixed in one folder")
    return list(found.values())


def slice_positions(headers: list[pydicom.Dataset]) -> np.ndarray:
    return np.sort([float(h.ImagePositionPatient[2]) for h in headers])


def problem(series: Series) -> str:
    """Reason code, or an empty string if the series can be measured."""
    headers = series.headers
    if any(h.get("Modality") != "CT" or h.get("SOPClassUID") != CT_IMAGE for h in headers):
        return "NOT_CT"
    kinds = {str(v).upper() for h in headers for v in (h.get("ImageType") or [])}
    if kinds & {"LOCALIZER", "MPR", "REFORMATTED"}:
        return "NOT_AXIAL"
    for h in headers:
        direction = h.get("ImageOrientationPatient")
        if direction is None or h.get("ImagePositionPatient") is None:
            return "NOT_AXIAL"
        # Patients can lie face down, so the sign is free, but not the axes.
        if not np.allclose(np.abs(np.array(direction, float)), [1, 0, 0, 0, 1, 0], atol=1e-3):
            return "NOT_AXIAL"
    if len(headers) < MIN_SLICES:
        return "TOO_FEW_SLICES"
    gaps = np.diff(slice_positions(headers))
    usual = float(np.median(gaps))
    if gaps.min() < TOLERANCE_MM or gaps.max() > 1.5 * usual:
        return "MISSING_SLICES"
    thickness = max(float(h.get("SliceThickness") or 0) for h in headers)
    if max(usual, thickness) > MAX_SLICE_MM + TOLERANCE_MM:
        return "SLICES_TOO_THICK"
    return ""


def sharpness(kernel) -> int:
    """0 for a soft-tissue kernel, 2 for a sharp one, 1 if unknown."""
    name = str(kernel[0] if isinstance(kernel, pydicom.multival.MultiValue) else kernel).upper()
    if re.search(r"BONE|LUNG|EDGE|DETAIL|SHARP|ULTRA", name):
        return 2
    if re.search(r"STANDARD|SOFT|BODY", name):
        return 0
    number = re.match(r"[A-Z]+(\d{2})", name)  # Siemens: B30f soft, B70f sharp
    if number:
        return 0 if int(number[1]) < 50 else 2
    return 1


def age_years(header: pydicom.Dataset) -> float | None:
    """From PatientAge, or from the birth and study dates. None if neither is recorded."""
    match = re.fullmatch(r"(\d{3})([YMWD])", str(header.get("PatientAge") or "").strip())
    if match:
        return int(match[1]) / {"Y": 1, "M": 12, "W": 52, "D": 365}[match[2]]
    born, scanned = str(header.get("PatientBirthDate") or ""), str(header.get("StudyDate") or "")
    if re.fullmatch(r"\d{8}", born) and re.fullmatch(r"\d{8}", scanned):
        return (int(scanned) - int(born)) / 10_000
    return None


def choose(study: list[Series]) -> tuple[Series | None, dict[str, str]]:
    """(series to measure, reason code of each refused series).

    Among usable series: soft-tissue kernel first, then the longest, then the thinnest slices.
    """
    ages = [age_years(s.headers[0]) for s in study]
    if any(age is not None and age < 18 for age in ages):
        return None, {s.uid: "UNDER_18" for s in study}
    refused = {s.uid: code for s in study if (code := problem(s))}

    def rank(series: Series):
        z = slice_positions(series.headers)
        kernel = series.headers[0].get("ConvolutionKernel", "")
        return sharpness(kernel), -round(z[-1] - z[0], -1), np.median(np.diff(z)), series.uid

    usable = sorted((s for s in study if s.uid not in refused), key=rank)
    return (usable[0] if usable else None), refused
