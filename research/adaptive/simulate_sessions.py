"""Simulate adaptive sessions for learning the feedback weights and mode gate.

    python research/adaptive/simulate_sessions.py

Produces out/adaptive_sessions.npz with per-turn feedback, state before/after,
set-points, mode and persona id.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from chubbyfish.adaptive import AdaptiveModel
from chubbyfish.config import contracts_dir, load_config

SESSIONS = 240
TURNS = 120
SEED = 20261130

REGIMES = {
    "neutral": (0.0, 0.0, 0.0),
    "praise": (0.8, 0.5, 0.6),
    "hostility": (-0.8, -0.3, -0.7),
    "fatigue": (-0.2, -0.2, -0.8),
    "task_fail": (0.0, -0.9, -0.3),
    "random": None,
}


def feedback_for(regime: str, rng: np.random.Generator) -> dict:
    if regime == "random":
        return {
            "explicit": float(rng.uniform(-1, 1)),
            "task": float(rng.uniform(-1, 1)),
            "text": float(rng.uniform(-1, 1)),
        }
    explicit, task, text = REGIMES[regime]
    noise = rng.normal(0, 0.15, size=3)
    return {
        "explicit": float(np.clip(explicit + noise[0], -1, 1)),
        "task": float(np.clip(task + noise[1], -1, 1)),
        "text": float(np.clip(text + noise[2], -1, 1)),
    }


def main() -> int:
    cfg = load_config(contracts_dir() / "personalities" / "chubby_adaptive.json")
    rng = np.random.default_rng(SEED)
    traits = cfg.initial_traits()

    rows_u, rows_s0, rows_s1, rows_sp, rows_mode, rows_persona, rows_turn, rows_session = [], [], [], [], [], [], [], []

    regimes = list(REGIMES)
    for session in range(SESSIONS):
        model = AdaptiveModel(cfg.adaptive_cfg, traits)
        turn = 0
        while turn < TURNS:
            regime = str(rng.choice(regimes))
            length = int(rng.integers(10, 30))
            for _ in range(min(length, TURNS - turn)):
                feedback = feedback_for(regime, rng)
                s0 = dict(model.states)
                sp = dict(model.setpoints)
                model.observe(feedback)
                rows_u.append([feedback["explicit"], feedback["task"], feedback["text"]])
                rows_s0.append([s0[k] for k in model.states])
                rows_s1.append([model.states[k] for k in model.states])
                rows_sp.append([sp[k] for k in model.states])
                rows_mode.append(model.mode)
                rows_persona.append(session % 8)
                rows_turn.append(turn)
                rows_session.append(session)
                turn += 1

    out = Path("out")
    out.mkdir(exist_ok=True)
    np.savez_compressed(
        out / "adaptive_sessions.npz",
        u=np.array(rows_u, dtype=np.float32),
        s0=np.array(rows_s0, dtype=np.float32),
        s1=np.array(rows_s1, dtype=np.float32),
        sp=np.array(rows_sp, dtype=np.float32),
        mode=np.array(rows_mode),
        persona=np.array(rows_persona, dtype=np.int16),
        turn=np.array(rows_turn, dtype=np.int16),
        session=np.array(rows_session, dtype=np.int16),
    )
    print(json.dumps({
        "sessions": SESSIONS,
        "turns": len(rows_u),
        "modes": {m: rows_mode.count(m) for m in sorted(set(rows_mode))},
        "out": str(out / "adaptive_sessions.npz"),
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
