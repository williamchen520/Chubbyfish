"""LLM realisation adapters.

The policy layer decides the posture; an LLM only turns it into text.  Three
layers decide which client is used, in this order:

1. environment variables (``CHUBBYFISH_LLM_*``);
2. ``configs/llm.local.json`` (gitignored; copy from ``configs/llm.example.json``);
3. :class:`EchoClient`, an offline stand-in used by tests and demos.

Check the current resolution without spending a token::

    python -m integrations.llm --check
"""

from __future__ import annotations

import argparse
import json
import os
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Protocol

from chubbyfish.config import Config
from chubbyfish.engine import PersonalityEngine
from chubbyfish.prompting import build_messages, render_directive
from chubbyfish.types import EmotionEvent, StepOutput

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parent.parent / "configs" / "llm.local.json"
PLACEHOLDER_KEYS = {"", "sk-REPLACE_ME", "REPLACE_ME"}


class LLMClient(Protocol):
    def complete(self, messages: List[Dict[str, str]], temperature: float = 0.7) -> str: ...


class EchoClient:
    """Deterministic offline client: proves the pipeline, not the prose."""

    name = "echo"

    def complete(self, messages: List[Dict[str, str]], temperature: float = 0.7) -> str:
        directive = ""
        for message in messages:
            content = message.get("content", "")
            if "【行为姿态】" in content:
                directive = content
                break
        label = "未指定"
        if "【行为姿态】" in directive:
            label = directive.split("【行为姿态】", 1)[1].splitlines()[0].strip()
        return f"（离线替身，未调用模型）我会按「{label}」回应；接入真实模型后这里就是自然语言。"


class OpenAICompatClient:
    """Minimal OpenAI-compatible chat client (no SDK dependency)."""

    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        timeout: float = 60.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout = timeout
        self.name = f"openai-compatible:{model}"

    def complete(self, messages: List[Dict[str, str]], temperature: float = 0.7) -> str:
        body = json.dumps({
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
        }).encode("utf-8")
        request = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=body,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:500]
            raise RuntimeError(f"LLM HTTP {exc.code}: {detail}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"LLM unreachable: {exc.reason}") from exc
        return payload["choices"][0]["message"]["content"]


def load_config_file(path: str | Path | None = None) -> tuple[Dict[str, Any], Path]:
    candidate = Path(path or os.environ.get("CHUBBYFISH_LLM_CONFIG") or DEFAULT_CONFIG_PATH)
    if not candidate.exists():
        return {}, candidate
    try:
        data = json.loads(candidate.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"invalid JSON in {candidate}: {exc}") from exc
    if not isinstance(data, dict):
        raise RuntimeError(f"{candidate}: top-level JSON must be an object")
    return data, candidate


def resolve(path: str | Path | None = None) -> Dict[str, Any]:
    cfg, file = load_config_file(path)
    base = (os.environ.get("CHUBBYFISH_LLM_BASE_URL") or cfg.get("base_url") or "").strip()
    key = (os.environ.get("CHUBBYFISH_LLM_API_KEY") or cfg.get("api_key") or "").strip()
    model = (os.environ.get("CHUBBYFISH_LLM_MODEL") or cfg.get("model") or "").strip()
    timeout = float(cfg.get("timeout_s") or 60)
    has_key = key not in PLACEHOLDER_KEYS and not key.startswith("sk-REPLACE")
    return {
        "base_url": base,
        "api_key": key,
        "model": model,
        "timeout": timeout,
        "file": file,
        "has_key": has_key,
        "ready": bool(base and model and has_key),
        "source": "env" if os.environ.get("CHUBBYFISH_LLM_BASE_URL") else ("file" if file.exists() else "none"),
    }


def llm_status(path: str | Path | None = None) -> Dict[str, Any]:
    state = resolve(path)
    return {
        "config_file": str(state["file"]),
        "config_exists": state["file"].exists(),
        "source": state["source"],
        "base_url": state["base_url"],
        "model": state["model"],
        "has_key": state["has_key"],
        "ready": state["ready"],
    }


def client_from_env(path: str | Path | None = None) -> LLMClient:
    """OpenAI-compatible client when fully configured, echo otherwise."""
    state = resolve(path)
    if state["ready"]:
        return OpenAICompatClient(state["base_url"], state["api_key"], state["model"], state["timeout"])
    return EchoClient()


def respond(
    engine: PersonalityEngine,
    client: LLMClient,
    text: str,
    events: tuple = (),
    tool_available: bool = True,
    tool_result: bool = False,
    context_summary: str = "",
) -> Dict[str, Any]:
    """One full turn: decide posture -> render contract -> realise text."""
    out: StepOutput = engine.step_message(
        text,
        events=[e if isinstance(e, EmotionEvent) else EmotionEvent(*e) for e in events],
        tool_available=tool_available,
        tool_result=tool_result,
        context_summary=context_summary,
    )
    directive = render_directive(out, engine.cfg, context_summary or text[:120])
    messages = build_messages(out, engine.cfg, text, context_summary)
    reply = client.complete(messages)
    return {"out": out, "directive": directive, "messages": messages, "reply": reply}


def top_probs(out: StepOutput, n: int = 3) -> List[tuple]:
    return sorted(out.probs.items(), key=lambda kv: -kv[1])[:n]


def main(argv: List[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Inspect the LLM route and optionally ping it")
    ap.add_argument("--config", default=None, help="path to llm.local.json")
    ap.add_argument("--check", action="store_true", help="send one tiny completion")
    args = ap.parse_args(argv)

    status = llm_status(args.config)
    print(json.dumps(status, ensure_ascii=False, indent=2))
    if not status["ready"]:
        print(f"\n未配置完成：请把 api_key 填进 {status['config_file']}（base_url 默认 https://api.deepseek.com/v1）")
        return 2
    if not args.check:
        return 0

    client = client_from_env(args.config)
    reply = client.complete([{"role": "user", "content": "Reply with exactly one word: pong"}], temperature=0)
    print(f"client={client.name}\nreply={reply.strip()[:200]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
