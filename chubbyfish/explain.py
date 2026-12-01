"""Exact per-branch decomposition for Route A.

Route A is linear in the feature space, so "why did it choose soothe?" has an
exact additive answer:

    logit_b = base_b(scenario)
            + gain * Σ_k W[k,b] * (trait_k - 0.5)
            + affect_gain * Σ_m V[m,b] * affect_feature_m
            + first_turn_bonus_b

Route B cannot offer this; it is a black box and the service returns 409 with a
suggestion to switch to the table backend for explanation.
"""

from __future__ import annotations

from typing import Dict, List

from . import prospect
from .affect import AffectModel, AffectState
from .config import Config
from .types import TRAITS


class ExplainUnavailable(RuntimeError):
    pass


def explain_table(
    cfg: Config,
    traits: Dict[str, float],
    scenario: str,
    valence: float,
    arousal: float,
    first_turn: bool = False,
) -> Dict[str, object]:
    cfg.scenario(scenario)  # validate
    affect_names = list(cfg.modulation.get("affect_features", []))
    affect_values = AffectModel(cfg.affect_cfg).features(
        AffectState(valence, arousal), affect_names
    )
    gain = float(cfg.modulation.get("trait_gain", 1.0))
    affect_gain = float(cfg.modulation.get("affect_gain", 1.0))
    order = cfg.behaviors
    base = cfg.scenario(scenario)["base_logits"]

    branches: Dict[str, object] = {}
    for behavior in order:
        terms: List[Dict[str, object]] = []
        total = float(base[behavior])
        terms.append({"name": "base", "value": round(total, 6)})

        for trait in TRAITS:
            weight = float(cfg.modulation.get("trait_matrix", {}).get(trait, {}).get(behavior, 0.0))
            value = gain * weight * (float(traits[trait]) - 0.5)
            if abs(value) > 1e-9:
                terms.append({"name": f"trait:{trait}", "value": round(value, 6)})
            total += value

        for name, feature in zip(affect_names, affect_values):
            weight = float(cfg.modulation.get("affect_matrix", {}).get(name, {}).get(behavior, 0.0))
            value = affect_gain * weight * feature
            if abs(value) > 1e-9:
                terms.append({"name": f"affect:{name}", "value": round(value, 6)})
            total += value

        if first_turn:
            value = float(cfg.modulation.get("context_bonus", {}).get("first_turn", {}).get(behavior, 0.0))
            if abs(value) > 1e-9:
                terms.append({"name": "context:first_turn", "value": round(value, 6)})
            total += value

        if cfg.prospect_cfg.get("enabled"):
            reference = prospect.reference_utilities(cfg, scenario).get(behavior, 0.0)
            penalty = -float(cfg.prospect_cfg.get("loss_aversion", 1.5)) * max(0.0, reference - total)
            if abs(penalty) > 1e-9:
                terms.append({"name": "prospect:loss", "value": round(penalty, 6)})
            total += penalty

        terms.sort(key=lambda item: -abs(float(item["value"])))
        branches[behavior] = {
            "utility": round(total, 6),
            "logit": round(total, 6),
            "terms": terms,
        }

    ranking = sorted(branches.items(), key=lambda item: item[1]["utility"], reverse=True)
    gap = ranking[0][1]["utility"] - ranking[1][1]["utility"] if len(ranking) > 1 else 0.0
    return {
        "scenario": scenario,
        "affect": {"valence": round(valence, 6), "arousal": round(arousal, 6)},
        "utility_gap": round(gap, 6),
        "top": ranking[0][0] if ranking else None,
        "top_terms": ranking[0][1]["terms"][:5] if ranking else [],
        "branches": branches,
    }
