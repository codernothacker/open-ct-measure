"""RECIST measurement on synthetic shapes with known answers (PLAN.md step 3.5)."""

import numpy as np
import pytest

from ctmeasure.lesions.recist import largest_component, measure_recist

SPACINGS = [(1.0, 1.0), (0.7, 0.7), (0.5, 0.9)]
ANGLES = [0, 17, 30, 45, 73, 90, 135]


def grid(spacing, size_mm=100.0):
    """Physical x, y of each pixel centre, with the origin in the middle."""
    row_mm, col_mm = spacing
    ny, nx = round(size_mm / row_mm), round(size_mm / col_mm)
    y = (np.arange(ny) - (ny - 1) / 2) * row_mm
    x = (np.arange(nx) - (nx - 1) / 2) * col_mm
    return np.meshgrid(x, y)


def rotated(spacing, angle_deg):
    x, y = grid(spacing)
    t = np.radians(angle_deg)
    return x * np.cos(t) + y * np.sin(t), -x * np.sin(t) + y * np.cos(t)


def tolerance(spacing):
    """Rasterising moves each end of an axis by up to about one pixel diagonal."""
    return 1.5 * np.hypot(*spacing)


def angle_difference(a, b):
    return abs((a - b + 90) % 180 - 90)


@pytest.mark.parametrize("spacing", SPACINGS)
@pytest.mark.parametrize("diameter", [8, 20, 60])
def test_circle(spacing, diameter):
    x, y = grid(spacing)
    m = measure_recist(np.hypot(x, y) <= diameter / 2, spacing)
    assert m.long_axis_mm == pytest.approx(diameter, abs=tolerance(spacing))
    assert m.short_axis_mm == pytest.approx(diameter, abs=tolerance(spacing))


@pytest.mark.parametrize("spacing", SPACINGS)
@pytest.mark.parametrize("angle", ANGLES)
def test_ellipse(spacing, angle):
    u, v = rotated(spacing, angle)
    m = measure_recist((u / 30) ** 2 + (v / 12) ** 2 <= 1, spacing)
    assert m.long_axis_mm == pytest.approx(60, abs=tolerance(spacing))
    assert m.short_axis_mm == pytest.approx(24, abs=tolerance(spacing))
    assert angle_difference(m.angle_deg, angle) < 5


@pytest.mark.parametrize("spacing", SPACINGS)
@pytest.mark.parametrize("angle", ANGLES)
def test_rotated_rectangle(spacing, angle):
    """The long axis is the diagonal; the short axis is the longest chord perpendicular to it."""
    length, width = 50.0, 20.0
    u, v = rotated(spacing, angle)
    m = measure_recist((np.abs(u) <= length / 2) & (np.abs(v) <= width / 2), spacing)
    diagonal = np.hypot(length, width)
    assert m.long_axis_mm == pytest.approx(diagonal, abs=tolerance(spacing))
    assert m.short_axis_mm == pytest.approx(width * diagonal / length, abs=tolerance(spacing))


def test_axis_aligned_rectangle_is_exact():
    mask = np.zeros((20, 20), bool)
    mask[5:8, 4:8] = True  # 3 rows x 4 columns
    m = measure_recist(mask, (1.0, 1.0))
    assert m.long_axis_mm == pytest.approx(5.0)
    assert m.short_axis_mm == pytest.approx(3.75, abs=0.2)


def test_spacing_order_is_row_then_column():
    mask = np.zeros((20, 20), bool)
    mask[2:12, 5] = True  # 10 rows, 1 column
    assert measure_recist(mask, (2.0, 0.5)).long_axis_mm == pytest.approx(np.hypot(20, 0.5))


def test_length_scales_with_spacing():
    x, y = grid((1.0, 1.0))
    mask = (x / 20) ** 2 + (y / 9) ** 2 <= 1
    one, two = measure_recist(mask, (1, 1)), measure_recist(mask, (2, 2))
    assert two.long_axis_mm == pytest.approx(2 * one.long_axis_mm)
    assert two.short_axis_mm == pytest.approx(2 * one.short_axis_mm)


def test_single_pixel():
    mask = np.zeros((5, 5), bool)
    mask[2, 2] = True
    m = measure_recist(mask, (1.0, 1.0))
    assert m.long_axis_mm == pytest.approx(np.sqrt(2))
    assert 0 < m.short_axis_mm <= m.long_axis_mm


def test_mask_touching_the_image_edge():
    m = measure_recist(np.ones((30, 40), bool), (1.0, 1.0))
    assert m.long_axis_mm == pytest.approx(50.0)


def test_random_blobs_have_short_axis_no_longer_than_long_axis():
    rng = np.random.default_rng(0)
    for _ in range(50):
        m = measure_recist(rng.random((25, 25)) > 0.5, (0.6, 0.8))
        assert 0 < m.short_axis_mm <= m.long_axis_mm + 1e-9


def test_only_the_largest_component_is_measured():
    mask = np.zeros((60, 60), bool)
    mask[10:20, 10:20] = True
    alone = measure_recist(mask, (1.0, 1.0))
    mask[50:52, 50:52] = True
    assert largest_component(mask).sum() == 100
    assert measure_recist(mask, (1.0, 1.0)) == alone


@pytest.mark.parametrize("spacing", [(0, 1), (-1, 1), (np.nan, 1)])
def test_invalid_spacing(spacing):
    with pytest.raises(ValueError, match="spacing"):
        measure_recist(np.ones((3, 3)), spacing)


def test_empty_mask():
    with pytest.raises(ValueError, match="empty"):
        measure_recist(np.zeros((5, 5)), (1.0, 1.0))


def test_3d_mask_is_rejected():
    with pytest.raises(ValueError, match="2D"):
        measure_recist(np.ones((3, 3, 3)), (1.0, 1.0))


def test_long_axis_ends_match_its_length():
    mask = np.zeros((30, 30), bool)
    mask[5:9, 10:22] = True
    result = measure_recist(mask, (2.0, 0.5))
    first, second = np.array(result.long_axis_ends)
    assert np.linalg.norm(second - first) == pytest.approx(result.long_axis_mm)
    assert sorted([first[0], second[0]]) == pytest.approx([9.5 * 0.5, 21.5 * 0.5])
