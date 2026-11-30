"""Generate cross-persona behaviour logs for the statistical model.

20 personas x 300 turns, sampled from the table policy with the shipped
codemap.  The point is to get *between-person* trait variation, which is the
only thing that identifies the trait->act weights W.

Run: python research/stat_model/generate_personas.py
Outputs: out/persona_logs.csv, out/persona_logs_summary.json
"""

from __future__ import annotations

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

N_PERSONAS = 20
TURNS = 300
SEED = 20261130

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
    mapping = raw["ocean_to_cf5"]
    traits = derive_traits_from_ocean(ocean, mapping)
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
    rng = np.random.default_rng(SEED)
    base = load_config(contracts_dir() / "personalities" / "chubby_calm.json")
    behaviors = list(base.behaviors)
    scenarios = list(SCENARIO_WEIGHTS)
    weights = np.array([SCENARIO_WEIGHTS[s] for s in scenarios], dtype=float)
    weights /= weights.sum()

    out = Path("out")
    out.mkdir(exist_ok=True)
    rows = []
    summary = []

    for p in range(N_PERSONAS):
        pid = f"p{p + 1:02d}"
        ocean = {k: float(rng.uniform(0.05, 0.95)) for k in
                 ("openness", "conscientiousness", "extraversion", "agreeableness", "neuroticism")}
        cfg, traits = make_config(base, pid, ocean)
        engine = PersonalityEngine(cfg, seed=int(rng.integers(0, 10**6)), audit=False)
        counts = {b: 0 for b in behaviors}

        for turn in range(TURNS):
            scenario = str(rng.choice(scenarios, p=weights))
            tool = True
            if scenario in ("task_request", "ambiguous_request"):
                tool = bool(rng.random() < 0.85)
            event_name = EVENT_FOR_SCENARIO.get(scenario)
            events = []
            if event_name and rng.random() < 0.7:
                events.append(EmotionEvent(event_name, float(rng.uniform(0.5, 1.2))))

            result = engine.step(StepInput(
                scenario=scenario,
                turn=turn,
                events=events,
                tool_available=tool,
            ))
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

    path = out / "persona_logs.csv"
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    (out / "persona_logs_summary.json").write_text(
        json.dumps({"n_personas": N_PERSONAS, "turns": TURNS, "seed": SEED,
                    "scenarios": SCENARIO_WEIGHTS, "personas": summary},
                   ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    trait_matrix = np.array([[s["traits"][t] for t in TRAITS] for s in summary])
    print(json.dumps({
        "rows": len(rows),
        "personas": N_PERSONAS,
        "turns": TURNS,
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
