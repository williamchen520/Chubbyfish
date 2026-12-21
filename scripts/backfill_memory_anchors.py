#!/usr/bin/env python3
"""Backfill anchor hashes for legacy Chubbyfish memory rows.

Default is a dry run.  Use --apply to re-sign and write rows.  No memory text is
printed.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from chubbyfish.memory.store import PersonalityMemory


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--memory", default="out/personality_memory.jsonl")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--include-inactive", action="store_true")
    args = parser.parse_args()
    memory = PersonalityMemory(
        args.memory,
        audit_path=str(Path(args.memory).with_name("memory_audit.jsonl")),
        efficacy_path=str(Path(args.memory).with_name("memory_efficacy.jsonl")),
    )
    result = memory.backfill_anchors(
        dry_run=not args.apply,
        include_inactive=args.include_inactive,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
