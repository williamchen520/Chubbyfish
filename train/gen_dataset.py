"""Generate training data for the Route B policy head.

The teacher is Route A (table + closed-form modulation), evaluated through the
exact same ``score_features`` path the live engine uses.  Nothing here is
hand-labelled, so the dataset is reproducible from the contract files alone.

Usage::

    python train/gen_dataset.py --n 30000 --out out/chubby_dataset.npz
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import List, Tuple

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from chubbyfish.affect import AffectModel, AffectState  # noqa: E402
from chubbyfish.backends.table import TablePolicy  # noqa: E402
from chubbyfish.config import contracts_dir, load_config  # noqa: E402
from chubbyfish.engine import score_features  # noqa: E402
from chubbyfish.types import TRAITS, PolicyFeatures  # noqa: E402


def affect_trajectory(rng: np.random.Generator, model: AffectModel, length: int) -> List[AffectState]:
    """A short random walk through emotion space, used as a state prior."""
    events = list(model.cfg["events"].keys())
    state = model.initial()
    out: List[AffectState] = []
    for _ in range(length):
        impulses = []
        if rng.random() < 0.35:
            name = str(rng.choice(events))
            spec = model.cfg["events"][name]
            impulses.append((float(spec["valence"]), float(spec["arousal"])))
        state = model.advance(state, impulses, dt=1.0)
        out.append(state)
    return out


def build(
    n: int,
    personality: str,
    seed: int = 0,
) -> Tuple[np.ndarray, np.ndarray, dict]:
    cfg = load_config(personality)
    backend = TablePolicy()
    affect = AffectModel(cfg.affect_cfg)
    rng = np.random.default_rng(seed)

    anchors = [np.array([cfg.initial_traits()[t] for t in TRAITS], dtype=np.float64)]

    states = affect_trajectory(rng, affect, max(64, n // 200))
    names = tuple(cfg.modulation.get("affect_features", []))
    scenarios = list(cfg.scenario_ids)
    behaviours = list(cfg.behaviors)
    n_scen, n_beh = len(scenarios), len(behaviours)

    X = np.zeros((n, 5 + n_scen + 5 + n_beh), dtype=np.float64)
    Y = np.zeros((n, n_beh), dtype=np.float64)

    t0 = time.time()
    for i in range(n):
        if rng.random() < 0.4:
            base = anchors[0] + rng.normal(0.0, 0.06, size=5)
            traits = np.clip(base, 0.02, 0.98)
        else:
            traits = rng.uniform(0.05, 0.95, size=5)
        s_idx = int(rng.integers(0, n_scen))
        state = states[int(rng.integers(0, len(states)))]
        turn = int(rng.integers(0, 41))
        tool = bool(rng.random() < 0.9)
        last = str(rng.choice(behaviours)) if rng.random() < 0.7 else None
        feats = PolicyFeatures(
            traits=tuple(float(x) for x in traits),
            scenario=scenarios[s_idx],
            scenario_index=s_idx,
            valence=float(state.valence),
            arousal=float(state.arousal),
            turn=turn,
            first_turn=turn == 0,
            tool_available=tool,
            last_behavior=last,
            affect_names=names,
            affect_features=tuple(affect.features(state, names)),
        )
        _, probs, _ = score_features(cfg, backend, feats, tool)
        X[i] = np.asarray(feats.vector(behaviours, n_scen), dtype=np.float64)
        Y[i] = np.asarray(probs, dtype=np.float64)

    meta = {
        "personality": cfg.personality_id,
        "config_digest": cfg.digest,
        "n": int(n),
        "seed": seed,
        "scenarios": scenarios,
        "behaviors": behaviours,
        "affect_features": list(names),
        "feature_dim": int(X.shape[1]),
        "generated_s": round(time.time() - t0, 2),
        "teacher": "route_a/table",
    }
    return X, Y, meta


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=30000)
    ap.add_argument("--personality", default=str(contracts_dir() / "personalities" / "chubby_calm.json"))
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", default="out/chubby_dataset.npz")
    args = ap.parse_args()

    X, Y, meta = build(args.n, args.personality, args.seed)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(out, X=X, Y=Y, meta=json.dumps(meta, ensure_ascii=False))

    entropy = float(np.mean(-np.sum(np.where(Y > 0, Y * np.log(Y + 1e-12), 0.0), axis=1)))
    print(json.dumps({**meta, "out": str(out), "mean_target_entropy": round(entropy, 4)}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
