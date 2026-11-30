"""Generate cross-persona behaviour logs for the statistical model.

    python research/stat_model/generate_personas.py --personas 48 --turns 300

Samples from the shipped table policy; between-person trait variation is the
only thing that identifies the trait->act weights W.
"""

from __future__ import annotations

import argparse
import copy
import csv
import hashlib
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from chubbyfish.config import Config, contracts_dir, derive_traits_from_ocean, load_config
from chubbyfish.engine import PersonalityEngine
from chubbyfish.types import TRAITS, EmotionEvent, StepInput

SCENARIO_WEIGHTS = {
    "casual_chat": 0.24,
    "task_request": 0.24,
    "ambiguous_request": 0.10,
    "user_distress": 0.12,
    "user_praise": 0.08,
    "user_hostility": 0.08,
    "tool_result": 0.09,
    "closing": 0.05,
}
EVENT_FOR_SCENARIO = {
    "user_distress": "user_distress",
    "user_hostility": "user_hostility",
    "user_praise": "user_praise",
    "closing": "fatigue",
}


def make_config(base: Config, pid: str, ocean: dict) -> tuple[Config, dict]:
    raw = copy.deepcopy(base.raw)
    traits = derive_traits_from_ocean(ocean, raw["ocean_to_cf5"])
    bounds = {
        name: [max(0.02, round(value - 0.12, 3)), min(0.98, round(value + 0.12, 3))]
        for name, value in traits.items()
    }
    raw["personality"] = {
        "id": pid,
        "label": pid,
        "ocean": ocean,
        "traits": traits,
        "bounds": bounds,
        "drift": {"enabled": False},
    }
    digest = hashlib.sha256(
        json.dumps(raw, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()[:16]
    return Config(raw=raw, codemap_path=base.codemap_path, personality_path=base.personality_path, digest=digest), traits


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--personas", type=int, default=20)
    ap.add_argument("--turns", type=int, default=300)
    ap.add_argument("--seed", type=int, default=20261130)
    ap.add_argument("--out", default="out/persona_logs.csv")
    args = ap.parse_args()

    rng = np.random.default_rng(args.seed)
    base = load_config(contracts_dir() / "personalities" / "chubby_calm.json")
    behaviors = list(base.behaviors)
    scenarios = list(SCENARIO_WEIGHTS)
    weights = np.array([SCENARIO_WEIGHTS[s] for s in scenarios], dtype=float)
    weights /= weights.sum()

    rows, summary = [], []
    for p in range(args.personas):
        pid = f"p{p + 1:02d}"
        ocean = {k: float(rng.uniform(0.05, 0.95)) for k in
                 ("openness", "conscientiousness", "extraversion", "agreeableness", "neuroticism")}
        cfg, traits = make_config(base, pid, ocean)
        engine = PersonalityEngine(cfg, seed=int(rng.integers(0, 10**6)), audit=False)
        counts = {b: 0 for b in behaviors}

        for turn in range(args.turns):
            scenario = str(rng.choice(scenarios, p=weights))
            tool = bool(rng.random() < 0.85) if scenario in ("task_request", "ambiguous_request") else True
            event_name = EVENT_FOR_SCENARIO.get(scenario)
            events = []
            if event_name and rng.random() < 0.7:
                events.append(EmotionEvent(event_name, float(rng.uniform(0.5, 1.2))))

            result = engine.step(StepInput(scenario=scenario, turn=turn, events=events, tool_available=tool))
            counts[result.behavior] += 1
            rows.append({
                "persona": pid,
                "turn": turn,
                "scenario": scenario,
                "behavior": result.behavior,
                "p": result.probs[result.behavior],
                "tool": int(tool),
                "valence": result.affect["valence"],
                "arousal": result.affect["arousal"],
                **{f"t_{name}": traits[name] for name in TRAITS},
                **{f"p_{name}": result.probs[name] for name in behaviors},
            })

        summary.append({
            "persona": pid,
            "ocean": {k: round(v, 3) for k, v in ocean.items()},
            "traits": {k: round(v, 3) for k, v in traits.items()},
            "behavior_counts": counts,
        })
        engine.close()

    path = Path(args.out)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    summary_path = path.with_name(path.stem + "_summary.json")
    summary_path.write_text(
        json.dumps({"n_personas": args.personas, "turns": args.turns, "seed": args.seed,
                    "scenarios": SCENARIO_WEIGHTS, "personas": summary},
                   ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    trait_matrix = np.array([[s["traits"][t] for t in TRAITS] for s in summary])
    print(json.dumps({
        "rows": len(rows),
        "personas": args.personas,
        "turns": args.turns,
        "csv": str(path),
        "trait_range": {t: [round(float(trait_matrix[:, i].min()), 3),
                            round(float(trait_matrix[:, i].max()), 3)]
                        for i, t in enumerate(TRAITS)},
        "behavior_share": {b: round(sum(r["behavior"] == b for r in rows) / len(rows), 3)
                           for b in behaviors},
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
