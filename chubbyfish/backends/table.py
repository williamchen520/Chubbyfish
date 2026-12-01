"""Route A: the look-up table + closed-form modulation backend.

This is the reference implementation and the teacher for Route B.  Every term
is a number that lives in JSON:

    z_b = base[scenario][b]
        + trait_gain * sum_k W[k][b] * (trait_k - 0.5)
        + sum_m V[m][b] * affect_feature_m
        + first_turn_bonus[b]
"""

from __future__ import annotations

from typing import List

from ..config import Config
from ..types import PolicyFeatures, TRAITS


class TablePolicy:
    name = "table"

    def __init__(self) -> None:
        self._cache_key: str | None = None
        self._cache: dict | None = None

    def _cached(self, cfg: Config) -> dict:
        if self._cache_key != cfg.digest:
            self._cache_key = cfg.digest
            self._cache = {
                "base": {
                    name: [float(spec["base_logits"][b]) for b in cfg.behaviors]
                    for name, spec in cfg.scenarios.items()
                },
                "trait": cfg.modulation.get("trait_matrix", {}),
                "affect": cfg.modulation.get("affect_matrix", {}),
                "gain": float(cfg.modulation.get("trait_gain", 1.0)),
                # Calibration knob for the state -> behaviour channel (patch
                # P1, docs/20): the raw affect weights were measured to
                # attenuate a full-strength insult to a few percent of
                # probability mass; affect_gain rescales the whole channel.
                "affect_gain": float(cfg.modulation.get("affect_gain", 1.0)),
                "first_turn": cfg.modulation.get("context_bonus", {}).get("first_turn", {}),
            }
        assert self._cache is not None
        return self._cache

    def logits(self, feats: PolicyFeatures, cfg: Config) -> List[float]:
        c = self._cached(cfg)
        order = cfg.behaviors
        z = list(c["base"][feats.scenario])

        for i, trait in enumerate(TRAITS):
            row = c["trait"].get(trait)
            if not row:
                continue
            delta = float(feats.traits[i]) - 0.5
            if abs(delta) < 1e-12:
                continue
            gain = c["gain"]
            for behavior, weight in row.items():
                z[order.index(behavior)] += gain * float(weight) * delta

        for name, value in zip(feats.affect_names, feats.affect_features):
            row = c["affect"].get(name)
            if not row:
                continue
            affect_gain = c["affect_gain"]
            for behavior, weight in row.items():
                z[order.index(behavior)] += affect_gain * float(weight) * float(value)

        if feats.first_turn:
            for behavior, weight in c["first_turn"].items():
                z[order.index(behavior)] += float(weight)

        return z
