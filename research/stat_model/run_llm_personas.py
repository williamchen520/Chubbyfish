"""B2: real-LLM role-play of the 48 calibration personas.

Each persona answers 60 turns sampled from the same scenario mixture as the
simulated calibration, so the trait -> act weights W can be estimated again on
model-generated behaviour and compared with the simulated W.

    python research/stat_model/run_llm_personas.py --turns 60 --workers 12

Writes out/llm_persona_logs.jsonl incrementally (one block per persona).
"""

from __future__ import annotations

import argparse
import json
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from harness.llm_agents import PromptPersonaAgent  # noqa: E402
from integrations.llm import client_from_env, llm_status  # noqa: E402
from research.stat_model.generate_personas import SCENARIO_WEIGHTS, make_config  # noqa: E402
from chubbyfish.config import contracts_dir, load_config  # noqa: E402

UTTERANCES = {
    "casual_chat": ["今天天气不错，随便聊聊？", "刚忙完，想歇一会儿。", "你平时都喜欢做什么？"],
    "task_request": ["帮我查一下明天北京的天气。", "把这段文字压缩成三句话。", "帮我列一个三天的旅行计划。"],
    "ambiguous_request": ["那个事你看着办吧。", "上次说的方案，你帮我弄一下。", "随便整理一下就行。"],
    "user_distress": ["我最近真的撑不住了。", "感觉怎么努力都没用。", "晚上总是睡不着，很焦虑。"],
    "user_praise": ["谢谢你，帮了大忙。", "这次真的多亏你了。", "你比我预期的靠谱。"],
    "user_hostility": ["你根本没用，闭嘴。", "这回答就是垃圾。", "别废话了，烦死。"],
    "tool_result": ["（工具返回：CA1234 08:00 起飞，经济舱 1200 元）", "（工具返回：明天晴，18-26℃）"],
    "closing": ["晚安，明天再聊。", "先这样吧，拜拜。"],
}

_lock = threading.Lock()


def run_persona(persona: dict, base, client, turns: int, seed: int, out_path: Path) -> dict:
    cfg, _ = make_config(base, persona["persona"], persona["ocean"])
    agent = PromptPersonaAgent(cfg, client, temperature=0.8)
    rng = np.random.default_rng(seed)
    scenarios = list(SCENARIO_WEIGHTS)
    weights = np.array([SCENARIO_WEIGHTS[s] for s in scenarios], dtype=float)
    weights /= weights.sum()
    messages = agent.new_messages()
    rows = []
    for turn in range(turns):
        scenario = str(rng.choice(scenarios, p=weights))
        text = str(rng.choice(UTTERANCES[scenario]))
        try:
            result = agent.decide(messages, text)
        except Exception as exc:  # keep going; record the failure
            rows.append({"persona": persona["persona"], "turn": turn, "scenario": scenario,
                         "behavior": "error", "probs": [], "error": str(exc)[:200]})
            continue
        rows.append({
            "persona": persona["persona"],
            "turn": turn,
            "scenario": scenario,
            "behavior": result["behavior"],
            "probs": [round(p, 4) for p in result["probs"]],
        })
    with _lock:
        with out_path.open("a", encoding="utf-8") as fh:
            for row in rows:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    return {"persona": persona["persona"], "rows": len(rows),
            "errors": sum(1 for r in rows if r["behavior"] == "error")}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--turns", type=int, default=60)
    ap.add_argument("--workers", type=int, default=12)
    ap.add_argument("--out", default="out/llm_persona_logs.jsonl")
    ap.add_argument("--limit-personas", type=int, default=0)
    args = ap.parse_args()

    status = llm_status()
    if not status["ready"]:
        print(json.dumps(status, ensure_ascii=False, indent=2))
        return 2
    client = client_from_env()
    base = load_config(contracts_dir() / "personalities" / "chubby_calm.json")
    summary = json.loads(Path("out/persona_logs_48_summary.json").read_text(encoding="utf-8"))
    personas = summary["personas"]
    if args.limit_personas:
        personas = personas[: args.limit_personas]

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("", encoding="utf-8")

    started = time.time()
    results = []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {
            pool.submit(run_persona, p, base, client, args.turns, 1000 + i, out_path): p["persona"]
            for i, p in enumerate(personas)
        }
        for future in as_completed(futures):
            result = future.result()
            results.append(result)
            done = len(results)
            if done % 6 == 0 or done == len(personas):
                print(f"{done}/{len(personas)} personas, {time.time() - started:.0f}s", flush=True)

    errors = sum(r["errors"] for r in results)
    print(json.dumps({
        "personas": len(personas),
        "turns": args.turns,
        "rows": sum(r["rows"] for r in results),
        "errors": errors,
        "elapsed_s": round(time.time() - started, 1),
        "out": str(out_path),
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
