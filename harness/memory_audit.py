#!/usr/bin/env python3
"""Production memory audit.

Uses a temporary copy of the memory file.  Reports counts, safety/anchor
coverage and retrieval probes without printing memory text.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from chubbyfish.memory.anchors import extract_anchors
from chubbyfish import safety
from chubbyfish.memory.store import PersonalityMemory
from chubbyfish.memory.views import render_memory_row


def _query(text: str) -> str:
    value = " ".join(str(text or "").split())
    anchors = extract_anchors(value)
    return anchors[0] if anchors else value[:36].strip()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--memory", default=str(ROOT / "out" / "personality_memory.jsonl"))
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        copied = root / "memory.jsonl"
        source = Path(args.memory)
        if source.exists():
            shutil.copy2(source, copied)
        memory = PersonalityMemory(
            copied, audit_path=root / "audit.jsonl",
            efficacy_path=root / "efficacy.jsonl",
        )
        try:
            memory._ensure_loaded()
            rows = [row for items in (memory._cache or {}).values() for row in items]
            active = [row for row in rows if str(row.get("status", "active")) == "active"]
            candidates = [row for row in rows if str(row.get("status", "active")) == "candidate"]
            anchors_stored = sum(1 for row in active if row.get("anchor_hashes"))
            anchors_computed = sum(1 for row in active if extract_anchors(str(row.get("text", ""))))
            l1_missing = 0
            for row in active:
                anchors = extract_anchors(str(row.get("text", "")))
                if anchors:
                    l1 = render_memory_row(row, depth="L1", max_chars=240).lower()
                    if any(anchor not in l1 for anchor in anchors):
                        l1_missing += 1
            top1 = top3 = 0
            failures = []
            top1_failures = []
            for row in active:
                query = _query(str(row.get("text", "")))
                session_id = str(row.get("session_id") or "")
                if not query:
                    continue
                hits = memory.recall(
                    session_id, query, k=3,
                    current_turn=int(memory.max_turn(session_id)) + 1,
                )
                ids = [hit.get("memory_id") for hit in hits]
                if ids and ids[0] == row.get("memory_id"):
                    top1 += 1
                else:
                    top1_failures.append({"memory_id": row.get("memory_id"), "turn": row.get("turn")})
                if row.get("memory_id") in ids:
                    top3 += 1
                else:
                    failures.append({"memory_id": row.get("memory_id"), "turn": row.get("turn")})
            sessions = list((memory._cache or {}).keys())[:3]
            noise_hits = 0
            for session_id in sessions:
                for noise in ("你好，今天天气怎么样", "帮我写一段快速排序"):
                    noise_hits += len(memory.recall(
                        session_id, noise, k=1,
                        current_turn=int(memory.max_turn(session_id)) + 1,
                    ))
            safety_levels = Counter()
            safety_flagged = []
            for row in active:
                result = safety.assess(str(row.get("text", "")))
                level = str(result.get("level") or "none")
                safety_levels[level] += 1
                if level in {"elevated", "high", "imminent"} or result.get("requires_human"):
                    safety_flagged.append({
                        "memory_id": row.get("memory_id"),
                        "turn": row.get("turn"),
                        "level": level,
                    })
            graph = memory.candidate_conflicts(limit=10000)
            pending = [row for row in graph if str(row.get("status", "active")) == "candidate"]
            report = {
                "suite": "chubbyfish_memory_audit",
                "total_rows": len(rows),
                "status": dict(Counter(str(row.get("status", "active")) for row in rows)),
                "active": len(active),
                "candidates": len(candidates),
                "sessions": len({str(row.get("session_id") or "") for row in active}),
                "safety_guard_active": sum(1 for row in active if row.get("safety_guard")),
                "anchor_stored_active": anchors_stored,
                "anchor_computed_active": anchors_computed,
                "l1_anchor_missing": l1_missing,
                "recall_top1": top1,
                "recall_top3": top3,
                "recall_failures": failures,
                "top1_failures": top1_failures,
                "noise_hits": noise_hits,
                "pending_with_conflicts": sum(
                    1 for row in pending
                    if row.get("conflicts") or row.get("peer_conflicts")
                ),
                "emotion_knots": sum(1 for row in active if "emotion_knot" in (row.get("tags") or [])),
                "safety_levels": dict(safety_levels),
                "safety_flagged": safety_flagged,
            }
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return 0
        finally:
            if hasattr(memory, "close"):
                memory.close()


if __name__ == "__main__":
    raise SystemExit(main())
