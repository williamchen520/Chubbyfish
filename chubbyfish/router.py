"""Deterministic scenario router: text -> scenario label + confidence.

Rules live in ``contracts/behavior_codemap.json#routing`` so the mapping is
inspectable and editable without code.  The router deliberately uses keyword
rules rather than a model: when a label is wrong we can point at the exact rule
that fired.  A learned classifier can later sit behind the same interface.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, Optional

from .config import Config


@dataclass(frozen=True)
class Route:
    scenario: str
    confidence: float
    matched: str
    scores: Dict[str, float]

    def as_dict(self) -> Dict[str, object]:
        return {
            "scenario": self.scenario,
            "confidence": round(self.confidence, 4),
            "matched": self.matched,
            "scores": {k: round(v, 3) for k, v in self.scores.items()},
        }


class ScenarioRouter:
    def __init__(self, cfg: Config) -> None:
        routing = cfg.raw.get("routing") or {}
        self.cfg = cfg
        self.rules = list(routing.get("rules", []))
        self.default = routing.get("default", "casual_chat")
        self.min_confidence = float(routing.get("min_confidence", 0.4))
        self.sticky = int(routing.get("sticky_short_text", 0))
        self.tool_override = bool(routing.get("tool_result_override", True))

    def route(
        self,
        text: str,
        tool_result: bool = False,
        prev_scenario: Optional[str] = None,
    ) -> Route:
        if tool_result and self.tool_override and "tool_result" in self.cfg.scenarios:
            return Route("tool_result", 0.95, "tool_result_override", {})

        lowered = (text or "").lower()
        scores: Dict[str, float] = {}
        best_id: Optional[str] = None
        best_scenario: Optional[str] = None
        best_score = 0.0

        for rule in self.rules:
            hits = sum(1 for pattern in rule.get("patterns", []) if pattern.lower() in lowered)
            if hits == 0:
                continue
            score = hits * float(rule.get("weight", 1.0))
            scores[rule["id"]] = score
            if score > best_score:
                best_id, best_scenario, best_score = rule["id"], rule["scenario"], score

        if best_id is not None and best_scenario is not None:
            confidence = 1.0 - math.exp(-best_score)
            if confidence >= self.min_confidence:
                return Route(best_scenario, confidence, best_id, scores)

        stripped = lowered.strip()
        if prev_scenario and len(stripped) <= self.sticky and prev_scenario in self.cfg.scenarios:
            return Route(prev_scenario, 0.30, "sticky_prev", scores)
        return Route(self.default, 0.20, "default", scores)
