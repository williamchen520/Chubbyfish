#!/usr/bin/env python3
"""Simulated daily life for the tiered memory model.

Four simulated days, one continuous session, then twenty retrieval questions.
No LLM is called: this checks the substrate the realisation model will read.

    python harness/daily_life_sim.py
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
from chubbyfish import embedding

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

CONFLICTS = {
    "enabled": True,
    "min_overlap": 0.15,
    "cues": ["改成", "搬到", "改为", "改到", "最终", "现在住", "已经搬", "换成", "变成"],
}

EMBED_CFG = {
    "enabled": True,
    "provider": "local",
    "model": "BAAI/bge-small-zh-v1.5",
    "cache_dir": str(ROOT / "models" / "embedding"),
    "threads": 2,
    "batch_size": 16,
    "min_similarity": 0.5,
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


DAYS = [
    {
        "day": 1,
        "label": "第一次认识",
        "events": [
            ("用户叫阿微，喜欢别人这样称呼", "ltm", 9, 72),
            ("用户是前端工程师", "ltm", 8, 72),
            ("用户住在北京", "ltm", 8, 72),
            ("用户对花生过敏", "ltm", 9, 72),
            ("用户养了一只叫团子的猫", "ltm", 8, 72),
            ("用户喜欢喝乌龙茶", "ltm", 7, 72),
            ("用户今天想看电影", "stm", 5, 80),
        ],
    },
    {
        "day": 2,
        "label": "搬家和工作变更",
        "events": [
            ("用户已经搬到上海", "ltm", 9, 48),
            ("用户的电话改成 456", "ltm", 9, 48),
            ("会议最终改到周五", "ltm", 9, 48),
            ("答应用户周五交材料", "ltm", 8, 48),
            ("用户不喜欢晚上十点后打电话", "ltm", 9, 48),
            ("项目 Alpha 用 Python，测试是 pytest", "ltm", 8, 48),
        ],
    },
    {
        "day": 3,
        "label": "疲惫和计划",
        "events": [
            ("用户今天有点累，想早点休息", "stm", 5, 24),
            ("用户想学吉他", "ltm", 7, 24),
            ("用户下个月去日本", "ltm", 8, 24),
        ],
    },
    {
        "day": 4,
        "label": "恢复和新任务",
        "events": [
            ("用户今天心情不错", "stm", 5, 1),
            ("用户最近在用 VS Code", "ltm", 7, 1),
            ("答应用户周末帮朋友搬家", "ltm", 8, 1),
        ],
    },
]

QUESTIONS = [
    ("名字", "阿微是谁", "阿微", None),
    ("城市", "用户现在住哪", "上海", "北京"),
    ("电话", "用户电话是多少", "456", "123"),
    ("会议", "会议什么时候", "周五", "周三"),
    ("过敏", "用户对什么过敏", "花生", None),
    ("猫", "猫叫什么", "团子", None),
    ("茶", "用户喜欢喝什么", "乌龙", None),
    ("工作", "用户做什么工作", "前端", None),
    ("项目", "Alpha 怎么测试", "pytest", None),
    ("承诺", "周五要交什么", "材料", None),
    ("边界", "晚上十点后打电话", "不喜欢", None),
    ("吉他", "用户想学什么乐器", "吉他", None),
    ("日本", "用户下个月去哪", "日本", None),
    ("编辑器", "用户用什么编辑器", "VS", None),
    ("语言", "项目用什么语言", "Python", None),
    ("周末", "周末帮朋友做什么", "搬家", None),
    ("旧电影", "用户想看电影吗", "电影", None),  # must be absent
    ("疲惫", "用户今天累不累", "累", None),
    ("心情", "用户今天心情", "心情", None),
    ("旧电话", "用户以前的电话", "123", None),  # must be absent
]


def add_event(memory: PersonalityMemory, turn: int, text: str, tier: str,
              importance: float, age_hours: float, vector=None) -> dict | None:
    expires = _ago(age_hours - 72) if tier == "stm" else None
    return memory.add(
        "daily", turn, text, "probe",
        importance=importance, tier=tier, expires_at=expires,
        embedding=vector,
        embedding_model=EMBED_CFG["model"] if vector else None,
    )


def main() -> int:
    with tempfile.TemporaryDirectory() as td:
        memory = PersonalityMemory(Path(td) / "memory.jsonl")
        turn = 0
        day_report = []
        for day in DAYS:
            new_ids = []
            vectors = embedding.embed_texts(
                EMBED_CFG, [event[0] for event in day["events"]],
            )
            for index, (text, tier, importance, age_hours) in enumerate(day["events"]):
                row = add_event(memory, turn, text, tier, importance, age_hours, vectors[index])
                if row:
                    new_ids.append(row["memory_id"])
                turn += 1
            conflicts = memory.resolve_conflicts("daily", CONFLICTS, new_ids)
            maintenance = memory.tier_maintenance("daily", TIERS)
            day_report.append({
                "day": day["day"],
                "label": day["label"],
                "written": len(new_ids),
                "promoted": maintenance["promoted"],
                "archived": maintenance["archived"],
                "superseded": conflicts["superseded"],
            })

        results = []
        for label, query, expect, reject in QUESTIONS:
            rows = memory.recall_tiered(
                "daily", query, turn, k=6, activation_cfg=CFG,
                embedding_cfg=EMBED_CFG,
            )
            texts = [str(row.get("text", "")) for row in rows]
            joined = "\n".join(texts)
            # The old movie and old phone questions are absence checks.
            if label in ("旧电影", "旧电话"):
                passed = expect not in joined
            else:
                passed = expect in joined
                if reject:
                    passed = passed and reject not in joined
            results.append({
                "question": label,
                "query": query,
                "pass": passed,
                "retrieved": texts,
            })

        passed = sum(1 for result in results if result["pass"])
        report = {
            "suite": "daily_life_simulation",
            "days": day_report,
            "questions": len(results),
            "passed": passed,
            "failed": len(results) - passed,
            "accuracy": round(passed / max(1, len(results)), 4),
            "results": results,
        }
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
