from observability.metrics import Metrics
from observability.stats import bootstrap_ci, percentile, wilson_interval


def test_percentile_interpolates_like_numpy():
    xs = [10, 20, 30, 40, 50]
    assert percentile(xs, 0.5) == 30.0 and percentile(xs, 0.75) == 40.0 and percentile(xs, 0.95) == 48.0
    assert percentile([7], 0.95) == 7.0 and percentile([], 0.5) == 0.0


def test_bootstrap_ci_is_deterministic_and_brackets_the_mean():
    values = [1.0] * 30 + [0.0] * 10
    lo, hi = bootstrap_ci(values)
    assert (lo, hi) == bootstrap_ci(values)
    assert lo < 0.75 < hi and 0.55 < lo and hi < 0.95


def test_wilson_interval():
    lo, hi = wilson_interval(30, 40)
    assert 0.59 < lo < 0.62 and 0.84 < hi < 0.87
    assert wilson_interval(0, 0) == (0.0, 0.0)


def test_metrics_snapshot_has_p75_and_cache_rate():
    m = Metrics()
    for i, lat in enumerate([100, 200, 300, 400]):
        m.record("situational", "en", lat, 1, ["cache_hit"] if i == 0 else [])
    snap = m.snapshot()
    assert snap["latency_ms_p75"] == 325.0 and snap["cache_hit_rate"] == 0.25
