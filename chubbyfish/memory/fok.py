"""Feeling-of-Knowing (FoK) prototype for memory recall (N-03).

The model is deliberately tiny: a standardized logistic regression over a few
efficacy-ledger features. It is a prototype for offline evaluation; it is not
wired into the live recall path until there are at least 200 labelled
delivered hits.

Labels come from E-05 ``USAGE_SIGNAL``: adopted=1, silent=0. The model only
modulates the recall threshold; it never creates or deletes memories.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

FEATURES = ("activation", "probability", "working", "archival", "turn_gap")


def _sigmoid(value: float) -> float:
    if value >= 0:
        z = math.exp(-min(60.0, value))
        return 1.0 / (1.0 + z)
    z = math.exp(max(-60.0, value))
    return z / (1.0 + z)


def _rank(values: Sequence[float]) -> List[float]:
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    index = 0
    while index < len(order):
        end = index + 1
        while end < len(order) and values[order[end]] == values[order[index]]:
            end += 1
        average = (index + end - 1) / 2.0 + 1.0
        for position in range(index, end):
            ranks[order[position]] = average
        index = end
    return ranks


def spearman(a: Sequence[float], b: Sequence[float]) -> float:
    if not a or len(a) != len(b):
        return 0.0
    ra, rb = _rank(a), _rank(b)
    n = len(ra)
    mean_a = sum(ra) / n
    mean_b = sum(rb) / n
    num = sum((x - mean_a) * (y - mean_b) for x, y in zip(ra, rb))
    da = math.sqrt(sum((x - mean_a) ** 2 for x in ra))
    db = math.sqrt(sum((y - mean_b) ** 2 for y in rb))
    if da <= 1e-9 or db <= 1e-9:
        return 0.0
    return max(-1.0, min(1.0, num / (da * db)))


def features_from_hit(hit: Dict[str, Any], turn_gap: int = 0) -> List[float]:
    level = str(hit.get("level", ""))
    return [
        float(hit.get("activation", 0.0) or 0.0),
        float(hit.get("probability", 0.0) or 0.0),
        1.0 if level == "working" else 0.0,
        1.0 if level == "archival" else 0.0,
        float(max(0, int(turn_gap))),
    ]


def build_samples(ledger_path: str | Path) -> List[Tuple[List[float], int]]:
    rows: List[Dict[str, Any]] = []
    path = Path(ledger_path)
    if not path.exists():
        return []
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(row, dict):
            rows.append(row)
    signals = {
        (str(row.get("recall_id")), str(row.get("memory_id"))): row
        for row in rows if row.get("event") == "USAGE_SIGNAL"
    }
    samples: List[Tuple[List[float], int]] = []
    for issue in rows:
        if issue.get("event") != "RECALL_ISSUED":
            continue
        for hit in issue.get("hits") or []:
            key = (str(issue.get("recall_id")), str(hit.get("memory_id")))
            signal = signals.get(key)
            if signal is None:
                continue
            gap = int(signal.get("turn", 0)) - int(issue.get("turn", 0))
            samples.append((features_from_hit(hit, gap),
                             1 if signal.get("signal") == "adopted" else 0))
    return samples


class FokModel:
    def __init__(self) -> None:
        self.mean = [0.0] * len(FEATURES)
        self.std = [1.0] * len(FEATURES)
        self.weights = [0.0] * len(FEATURES)
        self.bias = 0.0
        self.base_rate = 0.5
        self.samples = 0

    def _standardize(self, values: Sequence[float]) -> List[float]:
        return [(float(v) - self.mean[i]) / (self.std[i] or 1.0)
                for i, v in enumerate(values)]

    def predict(self, values: Sequence[float]) -> float:
        z = self.bias + sum(w * x for w, x in zip(self.weights, self._standardize(values)))
        return round(_sigmoid(z), 6)

    def train(self, samples: Sequence[Tuple[Sequence[float], int]],
              epochs: int = 300, rate: float = 0.08) -> Dict[str, Any]:
        if len(samples) < 20:
            return {"ok": False, "reason": "too_few_samples", "samples": len(samples)}
        columns = list(zip(*[list(features) for features, _ in samples]))
        self.mean = [sum(col) / len(col) for col in columns]
        self.std = [
            math.sqrt(sum((x - mean) ** 2 for x in col) / len(col)) or 1.0
            for col, mean in zip(columns, self.mean)
        ]
        labels = [int(label) for _, label in samples]
        self.samples = len(samples)
        self.base_rate = sum(labels) / len(labels)
        for _ in range(max(1, int(epochs))):
            grad_w = [0.0] * len(self.weights)
            grad_b = 0.0
            for features, label in samples:
                predicted = self.predict(features)
                error = predicted - label
                for index, value in enumerate(self._standardize(features)):
                    grad_w[index] += error * value
                grad_b += error
            scale = 1.0 / len(samples)
            self.weights = [w - rate * g * scale for w, g in zip(self.weights, grad_w)]
            self.bias -= rate * grad_b * scale
        predictions = [self.predict(features) for features, _ in samples]
        return {
            "ok": True,
            "samples": self.samples,
            "base_rate": round(self.base_rate, 4),
            "spearman": round(spearman(predictions, labels), 4),
            "weights": [round(weight, 6) for weight in self.weights],
            "bias": round(self.bias, 6),
        }

    def to_dict(self) -> Dict[str, Any]:
        return {
            "features": list(FEATURES),
            "mean": self.mean,
            "std": self.std,
            "weights": self.weights,
            "bias": self.bias,
            "base_rate": self.base_rate,
            "samples": self.samples,
        }

    def save(self, path: str | Path) -> None:
        Path(path).write_text(json.dumps(self.to_dict(), ensure_ascii=False, indent=2),
                              encoding="utf-8")

    @classmethod
    def load(cls, path: str | Path) -> "FokModel":
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        model = cls()
        model.mean = [float(x) for x in data.get("mean") or model.mean]
        model.std = [float(x) for x in data.get("std") or model.std]
        model.weights = [float(x) for x in data.get("weights") or model.weights]
        model.bias = float(data.get("bias", 0.0))
        model.base_rate = float(data.get("base_rate", 0.5))
        model.samples = int(data.get("samples", 0))
        return model


def tau_effective(base_tau: float, fok: float, base_rate: float,
                  gamma: float = 0.10, max_delta: float = 0.05) -> float:
    """Move tau by a bounded amount; FoK cannot flip the decision alone."""
    adjusted = float(base_tau) + float(gamma) * (float(fok) - float(base_rate))
    return round(max(base_tau - max_delta, min(base_tau + max_delta, adjusted)), 6)


def train_from_ledger(ledger_path: str | Path, min_samples: int = 200) -> Dict[str, Any]:
    samples = build_samples(ledger_path)
    if len(samples) < int(min_samples):
        return {"ok": False, "reason": "insufficient_labeled_hits",
                "samples": len(samples), "required": int(min_samples)}
    model = FokModel()
    result = model.train(samples)
    result["model"] = model
    return result
