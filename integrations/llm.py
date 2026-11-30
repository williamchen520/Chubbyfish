"""LLM realisation adapters.

The policy layer decides the posture; an LLM only turns it into text.  Two
clients ship here:

* :class:`OpenAICompatClient` - any `/v1/chat/completions` endpoint.
* :class:`EchoClient` - offline stand-in used by the demo and tests.

The stand-in does not reason.  It exists so the plumbing can be exercised
without an API key; swapping it for a real client changes one line.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any, Dict, List, Protocol

from chubbyfish.config import Config
from chubbyfish.engine import PersonalityEngine
from chubbyfish.prompting import build_messages, render_directive
from chubbyfish.types import EmotionEvent, StepOutput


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

    name = "openai-compatible"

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


def client_from_env() -> LLMClient:
    """OpenAI-compatible client when configured, echo otherwise."""
    base = os.environ.get("CHUBBYFISH_LLM_BASE_URL")
    key = os.environ.get("CHUBBYFISH_LLM_API_KEY", "")
    model = os.environ.get("CHUBBYFISH_LLM_MODEL", "")
    if base and model:
        return OpenAICompatClient(base, key, model)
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
