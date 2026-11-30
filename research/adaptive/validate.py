"""Validate the adaptive personality layer end to end.

    python research/adaptive/validate.py

Scenarios: stress -> defensive -> recovery, praise -> warm, fatigue ->
withdrawn, borderline-noise flapping, and state decay half-life.
"""

from __future__ import annotations

import json
import math
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from chubbyfish.config import contracts_dir, load_config
from chubbyfish.engine import PersonalityEngine
from chubbyfish.types import StepInput

CFG = load_config(contracts_dir() / "personalities" / "chubby_adaptive.json")


def run(engine, scenario, turns, feedback_fn, start_turn=0):
    rows = []
    for i in range(turns):
        turn = start_turn + i
        out = engine.step(StepInput(scenario=scenario, turn=turn, feedback=feedback_fn(i, turn)))
        rows.append({
            "turn": turn, "mode": out.mode, "probs": out.probs,
            "states": dict(out.states),
            "setpoints": dict(engine.adaptive.setpoints),
        })
    return rows


def transitions(rows):
    changes = []
    previous = None
    for row in rows:
        if row["mode"] != previous:
            changes.append({"turn": row["turn"], "mode": row["mode"]})
            previous = row["mode"]
    return changes


def half_life(series, setpoint):
    pts = [(i, abs(x - setpoint)) for i, x in enumerate(series) if abs(x - setpoint) > 1e-3]
    pts = [(t, y) for t, y in pts if y > 0.02 * pts[0][1]]
    if len(pts) < 4:
        return None
    n = len(pts)
    mx = sum(t for t, _ in pts) / n
    my = sum(math.log(y) for _, y in pts) / n
    num = sum((t - mx) * (math.log(y) - my) for t, y in pts)
    den = sum((t - mx) ** 2 for t, _ in pts)
    slope = num / den if den else 0.0
    return round(math.log(2) / (-slope), 2) if slope < -1e-6 else None


def main() -> int:
    summary = {}

    # 1 stress -> defensive -> recovery
    engine = PersonalityEngine(CFG, seed=11, audit=False)
    baseline = run(engine, "user_hostility", 10, lambda i, t: None)
    stress = run(engine, "user_hostility", 15, lambda i, t: {"explicit": -1.0, "text": -1.0}, 10)
    recovery = run(engine, "user_hostility", 40, lambda i, t: {"explicit": 1.0, "text": 1.0}, 25)
    engine.close()

    base_b = statistics.mean(r["probs"]["set_boundary"] for r in baseline)
    stress_b = statistics.mean(r["probs"]["set_boundary"] for r in stress if r["mode"] == "defensive") \
        if any(r["mode"] == "defensive" for r in stress) else None
    summary["stress"] = {
        "baseline_set_boundary": round(base_b, 4),
        "defensive_set_boundary": round(stress_b, 4) if stress_b else None,
        "transitions": transitions(baseline + stress + recovery),
        "safety_setpoint_after": round(recovery[-1]["setpoints"]["safety"], 4),
        "safety_final": round(recovery[-1]["states"]["safety"], 4),
    }

    # 2 praise -> warm
    engine = PersonalityEngine(CFG, seed=12, audit=False)
    praise = run(engine, "user_praise", 20, lambda i, t: {"explicit": 1.0, "task": 1.0, "text": 1.0})
    engine.close()
    summary["warm"] = {
        "transitions": transitions(praise),
        "banter_mean": round(statistics.mean(r["probs"]["banter"] for r in praise[-5:]), 4),
    }

    # 3 fatigue -> withdrawn
    engine = PersonalityEngine(CFG, seed=13, audit=False)
    tired = run(engine, "casual_chat", 40, lambda i, t: {"text": -1.0})
    engine.close()
    summary["withdrawn"] = {
        "transitions": transitions(tired),
        "terse_mean": round(statistics.mean(r["probs"]["terse"] for r in tired[-5:]), 4),
        "fatigue_final": round(tired[-1]["states"]["fatigue"], 4),
    }

    # 4 flapping under borderline noise
    engine = PersonalityEngine(CFG, seed=14, audit=False)
    import random
    rng = random.Random(14)
    noisy = run(engine, "user_hostility", 200, lambda i, t: {"explicit": rng.gauss(-0.45, 0.35), "text": rng.gauss(-0.4, 0.3)})
    engine.close()
    changes = transitions(noisy)
    summary["flapping"] = {
        "turns": 200,
        "transitions": len(changes) - 1,
        "rate_per_100": round((len(changes) - 1) / 200 * 100, 2),
        "max_transitions": changes[:10],
    }

    # 5 decay half-life (trust, no mode switch involved)
    engine = PersonalityEngine(CFG, seed=15, audit=False)
    boosted = run(engine, "task_request", 20, lambda i, t: {"task": 1.0})
    sp = engine.adaptive.setpoints["trust"]
    calm = run(engine, "task_request", 80, lambda i, t: None, 20)
    engine.close()
    series = [r["states"]["trust"] for r in calm]
    summary["decay"] = {
        "state": "trust",
        "configured_half_life": CFG.adaptive_cfg["states"]["trust"]["half_life"],
        "fitted_half_life": half_life(series, sp),
        "trust_after_boost": round(boosted[-1]["states"]["trust"], 4),
        "trust_after_80_turns": round(series[-1], 4),
        "setpoint": round(sp, 4),
    }

    out = Path("out")
    out.mkdir(exist_ok=True)
    (out / "adaptive_validation.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "adaptive_validation.md").write_text(render(summary), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


def render(s) -> str:
    st, wm, wd, fl, dc = s["stress"], s["warm"], s["withdrawn"], s["flapping"], s["decay"]
    lines = [
        "# 自适应人格层验证",
        "",
        "## 1. 压力 → 防御 → 恢复",
        "",
        f"- 基线 set_boundary 概率：{st['baseline_set_boundary']}",
        f"- 防御模式下 set_boundary 概率：{st['defensive_set_boundary']}",
        f"- 模式切换：{st['transitions']}",
        f"- 恢复后 safety：{st['safety_final']}；safety 设定点：{st['safety_setpoint_after']}（初始 0.7）",
        "",
        "## 2. 称赞 → 热络模式",
        "",
        f"- 切换：{wm['transitions']}",
        f"- 末段 banter 概率：{wm['banter_mean']}",
        "",
        "## 3. 疲劳 → 抽离模式",
        "",
        f"- 切换：{wd['transitions']}",
        f"- 末段 terse 概率：{wd['terse_mean']}",
        f"- fatigue：{wd['fatigue_final']}",
        "",
        "## 4. 边界噪声下的抖振",
        "",
        f"- 200 轮内模式切换 {fl['transitions']} 次（每 100 轮 {fl['rate_per_100']} 次）",
        "",
        "## 5. 遗忘曲线（trust）",
        "",
        f"- 配置半衰期：{dc['configured_half_life']} 轮；拟合：{dc['fitted_half_life']} 轮",
        f"- 提升后 trust={dc['trust_after_boost']}，80 轮后 {dc['trust_after_80_turns']}，设定点 {dc['setpoint']}",
    ]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    raise SystemExit(main())
