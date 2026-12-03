"""Modern Hopfield pattern completion for memory candidates (N-02).

This is a prototype, not a replacement for ACT-R. It takes embeddings already
stored on memory rows and returns candidate memory ids after a few energy
descent steps. The caller still decides whether to deliver a candidate through
the existing ACT-R probability.

The update is the modern Hopfield / attention form:

    state <- X · softmax(beta · Xᵀ · state)

where ``X`` is the matrix of stored patterns. The returned score is the cosine
between the completed state and each stored pattern, not a recall probability.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Sequence, Tuple


@dataclass(frozen=True)
class HopfieldHit:
    memory_id: str
    score: float
    cue_score: float


def _normalize(vector: Sequence[float]) -> List[float]:
    values = [float(x) for x in vector]
    norm = math.sqrt(sum(x * x for x in values))
    if norm <= 1e-9:
        return [0.0 for _ in values]
    return [x / norm for x in values]


def _dot(a: Sequence[float], b: Sequence[float]) -> float:
    return sum(float(x) * float(y) for x, y in zip(a, b))


def _cosine(a: Sequence[float], b: Sequence[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    na = math.sqrt(sum(float(x) * float(x) for x in a))
    nb = math.sqrt(sum(float(x) * float(x) for x in b))
    if na <= 1e-9 or nb <= 1e-9:
        return 0.0
    return max(-1.0, min(1.0, _dot(a, b) / (na * nb)))


class HopfieldIndex:
    def __init__(self, beta: float = 8.0, steps: int = 4) -> None:
        self.beta = max(1.0, float(beta))
        self.steps = max(1, min(12, int(steps)))
        self._ids: List[str] = []
        self._patterns: List[List[float]] = []
        self._dim = 0
        self.last_completion_score = 0.0
        self.last_error_attractor = False

    def __len__(self) -> int:
        return len(self._ids)

    @property
    def dim(self) -> int:
        return self._dim

    def add(self, memory_id: str, vector: Sequence[float]) -> bool:
        values = _normalize(vector)
        if not values:
            return False
        if self._dim and len(values) != self._dim:
            return False
        self._dim = len(values)
        self._ids.append(str(memory_id))
        self._patterns.append(values)
        return True

    def add_many(self, rows: Iterable[Tuple[str, Sequence[float]]]) -> int:
        added = 0
        for memory_id, vector in rows:
            if self.add(memory_id, vector):
                added += 1
        return added

    def _softmax(self, scores: Sequence[float]) -> List[float]:
        if not scores:
            return []
        top = max(scores)
        exps = [math.exp(self.beta * (score - top)) for score in scores]
        total = sum(exps) or 1.0
        return [value / total for value in exps]

    def retrieve(self, cue: Sequence[float], k: int = 5) -> List[HopfieldHit]:
        if not self._patterns:
            return []
        state = _normalize(cue)
        if not state or len(state) != self._dim:
            return []
        cue_scores = [_cosine(state, pattern) for pattern in self._patterns]
        for _ in range(self.steps):
            scores = [_dot(pattern, state) for pattern in self._patterns]
            weights = self._softmax(scores)
            state = _normalize([
                sum(weight * pattern[index] for weight, pattern in zip(weights, self._patterns))
                for index in range(self._dim)
            ])
        completion_scores = [_cosine(state, pattern) for pattern in self._patterns]
        order = sorted(range(len(self._ids)), key=lambda i: completion_scores[i], reverse=True)
        self.last_completion_score = completion_scores[order[0]] if order else 0.0
        # An error attractor is a completion whose best match is not the cue's
        # strongest lexical/cosine match. It is reported, not "fixed".
        self.last_error_attractor = bool(
            order and cue_scores[order[0]] < max(cue_scores) - 1e-9
        )
        return [
            HopfieldHit(self._ids[i], round(completion_scores[i], 6),
                        round(cue_scores[i], 6))
            for i in order[: max(1, int(k))]
        ]


def fragment_hit_rate(patterns: Dict[str, Sequence[float]],
                      fragment_ratio: float = 0.5,
                      beta: float = 8.0) -> Dict[str, float]:
    """Measure top-1 completion vs pure cosine on zeroed-dimension cues."""
    index = HopfieldIndex(beta=beta)
    for memory_id, vector in patterns.items():
        index.add(memory_id, vector)
    total = 0
    hopfield_hits = 0
    cosine_hits = 0
    errors = 0
    for memory_id, vector in patterns.items():
        values = [float(x) for x in vector]
        keep = max(1, int(len(values) * max(0.0, min(1.0, 1.0 - fragment_ratio))))
        cue = values[:keep] + [0.0] * (len(values) - keep)
        hits = index.retrieve(cue, k=len(index))
        if not hits:
            continue
        total += 1
        if hits[0].memory_id == memory_id:
            hopfield_hits += 1
        best_cosine = max(
            patterns,
            key=lambda key: _cosine(_normalize(cue), _normalize(patterns[key])),
        )
        if best_cosine == memory_id:
            cosine_hits += 1
        if hits[0].memory_id != memory_id:
            errors += 1
    return {
        "total": float(total),
        "hopfield_top1": round(hopfield_hits / total, 4) if total else 0.0,
        "cosine_top1": round(cosine_hits / total, 4) if total else 0.0,
        "error_attractor_rate": round(errors / total, 4) if total else 0.0,
    }
