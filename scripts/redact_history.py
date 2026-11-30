"""One-off redaction pass for existing audit/memory files.

    python scripts/redact_history.py --dry-run
    python scripts/redact_history.py --apply

New writes are redacted at the source; this script only cleans files produced
before that change. It keeps a timestamped backup before replacing anything.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from chubbyfish.audit import AuditLogger
from chubbyfish.redact import redact_text

AUDIT_FIELDS = ("context_summary", "text", "content")


def _redact_rows(path: Path, fields: tuple[str, ...], apply: bool, backup_dir: Path) -> dict:
    if not path.exists():
        return {"path": str(path), "total": 0, "changed": 0, "skipped": True}
    total = 0
    changed = 0
    output = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        total += 1
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            output.append(line)
            continue
        touched = False
        for field in fields:
            value = row.get(field)
            if isinstance(value, str):
                masked = redact_text(value)
                if masked != value:
                    row[field] = masked
                    touched = True
        if touched:
            changed += 1
            output.append(json.dumps(row, ensure_ascii=False))
        else:
            output.append(line)
    if changed and apply:
        backup_dir.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        shutil.copy2(path, backup_dir / f"{path.name}.{stamp}.bak")
        temporary = path.with_name(path.name + ".redacting")
        temporary.write_text("\n".join(output) + ("\n" if output else ""), encoding="utf-8")
        temporary.replace(path)
    return {"path": str(path), "total": total, "changed": changed, "skipped": False}


def main() -> int:
    parser = argparse.ArgumentParser(description="redact existing audit/memory JSONL files")
    parser.add_argument("--audit", default=str(ROOT / "out" / "plugin_audit.jsonl"))
    parser.add_argument("--memory", default=str(ROOT / "out" / "personality_memory.jsonl"))
    parser.add_argument("--backup-dir", default=str(ROOT / "out" / "redact-backups"))
    parser.add_argument("--apply", action="store_true", help="write changes (default: dry-run)")
    args = parser.parse_args()

    audit = Path(args.audit)
    memory = Path(args.memory)
    backup = Path(args.backup_dir)
    paths = [audit] + [Path(f"{audit}.{i}") for i in range(1, AuditLogger.KEEP_GENERATIONS + 1)]
    results = [_redact_rows(path, AUDIT_FIELDS, args.apply, backup) for path in paths]
    results.append(_redact_rows(memory, ("text",), args.apply, backup))

    for result in results:
        if result["skipped"]:
            continue
        print(f"{result['path']}: {result['changed']}/{result['total']} rows redacted")
    print("dry-run" if not args.apply else f"applied (backups: {backup})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
