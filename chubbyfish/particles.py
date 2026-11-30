"""Observation-only particle filter over the six relationship states.

The adaptive layer still produces the point estimate used for sampling. This
filter maintains a cloud around it and reports posterior mean / std / interval
so we can see how uncertain the state estimate is. It uses its own RNG; it must
never consume the engine RNG used for behaviour sampling.
"""

from __future__ import annotations

import math
import random
from typing import Dict, List

DEFAULT = {
    "enabled": True,
    "count": 256,
    "initial_sigma": 0.05,
    "process_sigma": 0.03,
    "measurement_sigma": 0.08,
    "pull": 0.5,
    "resample_ess": 0.5,
}


def _clamp(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


class StateParticleFilter:
    def __init__(self, states: Dict[str, float], cfg: Dict | None = None,
                 seed: int | None = None) -> None:
        self.cfg = dict(DEFAULT)
        self.cfg.update(cfg or {})
        self.names = list(states)
        self.count = max(8, int(self.cfg["count"]))
        self.rng = random.Random(seed)
        self.particles = [
            {name: _clamp(float(value) + self.rng.gauss(0.0, float(self.cfg["initial_sigma"])))
             for name, value in states.items()}
            for _ in range(self.count)
        ]
        self.weights = [1.0 / self.count] * self.count

    def _normalize(self) -> float:
        total = sum(self.weights) or 1.0
        self.weights = [w / total for w in self.weights]
        return 1.0 / sum(w * w for w in self.weights)

    def _resample(self) -> None:
        positions = [(self.rng.random() + i) / self.count for i in range(self.count)]
        cumulative = []
        running = 0.0
        for weight in self.weights:
            running += weight
            cumulative.append(running)
        picked: List[Dict[str, float]] = []
        index = 0
        for position in positions:
            while index < self.count - 1 and position > cumulative[index]:
                index += 1
            picked.append(dict(self.particles[index]))
        self.particles = picked
        self.weights = [1.0 / self.count] * self.count

    def update(self, target: Dict[str, float], dt: float = 1.0) -> Dict:
        pull = max(0.0, min(1.0, float(self.cfg["pull"])))
        process = max(1e-4, float(self.cfg["process_sigma"])) * math.sqrt(max(dt, 0.1))
        measurement = max(1e-4, float(self.cfg["measurement_sigma"]))
        for particle in self.particles:
            for name in self.names:
                aim = float(target.get(name, particle[name]))
                particle[name] = _clamp(
                    particle[name] + pull * (aim - particle[name]) + self.rng.gauss(0.0, process)
                )
        log_weights = []
        for particle in self.particles:
            error = sum(
                ((float(target.get(name, particle[name])) - particle[name]) / measurement) ** 2
                for name in self.names
            )
            log_weights.append(-0.5 * error)
        peak = max(log_weights)
        self.weights = [math.exp(value - peak) for value in log_weights]
        ess = self._normalize()
        threshold = float(self.cfg.get("resample_ess", 0.5)) * self.count
        resampled = ess < threshold
        if resampled:
            self._resample()
            ess = float(self.count)

        summary = {}
        for name in self.names:
            values = sorted(float(particle[name]) for particle in self.particles)
            mean = sum(values) / len(values)
            variance = sum((value - mean) ** 2 for value in values) / len(values)
            std = math.sqrt(max(0.0, variance))
            low = values[max(0, int(0.05 * len(values)) - 1)]
            high = values[min(len(values) - 1, int(0.95 * len(values)))]
            summary[name] = {
                "mean": round(mean, 4),
                "std": round(std, 4),
                "low": round(low, 4),
                "high": round(high, 4),
            }
        mean_std = sum(item["std"] for item in summary.values()) / max(1, len(summary))
        return {
            "n": self.count,
            "ess": round(ess, 2),
            "resampled": resampled,
            "mean_std": round(mean_std, 4),
            "states": summary,
        }

    def export_state(self) -> Dict:
        return {
            "names": list(self.names),
            "count": self.count,
            "particles": [dict(particle) for particle in self.particles],
        }

    def restore_state(self, state: Dict) -> None:
        particles = state.get("particles") or []
        names = [name for name in (state.get("names") or self.names) if name in self.names]
        if particles and names:
            self.particles = [
                {name: _clamp(float(particle.get(name, 0.5))) for name in self.names}
                for particle in particles
            ]
            self.count = len(self.particles)
            self.weights = [1.0 / self.count] * self.count
