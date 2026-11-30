"""Verify an audit JSONL hash chain.

    python scripts/audit_verify.py --path out/plugin_audit.jsonl
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from chubbyfish.audit import AuditLogger


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--path", default="out/plugin_audit.jsonl")
    args = ap.parse_args()
    result = AuditLogger.verify_chain(args.path)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
