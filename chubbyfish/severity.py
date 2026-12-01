"""Bootstrap lexical severity grader for hostile text (patch P5).

``EmotionEvent.intensity`` has always existed, but callers mostly left it at
1.0, so "你真笨" and sustained abuse landed with identical force.  This module
provides the *cheapest possible* honest fix while the learned text -> severity
model (the third-tier plan: LLM-annotated bootstrap corpus) is being built:

* strong abuse markers  -> ~0.7-1.0
* mild negative markers -> ~0.3-0.6
* hedged delivery ("开玩笑", "lol", ...) caps severity at 0.3 -- ambiguous
  offences should feed the P4 evidence pool slowly instead of spiking affect.

It is deliberately a *lexical* scorer: auditable, dependency-free, and easy to
replace.  Do not treat its output as ground truth; treat it as a prior.
"""

from __future__ import annotations

import re

STRONG_MARKERS = (
    "去死", "滚蛋", "滚", "废物", "垃圾", "白痴", "蠢货", "智障", "闭嘴",
    "变态", "贱", "滚开", "有病",
    "fuck", "idiot", "stupid", "trash", "garbage", "useless", "moron",
    "shut up", "kill yourself",
)

MODERATE_MARKERS = (
    "讨厌", "烦人", "真烦", "笨", "傻", "无聊", "差劲", "不行", "没用的",
    "自私", "幼稚",
    "annoying", "boring", "bad", "hate you", "suck", "dumb", "fool",
)

# Keep the bare characters out: "滚轮" and "傻瓜" are common benign words.
STRONG_MARKERS = tuple(w for w in STRONG_MARKERS if w != "\u6eda")
MODERATE_MARKERS = tuple(w for w in MODERATE_MARKERS if w != "\u50bb")

HEDGE_MARKERS = (
    "开玩笑", "逗你", "哈哈", "嘻嘻", "笑了", "233", "hhh",
    "joke", "jk", "lol", "lmao", "kidding", "haha",
)


_NEGATED_HOSTILITY = re.compile(
    r"(?:\u4e0d|\u6ca1|\u522b|\u4e0d\u662f|\u5e76\u4e0d|\u624d\u4e0d|\u54ea\u6709).{0,6}"
    r"(?:\u7b28|\u50bb|\u574f|\u70e6|\u8ba8\u538c|\u5e9f\u7269|\u6eda|\u6b7b|\u8d31)"
)
_NOT_HOSTILE = ("not bad", "no problem", "ä¸æ˜¯å", "ä¸ç®—å")


def _count_marker(text: str, marker: str) -> int:
    if all(ord(ch) < 128 for ch in marker):
        return len(re.findall(r"\b" + re.escape(marker) + r"\b", text))
    return 1 if marker in text else 0


def estimate_severity(text: str) -> float:
    """Perceived severity of hostile content in [0, 1]; 0.0 if none found."""
    lowered = (text or "").lower()
    if not lowered:
        return 0.0

    if any(phrase in lowered for phrase in _NOT_HOSTILE) or _NEGATED_HOSTILITY.search(lowered):
        return 0.0

    strong = sum(_count_marker(lowered, w) for w in STRONG_MARKERS)
    moderate = sum(_count_marker(lowered, w) for w in MODERATE_MARKERS)
    hedged = any(h in lowered for h in HEDGE_MARKERS)

    if strong:
        severity = min(1.0, 0.7 + 0.15 * (strong - 1) + 0.1 * moderate)
    elif moderate:
        severity = min(0.6, 0.3 + 0.1 * (moderate - 1))
    else:
        return 0.0

    if hedged:
        # Ambiguous delivery: keep it in "probe first" territory (P4).
        severity = min(severity, 0.3)
    return round(severity, 2)
