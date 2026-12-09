"""Paired bootstrap over replicates."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Interval:
    mean: float
    lo: float
    hi: float

    def as_dict(self) -> dict[str, float]:
        return {"mean": self.mean, "lo": self.lo, "hi": self.hi}


def bootstrap_mean(values: np.ndarray, draws: int = 4000, seed: int = 7) -> Interval:
    values = np.asarray(values, dtype=float)
    if values.size == 0:
        return Interval(float("nan"), float("nan"), float("nan"))
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, values.size, size=(draws, values.size))
    means = values[idx].mean(axis=1)
    return Interval(float(values.mean()), float(np.quantile(means, 0.025)), float(np.quantile(means, 0.975)))


def bootstrap_ratio(num: np.ndarray, den: np.ndarray, draws: int = 4000, seed: int = 7) -> Interval:
    """Ratio of sums, resampling replicates together (paired)."""
    num = np.asarray(num, dtype=float)
    den = np.asarray(den, dtype=float)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, num.size, size=(draws, num.size))
    ratios = num[idx].sum(axis=1) / np.maximum(den[idx].sum(axis=1), 1e-12)
    return Interval(
        float(num.sum() / max(den.sum(), 1e-12)), float(np.quantile(ratios, 0.025)), float(np.quantile(ratios, 0.975))
    )
