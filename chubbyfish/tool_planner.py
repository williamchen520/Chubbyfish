"""Small-model tool planner with strict schema and deterministic fallback.

The planner never reads code.  It only chooses from a fixed tool list.  Invalid
JSON, unknown tools, extra arguments or out-of-range values fall back to a
deterministic plan.

Search tools are declared here; fetching/execution is a separate layer.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any, Callable, Dict, Iterable, List, Optional

TOOL_SPECS: Dict[str, Dict[str, Any]] = {
    "github_search": {
        "required": ("query",),
        "optional": ("language", "max_results"),
        "max_results": 50,
    },
    "zenodo_search": {
        "required": ("query",),
        "optional": ("max_results",),
        "max_results": 50,
    },
    "download_artifact": {
        "required": ("url",),
        "optional": ("max_mb",),
        "max_results": None,
    },
    "parse_python": {
        "required": ("path",),
        "optional": (),
        "max_results": None,
    },
    "parse_r": {
        "required": ("path",),
        "optional": (),
        "max_results": None,
    },
    "parse_shell": {
        "required": ("path",),
        "optional": (),
        "max_results": None,
    },
    "ingest_record": {
        "required": ("source", "identifier", "commit_sha"),
        "optional": ("url",),
        "max_results": None,
    },
}


def fallback_calls(topic: str, language: str = "") -> List[Dict[str, Any]]:
    topic = " ".join(str(topic or "").split()).strip()
    calls = [
        {"tool": "github_search", "args": {"query": topic, "max_results": 20}},
        {"tool": "zenodo_search", "args": {"query": topic, "max_results": 20}},
    ]
    if language in {"python", "r", "shell"}:
        calls[0]["args"]["language"] = language
    return calls if topic else []


def _validate_args(tool: str, args: Any) -> Dict[str, Any]:
    spec = TOOL_SPECS[tool]
    if not isinstance(args, dict):
        raise ValueError("args must be an object")
    allowed = set(spec["required"]) | set(spec["optional"])
    if set(args) - allowed:
        raise ValueError(f"unexpected arguments for {tool}")
    for key in spec["required"]:
        if key not in args or not str(args[key]).strip():
            raise ValueError(f"missing argument: {key}")
    out = dict(args)
    if "max_results" in out:
        if spec["max_results"] is None:
            raise ValueError(f"{tool} does not accept max_results")
        out["max_results"] = max(1, min(int(spec["max_results"]), int(out["max_results"])))
    if "max_mb" in out:
        out["max_mb"] = max(1, min(500, int(out["max_mb"])))
    if "language" in out and str(out["language"]).lower() not in {"python", "r", "shell"}:
        raise ValueError("language must be python, r or shell")
    return out


def validate_plan(payload: Any) -> List[Dict[str, Any]]:
    if not isinstance(payload, dict):
        raise ValueError("plan must be an object")
    calls = payload.get("calls")
    if not isinstance(calls, list) or not calls:
        raise ValueError("calls must be a non-empty list")
    if len(calls) > 6:
        raise ValueError("too many tool calls")
    out = []
    for call in calls:
        if not isinstance(call, dict):
            raise ValueError("call must be an object")
        tool = str(call.get("tool") or "")
        if tool not in TOOL_SPECS:
            raise ValueError(f"unknown tool: {tool}")
        out.append({"tool": tool, "args": _validate_args(tool, call.get("args") or {})})
    return out


def parse_plan_text(text: str) -> List[Dict[str, Any]]:
    value = str(text or "").strip()
    if not value:
        raise ValueError("empty planner output")
    if "```" in value:
        value = value.replace("```json", "").replace("```", "").strip()
    return validate_plan(json.loads(value))


def plan(topic: str, planner: Optional[Callable[[str], str]] = None,
         language: str = "") -> Dict[str, Any]:
    """Use the model when valid; otherwise deterministic fallback."""
    if planner is not None:
        try:
            calls = parse_plan_text(planner(topic))
            return {"source": "model", "calls": calls, "fallback": False}
        except Exception as exc:
            return {
                "source": "fallback",
                "calls": fallback_calls(topic, language),
                "fallback": True,
                "error": str(exc)[:200],
            }
    return {"source": "fallback", "calls": fallback_calls(topic, language), "fallback": False}


class OllamaPlanner:
    """Small OpenAI-compatible local model used only for tool selection."""

    def __init__(self, base_url: str = "http://127.0.0.1:11434/v1",
                 model: str = "qwen2.5:7b-instruct", timeout_s: float = 60.0,
                 api_key: str = "ollama") -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_s = max(5.0, float(timeout_s))
        self.api_key = api_key

    def __call__(self, topic: str) -> str:
        system = (
            "You are a tool planner. Return ONLY JSON: "
            '{"calls":[{"tool":"...","args":{...}}]}. '
            "Allowed tools: github_search, zenodo_search, download_artifact, "
            "parse_python, parse_r, parse_shell, ingest_record. "
            "Never read code, never audit, never invent tools. "
            "For discovery use github_search and zenodo_search only."
        )
        payload = json.dumps({
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": str(topic)[:500]},
            ],
            "temperature": 0.0,
            "max_tokens": 220,
        }).encode("utf-8")
        request = urllib.request.Request(
            self.base_url + "/chat/completions",
            data=payload,
            headers={"content-type": "application/json", "authorization": "Bearer " + self.api_key},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=self.timeout_s) as response:
            data = json.loads(response.read().decode("utf-8"))
        return str(data["choices"][0]["message"]["content"])
