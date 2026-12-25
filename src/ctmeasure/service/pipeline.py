"""Measure one CT study: body composition at L3, liver and spleen, and lesions with a box.

    python -m ctmeasure.service.pipeline DICOM_FOLDER OUT_FOLDER [--boxes boxes.json]

A module that cannot give a value says why, with a code from codes.py. A module that breaks does
not stop the others. Writes report.json, report.pdf, report.dcm, audit.json and overlay pictures.
"""

import argparse
import json
import logging
import time
from pathlib import Path

import numpy as np
import pydicom
import SimpleITK as sitk

from ctmeasure.bodycomp.contrast import NEAR_MM, aorta_hu
from ctmeasure.bodycomp.l3 import body_problem, levels_plausible, pick_l3_slice
from ctmeasure.bodycomp.metrics import area_cm2, mean_hu
from ctmeasure.bodycomp.subgroups import contrast_from_aorta
from ctmeasure.lesions.recist import measure_recist
from ctmeasure.organs.measure import FATTY_LIVER_HU, density, liver_fat_flag, touches_end, volume_ml
from ctmeasure.report import audit, overlay, pdf
from ctmeasure.report.schema import SCHEMA_VERSION, validate
from ctmeasure.service import models
from ctmeasure.service.codes import REASONS, Skip
from ctmeasure.service.select import Series, choose, read_study

log = logging.getLogger("ctmeasure")
SLAB_MM = 5.0  # SAROS slices are 5 mm, so this is what the validation covers
CROP_MM = 60
EDGE_MM = 5
SOFT_TISSUE = (400.0, 40.0)  # window width and level


def read_volume(series: Series) -> sitk.Image:
    """The series in HU, LPS orientation."""
    order = np.argsort([float(h.ImagePositionPatient[2]) for h in series.headers])
    if float(series.headers[0].ImageOrientationPatient[0]) * float(
        series.headers[0].ImageOrientationPatient[4]
    ) < 0:  # fmt: skip
        order = order[::-1]  # a mirrored slice needs the other order to stay right-handed
    reader = sitk.ImageSeriesReader()
    reader.SetFileNames([str(series.files[i]) for i in order])
    return sitk.DICOMOrient(reader.Execute(), "LPS")


def z_positions(ct: sitk.Image) -> np.ndarray:
    if not np.allclose(np.reshape(ct.GetDirection(), (3, 3)), np.eye(3), atol=1e-3):
        raise Skip("NOT_AXIAL")
    return ct.GetOrigin()[2] + ct.GetSpacing()[2] * np.arange(ct.GetSize()[2])


def find_l3(ct: sitk.Image, labels: np.ndarray, z_mm: np.ndarray) -> float:
    """Height of the middle of the L3 body. Same checks as the validation (eval/find_l3.py)."""
    names = ("vertebrae_L4", "vertebrae_L3", "vertebrae_L2")
    ids = {name[-2:]: models.TOTAL[name] for name in names}
    l3 = labels == ids["L3"]
    if not l3.any():
        raise Skip("L3_NOT_IN_FOV")
    spacing = ct.GetSpacing()[::-1]
    crop = tuple(
        slice(max(int(i.min() - CROP_MM / s), 0), min(int(i.max() + CROP_MM / s) + 1, n))
        for i, s, n in zip(np.nonzero(l3), spacing, l3.shape, strict=True)
    )
    bodies = np.zeros(l3.shape, bool)
    bodies[crop] = models.vertebral_bodies(ct[crop[2], crop[1], crop[0]])
    return l3_middle(labels, bodies, ids, z_mm)


def l3_middle(labels: np.ndarray, bodies: np.ndarray, ids: dict, z_mm: np.ndarray) -> float:
    body = bodies & (labels == ids["L3"])
    if not body.any():
        raise Skip("L3_NOT_IN_FOV", "no vertebral body")
    if touches_end(body):
        raise Skip("L3_CUT_OFF")
    pick = pick_l3_slice(body, z_mm, z_mm)
    middles = {}
    for name, value in ids.items():
        found = z_mm[((labels == value) & bodies).any(axis=(1, 2))]
        # A body cut off by the scan has no meaningful middle, so it can't be used as a check.
        inside = len(found) and found.min() - z_mm.min() > EDGE_MM < z_mm.max() - found.max()
        if name == "L3":
            middles[name] = pick.middle_mm
        elif inside:
            middles[name] = float(z_mm[np.nonzero((labels == value) & bodies)[0]].mean())
    trouble = body_problem(labels, bodies, ids["L3"], pick, z_mm)
    if trouble or not levels_plausible(middles):
        raise Skip("L3_LEVEL_UNCLEAR", trouble or "implausible gaps between L2, L3 and L4")
    return pick.middle_mm


def slab(hu: np.ndarray, z_mm: np.ndarray, middle_mm: float, step_mm: float) -> np.ndarray:
    """Average of the slices within 5 mm around a height, each weighted by its overlap."""
    low, high = middle_mm - SLAB_MM / 2, middle_mm + SLAB_MM / 2
    overlap = np.minimum(z_mm + step_mm / 2, high) - np.maximum(z_mm - step_mm / 2, low)
    weights = np.clip(overlap, 0, None)
    used = np.flatnonzero(weights)
    return np.average(hu[used].astype(np.float32), axis=0, weights=weights[used])


def body_composition(ct, hu, z_mm, middle_mm: float, out: Path) -> dict:
    image = slab(hu, z_mm, middle_mm, ct.GetSpacing()[2])
    masks = models.tissues(image)
    pixel_mm = ct.GetSpacing()[1::-1]
    overlay.tissues(image, masks, pixel_mm, out / "overlay_l3.png")
    return {
        "l3_position_mm": round(middle_mm, 1),
        "muscle_area_cm2": round(area_cm2(masks["muscle"], pixel_mm), 1),
        "muscle_mean_hu": round(mean_hu(image, masks["muscle"]), 1),
        "subcutaneous_fat_area_cm2": round(area_cm2(masks["sat"], pixel_mm), 1),
        "visceral_fat_area_cm2": round(area_cm2(masks["vat"], pixel_mm), 1),
    }


def organ(hu, mask, voxel_mm) -> tuple[dict, list[str]]:
    if not mask.any():
        return {"volume_ml": None, "mean_hu": None}, ["ORGAN_NOT_FOUND"]
    cut, value = touches_end(mask), density(hu, mask, voxel_mm)["hu"]
    reasons = ["ORGAN_CUT_OFF"] * cut + ["ORGAN_NOT_FOUND"] * (not np.isfinite(value))
    return {
        "volume_ml": None if cut else round(volume_ml(mask, voxel_mm), 1),
        "mean_hu": round(value, 1) if np.isfinite(value) else None,
    }, reasons


def organs(ct, hu, labels, blood_hu: float, out: Path) -> dict:
    voxel_mm = ct.GetSpacing()[::-1]
    result, reasons = {}, []
    for name in ("liver", "spleen"):
        values, why = organ(hu, labels == models.TOTAL[name], voxel_mm)
        result |= {f"{name}_{key}": value for key, value in values.items()}
        reasons += why
    contrast = contrast_from_aorta(blood_hu)
    liver_hu = result["liver_mean_hu"]
    if contrast != "no":
        present = "PRESENT" if contrast == "yes" else "UNCLEAR"
        reasons.append(f"CONTRAST_{present}_NO_FAT_FLAG")
    flag = liver_fat_flag(float("nan") if liver_hu is None else liver_hu, contrast)
    result |= {
        "aorta_median_hu": round(blood_hu, 1) if np.isfinite(blood_hu) else None,
        "contrast": contrast,
        "liver_fat_flag": flag,
        "liver_fat_threshold_hu": FATTY_LIVER_HU,
    }
    masks = {name: labels == models.TOTAL[name] for name in ("liver", "spleen")}
    if any(mask.any() for mask in masks.values()):
        overlay.organs(hu, masks, voxel_mm, out / "overlay_organs.png")
    if result["liver_mean_hu"] is None and result["spleen_mean_hu"] is None:
        return {"status": "skipped", "reasons": sorted(set(reasons))}
    return {"status": "ok", "reasons": sorted(set(reasons)), **result}


def read_boxes(path: Path | None) -> list[dict]:
    if path is None or not path.exists():
        raise Skip("NO_LESION_BOX")
    lesions = json.loads(path.read_text()).get("lesions")
    if not lesions:
        raise Skip("NO_LESION_BOX")
    return lesions


def check_box(box, shape: tuple[int, int]) -> list[float]:
    """[x0, y0, x1, y1] in pixels of the original image, or Skip."""
    try:
        x0, y0, x1, y1 = (float(v) for v in box)
    except (TypeError, ValueError):
        raise Skip("LESION_BOX_INVALID", "a box is four numbers: x0, y0, x1, y1") from None
    inside = 0 <= x0 < x1 <= shape[1] and 0 <= y0 < y1 <= shape[0]
    if not inside or min(x1 - x0, y1 - y0) < 3:
        raise Skip("LESION_BOX_INVALID", "outside the image, or smaller than 3 pixels")
    return [x0, y0, x1, y1]


def one_lesion(entry: dict, study: list[Series], out: Path, number: int) -> dict:
    name = str(entry.get("id", number))
    try:
        uid = entry.get("sop_instance_uid")
        files = [f for s in study for f, h in zip(s.files, s.headers, strict=True)
                 if h.SOPInstanceUID == uid and h.get("Modality") == "CT"]  # fmt: skip
        if not files:
            raise Skip("LESION_BOX_INVALID", "the image is not a CT image of this study")
        ds = pydicom.dcmread(files[0])
        hu = ds.pixel_array * float(ds.RescaleSlope) + float(ds.RescaleIntercept)
        box = check_box(entry.get("box_px"), hu.shape)
        window = entry.get("window_width_level_hu", SOFT_TISSUE)
        mask = models.lesion(hu, box, window)
        if not mask.any():
            return {"id": name, "status": "skipped", "reasons": ["LESION_BOX_INVALID"],
                    "detail": "the model found nothing in the box"}  # fmt: skip
        spacing = tuple(float(v) for v in ds.PixelSpacing)
        size = measure_recist(mask, spacing)
        picture = out / f"overlay_lesion_{number}.png"
        overlay.lesion(hu, mask, box, spacing, window, size.long_axis_ends, picture)
        return {
            "id": name, "status": "ok", "reasons": [], "sop_instance_uid": uid,
            "long_axis_mm": round(size.long_axis_mm, 1),
            "short_axis_mm": round(size.short_axis_mm, 1),
        }  # fmt: skip
    except Skip as skip:
        return {"id": name, "status": "skipped", "reasons": [skip.code], "detail": skip.detail}


def lesions(study: list[Series], boxes: Path | None, out: Path) -> dict:
    found = [one_lesion(e, study, out, n) for n, e in enumerate(read_boxes(boxes), 1)]
    status = "ok" if any(r["status"] == "ok" for r in found) else "skipped"
    return {"status": status, "reasons": sorted({c for r in found for c in r["reasons"]}),
            "measurements": found}  # fmt: skip


def guarded(name: str, seconds: dict, work) -> dict:
    """Run one module. Known reasons become codes; anything else becomes MODULE_FAILED."""
    start = time.monotonic()
    try:
        result = work()
        return result if "status" in result else {"status": "ok", "reasons": [], **result}
    except Skip as skip:
        return {"status": "skipped", "reasons": [skip.code], "detail": skip.detail}
    except Exception:
        log.exception("%s failed", name)
        return {"status": "failed", "reasons": ["MODULE_FAILED"]}
    finally:
        seconds[name] = round(time.monotonic() - start, 1)


def measure_study(folder: Path, out: Path, boxes: Path | None = None) -> dict:
    """Measure a study and write all files to ``out``. Returns the report."""
    started = time.monotonic()
    out.mkdir(parents=True, exist_ok=True)
    seconds: dict[str, float] = {}
    study = read_study(folder)
    if not study:
        raise ValueError(f"no DICOM files in {folder}")
    chosen, refused = choose(study)
    report = {
        "schema_version": SCHEMA_VERSION,
        "notice": "Research use only. Not for diagnosis.",
        "study_instance_uid": str(study[0].headers[0].StudyInstanceUID),
        "series_instance_uid": chosen.uid if chosen else None,
        "refused_series": [{"series_instance_uid": u, "reason": c} for u, c in refused.items()],
        "modules": {},
    }
    modules = report["modules"]
    if "UNDER_18" in refused.values() or chosen is None:
        code = "UNDER_18" if "UNDER_18" in refused.values() else "NO_SUITABLE_SERIES"
        nothing = {"status": "skipped", "reasons": [code]}
        modules |= {"body_composition": nothing, "organs": nothing}
    else:
        modules |= measure_series(chosen, out, seconds)
    if "UNDER_18" in refused.values():
        modules["lesions"] = {"status": "skipped", "reasons": ["UNDER_18"]}
    else:
        modules["lesions"] = guarded("lesions", seconds, lambda: lesions(study, boxes, out))
    codes = {c for m in modules.values() for c in m["reasons"]} | set(refused.values())
    report["reason_texts"] = {code: REASONS[code] for code in sorted(codes)}
    report["model_versions"] = models.VERSIONS
    validate(report)
    (out / "report.json").write_text(json.dumps(report, indent=2))
    pdf.build(report, out)
    pdf.to_dicom(out / "report.pdf", study[0].files[0], out / "report.dcm")
    seconds["total"] = round(time.monotonic() - started, 1)
    audit.write(out, [f for s in study for f in s.files], boxes, seconds)
    return report


def measure_series(series: Series, out: Path, seconds: dict) -> dict:
    """Body composition and organs. Both need the same volume and the same first model run."""
    shared: dict = {}

    def prepare() -> dict:
        shared["ct"] = ct = read_volume(series)
        shared["z"], shared["hu"] = z_positions(ct), sitk.GetArrayFromImage(ct)
        shared["labels"] = models.organs_and_levels(ct)
        return {}

    ready = guarded("organ_model", seconds, prepare)
    if ready["status"] != "ok":
        return {"body_composition": ready, "organs": ready}
    ct, hu, labels, z_mm = (shared[k] for k in ("ct", "hu", "labels", "z"))

    def body() -> dict:
        shared["l3"] = find_l3(ct, labels, z_mm)
        return body_composition(ct, hu, z_mm, shared["l3"], out)

    def organ_module() -> dict:
        # Contrast was only checked near L3, so without L3 it stays unclear.
        blood = float("nan")
        if "l3" in shared:
            near = np.abs(z_mm - shared["l3"]) <= NEAR_MM
            blood, _ = aorta_hu(hu, labels == models.TOTAL["aorta"], near, ct.GetSpacing()[1::-1])
        return organs(ct, hu, labels, blood, out)

    return {
        "body_composition": guarded("body_composition", seconds, body),
        "organs": guarded("organs", seconds, organ_module),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--boxes", type=Path)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    models.disable_usage_statistics()
    print(json.dumps(measure_study(args.folder, args.out, args.boxes), indent=2))


if __name__ == "__main__":
    main()
