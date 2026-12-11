#!/usr/bin/env python3
"""Deterministic memory-tier smoke evaluation.

This is not a semantic benchmark; it is a regression harness for the tier
rules that the unit tests exercise.  It produces a compact JSON/Markdown
report suitable for CI or a quick manual check.

    python harness/memory_tiers_eval.py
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

from chubbyfish.memory import PersonalityMemory, StructMem

TIERS = {
    "enabled": True,
    "default": "stm",
    "stm_ttl_seconds": 3600,
    "promote_min_importance": 7.0,
    "promote_min_accesses": 2,
    "promote_loop": True,
    "quota": {"working": 1, "stm": 1, "ltm": 1, "legacy": 1},
    "boosts": {"working": 0.4, "stm": 0.15, "ltm": 0.0, "archive": -100.0, "legacy": 0.0},
}

RECALL_CFG = {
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


def _old(hours: int = 2) -> str:
    return (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat(timespec="seconds")


def _case(name: str, fn) -> dict:
    try:
        detail = fn()
        return {"case": name, "pass": True, **detail}
    except AssertionError as exc:
        return {"case": name, "pass": False, "error": str(exc)}


def case_expired_stm() -> dict:
    with tempfile.TemporaryDirectory() as td:
        memory = PersonalityMemory(Path(td) / "memory.jsonl")
        memory.add("s1", 0, "旧资料在邮箱", "probe", tier="stm", expires_at=_old())
        memory.add("s1", 1, "新资料在桌面", "probe", tier="ltm")
        rows = memory.recall_tiered("s1", "资料", 2, k=3, activation_cfg=RECALL_CFG)
        texts = {row["text"] for row in rows}
        assert "新资料在桌面" in texts, texts
        assert "旧资料在邮箱" not in texts, texts
        return {"retrieved": sorted(texts)}


def case_promotion() -> dict:
    with tempfile.TemporaryDirectory() as td:
        memory = PersonalityMemory(Path(td) / "memory.jsonl")
        memory.add("s1", 0, "答应你明天交材料", "deliberate", importance=8.5, tier="stm")
        result = memory.tier_maintenance("s1", TIERS)
        row = memory._cache["s1"][0]
        assert result["promoted"] == 1, result
        assert row["tier"] == "ltm", row
        assert memory.verify("s1")["ok"]
        return {"promoted": result["promoted"], "tier": row["tier"]}


def case_quota() -> dict:
    with tempfile.TemporaryDirectory() as td:
        memory = PersonalityMemory(Path(td) / "memory.jsonl")
        memory.add("s1", 0, "资料旧", "probe")
        memory.add("s1", 1, "资料短期", "probe", tier="stm")
        memory.add("s1", 2, "资料长期", "probe", tier="ltm")
        rows = memory.recall_tiered("s1", "资料", 3, k=3, activation_cfg=RECALL_CFG)
        tiers = {str(row.get("tier") or "legacy") for row in rows}
        assert tiers == {"legacy", "stm", "ltm"}, tiers
        return {"tiers": sorted(tiers)}


def case_cap_protects_ltm() -> dict:
    with tempfile.TemporaryDirectory() as td:
        memory = PersonalityMemory(Path(td) / "memory.jsonl", max_per_session=3)
        memory.add("s1", 0, "长期承诺", "deliberate", tier="ltm")
        for turn in range(1, 7):
            memory.add("s1", turn, f"短期闲聊 {turn}", "probe", tier="stm")
        texts = {row["text"] for row in memory._cache["s1"]}
        assert "长期承诺" in texts, texts
        assert len(texts) == 3, texts
        return {"kept": sorted(texts)}


def case_summary_invalidation() -> dict:
    with tempfile.TemporaryDirectory() as td:
        memory = PersonalityMemory(Path(td) / "memory.jsonl")
        struct = StructMem(
            memory,
            extractor=lambda text: {"factual": [text], "relational": []},
            summary_window_seconds=3600,
            min_events=1,
            default_tier="stm",
            stm_ttl_seconds=3600,
        )
        event = struct.record("s1", 0, "临时事件")
        struct.consolidate("s1")
        with memory._lock:
            memory._ensure_loaded()
            for row in memory._cache["s1"]:
                if row.get("event_id") == event["event_id"]:
                    row["expires_at"] = _old()
        result = memory.tier_maintenance("s1", TIERS)
        struct.invalidate_summaries("s1", result["archived_event_ids"], "stm_expired")
        summary = struct.summary_store.list("s1")[0]
        assert summary["status"] == "stale", summary
        assert struct.summary_store.covered_event_ids("s1") == set()
        return {"summary": summary["status"], "archived": result["archived"]}


def main() -> int:
    cases = [
        _case("expired_stm_excluded", case_expired_stm),
        _case("important_stm_promoted", case_promotion),
        _case("tier_quota_balance", case_quota),
        _case("ltm_survives_cap", case_cap_protects_ltm),
        _case("summary_invalidated_on_archive", case_summary_invalidation),
    ]
    passed = sum(1 for case in cases if case["pass"])
    report = {
        "suite": "memory_tiers",
        "total": len(cases),
        "passed": passed,
        "failed": len(cases) - passed,
        "cases": cases,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if passed == len(cases) else 1


if __name__ == "__main__":
    raise SystemExit(main())
