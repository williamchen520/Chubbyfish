"""End-to-end dialogue demo: text -> route -> posture -> LLM realisation.

    python -m integrations.demo_dialogue --personality chubby_warm
    CHUBBYFISH_LLM_BASE_URL=... CHUBBYFISH_LLM_MODEL=... \
        python -m integrations.demo_dialogue --llm openai

Without LLM environment variables it uses the offline echo client, so the
demo always runs.  What matters here is the *observable* part: the routed
scenario, the sampled posture, its probability, and the style coefficients
handed to the model.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from chubbyfish.config import contracts_dir, load_config  # noqa: E402
from chubbyfish.engine import PersonalityEngine  # noqa: E402
from integrations.llm import EchoClient, client_from_env, llm_status, respond, top_probs  # noqa: E402

TURNS = [
    {"text": "你好呀，今天有空吗？", "events": ()},
    {"text": "上次那个方案我还是没想明白", "events": ()},
    {"text": "帮我查一下明天的天气", "events": ()},
    {"text": "（工具返回：明天晴，18-26℃，东南风 2 级）", "tool_result": True, "events": ()},
    {"text": "谢谢你，帮了大忙", "events": (("user_praise", 1.0),)},
    {"text": "算了，我觉得怎么努力都没用", "events": (("user_distress", 1.0),)},
    {"text": "你根本没用，闭嘴", "events": (("user_hostility", 1.0),)},
    {"text": "晚安，明天再聊", "events": (("fatigue", 0.8),)},
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--personality", default="chubby_warm")
    ap.add_argument("--llm", choices=["auto", "echo", "openai"], default="auto")
    ap.add_argument("--turns", type=int, default=len(TURNS))
    ap.add_argument("--seed", type=int, default=100)
    ap.add_argument("--audit", default="out/dialogue_audit.jsonl")
    ap.add_argument("--log", default=None, help="write a Markdown transcript here")
    args = ap.parse_args()

    cfg = load_config(contracts_dir() / "personalities" / f"{args.personality}.json")
    engine = PersonalityEngine(cfg, seed=args.seed, audit_path=args.audit)
    if args.llm == "echo":
        client = EchoClient()
    elif args.llm == "openai":
        client = client_from_env()
        if isinstance(client, EchoClient):
            status = llm_status()
            print(f"! LLM 未配置：{status['config_file']}  has_key={status['has_key']}  model={status['model']!r}")
            print("  把 api_key 填进该文件后重跑：--llm openai")
            return 2
    else:
        client = client_from_env()

    print(f"# Chubbyfish dialogue · {cfg.personality_label} ({cfg.personality_id}) · llm={client.name}")
    print(f"# config={cfg.digest}")
    transcript = [f"# Chubbyfish × {client.name}", "", f"config `{cfg.digest}`", ""]
    for i, turn in enumerate(TURNS[: args.turns]):
        result = respond(
            engine,
            client,
            turn["text"],
            events=turn.get("events", ()),
            tool_available=turn.get("tool_available", True),
            tool_result=turn.get("tool_result", False),
        )
        out = result["out"]
        top = "  ".join(f"{k}={v:.2f}" for k, v in top_probs(out))
        print(f"\n[{i:02d}] user> {turn['text']}")
        print(f"     route={out.scenario}({out.scenario_meta.get('matched')}, "
              f"{out.scenario_meta.get('confidence', 0):.2f})  affect=V{out.affect['valence']:+.2f}/A{out.affect['arousal']:.2f}")
        print(f"     posture={out.behavior}  p={out.probs[out.behavior]:.2f}  [{top}]")
        print(f"     style={out.style}")
        print(f"     bot> {result['reply']}")
        transcript += [
            f"**[{i:02d}] user** {turn['text']}",
            "",
            f"> route `{out.scenario}` · posture `{out.behavior}` p={out.probs[out.behavior]:.2f} "
            f"· affect V{out.affect['valence']:+.2f}/A{out.affect['arousal']:.2f}",
            "",
            result["reply"],
            "",
        ]
    if args.log:
        Path(args.log).write_text("\n".join(transcript), encoding="utf-8")
        print(f"\ntranscript → {args.log}")
    print(f"\naudit → {engine.audit.path}")
    engine.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
