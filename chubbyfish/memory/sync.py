"""Local outbox for cross-store memory sync.

Chubbyfish never calls Mao directly. Delete/correct events are appended here;
the host-side sync script forwards them with at-least-once semantics.
"""

from __future__ import annotations

import json
import os
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict

_LOCK = threading.Lock()


def append(path: str | Path, event: Dict) -> Dict:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    record = {
        **event,
        "event_id": event.get("event_id") or uuid.uuid4().hex,
        "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    with _LOCK:
        with target.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
        try:
            os.chmod(target, 0o600)
        except OSError:
            pass
    return record
