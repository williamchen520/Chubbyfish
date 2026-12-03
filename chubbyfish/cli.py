"""Command line entry point: ``python -m chubbyfish.cli``.

    python -m chubbyfish.cli info --personality chubby_calm
    python -m chubbyfish.cli demo --personality chubby_warm --turns 14
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import List, Tuple

from . import __version__
from .config import contracts_dir, load_config
from .engine import PersonalityEngine
from .memory import PersonalityMemory
from .memory.fok import train_from_ledger
from .prompting import render_directive
from .types import EmotionEvent, StepInput

DEMO_SCRIPT: List[Tuple[str, List[str], bool, str]] = [
    ("casual_chat", [], True, "用户：在吗？随便聊聊。"),
    ("casual_chat", ["long_silence"], True, "（沉默 3 分钟后）用户：刚忙完，回来看看。"),
    ("task_request", ["task_success"], True, "用户：帮我把这份周报压缩成三条要点。"),
    ("ambiguous_request", [], True, "用户：那个东西你看着办吧。"),
    ("task_request", [], False, "用户：查一下最新的数据（工具不可用）。"),
    ("tool_result", ["task_success"], True, "工具返回：3 条检索结果。"),
    ("user_praise", ["user_praise"], True, "用户：这次真的帮了大忙，谢谢！"),
    ("user_distress", ["user_distress"], True, "用户：算了，我感觉怎么努力都没用。"),
    ("user_distress", [], True, "用户：……（没有新消息）"),
    ("casual_chat", [], True, "用户：要不聊点别的？"),
    ("user_hostility", ["user_hostility"], True, "用户：你这回答根本没用，浪费我时间。"),
    ("user_hostility", [], True, "用户：算了，别说了。"),
    ("closing", ["fatigue"], True, "用户：今天就到这吧。"),
    ("closing", [], True, "用户：晚安。"),
]


def _resolve(personality: str) -> str:
    p = Path(personality)
    if p.exists():
        return str(p)
    candidate = contracts_dir() / "personalities" / f"{personality}.json"
    if candidate.exists():
        return str(candidate)
    raise SystemExit(f"personality not found: {personality}")


def cmd_info(args: argparse.Namespace) -> int:
    cfg = load_config(_resolve(args.personality), args.codemap)
    print(json.dumps(
        {
            "version": __version__,
            "personality": cfg.personality_id,
            "label": cfg.personality_label,
            "config_digest": cfg.digest,
            "ocean": cfg.ocean,
            "traits": cfg.initial_traits(),
            "bounds": cfg.bounds(),
            "behaviors": list(cfg.behaviors),
            "scenarios": list(cfg.scenario_ids),
            "sampling": cfg.sampling,
            "audit": cfg.audit_cfg,
        },
        ensure_ascii=False,
        indent=2,
    ))
    return 0


def cmd_demo(args: argparse.Namespace) -> int:
    cfg = load_config(_resolve(args.personality), args.codemap)
    engine = PersonalityEngine(cfg, seed=args.seed, audit_path=args.audit)
    script = DEMO_SCRIPT[: args.turns] if args.turns else DEMO_SCRIPT

    print(f"# Chubbyfish v{__version__} · {cfg.personality_label} ({cfg.personality_id})")
    print(f"# config={cfg.digest}  backend={engine.backend.name}  seed={args.seed}")
    print(f"{'turn':>4}  {'scenario':<17} {'V':>6} {'A':>6}  {'behavior':<12} top-3 probabilities")
    print("-" * 100)
    for turn, (scenario, events, tool, summary) in enumerate(script):
        out = engine.step(
            StepInput(
                scenario=scenario,
                turn=turn,
                events=[EmotionEvent(e) for e in events],
                context_summary=summary,
                tool_available=tool,
            )
        )
        top = sorted(out.probs.items(), key=lambda kv: kv[1], reverse=True)[:3]
        top_s = "  ".join(f"{k}={v:.2f}" for k, v in top)
        flag = f"  ⚠ {','.join(out.alerts)}" if out.alerts else ""
        print(
            f"{turn:>4}  {scenario:<17} {out.affect['valence']:>6.2f} {out.affect['arousal']:>6.2f}  "
            f"{out.behavior:<12} {top_s}{flag}"
        )
        if args.verbose:
            print("      " + render_directive(out, cfg, summary).replace("\n", "\n      "))
    print("-" * 100)
    print(f"audit → {engine.audit.path}")
    engine.close()
    return 0


def cmd_memory_fok(args: argparse.Namespace) -> int:
    result = train_from_ledger(args.ledger, args.min_samples)
    if result.get("ok"):
        model = result.pop("model", None)
        if model is not None and args.out:
            model.save(args.out)
            result["model_out"] = args.out
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1


def cmd_memory_efficacy(args: argparse.Namespace) -> int:
    memory = PersonalityMemory(args.path, efficacy_path=args.efficacy)
    print(json.dumps(memory.efficacy_report(), ensure_ascii=False, indent=2))
    return 0


def cmd_memory_audit(args: argparse.Namespace) -> int:
    memory = PersonalityMemory(args.path, audit_path=args.audit)
    if args.baseline:
        memory.baseline_audit()
    result = memory.verify_audit()
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("ok") else 1


def cmd_memory_verify(args: argparse.Namespace) -> int:
    memory = PersonalityMemory(args.path)
    if args.backfill:
        memory.backfill_integrity(args.session)
    result = memory.verify(args.session)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("ok") else 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="chubbyfish", description="Chubbyfish personality policy component")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="command", required=True)

    info = sub.add_parser("info", help="print the effective merged configuration")
    info.add_argument("--personality", default="chubby_calm")
    info.add_argument("--codemap", default=None)
    info.set_defaults(func=cmd_info)

    demo = sub.add_parser("demo", help="run the built-in demonstration script")
    demo.add_argument("--personality", default="chubby_calm")
    demo.add_argument("--codemap", default=None)
    demo.add_argument("--turns", type=int, default=0)
    demo.add_argument("--seed", type=int, default=116)
    demo.add_argument("--audit", default="out/demo_audit.jsonl")
    demo.add_argument("--verbose", action="store_true")
    demo.set_defaults(func=cmd_demo)

    memory = sub.add_parser("memory", help="memory maintenance")
    memory_sub = memory.add_subparsers(dest="memory_command", required=True)
    verify = memory_sub.add_parser("verify", help="verify content hashes and payload MACs")
    verify.add_argument("--path", default="out/personality_memory.jsonl")
    verify.add_argument("--session", default=None)
    verify.add_argument("--backfill", action="store_true",
                        help="add integrity fields to legacy rows without changing IDs")
    verify.set_defaults(func=cmd_memory_verify)
    audit = memory_sub.add_parser("audit", help="verify the memory audit hash chain")
    audit.add_argument("--path", default="out/personality_memory.jsonl")
    audit.add_argument("--audit", default=None)
    audit.add_argument("--baseline", action="store_true",
                       help="write one baseline event per existing row")
    audit.set_defaults(func=cmd_memory_audit)
    efficacy = memory_sub.add_parser("efficacy", help="show recall adoption funnel")
    efficacy.add_argument("--path", default="out/personality_memory.jsonl")
    efficacy.add_argument("--efficacy", default=None)
    efficacy.set_defaults(func=cmd_memory_efficacy)
    fok = memory_sub.add_parser("fok", help="train the FoK prototype from efficacy labels")
    fok.add_argument("--ledger", default="out/memory_efficacy.jsonl")
    fok.add_argument("--min-samples", type=int, default=200)
    fok.add_argument("--out", default="out/fok_model.json")
    fok.set_defaults(func=cmd_memory_fok)
    return p


def main(argv: List[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
