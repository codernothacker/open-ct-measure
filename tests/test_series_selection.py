import pytest

from ctmeasure.service.select import age_years, choose, problem, read_study, sharpness


def only(folder):
    (series,) = read_study(folder)
    return series


def test_good_series_is_accepted(tmp_path, make_series):
    uid = make_series(tmp_path)
    chosen, refused = choose(read_study(tmp_path))
    assert chosen.uid == uid and refused == {}


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"Modality": "MR"}, "NOT_CT"),
        ({"ImageType": ["ORIGINAL", "PRIMARY", "LOCALIZER"]}, "NOT_AXIAL"),
        ({"orientation": (1, 0, 0, 0, 0, -1)}, "NOT_AXIAL"),
        ({"orientation": (1, 0, 0, 0, 0.966, 0.259)}, "NOT_AXIAL"),
        ({"slices": 12}, "TOO_FEW_SLICES"),
        ({"skip": (15,)}, "MISSING_SLICES"),
        ({"step": 7.5}, "SLICES_TOO_THICK"),
        ({"SliceThickness": 8}, "SLICES_TOO_THICK"),
        ({"step": 0.0}, "MISSING_SLICES"),
    ],
)
def test_refusals(tmp_path, make_series, change, code):
    make_series(tmp_path, **change)
    assert problem(only(tmp_path)) == code
    assert choose(read_study(tmp_path))[0] is None


def test_soft_kernel_wins_then_longer_scan(tmp_path, make_series):
    make_series(tmp_path / "a", ConvolutionKernel="LUNG", slices=60)
    make_series(tmp_path / "b", ConvolutionKernel="B30f", slices=40)
    best = make_series(tmp_path / "c", ConvolutionKernel="B30f", slices=50)
    assert choose(read_study(tmp_path))[0].uid == best


@pytest.mark.parametrize(
    ("kernel", "expected"),
    [("B30f", 0), ("B70f", 2), ("STANDARD", 0), ("BONE", 2), ("", 1), ("FC08", 0)],
)
def test_sharpness(kernel, expected):
    assert sharpness(kernel) == expected


def test_child_blocks_the_whole_study(tmp_path, make_series):
    make_series(tmp_path / "a", PatientAge="009Y")
    make_series(tmp_path / "b")
    chosen, refused = choose(read_study(tmp_path))
    assert chosen is None and set(refused.values()) == {"UNDER_18"}


def test_age_from_birth_date_when_age_is_missing(tmp_path, make_series):
    make_series(tmp_path, PatientAge="", PatientBirthDate="20050601", StudyDate="20200101")
    assert 14 < age_years(only(tmp_path).headers[0]) < 15


def test_mixed_studies_are_refused(tmp_path, make_series):
    make_series(tmp_path / "a", study="1.2.3")
    make_series(tmp_path / "b", study="1.2.4")
    with pytest.raises(ValueError, match="2 studies"):
        read_study(tmp_path)


def test_other_files_are_ignored(tmp_path, make_series):
    make_series(tmp_path)
    (tmp_path / "readme.txt").write_text("hello")
    assert len(read_study(tmp_path)) == 1
