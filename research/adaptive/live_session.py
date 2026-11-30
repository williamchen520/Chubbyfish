"""Drive a live sidecar session with feedback, to prove the log pipeline."""

from __future__ import annotations

import json
import urllib.request

BASE = "http://127.0.0.1:8766"
SESSION = "live-adaptive-demo"


def decide(turn: int, feedback: dict) -> dict:
    body = json.dumps({
        "session_id": SESSION,
        "personality": "chubby_adaptive",
        "scenario": "user_hostility",
        "feedback": feedback,
    }).encode()
    request = urllib.request.Request(
        f"{BASE}/v1/decide", data=body,
        headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(request, timeout=10) as response:
        return json.loads(response.read())


def main() -> int:
    modes = []
    for i in range(30):
        feedback = {"explicit": -1.0, "text": -1.0} if i < 20 else {"explicit": 1.0, "text": 1.0}
        result = decide(i, feedback)
        modes.append(result["mode"])
        if i in (0, 5, 10, 15, 19, 20, 25, 29):
            print(i, result["mode"], round(result["states"]["safety"], 3), result["behavior"])
    print("mode sequence:", modes)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
