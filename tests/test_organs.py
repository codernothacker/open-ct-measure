import io
import sys
import tarfile
from pathlib import Path

import numpy as np
import pytest

from ctmeasure.organs.measure import core, density, liver_fat_flag, touches_end, volume_ml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "eval"))
from download_msd import parse_headers  # noqa: E402

VOXEL = (2.0, 1.0, 1.0)


def block(edge=10):
    mask = np.zeros((20, 40, 40), bool)
    mask[5:15, 10 : 10 + 2 * edge, 10 : 10 + 2 * edge] = True
    return mask


def test_volume_uses_voxel_size():
    assert volume_ml(block(), VOXEL) == pytest.approx(20 * 20 * 20 / 1000)


def test_core_shrinks_by_mm_not_voxels():
    inner = np.argwhere(core(block(), VOXEL))
    # Distance runs from the first voxel outside: 2 mm slices lose 1, 1 mm pixels lose 3.
    assert inner.min(0).tolist() == [6, 13, 13]
    assert inner.max(0).tolist() == [13, 26, 26]


def test_core_treats_scan_border_as_edge():
    assert not core(np.ones((9, 9, 9), bool), (1, 1, 1))[0].any()


def test_density_ignores_edge_and_implausible_values():
    mask, hu = block(edge=14), np.full((20, 40, 40), -100.0)
    hu[core(mask, VOXEL)] = 55
    hu[10, 20, 20] = 1500
    result = density(hu, mask, VOXEL)
    assert result["hu"] == pytest.approx(55)
    assert 0.99 < result["kept"] < 1


def test_density_is_nan_when_too_little_is_left():
    assert np.isnan(density(np.zeros((20, 40, 40)), block(edge=3), VOXEL)["hu"])
    assert np.isnan(density(np.zeros((20, 40, 40)), np.zeros((20, 40, 40), bool), VOXEL)["hu"])


def test_touches_end():
    mask = block()
    assert not touches_end(mask)
    mask[-1, 0, 0] = True
    assert touches_end(mask)


@pytest.mark.parametrize(
    ("hu", "contrast", "expected"),
    [
        (39.9, "no", "below 40 HU"),
        (40.0, "no", "not below 40 HU"),
        (20.0, "yes", "not assessed"),
        (20.0, "unclear", "not assessed"),
        (float("nan"), "no", "not assessed"),
    ],
)
def test_liver_fat_flag(hu, contrast, expected):
    assert liver_fat_flag(hu, contrast) == expected


def test_parse_headers_finds_the_same_files_as_tarfile():
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as archive:
        for name, size in (("a/one.nii.gz", 700), ("a/two.nii.gz", 512), ("empty", 0)):
            info = tarfile.TarInfo(name)
            info.size = size
            archive.addfile(info, io.BytesIO(b"x" * size))
    data = buffer.getvalue()
    found, _, end = parse_headers(data)
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        assert found == [(m.name, m.offset_data, m.size) for m in archive]
    assert end
