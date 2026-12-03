#!/usr/bin/env python3
"""Read-only E-01 memory inventory probe.

Inspects a PersonalityMemory JSONL file without modifying it. It reports:

* active / deleted / superseded row counts
* sessions
* missing or duplicate memory_id
* duplicate plaintext content
* encrypted-field coverage
* consolidation lineage gaps (source_turns -> source row)

Usage:
    python experiments/memory_audit_probe.py --memory out/personality_memory.jsonl
    python experiments/memory_audit_probe.py --memory ... --json

The probe never writes to the memory file. It only reads and prints a report.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from chubbyfish.memory import PersonalityMemory  # noqa: E402
from chubbyfish.crypto import PREFIX as ENC_PREFIX  # noqa: E402


def _sha(text: str) -> str:
    return hashlib.sha256(str(text or "").encode("utf-8")).hexdigest()


def _raw_rows(path: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    if not path.exists():
        return rows
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return rows


def probe(path: Path) -> Dict[str, Any]:
    raw = _raw_rows(path)
    memory = PersonalityMemory(path)
    memory._ensure_loaded()
    decoded = [row for rows in memory._cache.values() for row in rows]

    active = [r for r in decoded if str(r.get("status", "active")) == "active"]
    by_session = Counter(str(r.get("session_id", "")) for r in decoded)
    active_sessions = Counter(str(r.get("session_id", "")) for r in active)

    ids = Counter(str(r.get("memory_id", "")) for r in active)
    missing_ids = sum(1 for r in active if not r.get("memory_id"))
    duplicate_ids = sum(1 for value, count in ids.items() if value and count > 1)

    text_hashes = Counter(_sha(str(r.get("text", ""))) for r in active if r.get("text"))
    duplicate_text_rows = sum(count for count in text_hashes.values() if count > 1)
    duplicate_text_groups = sum(1 for count in text_hashes.values() if count > 1)

    nonempty_raw = [r for r in raw if isinstance(r.get("text"), str) and r.get("text").strip()]
    encrypted = sum(1 for r in nonempty_raw if str(r["text"]).startswith(ENC_PREFIX))
    raw_plaintext = len(nonempty_raw) - encrypted

    rows_by_session_turn: Dict[str, Dict[int, Dict[str, Any]]] = defaultdict(dict)
    for row in decoded:
        sid = str(row.get("session_id", ""))
        try:
            turn = int(row.get("turn", -1))
        except (TypeError, ValueError):
            continue
        rows_by_session_turn[sid][turn] = row

    consolidated = [r for r in active if r.get("kind") == "consolidated" or r.get("source_turns")]
    lineage_missing = 0
    lineage_inactive = 0
    lineage_present = 0
    for row in consolidated:
        sid = str(row.get("session_id", ""))
        sources = row.get("source_turns") or []
        if not sources:
            lineage_missing += 1
            continue
        for source_turn in sources:
            try:
                source = rows_by_session_turn.get(sid, {}).get(int(source_turn))
            except (TypeError, ValueError):
                source = None
            if source is None:
                lineage_missing += 1
            elif str(source.get("status", "active")) != "active":
                lineage_inactive += 1
            else:
                lineage_present += 1

    return {
        "path": str(path),
        "raw_lines": len(raw),
        "decoded_rows": len(decoded),
        "active_rows": len(active),
        "deleted_or_superseded_rows": len(decoded) - len(active),
        "sessions": len(by_session),
        "active_sessions": len(active_sessions),
        "missing_memory_id": missing_ids,
        "duplicate_memory_id_values": duplicate_ids,
        "duplicate_plaintext_rows": duplicate_text_rows,
        "duplicate_plaintext_groups": duplicate_text_groups,
        "encrypted_text_rows": encrypted,
        "plaintext_text_rows": raw_plaintext,
        "consolidated_rows": len(consolidated),
        "lineage_present": lineage_present,
        "lineage_missing": lineage_missing,
        "lineage_inactive": lineage_inactive,
        "top_sessions": active_sessions.most_common(8),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Read-only memory inventory (E-01)")
    parser.add_argument("--memory", default="out/personality_memory.jsonl")
    parser.add_argument("--json", action="store_true", help="print one JSON object")
    args = parser.parse_args(argv)
    result = probe(Path(args.memory))
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print("Memory audit probe (read-only)")
        print(f"path: {result['path']}")
        print(f"rows: {result['decoded_rows']} total / {result['active_rows']} active "
              f"/ {result['deleted_or_superseded_rows']} inactive")
        print(f"sessions: {result['sessions']} total / {result['active_sessions']} active")
        print(f"missing memory_id: {result['missing_memory_id']}")
        print(f"duplicate memory_id values: {result['duplicate_memory_id_values']}")
        print(f"duplicate plaintext: {result['duplicate_plaintext_rows']} rows "
              f"in {result['duplicate_plaintext_groups']} groups")
        print(f"encrypted text: {result['encrypted_text_rows']} / "
              f"plaintext text: {result['plaintext_text_rows']}")
        print(f"consolidated rows: {result['consolidated_rows']} "
              f"(lineage present={result['lineage_present']}, "
              f"missing={result['lineage_missing']}, inactive={result['lineage_inactive']})")
        print("top active sessions:")
        for session, count in result["top_sessions"]:
            print(f"  {session or '<none>'}: {count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
