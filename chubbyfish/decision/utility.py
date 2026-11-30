"""Pure decision maths: utility, EBA elimination, rare-choice alert."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from .. import prospect, sampler
from ..config import Config
from ..types import PolicyFeatures


class EngineError(RuntimeError):
    pass


def elimination_steps(cfg: Config, tool_available: bool,
                      scenario: Optional[str] = None) -> List[Dict[str, Any]]:
    """EBA-style hard elimination, applied aspect by aspect.

    Order matters: tool first, then safety, then scenario. A branch removed by
    an earlier aspect keeps that reason; later aspects cannot overwrite it.
    """
    steps: List[Dict[str, Any]] = []
    if not tool_available and "tool_report" in cfg.behaviors:
        steps.append({"aspect": "tool", "removed": ["tool_report"], "reason": "tool unavailable"})

    masking = cfg.raw.get("masking", {})
    safety = masking.get("safety", {})
    if safety.get("enabled"):
        forbidden = [b for b in safety.get("forbidden", []) if b in cfg.behaviors]
        if forbidden:
            steps.append({"aspect": "safety", "removed": forbidden, "reason": "safety policy"})

    scenario_block = masking.get("scenario", {})
    if scenario_block.get("enabled") and scenario:
        forbidden = [b for b in scenario_block.get("forbidden", {}).get(scenario, []) if b in cfg.behaviors]
        if forbidden:
            steps.append({"aspect": "scenario", "removed": forbidden, "reason": f"not allowed in {scenario}"})
    return steps


def elimination(cfg: Config, tool_available: bool,
                scenario: Optional[str] = None) -> tuple[Dict[str, Dict[str, str]], List[Dict[str, Any]]]:
    removed: Dict[str, Dict[str, str]] = {}
    steps = elimination_steps(cfg, tool_available, scenario)
    for step in steps:
        for behavior in step["removed"]:
            removed.setdefault(behavior, {"aspect": step["aspect"], "reason": step["reason"]})
    return removed, steps


def allowed_mask(cfg: Config, tool_available: bool,
                 scenario: Optional[str] = None) -> List[bool]:
    removed, _ = elimination(cfg, tool_available, scenario)
    return [name not in removed for name in cfg.behaviors]


def rare_choice_alert(probability: float, threshold: float) -> Optional[str]:
    if probability < float(threshold):
        return f"rare_choice(p={probability:.3f},threshold={float(threshold):.2f})"
    return None


def score_features(
    cfg: Config,
    backend,
    feats: PolicyFeatures,
    tool_available: bool,
    logit_bias: Optional[Dict[str, float]] = None,
) -> tuple[List[float], List[float], List[bool]]:
    """Shared decision maths: logits -> mask -> softmax -> floor."""
    allowed = allowed_mask(cfg, tool_available, feats.scenario)
    logits = backend.logits(feats, cfg)
    if len(logits) != len(cfg.behaviors):
        raise EngineError(
            f"backend returned {len(logits)} logits for {len(cfg.behaviors)} behaviours"
        )
    if logit_bias:
        logits = [float(z) + float(logit_bias.get(name, 0.0))
                  for z, name in zip(logits, cfg.behaviors)]
    if cfg.prospect_cfg.get("enabled"):
        reference = prospect.reference_utilities(cfg, feats.scenario)
        logits = prospect.adjust(
            logits, reference, cfg.behaviors,
            float(cfg.prospect_cfg.get("loss_aversion", 1.5)),
        )
    sampling = cfg.sampling
    probs = sampler.finalize(
        logits,
        allowed,
        temperature=float(sampling.get("temperature", 1.0)),
        floor=float(sampling.get("prob_floor", 0.0)),
    )
    return logits, probs, allowed
