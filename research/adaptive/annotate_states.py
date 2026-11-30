"""Pilot: an independent LLM annotator labels the six states from 5-turn windows.

The annotator sees the three feedback channels and the agent's chosen posture
for each turn, then rates trust / rapport / patience / fatigue / safety /
engagement on a 1-5 scale.

    python research/adaptive/annotate_states.py

Outputs out/annotation_labels.json and a comparison against the simulator.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from chubbyfish.config import contracts_dir, load_config
from integrations.llm import client_from_env, llm_status

TRAJECTORIES = 20
WINDOW = 5
STATE_NAMES = ["trust", "rapport", "patience", "fatigue", "safety", "engagement"]

SYSTEM = """你是心理状态标注员。下面是一个角色连续 5 轮收到的反馈与它采取的行为。
反馈三通道取值 -1 到 1：explicit 是用户显式评价，task 是任务结果，text 是文本语气（负=负面）。
行为是角色选择的回应姿态。
请为每一轮估计角色此刻的 6 个状态，用 1-5 的整数表示（1=很低，5=很高）：
trust 信任, rapport 好感, patience 耐心, fatigue 疲劳, safety 安全感, engagement 投入。
只输出一个 JSON 数组，长度 5，每项形如 {"trust":3,"rapport":2,"patience":4,"fatigue":2,"safety":3,"engagement":3}，不要解释。"""


def behavior_of(state, cfg, behaviors):
    base = cfg.scenario("casual_chat")["base_logits"]
    logits = np.array([float(base[b]) for b in behaviors])
    traits = cfg.initial_traits()
    for t in ("prudence", "tact", "inquiry", "liveliness", "empathy"):
        for b, w in cfg.modulation["trait_matrix"][t].items():
            logits[behaviors.index(b)] += float(w) * (traits[t] - 0.5)
    for s, row in cfg.adaptive_cfg["state_matrix"].items():
        dev = float(state[s]) - float(cfg.adaptive_cfg["states"][s].get("setpoint", 0.5))
        for b, w in row.items():
            logits[behaviors.index(b)] += float(w) * dev
    return behaviors[int(np.argmax(logits))]


def parse(text, n):
    start = text.find("[")
    end = text.rfind("]")
    if start == -1 or end == -1:
        return None
    try:
        data = json.loads(text[start:end + 1])
    except json.JSONDecodeError:
        return None
    if not isinstance(data, list) or len(data) != n:
        return None
    out = []
    for item in data:
        if not isinstance(item, dict):
            return None
        out.append({s: float(item.get(s, 3)) for s in STATE_NAMES})
    return out


def main() -> int:
    status = llm_status()
    if not status["ready"]:
        print(json.dumps(status, ensure_ascii=False, indent=2))
        return 2
    client = client_from_env()
    cfg = load_config(contracts_dir() / "personalities" / "chubby_adaptive.json")
    behaviors = list(cfg.behaviors)
    data = np.load("out/adaptive_sessions.npz", allow_pickle=True)
    session = data["session"]; turn = data["turn"]
    s1 = data["s1"]; u = data["u"]

    records = []
    for i in range(TRAJECTORIES):
        sess = i
        mask = (session == sess) & (turn >= 10) & (turn < 10 + WINDOW)
        idx = np.where(mask)[0]
        if len(idx) != WINDOW:
            continue
        lines = []
        true_states = []
        for t, row in enumerate(idx):
            state = {name: float(s1[row, j]) for j, name in enumerate(STATE_NAMES)}
            true_states.append(state)
            lines.append(
                f"第{t+1}轮: explicit={u[row,0]:+.2f}, task={u[row,1]:+.2f}, text={u[row,2]:+.2f}, "
                f"行为={behavior_of(state, cfg, behaviors)}"
            )
        messages = [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": "\n".join(lines)},
        ]
        reply = client.complete(messages, temperature=0.0)
        labels = parse(reply, WINDOW)
        if labels is None:
            records.append({"session": sess, "error": reply[:200]})
            continue
        records.append({"session": sess, "labels": labels, "true": true_states,
                        "feedback": u[idx].tolist()})

    valid = [r for r in records if "labels" in r]
    if not valid:
        print("no valid annotations")
        return 1

    # agreement per state
    agreement = {}
    for name in STATE_NAMES:
        pred = np.array([row["labels"][t][name] for row in valid for t in range(WINDOW)]) / 5.0
        true = np.array([row["true"][t][name] for row in valid for t in range(WINDOW)])
        agreement[name] = round(float(np.corrcoef(pred, true)[0, 1]), 3)

    # fit weights from annotated deltas (4 pairs per trajectory)
    g = float(cfg.adaptive_cfg["gain"])
    X, Y = [], []
    for row in valid:
        for t in range(1, WINDOW):
            x = np.array(row["feedback"][t], dtype=float)
            X.append(x)
            for j, name in enumerate(STATE_NAMES):
                half = float(cfg.adaptive_cfg["states"][name]["half_life"])
                d = 1 - 0.5 ** (1 / half)
                y = (row["labels"][t][name] - row["labels"][t - 1][name]) / 5.0
                y += d * (row["labels"][t - 1][name] / 5.0 - float(cfg.adaptive_cfg["states"][name].get("setpoint", 0.5)))
                Y.append((j, y))
    true_w = np.array([[float(cfg.adaptive_cfg["feedback_weights"][s].get(c, 0.0)) for s in STATE_NAMES]
                       for c in ("explicit", "task", "text")])
    w_hat = np.zeros((3, len(STATE_NAMES)))
    Xa = np.array(X)
    for j, name in enumerate(STATE_NAMES):
        y = np.array([v for jj, v in Y if jj == j])
        coef, *_ = np.linalg.lstsq(Xa, y, rcond=None)
        w_hat[:, j] = coef / g
    corr = float(np.corrcoef(w_hat.ravel(), true_w.ravel())[0, 1])

    result = {
        "trajectories": len(valid),
        "windows": len(valid) * WINDOW,
        "agreement_with_simulator": agreement,
        "weight_corr_from_labels": round(corr, 4),
        "records": records,
    }
    Path("out/annotation_labels.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "records"}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
