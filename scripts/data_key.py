"""Inspect or initialize the at-rest data key.

    python scripts/data_key.py --init
    python scripts/data_key.py --path
    python scripts/data_key.py --fingerprint

The key is never printed. Back it up separately: losing it makes encrypted
audit/memory fields unrecoverable.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from chubbyfish import crypto


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--init", action="store_true", help="create the key if absent")
    ap.add_argument("--path", action="store_true", help="print the key path")
    ap.add_argument("--fingerprint", action="store_true", help="print a non-secret fingerprint")
    args = ap.parse_args()

    if args.init:
        key = crypto.load_key(create=True)
    else:
        key = crypto.load_key(create=False)
    path = crypto._key_path()
    result = {
        "path": str(path),
        "exists": path.exists(),
        "enabled": key is not None,
        "fingerprint": hashlib.sha256(key).hexdigest()[:16] if key else None,
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if key is not None or not args.init else 1


if __name__ == "__main__":
    raise SystemExit(main())
