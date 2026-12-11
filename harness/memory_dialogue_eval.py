#!/usr/bin/env python3
"""Small Chinese long-horizon retrieval evaluation for memory tiers.

This is deliberately deterministic: it does not call an LLM.  It checks the
retrieval substrate that the realisation model depends on (tier selection,
expiry, promotion, quota), not answer wording.

    python harness/memory_dialogue_eval.py
"""

from __future__ import annotations

import json
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from chubbyfish.memory import PersonalityMemory

TIERS = {
    "enabled": True,
    "default": "stm",
    "stm_ttl_seconds": 259200,
    "promote_min_importance": 7.0,
    "promote_min_accesses": 2,
    "promote_loop": True,
    "quota": {"working": 0, "stm": 2, "ltm": 3, "legacy": 1},
    "boosts": {"working": 0.4, "stm": 0.15, "ltm": 0.0, "archive": -100.0, "legacy": 0.0},
}

CFG = {
    "enabled": True,
    "threshold": -10.0,
    "scale": 0.25,
    "decay": 0.5,
    "noise": 0.0,
    "semantic_weight": 1.0,
    "importance_weight": 0.15,
    "max_accesses": 20,
    "tiers": TIERS,
}


def _ago(hours: float) -> str:
    return (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat(timespec="seconds")


CASES = [
    {
        "name": "name",
        "memories": [("用户叫阿微，喜欢别人这样称呼", "ltm", 9, 1)],
        "query": "阿微是谁",
        "expect": "阿微",
    },
    {
        "name": "allergy",
        "memories": [("用户对花生过敏，不能吃花生制品", "ltm", 9, 2)],
        "query": "花生能吃吗",
        "expect": "过敏",
    },
    {
        "name": "work_boundary",
        "memories": [("用户不喜欢晚上十点后聊工作", "ltm", 9, 3)],
        "query": "晚上十点后聊工作",
        "expect": "十点",
    },
    {
        "name": "promise",
        "memories": [("答应用户明天提醒交材料", "ltm", 8, 4)],
        "query": "明天要提醒什么",
        "expect": "材料",
    },
    {
        "name": "drink",
        "memories": [("用户喜欢喝乌龙茶，不喜欢咖啡", "ltm", 8, 5)],
        "query": "喝什么茶",
        "expect": "乌龙",
    },
    {
        "name": "project",
        "memories": [("项目 Alpha 的测试命令是 pnpm test", "ltm", 8, 6)],
        "query": "Alpha 怎么测试",
        "expect": "pnpm",
    },
    {
        "name": "recent_mood",
        "memories": [("用户今天有点累，想早点休息", "stm", 5, 1)],
        "query": "今天状态怎么样",
        "expect": "累",
    },
    {
        "name": "pet",
        "memories": [("用户养了一只叫团子的猫", "ltm", 8, 8)],
        "query": "猫叫什么",
        "expect": "团子",
    },
    {
        "name": "old_short_expired",
        "memories": [
            ("旧资料在邮箱", "stm", 4, 100),
            ("新资料在桌面", "ltm", 8, 1),
        ],
        "query": "资料在哪",
        "expect": "桌面",
        "reject": "邮箱",
    },
    {
        "name": "recent_correction",
        "memories": [
            ("会议改到周三", "ltm", 8, 10),
            ("会议最终改到周五", "ltm", 9, 1),
        ],
        "query": "会议什么时候",
        "expect": "周五",
    },
    {
        "name": "quota_mix",
        "memories": [
            ("旧资料在邮箱", "legacy", 4, 30),
            ("资料短期在桌面", "stm", 5, 1),
            ("资料长期在云盘", "ltm", 8, 2),
        ],
        "query": "资料",
        "expect": "云盘",
    },
    {
        "name": "stm_retained",
        "memories": [("用户刚说今晚想看电影", "stm", 5, 1)],
        "query": "今晚想看什么",
        "expect": "电影",
    },
]


def run_case(case: dict) -> dict:
    with tempfile.TemporaryDirectory() as td:
        memory = PersonalityMemory(Path(td) / "memory.jsonl")
        for turn, (text, tier, importance, age_hours) in enumerate(case["memories"]):
            expires = _ago(age_hours - 72) if tier == "stm" and age_hours > 72 else None
            memory.add(
                "s1", turn, text, "probe",
                importance=importance, tier=tier,
                expires_at=expires,
            )
        memory.tier_maintenance("s1", TIERS)
        rows = memory.recall_tiered("s1", case["query"], len(case["memories"]), k=5, activation_cfg=CFG)
        texts = [row.get("text", "") for row in rows]
        joined = "\n".join(texts)
        passed = case["expect"] in joined
        if case.get("reject"):
            passed = passed and case["reject"] not in joined
        return {
            "case": case["name"],
            "pass": passed,
            "retrieved": texts,
            "expected": case["expect"],
        }


def main() -> int:
    results = [run_case(case) for case in CASES]
    passed = sum(1 for result in results if result["pass"])
    report = {
        "suite": "memory_long_horizon_retrieval",
        "total": len(results),
        "passed": passed,
        "failed": len(results) - passed,
        "accuracy": round(passed / max(1, len(results)), 4),
        "results": results,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
