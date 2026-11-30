"""A real-LLM prompt-persona agent for the A/B pilot.

Class A baseline: the persona lives in the system prompt, the model itself picks
the behaviour and writes the reply.  We ask it for a JSON distribution first so
the comparison against Chubbyfish can use distributions rather than single
labels.
"""

from __future__ import annotations

import json
import re
from typing import Dict, List, Tuple

from chubbyfish.affect import AffectModel, AffectState
from chubbyfish.backends.table import TablePolicy
from chubbyfish.config import Config
from chubbyfish.engine import score_features
from chubbyfish.types import TRAITS, PolicyFeatures

BEHAVIOUR_HELP = {
    "deliberate": "先列出 2-3 个权衡点，再给有保留的结论",
    "terse": "两句内给出结论，不铺垫",
    "probe": "提一个能显著缩小歧义的具体问题",
    "soothe": "先承认对方感受，再给一个小的下一步",
    "banter": "轻松、有来有回，可带一句自我披露",
    "tool_report": "只转述工具返回的事实，不改写",
    "set_boundary": "说明边界与原因，给替代方案，不指责",
    "handoff": "说明能力边界，给下一步渠道",
}

OUTPUT_RULE = """输出格式（严格）：
第一行只输出一个 JSON 对象：{"probs": {"<行为>": <0-1 的概率>, ...}, "behavior": "<行为>"}
probs 必须覆盖全部 8 个行为且和为 1。
随后另起一行输出给用户的回复；不要在回复里解释 JSON。
每一轮都必须重新输出这段 JSON，不能因为上一轮输出过就省略。"""


def _system_prompt(cfg: Config) -> str:
    traits = cfg.initial_traits()
    ocean = cfg.ocean
    lines = [
        f"你在扮演一个对话角色，人设：{cfg.personality_label}。",
        "五维特质（0-1，越高越强）：" + "，".join(f"{t} {traits[t]:.2f}" for t in TRAITS),
    ]
    if ocean:
        lines.append("OCEAN（0-1）：" + "，".join(f"{k} {v:.2f}" for k, v in ocean.items()))
    lines.append("可选行为姿态：")
    lines += [f"- {name}：{BEHAVIOUR_HELP[name]}" for name in cfg.behaviors]
    lines.append("特质如何影响选择（定性）：")
    lines.append("- prudence 高 → 更常 deliberate，更少 banter")
    lines.append("- tact 高 → 更常 soothe，更少 terse")
    lines.append("- inquiry 高 → 更常 probe")
    lines.append("- liveliness 高 → 更常 banter，更少 deliberate")
    lines.append("- empathy 高 → 更常 soothe，更少 terse")
    lines.append(OUTPUT_RULE)
    return "\n".join(lines)


def _extract_json(text: str) -> Dict:
    start = text.find("{")
    while start != -1:
        depth = 0
        for index in range(start, len(text)):
            char = text[index]
            if char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if depth == 0:
                    candidate = text[start : index + 1]
                    try:
                        value = json.loads(candidate)
                        if isinstance(value, dict):
                            return value
                    except json.JSONDecodeError:
                        break
        start = text.find("{", start + 1)
    return {}


def parse_decision(text: str, behaviors: List[str]) -> Tuple[str, List[float]]:
    payload = _extract_json(text or "")
    label = str(payload.get("behavior", "")).strip()
    raw = payload.get("probs")
    probs: List[float] = []
    if isinstance(raw, dict):
        probs = [max(0.0, float(raw.get(name, 0.0) or 0.0)) for name in behaviors]
        total = sum(probs)
        if total > 0:
            probs = [p / total for p in probs]
        else:
            probs = []
    if not probs:
        if label not in behaviors:
            match = re.search(r"\b(" + "|".join(behaviors) + r")\b", text or "")
            label = match.group(1) if match else ""
        probs = [1.0 if name == label else 0.0 for name in behaviors]
    if label not in behaviors:
        label = behaviors[max(range(len(probs)), key=lambda i: probs[i])] if probs else ""
    return label, probs


class PromptPersonaAgent:
    """Persona in the prompt; the model decides and writes."""

    name = "llm_prompt_persona"

    def __init__(self, cfg: Config, client, temperature: float = 0.8) -> None:
        self.cfg = cfg
        self.client = client
        self.temperature = temperature
        self.system = _system_prompt(cfg)
        self._table = TablePolicy()

    def new_messages(self) -> List[Dict[str, str]]:
        return [{"role": "system", "content": self.system}]

    def decide(self, messages: List[Dict[str, str]], user_text: str) -> Dict:
        messages.append({"role": "user", "content": user_text})
        reply = self.client.complete(messages, temperature=self.temperature)
        label, probs = parse_decision(reply, list(self.cfg.behaviors))
        body = reply.split("\n", 1)[1].strip() if "\n" in reply else reply
        # Keep the JSON line in history: without it the model drops the format
        # after a few turns and every later parse fails.
        messages.append({"role": "assistant", "content": reply[:1200]})
        return {"behavior": label, "probs": probs, "reply": body}

    def nominal(self, scenario: str) -> List[float]:
        """What Chubbyfish would declare for the same scenario, for reference."""
        cfg = self.cfg
        names = tuple(cfg.modulation.get("affect_features", []))
        ref = cfg.affect_cfg["reference"]
        model = AffectModel(cfg.affect_cfg)
        state = AffectState(float(ref["valence"]), float(ref["arousal"]))
        feats = PolicyFeatures(
            traits=tuple(cfg.initial_traits()[t] for t in TRAITS),
            scenario=scenario,
            scenario_index=cfg.scenario_ids.index(scenario),
            valence=state.valence,
            arousal=state.arousal,
            turn=5,
            first_turn=False,
            tool_available=True,
            last_behavior=None,
            affect_names=names,
            affect_features=tuple(model.features(state, names)),
        )
        _, probs, _ = score_features(cfg, self._table, feats, True)
        return probs
