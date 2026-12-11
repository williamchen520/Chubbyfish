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

CONFLICTS = {"enabled": True, "min_overlap": 0.15, "cues": ["改成", "搬到", "改为", "改到", "最终", "现在住", "已经搬", "换成", "变成"]}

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
    {
        "name": "birthday",
        "memories": [("用户的生日是 5 月 12 日", "ltm", 9, 2)],
        "query": "用户生日",
        "expect": "5 月",
    },
    {
        "name": "city",
        "memories": [("用户住在杭州", "ltm", 8, 3)],
        "query": "用户住哪",
        "expect": "杭州",
    },
    {
        "name": "job",
        "memories": [("用户是前端工程师", "ltm", 8, 4)],
        "query": "用户做什么工作",
        "expect": "前端",
    },
    {
        "name": "food",
        "memories": [("用户喜欢吃辣，但不吃香菜", "ltm", 8, 5)],
        "query": "用户吃香菜吗",
        "expect": "香菜",
    },
    {
        "name": "sleep",
        "memories": [("用户通常十二点以后才睡", "ltm", 8, 6)],
        "query": "用户几点睡",
        "expect": "十二",
    },
    {
        "name": "friend",
        "memories": [("用户的朋友叫小林", "ltm", 8, 7)],
        "query": "朋友叫什么",
        "expect": "小林",
    },
    {
        "name": "meeting_time",
        "memories": [("周五下午三点开会", "ltm", 8, 8)],
        "query": "周五几点开会",
        "expect": "三点",
    },
    {
        "name": "deadline",
        "memories": [("项目 Beta 在周五交付", "ltm", 8, 9)],
        "query": "Beta 什么时候交付",
        "expect": "周五",
    },
    {
        "name": "editor",
        "memories": [("用户常用 VS Code 写代码", "ltm", 7, 10)],
        "query": "用户用什么编辑器",
        "expect": "VS",
    },
    {
        "name": "language",
        "memories": [("用户主要写 Python", "ltm", 8, 11)],
        "query": "用户用什么语言",
        "expect": "Python",
    },
    {
        "name": "moved_city",
        "memories": [
            ("用户以前住在北京", "ltm", 7, 30),
            ("用户已经搬到上海", "ltm", 9, 1),
        ],
        "query": "用户现在住哪",
        "expect": "上海",
        "reject": "北京",
    },
    {
        "name": "phone_change",
        "memories": [
            ("用户的电话是 123", "ltm", 7, 30),
            ("用户的电话改成 456", "ltm", 9, 1),
        ],
        "query": "用户电话",
        "expect": "456",
        "reject": "123",
    },
    {
        "name": "meeting_change",
        "memories": [
            ("会议改到周三", "ltm", 7, 30),
            ("会议最终改到周五", "ltm", 9, 1),
        ],
        "query": "会议什么时候",
        "expect": "周五",
        "reject": "周三",
    },
    {
        "name": "guitar",
        "memories": [("用户上周说想学吉他", "ltm", 7, 12)],
        "query": "用户想学什么乐器",
        "expect": "吉他",
    },
    {
        "name": "japan",
        "memories": [("用户下个月去日本", "ltm", 8, 13)],
        "query": "用户下个月去哪",
        "expect": "日本",
    },
    {
        "name": "boundary_call",
        "memories": [("用户不喜欢晚上十点后打电话", "ltm", 9, 14)],
        "query": "十点后打电话",
        "expect": "不喜欢",
    },
    {
        "name": "move_help",
        "memories": [("答应用户周末帮朋友搬家", "ltm", 8, 15)],
        "query": "周末做什么",
        "expect": "搬家",
    },
    {
        "name": "cat_allergy",
        "memories": [("用户对猫毛过敏", "ltm", 9, 16)],
        "query": "猫毛过敏",
        "expect": "过敏",
    },
]


def run_case(case: dict) -> dict:
    with tempfile.TemporaryDirectory() as td:
        memory = PersonalityMemory(Path(td) / "memory.jsonl")
        new_ids = []
        for turn, (text, tier, importance, age_hours) in enumerate(case["memories"]):
            expires = _ago(age_hours - 72) if tier == "stm" and age_hours > 72 else None
            row = memory.add(
                "s1", turn, text, "probe",
                importance=importance, tier=tier,
                expires_at=expires,
            )
            if row:
                new_ids.append(row["memory_id"])
        memory.resolve_conflicts("s1", CONFLICTS, new_ids)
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
            "known_failure": bool(case.get("known_failure")),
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
        "known_failures": sum(1 for result in results if result.get("known_failure")),
        "results": results,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    unknown_failures = [
        result for result in results
        if not result["pass"] and not result.get("known_failure")
    ]
    return 0 if not unknown_failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
