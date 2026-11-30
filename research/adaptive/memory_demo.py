"""Short session that exercises the anchor + memory path and writes an audit log."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from chubbyfish.config import contracts_dir, load_config
from chubbyfish.engine import PersonalityEngine
from chubbyfish.memory import PersonalityMemory
from chubbyfish.prompting import render_directive
from chubbyfish.types import StepInput

TURNS = [
    "我答应过帮你查资料",
    "那个资料查到了吗",
    "你上次说不喜欢被催，我记着",
    "好，那先这样",
]


def main() -> int:
    cfg = load_config(contracts_dir() / "personalities" / "chubby_ab.json")
    memory = PersonalityMemory("out/memory_demo.jsonl")
    engine = PersonalityEngine(cfg, seed=3, audit_path="out/memory_audit.jsonl",
                               memory=memory, weights="policy")
    for i, text in enumerate(TURNS):
        out = engine.step(StepInput(scenario="task_request", turn=i, context_summary=text))
        directive = render_directive(out, cfg, text, out.memories)
        print(f"[{i}] {text} -> {out.behavior} ({out.weights_version}) recalled={len(out.memories)}")
        if "【相关记忆】" in directive:
            print("    " + directive.split("【相关记忆】", 1)[1].split("【", 1)[0].strip())
    engine.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
