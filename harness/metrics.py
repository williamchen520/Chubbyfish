"""Quantitative metrics for the harness.  No LLM judge, no vibes."""

from __future__ import annotations

import math
from typing import Dict, List, Sequence, Tuple

from chubbyfish.sampler import entropy, tvd


def wilson(k: int, n: int, z: float = 1.96) -> Tuple[float, float]:
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


def branch_calibration(
    observed_hist: Sequence[float],
    expected_probs: Sequence[float],
    n: int,
    labels: Sequence[str],
) -> Dict:
    """Compare realised branch frequencies with the model-implied probability."""
    rows = []
    chi2 = 0.0
    covered = 0
    for label, obs, exp in zip(labels, observed_hist, expected_probs):
        k = round(obs * n)
        lo, hi = wilson(k, n)
        z = (obs - exp) / math.sqrt(max(exp * (1 - exp) / n, 1e-12))
        inside = lo <= exp <= hi
        covered += int(inside)
        chi2 += (obs - exp) ** 2 / max(exp, 1e-9)
        rows.append(
            {
                "branch": label,
                "observed": round(obs, 4),
                "expected": round(exp, 4),
                "abs_diff": round(abs(obs - exp), 4),
                "z": round(z, 2),
                "wilson_95": [round(lo, 4), round(hi, 4)],
                "expected_in_ci": inside,
            }
        )
    # Expected TVD from pure multinomial noise: E|p_hat - p| ~ sqrt(2p(1-p)/(pi n)).
    null_tvd = 0.5 * sum(
        math.sqrt(2 * p * (1 - p) / (math.pi * n)) for p in expected_probs if 0 < p < 1
    )
    observed_tvd = tvd(observed_hist, expected_probs)
    return {
        "n": n,
        "rows": rows,
        "tvd": round(observed_tvd, 4),
        "null_tvd": round(null_tvd, 4),
        "tvd_vs_null": round(observed_tvd / null_tvd, 2) if null_tvd else 0.0,
        "max_abs_diff": round(max(r["abs_diff"] for r in rows), 4),
        "chi2": round(chi2 * n, 2),
        "df": len(labels) - 1,
        "branches_expected_in_ci": f"{covered}/{len(labels)}",
    }


def pulse_metrics(values: Sequence[float], reference: float, pulse_index: int, dt: float = 1.0) -> Dict:
    """Rise / peak / decay half-life / recovery for one emotion pulse response."""
    deltas = [v - reference for v in values]
    peak_idx = max(range(pulse_index, len(values)), key=lambda i: abs(deltas[i]))
    peak_delta = deltas[peak_idx]
    rise_steps = (peak_idx - pulse_index) * dt

    tail = [(i * dt, deltas[i]) for i in range(peak_idx + 1, len(values)) if abs(deltas[i]) > 1e-9]
    half_life = float("nan")
    sign = 1.0 if peak_delta >= 0 else -1.0
    pts = [(t, math.log(abs(d))) for t, d in tail if d * sign > 0 and abs(d) > 0.02 * abs(peak_delta)]
    if len(pts) >= 4:
        n = len(pts)
        mx = sum(t for t, _ in pts) / n
        my = sum(y for _, y in pts) / n
        num = sum((t - mx) * (y - my) for t, y in pts)
        den = sum((t - mx) ** 2 for t, _ in pts)
        slope = num / den if den else 0.0
        if slope < -1e-6:
            half_life = math.log(2) / (-slope)

    recovery = next(
        (
            (i - peak_idx) * dt
            for i in range(peak_idx + 1, len(values))
            if abs(deltas[i]) <= 0.05 * abs(peak_delta)
        ),
        float("nan"),
    )
    auc = sum(abs(d) for d in deltas[pulse_index:]) * dt
    return {
        "peak_delta": round(peak_delta, 4),
        "peak_index": peak_idx,
        "rise_steps": rise_steps,
        "fitted_half_life_turns": round(half_life, 3),
        "recovery_95pct_steps": recovery,
        "auc_abs": round(auc, 4),
    }


def stability(prob_rows: Sequence[Sequence[float]], window: int = 50) -> Dict:
    """How far does the behaviour-distribution centroid wander over time?"""
    k = len(prob_rows[0])
    means: List[List[float]] = []
    for start in range(0, len(prob_rows) - window + 1, window):
        chunk = prob_rows[start:start + window]
        means.append([sum(row[j] for row in chunk) / window for j in range(k)])
    per_branch_std = [
        math.sqrt(sum((m[j] - sum(x[j] for x in means) / len(means)) ** 2 for m in means) / len(means))
        for j in range(k)
    ]
    jumps = [tvd(means[i], means[i + 1]) for i in range(len(means) - 1)]
    return {
        "windows": len(means),
        "window_size": window,
        "mean_branch_std": round(sum(per_branch_std) / k, 4),
        "max_branch_std": round(max(per_branch_std), 4),
        "max_consecutive_tvd": round(max(jumps), 4) if jumps else 0.0,
        "first_last_tvd": round(tvd(means[0], means[-1]), 4) if len(means) > 1 else 0.0,
        "mean_entropy": round(sum(entropy(row) for row in prob_rows) / len(prob_rows), 4),
    }


def discriminability(hist_a: Sequence[float], hist_b: Sequence[float]) -> float:
    """TVD between two characters' realised behaviour mixes (persona signal)."""
    return round(tvd(hist_a, hist_b), 4)
