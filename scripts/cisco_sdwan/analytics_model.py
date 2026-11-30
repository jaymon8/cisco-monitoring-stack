"""Hourly SD-WAN analytics; timestamps are Unix hours."""
from math import isfinite
from statistics import linear_regression, median

METRICS = ("loss_percentage", "latency", "jitter")


def summarize(samples, hour, floor):
    """Estimate the next hour and score degradation against previous hours."""
    history = sorted((t, v) for t, v in samples.items()
                     if hour - 24 <= t <= hour and isfinite(v) and v >= 0)
    if len(history) < 7 or history[-1][0] != hour:
        return None
    times, values = zip(*history)
    slope, intercept = linear_regression([t - hour for t in times], values)
    baseline = median(values[:-1])
    mad = median(abs(v - baseline) for v in values[:-1])
    return max(0.0, intercept + slope), (values[-1] - baseline) / max(1.4826 * mad, floor)


def rank_paths(paths, limits):
    """Rank only alternatives with complete predictions meeting all thresholds."""
    eligible = []
    for path, metrics in paths.items():
        if all(m in metrics for m in METRICS):
            score = max(metrics[m] / limits[m] for m in METRICS)
            if score <= 1:
                eligible.append((score, path))
    return min(eligible)[1] if len(paths) >= 2 and eligible else None
