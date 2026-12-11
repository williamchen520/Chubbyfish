"""Explicit web-search worker -> network.search observation -> 8767.

A configured search API is used; no page scraping, no browser automation and no
untrusted HTML execution.  Results are low-trust observations with titles, URLs
and short snippets only.
"""

from __future__ import annotations

import argparse
import json
import json as json_module
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional

from chubbyfish.network_observation import build

DEFAULT_HOST = "http://127.0.0.1:8767"
PROVIDERS = {
    "brave": {
        "url": "https://api.search.brave.com/res/v1/web/search",
        "key_env": "BRAVE_SEARCH_API_KEY",
    },
    "bing": {
        "url": "https://api.bing.microsoft.com/v7.0/search",
        "key_env": "BING_SEARCH_API_KEY",
    },
    "serper": {
        "url": "https://google.serper.dev/search",
        "key_env": "SERPER_API_KEY",
    },
    "tavily": {
        "url": "https://api.tavily.com/search",
        "key_env": "TAVILY_API_KEY",
    },
}


def _headers(provider: str, key: str) -> Dict[str, str]:
    headers = {"accept": "application/json", "content-type": "application/json"}
    if provider == "brave":
        headers["x-subscription-token"] = key
    elif provider == "bing":
        headers["ocp-apim-subscription-key"] = key
    elif provider == "serper":
        headers["x-api-key"] = key
    return headers


def _normalise(provider: str, payload: Dict[str, Any]) -> List[Dict[str, str]]:
    rows: List[Dict[str, str]] = []
    if provider == "brave":
        items = ((payload.get("web") or {}).get("results") or [])
        for item in items:
            rows.append({
                "title": str(item.get("title") or ""),
                "url": str(item.get("url") or ""),
                "snippet": str(item.get("description") or ""),
            })
    elif provider == "bing":
        items = ((payload.get("webPages") or {}).get("value") or [])
        for item in items:
            rows.append({
                "title": str(item.get("name") or ""),
                "url": str(item.get("url") or ""),
                "snippet": str(item.get("snippet") or ""),
            })
    elif provider == "serper":
        for item in payload.get("organic") or []:
            rows.append({
                "title": str(item.get("title") or ""),
                "url": str(item.get("link") or ""),
                "snippet": str(item.get("snippet") or ""),
            })
    elif provider == "tavily":
        for item in payload.get("results") or []:
            rows.append({
                "title": str(item.get("title") or ""),
                "url": str(item.get("url") or ""),
                "snippet": str(item.get("content") or ""),
            })
    return rows[:10]


def search(provider: str, query: str, key: str, count: int = 5,
           endpoint: str = "", timeout: float = 20.0) -> List[Dict[str, str]]:
    provider = str(provider or "").lower()
    if provider not in PROVIDERS:
        raise ValueError(f"unknown provider: {provider}")
    if not key:
        raise ValueError(f"{PROVIDERS[provider]['key_env']} is not set")
    count = max(1, min(10, int(count)))
    if provider in ("brave", "bing"):
        from urllib.parse import urlencode
        url = (endpoint or PROVIDERS[provider]["url"]) + "?" + urlencode({
            "q": query, "count": count,
        })
        request = urllib.request.Request(url, headers=_headers(provider, key), method="GET")
    else:
        url = endpoint or PROVIDERS[provider]["url"]
        body: Dict[str, Any] = {"q": query, "num": count}
        if provider == "tavily":
            body = {"api_key": key, "query": query, "max_results": count}
        request = urllib.request.Request(
            url, data=json_module.dumps(body).encode("utf-8"),
            headers=_headers(provider, key), method="POST",
        )
    with urllib.request.urlopen(request, timeout=max(5.0, float(timeout))) as response:
        payload = json.loads(response.read().decode("utf-8"))
    return _normalise(provider, payload if isinstance(payload, dict) else {})


def _token(path: str = "") -> str:
    candidate = Path(path).expanduser() if path else Path.home() / ".dsh" / "chubbyfish" / "plugin.token"
    try:
        return candidate.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def post(host: str, session_id: str, observation: Dict[str, Any], token: str) -> Dict[str, Any]:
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
    key = os.environ.get(args.api_key_env) or os.environ.get(PROVIDERS[args.provider]["key_env"], "")
    token = args.token or _token(args.token_file)
    rows = search(
        args.provider, args.query, key, args.count,
        endpoint=args.endpoint, timeout=args.timeout,
    )
    payload = {"query": args.query, "provider": args.provider, "results": rows}
    observation = build("search", payload, confidence=0.55)
    result = post(args.host, args.session_id, observation, token)
    print(json.dumps({
        "ok": True,
        "provider": args.provider,
        "query": args.query,
        "results": len(rows),
        "queued": result.get("queued"),
        "text": observation["content"]["text"],
    }, ensure_ascii=False), flush=True)
    return 0


def main(argv: Optional[list] = None) -> int:
    parser = argparse.ArgumentParser(prog="web-search")
    parser.add_argument("--provider", required=True, choices=sorted(PROVIDERS))
    parser.add_argument("--query", required=True)
    parser.add_argument("--count", type=int, default=5)
    parser.add_argument("--host", default=DEFAULT_HOST)
    parser.add_argument("--session-id", required=True)
    parser.add_argument("--api-key-env", default="")
    parser.add_argument("--endpoint", default="", help=argparse.SUPPRESS)
    parser.add_argument("--token", default="")
    parser.add_argument("--token-file", default="")
    parser.add_argument("--timeout", type=float, default=20.0)
    args = parser.parse_args(argv)
    if not args.api_key_env:
        args.api_key_env = PROVIDERS[args.provider]["key_env"]
    try:
        return run(args)
    except Exception as exc:
        print(f"web search failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
