"""ACT-R-style activation: memories decay, get reinforced, and are recalled
probabilistically when a cue matches.

This is deliberately separate from the personality traits. Recall changes what
the character knows; it never edits `theta`, trait bounds or the adaptive state.

    B_i = ln(sum_j age_j^-d)    # age_j in real seconds
    A_i = B_i + w_sem * relevance + w_imp * (importance-5)/5 + noise
    P(recall) = sigmoid((A_i - tau) / scale)
"""

from __future__ import annotations

import math
import random
from typing import Dict, Iterable, List, Sequence


def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def base_activation(access_turns: Sequence[int], current_turn: int, decay: float) -> float:
    """Legacy turn-based activation.

    Deprecated for runtime use: ACT-R defines ``t_j`` in real seconds.
    Kept for callers/tests that still measure elapsed time in turns.
    """
    ages = [max(0.5, float(current_turn) - float(turn) + 0.5) for turn in access_turns]
    if not ages:
        ages = [max(0.5, float(current_turn) + 0.5)]
    d = max(0.0, float(decay))
    return math.log(sum(age ** (-d) for age in ages))


SECONDS_PER_DAY = 86400.0


def base_activation_time(
    access_times: Sequence[float], current_time: float, decay: float
) -> float:
    """ACT-R base activation with real epoch seconds.

    Epoch timestamps are in seconds, but the ACT-R decay constant ``d`` is
    conventionally expressed per day.  Convert ages to days before applying
    the power law; otherwise a memory becomes unreachable after a few minutes.
    """
    ages = [
        max(0.5 / SECONDS_PER_DAY, (float(current_time) - float(stamp)) / SECONDS_PER_DAY)
        for stamp in access_times
    ]
    if not ages:
        ages = [0.5 / SECONDS_PER_DAY]
    d = max(0.0, float(decay))
    return math.log(sum(age ** (-d) for age in ages))


def recall_probability(activation: float, threshold: float, scale: float) -> float:
    s = max(1e-3, float(scale))
    return 1.0 / (1.0 + math.exp(-(float(activation) - float(threshold)) / s))


def level(activation: float, working: float = 1.0, archival: float = -0.5) -> str:
    if activation >= float(working):
        return "working"
    if activation >= float(archival):
        return "archival"
    return "cold"


def edge_weight(
    tokens_a: Sequence[str],
    tokens_b: Sequence[str],
    same_behavior: bool,
    turn_gap: int,
    cfg: Dict,
    semantic_similarity: float = 0.0,
    use_semantic: bool = False,
) -> float:
    a, b = set(tokens_a), set(tokens_b)
    if not a or not b:
        return 0.0
    overlap = len(a & b) / len(a | b)
    if use_semantic and semantic_similarity > 0:
        overlap = max(overlap, float(semantic_similarity))
    if same_behavior and overlap > 0:
        overlap = max(overlap, float(cfg.get("same_behavior_bonus", 0.1)))
    window = max(1.0, float(cfg.get("time_window", 20)))
    temporal = 1.0 / (1.0 + max(0, int(turn_gap)) / window)
    return round(overlap * temporal, 4)


def offset(info: Dict, delta: float, cfg: Dict) -> Dict:
    score = float(info["activation"]) + float(delta)
    updated = dict(info)
    updated["activation"] = round(score, 4)
    updated["probability"] = round(
        recall_probability(score, float(cfg.get("threshold", 0.35)), float(cfg.get("scale", 0.25))), 4
    )
    updated["level"] = level(
        score, float(cfg.get("working", 1.0)), float(cfg.get("archival", -0.5))
    )
    return updated


def boosted(info: Dict, boost: float, cfg: Dict) -> Dict:
    updated = offset(info, max(0.0, float(boost)), cfg)
    updated["spread_boost"] = round(max(0.0, float(boost)), 4)
    return updated


def mood_congruence(mood_dev: Sequence[float] | None, affect_tag: Dict | None) -> float:
    """Cosine between current mood deviation and a memory's affect tag."""
    if not mood_dev or not isinstance(affect_tag, dict):
        return 0.0
    try:
        if isinstance(mood_dev, dict):
            mv = float(mood_dev.get("v", 0.0))
            ma = float(mood_dev.get("a", 0.0))
        else:
            mv, ma = float(mood_dev[0]), float(mood_dev[1])
        tv, ta = float(affect_tag.get("v", 0.0)), float(affect_tag.get("a", 0.0))
    except (TypeError, ValueError, IndexError):
        return 0.0
    m_norm = math.sqrt(mv * mv + ma * ma)
    t_norm = math.sqrt(tv * tv + ta * ta)
    if m_norm <= 1e-9 or t_norm <= 1e-9:
        return 0.0
    return max(-1.0, min(1.0, (mv * tv + ma * ta) / (m_norm * t_norm)))


def activation_score(
    access_turns: Sequence[int],
    current_turn: int,
    relevance: float,
    importance: float,
    cfg: Dict,
    rng: random.Random | None = None,
    *,
    access_times: Sequence[float] | None = None,
    current_time: float | None = None,
    mood_dev: Sequence[float] | None = None,
    affect_tag: Dict | None = None,
    sleep_offset: float = 0.0,
    loop_boost: float = 0.0,
    context_boost: float = 0.0,
    suppression: float = 0.0,
) -> Dict[str, float | str]:
    if access_times is not None and current_time is not None:
        base = base_activation_time(
            access_times, current_time, float(cfg.get("decay", 0.5))
        )
    else:
        base = base_activation(access_turns, current_turn, float(cfg.get("decay", 0.5)))
    mood_term = float(cfg.get("mood_weight", 0.0)) * mood_congruence(mood_dev, affect_tag)
    base += (mood_term + float(sleep_offset) + float(loop_boost)
             + float(context_boost) - float(suppression))
    semantic = float(cfg.get("semantic_weight", 1.0)) * _clamp(relevance)
    importance_term = float(cfg.get("importance_weight", 0.15)) * ((float(importance) - 5.0) / 5.0)
    noise = 0.0
    if rng is not None and float(cfg.get("noise", 0.25)) > 0:
        noise = rng.gauss(0.0, float(cfg.get("noise", 0.25)))
    score = base + semantic + importance_term + noise
    probability = recall_probability(
        score, float(cfg.get("threshold", 0.35)), float(cfg.get("scale", 0.25))
    )
    return {
        "activation": round(score, 4),
        "base": round(base, 4),
        "mood": round(mood_term, 4),
        "sleep_offset": round(float(sleep_offset), 4),
        "loop_boost": round(float(loop_boost), 4),
        "context_boost": round(float(context_boost), 4),
        "suppression": round(float(suppression), 4),
        "semantic": round(semantic, 4),
        "importance": round(importance_term, 4),
        "noise": round(noise, 4),
        "probability": round(probability, 4),
        "level": level(
            score,
            float(cfg.get("working", 1.0)),
            float(cfg.get("archival", -0.5)),
        ),
    }
