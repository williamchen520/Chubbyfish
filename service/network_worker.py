"""Explicit network-data worker: configured URL -> network observation -> 8767.

This is not an autonomous browser.  The operator gives one URL and one kind;
the worker fetches JSON, maps it to the network observation contract, and posts
it to the observation host.  No credentials are stored in observations.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, Optional

from chubbyfish.network_observation import KINDS, build

DEFAULT_HOST = "http://127.0.0.1:8767"


def _token(path: str = "") -> str:
    candidate = Path(path).expanduser() if path else Path.home() / ".dsh" / "chubbyfish" / "plugin.token"
    try:
        return candidate.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def _fetch(url: str, timeout: float = 10.0) -> Dict[str, Any]:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise ValueError("network worker only accepts http/https URLs")
    request = urllib.request.Request(url, headers={"accept": "application/json"})
    with urllib.request.urlopen(request, timeout=max(1.0, float(timeout))) as response:
        data = json.loads(response.read().decode("utf-8"))
    if not isinstance(data, dict):
        raise ValueError("network JSON must be an object")
    return data


def _post(host: str, session_id: str, observation: Dict[str, Any], token: str) -> Dict[str, Any]:
    body = json.dumps({"session_id": session_id, "observation": observation}).encode("utf-8")
    headers = {"content-type": "application/json"}
    if token:
        headers["authorization"] = "Bearer " + token
    request = urllib.request.Request(
        host.rstrip("/") + "/v1/observations",
        data=body, headers=headers, method="POST",
    )
    with urllib.request.urlopen(request, timeout=15) as response:
        return json.loads(response.read().decode("utf-8"))


def run(args: argparse.Namespace) -> int:
    token = args.token or _token(args.token_file)
    while True:
        try:
            payload = _fetch(args.url, args.timeout)
            observation = build(args.kind, payload, confidence=args.confidence)
            result = _post(args.host, args.session_id, observation, token)
            print(json.dumps({
                "ok": True,
                "source": observation["source"],
                "text": observation["content"]["text"],
                "queued": result.get("queued"),
            }, ensure_ascii=False), flush=True)
        except Exception as exc:
            print(f"network observation failed: {exc}", file=sys.stderr, flush=True)
            if args.once:
                return 1
        if args.once:
            return 0
        time.sleep(max(5.0, float(args.interval)))


def main(argv: Optional[list] = None) -> int:
    parser = argparse.ArgumentParser(prog="network-observation")
    parser.add_argument("--url", required=True)
    parser.add_argument("--kind", required=True, choices=KINDS)
    parser.add_argument("--host", default=DEFAULT_HOST)
    parser.add_argument("--session-id", required=True)
    parser.add_argument("--token", default="")
    parser.add_argument("--token-file", default="")
    parser.add_argument("--confidence", type=float, default=0.6)
    parser.add_argument("--timeout", type=float, default=10.0)
    parser.add_argument("--interval", type=float, default=300.0)
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args(argv)
    try:
        return run(args)
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
