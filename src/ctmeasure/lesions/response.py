"""How often would measurement error alone change a RECIST 1.1 call for an unchanged patient?"""

import numpy as np


def recist_call(baseline_sum, followup_sum) -> tuple[np.ndarray, np.ndarray]:
    """(progression, partial response) for sums of target diameters in mm.

    Only two time points, so baseline is also the smallest earlier sum.
    """
    baseline, followup = np.asarray(baseline_sum, float), np.asarray(followup_sum, float)
    tiny = 1e-9  # so that exactly 20% or 30% counts, despite rounding
    grown = followup - baseline
    progression = (grown >= 0.20 * baseline - tiny) & (grown >= 5 - tiny)
    response = -grown >= 0.30 * baseline - tiny
    return progression, response


def simulate_unchanged(
    true_mm: np.ndarray,
    ratio: np.ndarray,
    group: np.ndarray,
    lesions: int,
    trials: int,
    rng: np.random.Generator,
) -> tuple[float, float]:
    """Share of trials called (progression, partial response) although nothing changed.

    Each trial draws ``lesions`` true sizes. Each is measured twice, and each measurement takes
    its error (``ratio`` = measured / true) from a random lesion of the same group. The two errors
    are independent, which likely overstates the flips: a model tends to repeat its mistakes.
    """
    true_mm, ratio = np.asarray(true_mm, float), np.asarray(ratio, float)
    codes = np.unique(group, return_inverse=True)[1]
    order = np.argsort(codes, kind="stable")
    counts = np.bincount(codes)
    starts = np.concatenate([[0], counts.cumsum()[:-1]])
    chosen = rng.integers(len(true_mm), size=(trials, lesions))
    sums = []
    for _ in range(2):
        pick = starts[codes[chosen]] + rng.integers(counts[codes[chosen]])
        sums.append((true_mm[chosen] * ratio[order[pick]]).sum(axis=1))
    progression, response = recist_call(*sums)
    return float(progression.mean()), float(response.mean())
