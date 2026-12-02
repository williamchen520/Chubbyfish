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
from pathlib import Path
from typing import Any, Dict, Optional

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from chubbyfish.plugin_process import PluginProcessManager  # noqa: E402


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
            state = _snapshot(manager)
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
    args = parser.parse_args(argv)
    return run(args)


if __name__ == "__main__":
    raise SystemExit(main())
