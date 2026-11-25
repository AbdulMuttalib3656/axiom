"""Benchmark statistics: percentile bootstrap over faults, exact one-sided upper bound (Clopper-Pearson) for rates."""
from __future__ import annotations
import math, random

def bootstrap_mean_ci(values: list[float], resamples: int = 10_000, seed: int = 20260101, alpha: float = 0.05) -> tuple[float | None, float | None, float | None]:
    if not values: return None, None, None
    rng = random.Random(seed); n = len(values)
    means = sorted(sum(values[rng.randrange(n)] for _ in range(n)) / n for _ in range(resamples))
    return sum(values) / n, means[int(alpha / 2 * resamples)], means[min(resamples - 1, int((1 - alpha / 2) * resamples))]

def _binom_cdf(k: int, n: int, p: float) -> float:
    if p <= 0: return 1.0
    if p >= 1: return 1.0 if k >= n else 0.0
    # sum of pmf in log space
    lp, lq, s = math.log(p), math.log1p(-p), 0.0
    for i in range(k + 1):
        s += math.exp(math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1) + i * lp + (n - i) * lq)
    return min(1.0, s)

def upper_bound_95(k: int, n: int) -> float | None:
    """One-sided 95% Clopper-Pearson upper bound for a proportion with k events in n trials."""
    if n <= 0: return None
    if k >= n: return 1.0
    lo, hi = 0.0, 1.0
    for _ in range(60):
        mid = (lo + hi) / 2
        if _binom_cdf(k, n, mid) > 0.05: lo = mid
        else: hi = mid
    return hi

def median(xs: list[float]) -> float | None:
    if not xs: return None
    s = sorted(xs); m = len(s) // 2
    return s[m] if len(s) % 2 else (s[m - 1] + s[m]) / 2
