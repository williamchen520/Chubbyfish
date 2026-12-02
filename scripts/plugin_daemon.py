"""Small plugin supervisor daemon.

It is deliberately outside the core runtime.  It keeps external plugin
processes alive, checks their health, and writes a status file.

    python scripts/plugin_daemon.py --config contracts/plugin_processes.json

The daemon owns the Windows Job Objects, so it must stay running for
kill-on-close containment to remain active.
"""

from __future__ import annotations

import argparse
import json
import os
import signal
import sys
import time
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Optional

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from chubbyfish.plugin_process import PluginProcessManager  # noqa: E402


@dataclass
class RestartPolicy:
    max_restarts: int = 5
    base_seconds: float = 1.0
    max_seconds: float = 60.0
    attempts: Dict[str, int] = field(default_factory=lambda: defaultdict(int))
    next_at: Dict[str, float] = field(default_factory=lambda: defaultdict(float))

    def can_restart(self, plugin_id: str, now: Optional[float] = None) -> bool:
        if self.max_restarts <= 0 or self.attempts[plugin_id] >= self.max_restarts:
            return False
        return (time.time() if now is None else now) >= self.next_at[plugin_id]

    def record_attempt(self, plugin_id: str, now: Optional[float] = None) -> float:
        self.attempts[plugin_id] += 1
        delay = min(self.max_seconds,
                    self.base_seconds * (2 ** max(0, self.attempts[plugin_id] - 1)))
        self.next_at[plugin_id] = (time.time() if now is None else now) + delay
        return delay

    def record_success(self, plugin_id: str) -> None:
        self.attempts[plugin_id] = 0
        self.next_at[plugin_id] = 0.0


def _write_state(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def _snapshot(manager: PluginProcessManager) -> Dict[str, Any]:
    health = {}
    for row in manager.status()["plugins"]:
        pid = row["plugin_id"]
        health[pid] = manager.health(pid)
    return {
        "at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "processes": manager.status(),
        "health": health,
    }


def run(args: argparse.Namespace) -> int:
    manager = PluginProcessManager.from_file(args.config)
    policy = RestartPolicy(args.restart_max, args.backoff_base, args.backoff_max)
    if not manager.specs:
        print("no plugins configured", file=sys.stderr)
        return 2
    stopping = False

    def stop(signum=None, frame=None):
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGINT, stop)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, stop)

    started = []
    try:
        for plugin_id in sorted(manager.specs):
            result = manager.start(plugin_id)
            started.append(result)
            print(json.dumps(result, ensure_ascii=False))
        if args.once:
            state = _snapshot(manager)
            _write_state(Path(args.state), state)
            print(json.dumps(state, ensure_ascii=False, indent=2))
            return 0
        while not stopping:
            status = manager.status()["plugins"]
            for row in status:
                pid = row["plugin_id"]
                if row["state"] == "running":
                    health = manager.health(pid)
                    if health.get("ok"):
                        policy.record_success(pid)
                    continue
                if policy.can_restart(pid):
                    result = manager.start(pid)
                    delay = policy.record_attempt(pid)
                    print(json.dumps({"restart": pid, "result": result,
                                      "attempt": policy.attempts[pid],
                                      "next_delay_s": delay}, ensure_ascii=False))
            state = _snapshot(manager)
            state["restart_attempts"] = dict(policy.attempts)
            _write_state(Path(args.state), state)
            time.sleep(max(1.0, float(args.interval)))
        return 0
    finally:
        manager.stop_all()


def main(argv: Optional[list] = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default=str(ROOT / "contracts" / "plugin_processes.json"))
    parser.add_argument("--state", default=str(ROOT / "out" / "plugin_daemon.json"))
    parser.add_argument("--interval", type=float, default=10.0)
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--restart-max", type=int, default=5)
    parser.add_argument("--backoff-base", type=float, default=1.0)
    parser.add_argument("--backoff-max", type=float, default=60.0)
    args = parser.parse_args(argv)
    return run(args)


if __name__ == "__main__":
    raise SystemExit(main())
