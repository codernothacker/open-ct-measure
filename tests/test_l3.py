import numpy as np
import pytest

from ctmeasure.bodycomp.l3 import body_problem, levels_plausible, pick_l3_slice

Z = np.arange(0.0, 100.0, 1.0)


def block(low, high, size=10):
    mask = np.zeros((len(Z), 20, 20), bool)
    mask[low:high, :size, :size] = True
    return mask


def test_picks_nearest_annotated_slice():
    found = pick_l3_slice(block(40, 70), Z, np.array([20.0, 45.0, 70.0]))
    assert found.middle_mm == pytest.approx(54.5)
    assert found.index == 1
    assert found.offset_mm == pytest.approx(-9.5)


def test_none_when_no_annotated_slice_is_inside():
    found = pick_l3_slice(block(40, 60), Z, np.array([10.0, 35.0, 62.0]))
    assert found.index is None and found.offset_mm is None


def test_sliver_of_a_tilted_body_is_not_inside():
    mask = block(40, 60)
    mask[60:66, 0, 0] = True
    assert pick_l3_slice(mask, Z, np.array([64.0])).index is None


def test_works_when_slices_run_head_to_foot():
    found = pick_l3_slice(block(40, 70)[::-1], Z[::-1], np.array([70.0, 45.0, 20.0]))
    assert (found.index, found.offset_mm) == (1, pytest.approx(-9.5))


def test_empty_mask_raises():
    with pytest.raises(ValueError, match="empty"):
        pick_l3_slice(block(0, 0), Z, np.array([1.0]))


@pytest.mark.parametrize(
    ("middles", "expected"),
    [
        ({"L4": 0, "L3": 35, "L2": 70}, True),
        ({"L3": 35, "L2": 70}, True),
        ({"L4": 0, "L3": 70, "L2": 105}, False),  # a level is missing between L4 and L3
        ({"L4": 35, "L3": 0, "L2": 70}, False),
        ({"L4": 0, "L2": 35}, False),
        ({"L3": 35}, False),
    ],
)
def test_levels_plausible(middles, expected):
    assert levels_plausible(middles) is expected


def problem(l3_mask, other=None):
    levels = l3_mask * 29
    if other is not None:
        levels[other & ~l3_mask] = 30
    pick = pick_l3_slice(l3_mask, Z, np.array([50.0]))
    return body_problem(levels, levels > 0, 29, pick, Z)


def test_one_whole_body_is_fine():
    assert problem(block(40, 67), block(70, 97)) == ""


def test_l3_covering_two_vertebrae():
    assert "tall" in problem(block(20, 45) | block(50, 75))


def test_vertebra_shared_with_neighbour():
    half = block(40, 67)
    half[:, :5] = False
    assert "only 50%" in problem(half, block(40, 67))
