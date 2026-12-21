"""Small statistics helpers shared by /metrics and the evaluation scripts (no numpy needed)."""
import random


def percentile(values: list[float], p: float) -> float:
    """p in 0..1, linear interpolation between the two nearest ranks (same as numpy's default)."""
    if not values:
        return 0.0
    xs = sorted(values)
    pos = p * (len(xs) - 1)
    lo = int(pos)
    hi = min(lo + 1, len(xs) - 1)
    return round(xs[lo] + (xs[hi] - xs[lo]) * (pos - lo), 1)


def bootstrap_ci(values: list[float], n_boot: int = 2000, alpha: float = 0.05, seed: int = 0) -> tuple[float, float]:
    """Bootstrap confidence interval of the MEAN. With only 40 questions a single number hides how uncertain it is."""
    if not values:
        return (0.0, 0.0)
    rng = random.Random(seed)
    n = len(values)
    means = sorted(sum(values[rng.randrange(n)] for _ in range(n)) / n for _ in range(n_boot))
    return (round(means[int(alpha / 2 * n_boot)], 3), round(means[int((1 - alpha / 2) * n_boot) - 1], 3))


def wilson_interval(successes: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """Wilson 95% interval for a proportion such as hit@5 (better than the normal approximation for small n)."""
    if n == 0:
        return (0.0, 0.0)
    p = successes / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / denom
    return (round(centre - half, 3), round(centre + half, 3))
