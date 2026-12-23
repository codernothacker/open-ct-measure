"""Scores for body composition: overlap, area, agreement and confidence intervals."""

import numpy as np


def dice(a: np.ndarray, b: np.ndarray) -> float:
    """Overlap from 0 to 1. NaN when both are empty, since there is nothing to agree on."""
    total = np.count_nonzero(a) + np.count_nonzero(b)
    return 2 * np.count_nonzero(a & b) / total if total else float("nan")


def area_cm2(mask: np.ndarray, pixel_mm: tuple[float, float]) -> float:
    return np.count_nonzero(mask) * pixel_mm[0] * pixel_mm[1] / 100


def mean_hu(hu: np.ndarray, mask: np.ndarray) -> float:
    return float(hu[mask].mean()) if mask.any() else float("nan")


def bland_altman(model: np.ndarray, reference: np.ndarray) -> dict[str, float]:
    """Bias is model minus reference. The limits hold about 95% of differences if roughly normal."""
    difference = np.asarray(model, float) - np.asarray(reference, float)
    bias, sd = difference.mean(), difference.std(ddof=1)
    return {"bias": bias, "low": bias - 1.96 * sd, "high": bias + 1.96 * sd}


def bootstrap_ci(statistic, *samples, repeats: int = 5000, seed: int = 0) -> tuple[float, float]:
    """95% percentile interval, resampling cases. Paired samples are resampled together."""
    samples = [np.asarray(s) for s in samples]
    count = len(samples[0])
    if any(len(s) != count for s in samples):
        raise ValueError("samples must be paired")
    rng = np.random.default_rng(seed)
    picks = rng.integers(0, count, (repeats, count))
    values = [statistic(*(s[pick] for s in samples)) for pick in picks]
    low, high = np.percentile(values, [2.5, 97.5])
    return float(low), float(high)
