"""Explicit bridge: drain observations from the plugin host, then decide in core.

This command is intentionally manual.  It does not poll, schedule, or run a
background loop.  The operator supplies the user turn text and confirms consent.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional

DEFAULT_HOST = "http://127.0.0.1:8767"
DEFAULT_CORE = "http://127.0.0.1:8765"


def _request(url: str, method: str = "GET", body: Optional[Dict[str, Any]] = None,
             token: str = "", timeout: float = 30.0) -> Dict[str, Any]:
    data = None if body is None else json.dumps(body).encode("utf-8")
    headers = {"content-type": "application/json"}
    if token:
        headers["authorization"] = "Bearer " + token
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:300]
        raise RuntimeError(f"HTTP {exc.code}: {detail}") from exc
    return json.loads(raw) if raw else {}


def _read_token(path: Optional[str], env: str) -> str:
    if path:
        try:
            return Path(path).expanduser().read_text(encoding="utf-8").strip()
        except OSError:
            return ""
    if os.environ.get(env):
        return os.environ[env]
    fallback = Path.home() / ".dsh" / "chubbyfish" / "sidecar.token"
    try:
        return fallback.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def drain(host: str, session_id: str, token: str, *, peek: bool = False) -> List[Dict[str, Any]]:
    if peek:
        payload = _request(
            host.rstrip("/") + "/v1/observations?session_id=" + urllib.parse.quote(session_id),
            token=token,
        )
    else:
        payload = _request(
            host.rstrip("/") + "/v1/observations",
            method="POST",
            body={"session_id": session_id, "action": "drain"},
            token=token,
        )
    return list(payload.get("observations") or [])


def decide(core: str, token: str, session_id: str, personality: str,
           text: str, observations: List[Dict[str, Any]]) -> Dict[str, Any]:
    return _request(
        core.rstrip("/") + "/v1/decide",
        method="POST",
        body={
            "session_id": session_id,
            "personality": personality,
            "text": text,
            "observations": observations,
        },
        token=token,
    )


def run(args: argparse.Namespace) -> Dict[str, Any]:
    if not args.consent:
        raise PermissionError("explicit --consent is required for the bridge")
    if args.dry_run:
        return {
            "ok": True,
            "dry_run": True,
            "host": args.host,
            "core": args.core,
            "session_id": args.session_id,
            "text": args.text,
            "peek": bool(args.peek),
        }
    host_token = _read_token(args.host_token_file, "CHUBBYFISH_PLUGIN_TOKEN")
    core_token = _read_token(args.core_token_file, "CHUBBYFISH_TOKEN")
    observations = drain(args.host, args.session_id, host_token, peek=args.peek)
    result = decide(args.core, core_token, args.session_id, args.personality,
                    args.text, observations)
    return {
        "ok": True,
        "drained": len(observations),
        "sources": sorted({row.get("source", "") for row in observations}),
        "session_id": args.session_id,
        "behavior": result.get("behavior"),
        "prompt_has_observations": "【观察】" in str(result.get("chat_directive", "")),
        "percepts": result.get("percepts", []),
        "decision": result if args.full else None,
    }


def main(argv: Optional[list] = None) -> int:
    parser = argparse.ArgumentParser(prog="observation-bridge")
    parser.add_argument("--host", default=DEFAULT_HOST)
    parser.add_argument("--core", default=DEFAULT_CORE)
    parser.add_argument("--session-id", required=True)
    parser.add_argument("--personality", default="mao")
    parser.add_argument("--text", required=True)
    parser.add_argument("--host-token-file", default="")
    parser.add_argument("--core-token-file", default="")
    parser.add_argument("--peek", action="store_true", help="read without removing")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--full", action="store_true")
    parser.add_argument("--consent", action="store_true")
    parser.add_argument("--out", default="")
    args = parser.parse_args(argv)
    try:
        result = run(args)
    except PermissionError as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"bridge failed: {exc}", file=sys.stderr)
        return 1
    if args.out:
        Path(args.out).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
