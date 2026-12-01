"""Subjective time as an expression-layer estimate, never a state driver.

Objective elapsed time is what the clock measured.  This module estimates how
that interval *may* feel, using the same two ideas as the time-perception
literature:

* prospective timing: negative valence and arousal pull attention toward the
  passage of time, making a wait feel longer;
* retrospective timing: a dense interval with more remembered changes feels
  longer when recalled.

The result is deliberately a small, auditable heuristic.  It must not feed
back into affect, relationship, evidence or memory activation.
"""

from __future__ import annotations

from typing import Any, Dict


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _human(seconds: float) -> str:
    seconds = max(0.0, float(seconds))
    if seconds < 45:
        return "几乎同时"
    if seconds < 3600:
        return f"约 {max(1, round(seconds / 60))} 分钟"
    if seconds < 86400:
        return f"约 {max(1, round(seconds / 3600, 1))} 小时"
    return f"约 {max(1, round(seconds / 86400, 1))} 天"


def estimate(
    elapsed_seconds: float,
    valence: float,
    arousal: float,
    event_count: int = 0,
    memory_count: int = 0,
) -> Dict[str, Any]:
    """Return an expression-only subjective-time estimate.

    ``elapsed_seconds`` is the objective interval.  ``valence`` and ``arousal``
    are the post-event affect values in [-1, 1] and [0, 1].  ``event_count`` and
    ``memory_count`` approximate the density of changes in the interval.
    """
    seconds = max(0.0, float(elapsed_seconds))
    v = _clamp(float(valence), -1.0, 1.0)
    a = _clamp(float(arousal), 0.0, 1.0)
    negative = max(0.0, -v)
    positive = max(0.0, v)

    prospective = (
        0.45
        + 0.70 * negative
        + 0.30 * a
        - 0.20 * positive
    )
    retrospective = 1.0 + 0.025 * min(12, max(0, int(memory_count)))
    density = 1.0 + 0.015 * min(20, max(0, int(event_count)))
    ratio = _clamp(0.55 * prospective + 0.30 * retrospective + 0.15 * density, 0.55, 1.80)
    subjective = seconds * ratio

    if seconds < 45:
        label = "just_now"
    elif ratio >= 1.12:
        label = "longer"
    elif ratio <= 0.88:
        label = "shorter"
    else:
        label = "about_right"

    return {
        "objective_seconds": round(seconds, 3),
        "subjective_seconds": round(subjective, 3),
        "objective_human": _human(seconds),
        "subjective_human": _human(subjective),
        "ratio": round(ratio, 4),
        "label": label,
        "prospective": round(prospective, 4),
        "retrospective": round(retrospective, 4),
        "density": round(density, 4),
        "source": "affect + remembered change density; expression only",
    }
