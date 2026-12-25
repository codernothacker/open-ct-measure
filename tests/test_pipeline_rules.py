"""The whole pipeline on a made-up study, with the models replaced by known masks."""

import json

import numpy as np
import pydicom
import pytest
import SimpleITK as sitk

from ctmeasure.report.schema import validate
from ctmeasure.service import models
from ctmeasure.service.codes import Skip
from ctmeasure.service.pipeline import check_box, l3_middle, measure_study, read_volume, slab
from ctmeasure.service.select import read_study

ID = models.TOTAL
TISSUES = ("muscle", "sat", "vat")


def anatomy(liver_hu=55, blood_hu=45, shift=0):
    """(HU, labels, vertebral bodies). Slices are 4 mm; each body is 7 slices, 28 mm tall."""
    hu, labels = np.full((60, 128, 128), 0), np.zeros((60, 128, 128), np.uint8)
    for name, start in (("vertebrae_L4", 6), ("vertebrae_L3", 15), ("vertebrae_L2", 24)):
        labels[max(start + shift, 0) : start + 7 + shift, 80:110, 50:80] = ID[name]
    bodies = labels > 0
    labels[5:55, 60:76, 50:80] = ID["aorta"]
    labels[35:55, 20:60, 10:60] = ID["liver"]
    labels[35:50, 20:50, 80:110] = ID["spleen"]
    for name, value in (("aorta", blood_hu), ("liver", liver_hu), ("spleen", 49)):
        hu[labels == ID[name]] = value
    return hu, labels, bodies


@pytest.fixture
def fake_models(monkeypatch, tmp_path):
    def install(labels, bodies):
        def crop_of_bodies(ct):
            low = round(ct.GetOrigin()[2] / 4)
            x, y = (round(ct.GetOrigin()[i] / s) for i, s in ((0, 0.5), (1, 0.8)))
            nx, ny, nz = ct.GetSize()
            return bodies[low : low + nz, y : y + ny, x : x + nx]

        square = np.zeros(labels.shape[1:], bool)
        square[40:60, 40:80] = True  # 16 mm by 20 mm
        monkeypatch.setattr(models, "organs_and_levels", lambda ct: labels)
        monkeypatch.setattr(models, "vertebral_bodies", crop_of_bodies)
        monkeypatch.setattr(
            models, "tissues", lambda hu: dict.fromkeys(("muscle", "sat", "vat"), square)
        )
        monkeypatch.setattr(models, "lesion", lambda hu, box, window: square)
        monkeypatch.setattr(models, "weight_hashes", lambda model: {})

    return install


def test_full_report(tmp_path, make_series, fake_models, first_image):
    hu, labels, bodies = anatomy(liver_hu=20)
    fake_models(labels, bodies)
    make_series(tmp_path / "in", slices=60, hu=hu)
    uid = first_image(tmp_path / "in").SOPInstanceUID
    boxes = tmp_path / "boxes.json"
    boxes.write_text(json.dumps({"lesions": [
        {"id": "good", "sop_instance_uid": uid, "box_px": [35, 35, 85, 65]},
        {"id": "<b>elsewhere</b>", "sop_instance_uid": "9.9.9", "box_px": [35, 35, 85, 65]},
    ]}))  # fmt: skip
    report = measure_study(tmp_path / "in", tmp_path / "out", boxes)
    body, organs, lesions = (
        report["modules"][k] for k in ("body_composition", "organs", "lesions")
    )
    assert body["status"] == organs["status"] == lesions["status"] == "ok"
    assert body["muscle_area_cm2"] == pytest.approx(3.2)
    assert body["l3_position_mm"] == pytest.approx(18 * 4)
    assert organs["liver_volume_ml"] == pytest.approx(20 * 40 * 50 * 4 * 0.8 * 0.5 / 1000)
    assert organs["liver_mean_hu"] == pytest.approx(20)
    assert (organs["contrast"], organs["liver_fat_flag"]) == ("no", "below 40 HU")
    good, elsewhere = lesions["measurements"]
    assert good["long_axis_mm"] == pytest.approx(np.hypot(16, 20), abs=0.1)
    assert elsewhere["reasons"] == ["LESION_BOX_INVALID"]

    names = {p.name for p in (tmp_path / "out").iterdir()}
    assert {"report.json", "report.pdf", "report.dcm", "audit.json", "overlay_l3.png"} <= names
    audit = json.loads((tmp_path / "out/audit.json").read_text())
    assert len(audit["inputs_sha256"]) == 60 and "report.pdf" in audit["outputs_sha256"]
    assert "Phantom" not in (tmp_path / "out/report.json").read_text()


@pytest.mark.parametrize(("blood", "word"), [(180, "PRESENT"), (85, "UNCLEAR")])
def test_no_fat_flag_unless_contrast_is_clearly_absent(
    tmp_path, make_series, fake_models, blood, word
):
    hu, labels, bodies = anatomy(liver_hu=20, blood_hu=blood)
    fake_models(labels, bodies)
    make_series(tmp_path / "in", slices=60, hu=hu)
    organs = measure_study(tmp_path / "in", tmp_path / "out")["modules"]["organs"]
    assert organs["liver_fat_flag"] == "not assessed"
    assert f"CONTRAST_{word}_NO_FAT_FLAG" in organs["reasons"]


def test_missing_l3_and_cut_organ_are_reported(tmp_path, make_series, fake_models):
    hu, labels, bodies = anatomy()
    labels[np.isin(labels, [ID["vertebrae_L3"]])] = 0
    labels[55:, 20:60, 10:60] = ID["liver"]
    fake_models(labels, bodies)
    make_series(tmp_path / "in", slices=60, hu=hu)
    modules = measure_study(tmp_path / "in", tmp_path / "out")["modules"]
    assert modules["body_composition"]["reasons"] == ["L3_NOT_IN_FOV"]
    assert modules["organs"]["liver_volume_ml"] is None
    assert {"ORGAN_CUT_OFF", "CONTRAST_UNCLEAR_NO_FAT_FLAG"} <= set(modules["organs"]["reasons"])
    assert modules["lesions"]["reasons"] == ["NO_LESION_BOX"]


def test_one_broken_module_does_not_stop_the_others(
    tmp_path, make_series, fake_models, monkeypatch
):
    hu, labels, bodies = anatomy()
    fake_models(labels, bodies)

    def broken(hu):
        raise RuntimeError("out of memory")

    monkeypatch.setattr(models, "tissues", broken)
    make_series(tmp_path / "in", slices=60, hu=hu)
    modules = measure_study(tmp_path / "in", tmp_path / "out")["modules"]
    assert modules["body_composition"] == {"status": "failed", "reasons": ["MODULE_FAILED"]}
    assert modules["organs"]["status"] == "ok"
    assert modules["organs"]["contrast"] == "no"


@pytest.mark.parametrize(
    ("change", "code"),
    [({"PatientAge": "012Y"}, "UNDER_18"), ({"slices": 9}, "NO_SUITABLE_SERIES")],
)
def test_refused_study_still_gets_a_report(tmp_path, make_series, monkeypatch, change, code):
    monkeypatch.setattr(models, "weight_hashes", lambda model: {})
    make_series(tmp_path / "in", **change)
    report = measure_study(tmp_path / "in", tmp_path / "out")
    assert report["modules"]["organs"]["reasons"] == [code]
    assert (tmp_path / "out/report.pdf").exists()
    validate(report)


IDS = {"L4": 1, "L3": 2, "L2": 3}


def spine(starts, height=7, slices=60):
    labels = np.zeros((slices, 10, 10), np.uint8)
    for name, start in starts.items():
        labels[start : start + height] = IDS[name]
    return labels, labels > 0, np.arange(slices) * 4.0


@pytest.mark.parametrize(
    ("starts", "code"),
    [
        ({"L4": 6, "L2": 24}, "L3_NOT_IN_FOV"),
        ({"L3": 0, "L2": 9}, "L3_CUT_OFF"),
        ({"L4": 6, "L3": 33, "L2": 45}, "L3_LEVEL_UNCLEAR"),
        ({"L4": 24, "L3": 15, "L2": 6}, "L3_LEVEL_UNCLEAR"),
        ({"L3": 15}, "L3_LEVEL_UNCLEAR"),
    ],
)
def test_wrong_level_is_refused(starts, code):
    labels, bodies, z_mm = spine(starts)
    with pytest.raises(Skip) as skip:
        l3_middle(labels, bodies, IDS, z_mm)
    assert skip.value.code == code


def test_slab_weights_by_overlap():
    hu = np.arange(10, dtype=float)[:, None, None] * np.ones((10, 2, 2))
    z_mm = np.arange(10) * 2.0
    assert slab(hu, z_mm, 8.0, 2.0)[0, 0] == pytest.approx(4)
    assert slab(hu, z_mm, 9.0, 2.0)[0, 0] == pytest.approx(4.5)
    assert slab(np.stack([hu[0], hu[9]]), np.array([0.0, 5.0]), 5.0, 5.0)[0, 0] == pytest.approx(9)


@pytest.mark.parametrize(
    "box",
    [None, [1, 2, 3], ["a", 1, 2, 3], [10, 10, 5, 20], [0, 0, 200, 10], [5, 5, 7, 20],
     [-1, 0, 9, 9], [float("nan"), 0, 9, 9]],
)  # fmt: skip
def test_bad_boxes(box):
    with pytest.raises(Skip, match="LESION_BOX_INVALID"):
        check_box(box, (100, 100))


@pytest.mark.parametrize("orientation", [(1, 0, 0, 0, 1, 0), (-1, 0, 0, 0, -1, 0)])
def test_volume_has_hu_and_right_way_up(tmp_path, make_series, orientation):
    hu = np.zeros((40, 32, 48), int)
    hu[30, 4, 6] = 500  # near the first row and column, towards the head
    make_series(tmp_path, hu=hu, orientation=orientation)
    ct = read_volume(read_study(tmp_path)[0])
    array = sitk.GetArrayFromImage(ct)
    k, j, i = np.unravel_index(array.argmax(), array.shape)
    assert array.max() == 500
    place = np.array(ct.TransformIndexToPhysicalPoint([int(i), int(j), int(k)]))
    assert place == pytest.approx([orientation[0] * 6 * 0.5, orientation[4] * 4 * 0.8, 30 * 4])
    assert np.allclose(ct.GetDirection(), np.eye(3).ravel())


def test_report_dicom_belongs_to_the_study(tmp_path, make_series, monkeypatch):
    monkeypatch.setattr(models, "weight_hashes", lambda model: {})
    make_series(tmp_path / "in", study="1.2.77", slices=9)
    measure_study(tmp_path / "in", tmp_path / "out")
    ds = pydicom.dcmread(tmp_path / "out/report.dcm")
    assert (ds.StudyInstanceUID, ds.PatientID, ds.Modality) == ("1.2.77", "P1", "DOC")
    assert ds.EncapsulatedDocument.startswith(b"%PDF")
