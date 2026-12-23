import numpy as np
import pytest

from ctmeasure.bodycomp.metrics import area_cm2, bland_altman, bootstrap_ci, dice, mean_hu
from ctmeasure.bodycomp.reference import reference_masks


def box(y0, y1, x0, x1, shape=(100, 100)):
    mask = np.zeros(shape, bool)
    mask[y0:y1, x0:x1] = True
    return mask


def test_dice_known_values():
    a = box(0, 10, 0, 10)
    assert dice(a, a) == 1
    assert dice(a, box(0, 10, 5, 15)) == 0.5
    assert dice(a, box(50, 60, 50, 60)) == 0
    assert np.isnan(dice(box(0, 0, 0, 0), box(0, 0, 0, 0)))


def test_area_uses_both_spacings():
    assert area_cm2(box(0, 10, 0, 20), (0.5, 2.0)) == pytest.approx(2.0)


def test_mean_hu():
    hu = np.where(box(0, 10, 0, 10), 40.0, -100.0)
    assert mean_hu(hu, box(0, 10, 0, 20)) == -30
    assert np.isnan(mean_hu(hu, box(0, 0, 0, 0)))


def test_bland_altman_sign_and_limits():
    result = bland_altman([12, 14, 16], [10, 10, 10])
    assert result["bias"] == 4
    assert (result["low"], result["high"]) == pytest.approx((4 - 3.92, 4 + 3.92))


def test_bootstrap_covers_the_true_mean_about_95_percent_of_the_time():
    rng = np.random.default_rng(1)
    hits = 0
    for trial in range(200):
        low, high = bootstrap_ci(np.mean, rng.normal(5, 2, 60), repeats=400, seed=trial)
        hits += low <= 5 <= high
    assert 0.90 <= hits / 200 <= 0.99


def test_bootstrap_keeps_pairs_together():
    x = np.arange(50.0)
    assert bootstrap_ci(lambda a, b: (a - b).mean(), x + 3, x, repeats=200) == (3, 3)
    with pytest.raises(ValueError, match="paired"):
        bootstrap_ci(np.mean, [1, 2], [1])


def test_reference_separates_arms_skin_and_visceral_fat():
    regions = np.zeros((100, 100), np.uint8)
    regions[20:80, 20:80] = 1  # subcutaneous, including skin
    regions[30:70, 30:70] = 2  # muscle
    regions[40:60, 40:60] = 3  # abdominal cavity
    regions[40:60, 2:12] = 2  # arm
    parts = np.where(box(20, 80, 20, 80), 1, 0).astype(np.uint8)
    parts[40:60, 2:12] = 5
    parts[79, 20:80] = 255
    hu = np.full((100, 100), 40.0)
    hu[40:60, 40:50] = -100  # visceral fat
    hu[40:50, 50:60] = -300  # bowel gas
    found = reference_masks(hu, regions, parts, (1.0, 1.0))
    assert found.tissues["muscle"].sum() == 40 * 40 - 20 * 20
    assert found.tissues["vat_proxy"].sum() == 200
    assert found.arms.sum() == 200
    assert found.tissues["sat"].sum() == 59 * 60 - 40 * 40
    # Two pixels go from every side of the 59 x 60 torso.
    assert found.tissues["sat_no_skin"].sum() == 55 * 56 - 40 * 40
    assert not found.valid[79, 20:80].any()
