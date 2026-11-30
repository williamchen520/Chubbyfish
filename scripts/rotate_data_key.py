"""Rotate the at-rest data key and re-encrypt audit/memory files.

Stop the sidecar first. This is a two-phase migration with backups:

    python scripts/rotate_data_key.py --dry-run
    python scripts/rotate_data_key.py --apply

Audit hash chains are rebuilt because ciphertext changes; the old chain is
preserved only in the backup. Memory rows are re-encrypted in place.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from chubbyfish import crypto
from chubbyfish.audit import ZERO_HASH, _digest

AUDIT_FIELDS = ("context_summary",)
MEMORY_FIELDS = ("text",)


def _reencrypt_rows(path: Path, old_key: bytes, new_key: bytes, fields, chain: bool) -> int:
    rows = []
    previous = ZERO_HASH
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        for field in fields:
            value = row.get(field)
            if isinstance(value, str):
                row[field] = crypto.encrypt_text_with(crypto.decrypt_text_with(value, old_key), new_key)
        if chain:
            row.pop("hash", None)
            row["prev_hash"] = previous
            row["hash"] = _digest(row)
            previous = row["hash"]
        rows.append(row)
    temporary = path.with_name(path.name + ".rotating")
    temporary.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + ("\n" if rows else ""), encoding="utf-8")
    os.replace(temporary, path)
    return len(rows)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--audit", default="out/plugin_audit.jsonl")
    ap.add_argument("--memory", default="out/personality_memory.jsonl")
    ap.add_argument("--backup-dir", default="out/key-rotation-backups")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()
    if not args.apply:
        args.dry_run = True

    old_key = crypto.load_key(create=False)
    if old_key is None:
        print("no data key / encryption disabled")
        return 1
    if os.environ.get("CHUBBYFISH_DATA_KEY"):
        print("CHUBBYFISH_DATA_KEY is set; unset it and use the key file, or update the env key manually")
        return 1
    if crypto.Fernet is None:
        print("cryptography is not installed")
        return 1
    new_key = crypto.Fernet.generate_key()

    audit = Path(args.audit)
    memory = Path(args.memory)
    paths = [Path(f"{audit}.{i}") for i in range(3, 0, -1)] + [audit]
    memory_paths = [memory]

    if args.dry_run:
        total = 0
        for path in paths + memory_paths:
            if path.exists():
                total += len(path.read_text(encoding="utf-8").splitlines())
        print(json.dumps({"dry_run": True, "rows": total, "key_path": str(crypto._key_path())}, ensure_ascii=False, indent=2))
        return 0

    stamp = time.strftime("%Y%m%d-%H%M%S")
    backup = Path(args.backup_dir) / stamp
    backup.mkdir(parents=True, exist_ok=True)

    for path in paths + memory_paths:
        if path.exists():
            shutil.copy2(path, backup / path.name)
    key_path = crypto._key_path()
    if key_path.exists():
        shutil.copy2(key_path, backup / "data.key.old")
        try:
            os.chmod(backup / "data.key.old", 0o600)
        except OSError:
            pass

    counts = {}
    for path in paths:
        if path.exists():
            counts[path.name] = _reencrypt_rows(path, old_key, new_key, AUDIT_FIELDS, chain=True)
    for path in memory_paths:
        if path.exists():
            counts[path.name] = _reencrypt_rows(path, old_key, new_key, MEMORY_FIELDS, chain=False)

    crypto.save_key(new_key, key_path)
    print(json.dumps({
        "rotated": True,
        "key_path": str(key_path),
        "backup": str(backup),
        "rows": counts,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
