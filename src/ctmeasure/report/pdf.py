"""The report as a PDF, and that PDF wrapped as DICOM so it can go back to the archive."""

import datetime
from pathlib import Path

import pydicom
from pydicom.dataset import FileDataset, FileMetaDataset
from pydicom.uid import EncapsulatedPDFStorage, ExplicitVRLittleEndian, generate_uid
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table

TITLE = "open-ct-measure report"
SECTIONS = {
    "body_composition": ("Body composition at L3", [
        ("Muscle area", "muscle_area_cm2", "cm²"), ("Muscle density", "muscle_mean_hu", "HU"),
        ("Subcutaneous fat area", "subcutaneous_fat_area_cm2", "cm²"),
        ("Visceral fat area", "visceral_fat_area_cm2", "cm²")]),
    "organs": ("Liver and spleen", [
        ("Liver volume", "liver_volume_ml", "ml"), ("Liver density", "liver_mean_hu", "HU"),
        ("Spleen volume", "spleen_volume_ml", "ml"), ("Spleen density", "spleen_mean_hu", "HU"),
        ("Aorta density", "aorta_median_hu", "HU"), ("Contrast in the blood", "contrast", ""),
        ("Liver-fat flag", "liver_fat_flag", "")]),
    "lesions": ("Lesions", []),
}  # fmt: skip
LIMITS = {
    "body_composition": "Fat between muscle fibres is not counted as muscle.",
    "organs": "The liver-fat flag is a measurement against a published cutoff (40 HU), not a "
    "diagnosis. Its accuracy was not tested.",
    "lesions": "The size depends strongly on the box. In our tests the model was only useful when "
    "the box already fitted the lesion closely.",
}


def _module(name: str, module: dict, texts: dict, out: Path, styles) -> list:
    title, fields = SECTIONS[name]
    rows = [[label, "not given" if module.get(key) is None else f"{module[key]} {unit}".strip()]
            for label, key, unit in fields if module["status"] == "ok"]  # fmt: skip
    for found in module.get("measurements", []):
        if found["status"] == "ok":
            size = f"{found['long_axis_mm']} x {found['short_axis_mm']} mm"
        else:
            size = f"not measured: {', '.join(found['reasons'])}"
        rows.append([Paragraph(_safe(found["id"]), styles["BodyText"]), size])
    parts = [Paragraph(f"{title}: {module['status']}", styles["Heading2"])]
    if rows:
        table = Table(rows, colWidths=[70 * mm, 95 * mm], hAlign="LEFT")
        table.setStyle([("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.lightgrey)])
        parts.append(table)
    for code in module["reasons"]:
        parts.append(Paragraph(f"<b>{code}</b>: {_safe(texts[code])}", styles["BodyText"]))
    if module.get("detail"):
        parts.append(Paragraph(_safe(module["detail"]), styles["BodyText"]))
    if module["status"] == "ok":
        parts.append(Paragraph(LIMITS[name], styles["Italic"]))
    pattern = {"body_composition": "overlay_l3.png", "organs": "overlay_organs.png",
               "lesions": "overlay_lesion_*.png"}[name]  # fmt: skip
    blocks = [KeepTogether(parts)]
    for path in sorted(out.glob(pattern)):
        picture = Image(str(path))
        picture.drawWidth, picture.drawHeight = _fit(picture, 150 * mm, 78 * mm)
        blocks.append(picture)
    return [*blocks, Spacer(1, 4 * mm)]


def _safe(text: str) -> str:
    return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _fit(picture: Image, width: float, height: float) -> tuple[float, float]:
    scale = min(width / picture.imageWidth, height / picture.imageHeight)
    return picture.imageWidth * scale, picture.imageHeight * scale


def _banner(canvas, document) -> None:
    canvas.saveState()
    canvas.setFillColor(colors.HexColor("#b3261e"))
    canvas.rect(0, A4[1] - 11 * mm, A4[0], 11 * mm, stroke=0, fill=1)
    canvas.setFillColor(colors.white)
    canvas.setFont("Helvetica-Bold", 11)
    canvas.drawCentredString(A4[0] / 2, A4[1] - 7.3 * mm, "RESEARCH USE ONLY. NOT FOR DIAGNOSIS.")
    canvas.setFillColor(colors.grey)
    canvas.setFont("Helvetica", 8)
    canvas.drawRightString(A4[0] - 15 * mm, 8 * mm, f"Page {document.page}")
    canvas.restoreState()


def build(report: dict, out: Path) -> Path:
    styles, path = getSampleStyleSheet(), out / "report.pdf"
    texts = report["reason_texts"]
    story = [
        Paragraph(TITLE, styles["Title"]),
        Paragraph(f"Study {_safe(report['study_instance_uid'])}", styles["BodyText"]),
        Paragraph(f"Series {_safe(report['series_instance_uid'] or 'none')}", styles["BodyText"]),
    ]
    for name in SECTIONS:
        story += _module(name, report["modules"][name], texts, out, styles)
    if report["refused_series"]:
        story.append(Paragraph("Series not used", styles["Heading2"]))
        story += [Paragraph(f"{_safe(r['series_instance_uid'])}: <b>{r['reason']}</b>, "
                            f"{_safe(texts[r['reason']])}", styles["BodyText"])
                  for r in report["refused_series"]]  # fmt: skip
    story.append(Paragraph("Models", styles["Heading2"]))
    story += [Paragraph(f"{_safe(name)}: {_safe(version)}", styles["BodyText"])
              for name, version in report["model_versions"].items()]  # fmt: skip
    SimpleDocTemplate(str(path), pagesize=A4, title=TITLE, topMargin=18 * mm,
                      bottomMargin=15 * mm).build(story, _banner, _banner)  # fmt: skip
    return path


def to_dicom(source: Path, example: Path, target: Path) -> Path:
    """Wrap the PDF. Patient and study fields are copied from an image of the same study."""
    image = pydicom.dcmread(example, stop_before_pixels=True)
    meta = FileMetaDataset()
    meta.MediaStorageSOPClassUID = EncapsulatedPDFStorage
    meta.MediaStorageSOPInstanceUID = generate_uid()
    meta.TransferSyntaxUID = ExplicitVRLittleEndian
    ds = FileDataset(str(target), {}, file_meta=meta, preamble=b"\0" * 128)
    for tag in ("SpecificCharacterSet", "PatientName", "PatientID", "PatientBirthDate",
                "PatientSex", "StudyInstanceUID", "StudyDate", "StudyTime", "StudyID",
                "AccessionNumber", "ReferringPhysicianName"):  # fmt: skip
        setattr(ds, tag, image.get(tag, ""))
    now = datetime.datetime.now()
    ds.SOPClassUID, ds.SOPInstanceUID = EncapsulatedPDFStorage, meta.MediaStorageSOPInstanceUID
    ds.SeriesInstanceUID, ds.SeriesNumber, ds.InstanceNumber = generate_uid(), 9000, 1
    ds.Modality, ds.ConversionType, ds.Manufacturer = "DOC", "WSD", "open-ct-measure"
    ds.SeriesDescription = ds.DocumentTitle = TITLE
    ds.ContentDate, ds.ContentTime = now.strftime("%Y%m%d"), now.strftime("%H%M%S")
    ds.AcquisitionDateTime, ds.BurnedInAnnotation = "", "NO"
    ds.ConceptNameCodeSequence = []
    data = source.read_bytes()
    ds.MIMETypeOfEncapsulatedDocument = "application/pdf"
    ds.EncapsulatedDocumentLength = len(data)
    ds.EncapsulatedDocument = data + b"\0" * (len(data) % 2)
    ds.save_as(target, enforce_file_format=True)
    return target
