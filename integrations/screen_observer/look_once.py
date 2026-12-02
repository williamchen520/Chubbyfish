"""Run one explicit 'look at the screen' turn end-to-end.

Flow:
    decide(user text)
      -> perception_request?
        -> observe foreground window once
        -> POST /v1/perception
        -> decide(user text) again

No request means no capture.  This is a development-caller helper, not part of
Mao's frozen deployment.
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from pathlib import Path
from typing import Any, Callable, Dict, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import screen_observer  # noqa: E402

DEFAULT_ENDPOINT = "http://127.0.0.1:8765"


def _token(path: Optional[str]) -> str:
    if path:
        candidate = Path(path).expanduser()
    else:
        candidate = Path.home() / ".dsh" / "chubbyfish" / "sidecar.token"
    try:
        return candidate.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def _post(endpoint: str, path: str, body: Dict[str, Any], token: str) -> Dict[str, Any]:
    request = urllib.request.Request(
        endpoint.rstrip("/") + path,
        data=json.dumps(body).encode("utf-8"),
        headers={
            "content-type": "application/json",
            **({"authorization": "Bearer " + token} if token else {}),
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def decide(endpoint: str, token: str, session_id: str, text: str,
           personality: str = "mao") -> Dict[str, Any]:
    return _post(endpoint, "/v1/decide", {
        "session_id": session_id,
        "personality": personality,
        "text": text,
    }, token)


def run_cycle(text: str, decide_fn: Callable[[str], Dict[str, Any]],
              observe_fn: Callable[[], Dict[str, Any]]) -> Dict[str, Any]:
    """Pure orchestration; injectable for tests."""
    first = decide_fn(text)
    request = first.get("perception_request")
    if not request or request.get("action") != "observe":
        return {"looked": False, "decision": first, "perception": None}
    perception = observe_fn()
    second = decide_fn(text)
    return {"looked": True, "decision": second, "perception": perception, "first": first}


def observe(args: argparse.Namespace) -> Dict[str, Any]:
    observation = screen_observer.foreground_window()
    image_path = ""
    try:
        if args.ocr_command:
            image_path = screen_observer.capture_foreground()
            observation = screen_observer.build_observation(
                observation.get("app", ""),
                observation.get("title", ""),
                screen_observer.run_ocr(image_path, args.ocr_command, args.ocr_timeout),
            )
    finally:
        if image_path:
            try:
                Path(image_path).unlink(missing_ok=True)
            except OSError:
                pass
    return observation


def main(argv: Optional[list] = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--session-id", required=True)
    parser.add_argument("--text", required=True)
    parser.add_argument("--endpoint", default=DEFAULT_ENDPOINT)
    parser.add_argument("--token-file", default=None)
    parser.add_argument("--personality", default="mao")
    parser.add_argument("--consent", action="store_true")
    parser.add_argument("--ocr-command", default="")
    parser.add_argument("--ocr-timeout", type=float, default=20.0)
    args = parser.parse_args(argv)
    if not args.consent:
        print("refused: explicit user consent is required", file=sys.stderr)
        return 2
    token = _token(args.token_file)

    def decide_fn(text: str) -> Dict[str, Any]:
        return decide(args.endpoint, token, args.session_id, text, args.personality)

    def observe_fn() -> Dict[str, Any]:
        observation = observe(args)
        result = screen_observer.post_observation(
            args.endpoint, token, args.session_id, observation
        )
        return {"observation": observation, "result": result}

    try:
        result = run_cycle(args.text, decide_fn, observe_fn)
    except Exception as exc:
        print(f"look cycle failed: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
