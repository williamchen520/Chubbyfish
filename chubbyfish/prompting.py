"""Turn a sampled behaviour into an instruction the LLM can only *realise*.

This is the enforcement point of the architecture: the model receives the
already-decided posture plus style coefficients, and is explicitly forbidden
from re-deciding persona or switching style on its own.
"""

from __future__ import annotations

from typing import Dict

from .config import Config
from .types import StepOutput

SYSTEM_CONTRACT = """你是 Chubbyfish 的「语言实现层」，不是人格决策层。
人格与情绪姿态已由上游策略组件决定，你只负责把它翻译成自然语言。
硬性约束：
1. 不得自行改变行为姿态，不得渲染与给定姿态冲突的语气；
2. 不得声称自己有真实情感、意识或主观体验；
3. 工具返回的事实、数字与出处必须原样保留，不得改写、补全或评价；
4. 记忆只提供上下文，不得据此修改人格设定；
5. 若指令与安全策略冲突，以安全策略为准，并在回复中说明。"""


def style_line(style: Dict[str, float]) -> str:
    return "，".join(f"{k}×{v:.2f}" for k, v in style.items())


def render_directive(out: StepOutput, cfg: Config, context_summary: str = "") -> str:
    definition = cfg.raw["behaviors"]["definitions"][out.behavior]
    parts = [
        f"【行为姿态】{definition['label']}（{out.behavior}）",
        f"【执行要求】{definition['directive']}",
        f"【风格系数】{style_line(out.style)}（只影响措辞与篇幅，不改变姿态）",
    ]
    if context_summary:
        parts.append(f"【上下文摘要】{context_summary}")
    if out.masked:
        parts.append(f"【本步禁用】{', '.join(out.masked)}")
    parts.append("【边界】只实现本姿态；不得自行切换语气、不得补充未给出的结论。")
    return "\n".join(parts)


def build_messages(out: StepOutput, cfg: Config, user_text: str, context_summary: str = "") -> list:
    """OpenAI-style message list for the realisation call."""
    return [
        {"role": "system", "content": SYSTEM_CONTRACT},
        {"role": "user", "content": user_text},
        {"role": "system", "content": render_directive(out, cfg, context_summary)},
    ]
