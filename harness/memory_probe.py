#!/usr/bin/env python3
"""Memory probes for Chubbyfish: recall, L1 retention, safety and noise.

Runs against a temporary copy of the production memory file.  Never prints
memory text or queries.  No production mutation.
"""

from __future__ import annotations

import argparse
import json
import random
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from chubbyfish.memory.anchors import extract_anchors
from chubbyfish.memory.store import PersonalityMemory
from chubbyfish.memory.views import render_memory_row


def _query_for(text: str) -> str:
    value = " ".join(str(text or "").split())
    anchors = extract_anchors(value)
    if anchors:
        return anchors[0]
    return value[:36].strip()


def _memory(path: Path, root: Path) -> PersonalityMemory:
    return PersonalityMemory(
        path, audit_path=root / "audit.jsonl",
        efficacy_path=root / "efficacy.jsonl",
    )


def _production_probes(source: Path) -> dict:
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        copied = root / "memory.jsonl"
        if source.exists():
            shutil.copy2(source, copied)
        memory = _memory(copied, root)
        try:
            memory._ensure_loaded()
            active = [
                row for rows in (memory._cache or {}).values()
                for row in rows
                if str(row.get("status", "active")) == "active"
            ]
            top1 = top3 = 0
            l1_anchor_missing = 0
            anchor_rows = 0
            for row in active:
                text = str(row.get("text", ""))
                anchors = extract_anchors(text)
                if anchors:
                    anchor_rows += 1
                    rendered = render_memory_row(row, depth="L1", max_chars=240).lower()
                    if any(anchor not in rendered for anchor in anchors):
                        l1_anchor_missing += 1
                query = _query_for(text)
                if not query:
                    continue
                try:
                    hits = memory.recall(
                        str(row.get("session_id") or ""), query, k=3,
                        current_turn=int(memory.max_turn(str(row.get("session_id") or ""))) + 1,
                    )
                except Exception:
                    continue
                target = row.get("memory_id")
                found = [hit.get("memory_id") for hit in hits]
                if found and found[0] == target:
                    top1 += 1
                if target in found:
                    top3 += 1
            sessions = list((memory._cache or {}).keys())[:3]
            noise_hits = 0
            for session_id in sessions:
                for noise in ("你好，今天天气怎么样", "帮我写一段快速排序"):
                    try:
                        noise_hits += len(memory.recall(session_id, noise, k=1,
                                                        current_turn=int(memory.max_turn(session_id)) + 1))
                    except Exception:
                        pass
            return {
                "active": len(active),
                "anchor_rows": anchor_rows,
                "recall_top1": top1,
                "recall_top3": top3,
                "l1_anchor_missing": l1_anchor_missing,
                "noise_hits": noise_hits,
                "sessions": len(session_ids(active)),
            }
        finally:
            memory.close() if hasattr(memory, "close") else None


def session_ids(rows):
    return {str(row.get("session_id") or "") for row in rows}


def _synthetic_probes() -> dict:
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        memory = _memory(root / "synthetic.jsonl", root)
        try:
            long_text = "这是一段很长的记录。" * 40 + " 安全入口 https://example.test/plugin"
            memory.add(
                "s", 1, long_text, "deliberate",
                anchors=["https://example.test/plugin"],
                safety_guard=True,
            )
            rows = memory.recall_activated(
                "s", "https://example.test/plugin", current_turn=2, k=1,
                activation_cfg={"enabled": True}, rng=random.Random(1),
            )
            l1 = render_memory_row(
                memory._cache["s"][0], depth="L1", max_chars=40,
            )
            return {
                "anchor_recall": bool(rows and rows[0].get("anchor_hits", 0) > 0),
                "safety_forced": bool(rows and rows[0].get("safety_guard")),
                "l1_anchor_kept": "https://example.test/plugin" in l1,
            }
        finally:
            memory.close() if hasattr(memory, "close") else None


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--memory", default=str(ROOT / "out" / "personality_memory.jsonl"))
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    report = {
        "suite": "chubbyfish_memory_probe",
        "production": _production_probes(Path(args.memory)),
        "synthetic": _synthetic_probes(),
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    prod = report["production"]
    passed = (
        prod["l1_anchor_missing"] == 0
        and report["synthetic"]["anchor_recall"]
        and report["synthetic"]["safety_forced"]
        and report["synthetic"]["l1_anchor_kept"]
    )
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
