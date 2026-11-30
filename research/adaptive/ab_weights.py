"""A/B over feedback-weight variants against a synthetic user.

The hidden user state evolves with the true weights; the agent maintains its own
estimate with a candidate weight matrix and chooses a posture. Reward depends on
whether the posture matches the user's need, which is a function of the hidden
state.

    python research/adaptive/ab_weights.py
"""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from chubbyfish.adaptive import AdaptiveModel
from chubbyfish.config import contracts_dir, load_config

SESSIONS = 200
TURNS = 80
SEED = 20261130


def softmax(z):
    z = z - z.max()
    e = np.exp(z)
    return e / e.sum()


def need_for(state: dict) -> set:
    if state["safety"] < 0.4:
        return {"set_boundary", "soothe"}
    if state["fatigue"] > 0.7:
        return {"terse", "handoff"}
    if state["rapport"] > 0.5 and state["safety"] > 0.55:
        return {"banter", "soothe"}
    return {"probe", "deliberate"}


def make_model(cfg, traits, weights):
    local = copy.deepcopy(cfg.adaptive_cfg)
    local["feedback_weights"] = weights
    local["modes"] = {"normal": {"priority": 0, "delta": {}}}
    local["setpoint_shift_rate"] = 0.0
    return AdaptiveModel(local, traits)


def run_variant(cfg, traits, weights, seed):
    rng = np.random.default_rng(seed)
    behaviors = list(cfg.behaviors)
    base = cfg.scenario("casual_chat")["base_logits"]
    trait_w = cfg.modulation["trait_matrix"]
    state_w = cfg.adaptive_cfg["state_matrix"]
    states = list(cfg.adaptive_cfg["states"])

    hidden = make_model(cfg, traits, cfg.adaptive_cfg["feedback_weights"])
    agent = make_model(cfg, traits, weights)
    rewards, track = [], []
    for _ in range(SESSIONS):
        hidden = make_model(cfg, traits, cfg.adaptive_cfg["feedback_weights"])
        agent = make_model(cfg, traits, weights)
        for _ in range(TURNS):
            need = need_for(hidden.states)
            logits = np.array([float(base[b]) for b in behaviors])
            for i, t in enumerate(("prudence", "tact", "inquiry", "liveliness", "empathy")):
                for b, w in trait_w[t].items():
                    logits[behaviors.index(b)] += float(w) * (traits[t] - 0.5)
            for s, row in state_w.items():
                dev = agent.states[s] - agent.setpoints[s]
                for b, w in row.items():
                    logits[behaviors.index(b)] += float(w) * dev
            probs = softmax(logits)
            choice = behaviors[int(rng.choice(len(behaviors), p=probs))]
            reward = 1.0 if choice in need else 0.0
            rewards.append(reward)
            track.append(float(np.mean([abs(hidden.states[s] - agent.states[s]) for s in states])))
            feedback = {
                "explicit": 1.0 if reward else -1.0,
                "task": 0.5 if reward else -0.5,
                "text": float(np.clip(0.6 * (2 * reward - 1) + rng.normal(0, 0.2), -1, 1)),
            }
            hidden.observe(feedback)
            agent.observe(feedback)
    return {"reward": float(np.mean(rewards)), "tracking_error": float(np.mean(track))}


def main() -> int:
    cfg = load_config(contracts_dir() / "personalities" / "chubby_adaptive.json")
    traits = cfg.initial_traits()
    true_weights = cfg.adaptive_cfg["feedback_weights"]
    variants = {
        "true": true_weights,
        "wrong_sign_text": {s: {c: (-v if c == "text" else v) for c, v in row.items()}
                            for s, row in true_weights.items()},
        "zero": {s: {c: 0.0 for c in row} for s, row in true_weights.items()},
        "scaled_1.5": {s: {c: v * 1.5 for c, v in row.items()} for s, row in true_weights.items()},
    }
    results = {name: run_variant(cfg, traits, weights, SEED + i)
               for i, (name, weights) in enumerate(variants.items())}
    best = max(results, key=lambda k: results[k]["reward"])
    out = Path("out")
    out.mkdir(exist_ok=True)
    (out / "adaptive_ab.json").write_text(json.dumps({
        "sessions": SESSIONS, "turns": TURNS,
        "variants": results, "best": best,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"sessions": SESSIONS, "turns": TURNS, "variants": results, "best": best},
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
