import pytest

from ctmeasure.bodycomp.subgroups import age_bin, contrast, maker, thickness_bin


@pytest.mark.parametrize(
    ("agent", "series", "expected"),
    [
        ("APPLIED", "CT WB 3.0", "yes"),
        ("Omnipaque 300", "", "yes"),
        ("GASTROVIEW & OPTI 320 100cc", "", "yes"),
        ("", "Venous phase    5.0  B30f", "yes"),
        ("H20 &", "Abdomen", "not recorded"),
        ("", "PET-CT SERIES", "not recorded"),
        ("None", "CT IMAGES", "not recorded"),
        ("", "Abdomen NATIVE 5.0", "no"),
        ("", "CT NON-ENHANCED", "no"),
    ],
)
def test_contrast(agent, series, expected):
    assert contrast(agent, series) == expected


def test_bins():
    values = [0.0, float("nan"), 2.0, 2.5, 5.0, 7.5]
    assert [thickness_bin(v) for v in values] == [
        "not recorded", "not recorded", "<=2 mm", "2-5 mm", "2-5 mm", ">5 mm",
    ]  # fmt: skip
    assert [age_bin(a) for a in ("049Y", "050Y", "070Y", "")] == [
        "<50", "50-69", ">=70", "not recorded",
    ]  # fmt: skip
    assert [maker(m) for m in ("SIEMENS", "GE MEDICAL SYSTEMS / MIMvista", "Philips", "")] == [
        "Siemens", "GE", "Other", "not recorded",
    ]  # fmt: skip
