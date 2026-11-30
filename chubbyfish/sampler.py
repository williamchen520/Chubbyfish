"""Probability post-processing and sampling.

The pipeline is deliberately explicit so every step can be logged and replayed:

    logits --mask--> softmax(T) --floor--> renormalise --> categorical sample
"""

from __future__ import annotations

import math
import random
from typing import Dict, Iterable, List, Sequence, Tuple


class SamplingError(ValueError):
    pass


def softmax(logits: Sequence[float], temperature: float = 1.0) -> List[float]:
    if temperature <= 0:
        raise SamplingError("temperature must be > 0")
    scaled = [float(z) / temperature for z in logits]
    m = max(scaled)
    exps = [math.exp(z - m) for z in scaled]
    total = sum(exps)
    if total <= 0 or not math.isfinite(total):
        raise SamplingError("softmax overflow/underflow")
    return [e / total for e in exps]


def apply_mask(logits: Sequence[float], allowed: Sequence[bool]) -> List[float]:
    return [z if ok else float("-inf") for z, ok in zip(logits, allowed)]


def apply_floor(probs: Sequence[float], floor: float, allowed: Sequence[bool]) -> List[float]:
    """Guarantee a minimum probability for every *available* branch.

    This encodes a modelling commitment: a high-prudence character still has a
    real (if small) chance of answering plainly.  Exceptions are the source of
    human-likeness, so they must not be rounded to zero.
    """
    if floor < 0:
        raise SamplingError("prob_floor must be >= 0")
    n_allowed = sum(1 for ok in allowed if ok)
    if n_allowed == 0:
        raise SamplingError("no behaviour branch is available")
    mass = floor * n_allowed
    if mass >= 1.0:
        raise SamplingError(f"prob_floor={floor} too large for {n_allowed} branches")
    # Reserve `floor` for every available branch, then share the remaining mass
    # proportionally.  This guarantees p_i >= floor *and* sum(p) == 1 (simply
    # lifting and renormalising would violate the floor again).
    scale = 1.0 - mass
    return [(floor + scale * float(p)) if ok else 0.0 for p, ok in zip(probs, allowed)]


def finalize(
    logits: Sequence[float],
    allowed: Sequence[bool],
    temperature: float = 1.0,
    floor: float = 0.0,
) -> List[float]:
    if len(logits) != len(allowed):
        raise SamplingError("logits/allowed length mismatch")
    if not any(allowed):
        raise SamplingError("no behaviour branch is available")
    masked = apply_mask(logits, allowed)
    probs = softmax(masked, temperature)
    return apply_floor(probs, floor, allowed)


def sample(probs: Sequence[float], rng: random.Random) -> int:
    if not probs:
        raise SamplingError("empty probability vector")
    total = sum(probs)
    if abs(total - 1.0) > 1e-6:
        raise SamplingError(f"probabilities do not sum to 1 (got {total:.9f})")
    r = rng.random()
    acc = 0.0
    for i, p in enumerate(probs):
        acc += p
        if r < acc:
            return i
    return len(probs) - 1


def as_dict(probs: Sequence[float], names: Sequence[str]) -> Dict[str, float]:
    return {name: round(float(p), 8) for name, p in zip(names, probs)}


def top_two(probs: Sequence[float]) -> Tuple[int, int, float]:
    order = sorted(range(len(probs)), key=lambda i: probs[i], reverse=True)
    first = order[0]
    second = order[1] if len(order) > 1 else order[0]
    return first, second, float(probs[first] - probs[second])


# -- divergence helpers (shared with the harness) -------------------------

def tvd(p: Sequence[float], q: Sequence[float]) -> float:
    return 0.5 * sum(abs(a - b) for a, b in zip(p, q))


def js_divergence(p: Sequence[float], q: Sequence[float]) -> float:
    m = [(a + b) / 2 for a, b in zip(p, q)]
    return 0.5 * kl(p, m) + 0.5 * kl(q, m)


def kl(p: Sequence[float], q: Sequence[float], eps: float = 1e-12) -> float:
    total = 0.0
    for a, b in zip(p, q):
        if a <= 0:
            continue
        total += a * math.log(a / max(b, eps))
    return total


def entropy(p: Sequence[float]) -> float:
    return -sum(x * math.log(x) for x in p if x > 0)


def normalize_histogram(counts: Iterable[float]) -> List[float]:
    counts = [float(c) for c in counts]
    total = sum(counts)
    if total <= 0:
        raise SamplingError("empty histogram")
    return [c / total for c in counts]
