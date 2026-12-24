import numpy as np
import pytest

from ctmeasure.lesions.prompts import jitter_box
from ctmeasure.lesions.response import recist_call, simulate_unchanged


def test_jittered_box_contains_the_lesion_box_and_stays_loose():
    rng = np.random.default_rng(0)
    box = np.array([100, 200, 140, 220])
    for _ in range(500):
        x0, y0, x1, y1 = jitter_box(box, (512, 512), rng)
        assert x0 <= 100 and y0 <= 200 and x1 >= 140 and y1 >= 220
        assert 1.2 * 40 <= x1 - x0 <= 1.6 * 40
        assert 1.2 * 20 <= y1 - y0 <= 1.6 * 20


def test_jittered_box_is_clipped_and_repeatable():
    first, second = (
        jitter_box([0, 0, 50, 512], (512, 512), np.random.default_rng(3)) for _ in "ab"
    )
    assert (first == second).all()
    assert first.min() >= 0 and first.max() <= 512


def test_empty_box_is_refused():
    with pytest.raises(ValueError):
        jitter_box([5, 5, 5, 9], (10, 10), np.random.default_rng(0))


def test_recist_thresholds():
    baseline = [100, 100, 20, 25, 100, 100]
    followup = [120, 119.9, 24.5, 30, 70, 70.1]
    progression, response = recist_call(baseline, followup)
    # 20 to 24.5 mm is +22% but only +4.5 mm, so it is not progression.
    assert progression.tolist() == [True, False, False, True, False, False]
    assert response.tolist() == [False, False, False, False, True, False]


def test_no_flips_without_random_error():
    true, group = np.array([20.0, 40, 60]), np.array(["a", "a", "b"])
    for ratio in (1.0, 1.4):  # the same relative error twice cancels
        result = simulate_unchanged(
            true, np.full(3, ratio), group, 2, 1000, np.random.default_rng(0)
        )
        assert result == (0, 0)


def test_flip_rate_matches_hand_calculation():
    # Measured as 1x or 1.5x with equal chance: up 50% in 1/4 of trials, down 33% in 1/4.
    true, ratio = np.full(2, 40.0), np.array([1, 1.5])
    result = simulate_unchanged(true, ratio, np.zeros(2), 1, 200_000, np.random.default_rng(0))
    assert result == pytest.approx((0.25, 0.25), abs=0.005)


def test_errors_stay_in_their_group():
    # Group b never errs, group a errs a lot. Lesions of b alone must not flip.
    true, ratio = np.array([30.0, 30, 30]), np.array([1, 2, 1])
    group = np.array(["a", "a", "b"])
    result = simulate_unchanged(true, ratio, group, 1, 100_000, np.random.default_rng(0))
    assert result == pytest.approx((2 / 3 / 4, 2 / 3 / 4), abs=0.005)
