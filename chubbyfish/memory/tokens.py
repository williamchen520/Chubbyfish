"""Tokenization, cue lists and importance tiers for personality memory."""

from __future__ import annotations

from typing import List


SYNTHETIC_MARKERS = (
    "【你脑子里的记忆】",
    "【刚才和主人聊过】",
    "【可聊的素材】",
    "【任务完成】",
    "【执行结果】",
    "【自己玩电脑】",
    "请从记忆或桌面上",
    "请从记忆或桌面",
)


def is_synthetic_prompt(text: str) -> bool:
    """Rendered prompt blocks must never become memory or attention content."""
    value = " ".join(str(text or "").split()).strip()
    if not value:
        return True
    return value.startswith("【") or any(marker in value for marker in SYNTHETIC_MARKERS)


def _tokens(text: str) -> List[str]:
    text = (text or "").strip()
    if len(text) < 2:
        return [text] if text else []
    return [text[i:i + 2] for i in range(len(text) - 1)]


# Only lines that can change future behaviour are worth keeping. Everything
# else is chat history, which the pet already stores in its own memory.json.
MEMORY_CUES = (
    "我答应", "我承诺", "我们说好", "我保证", "我不喜欢", "我讨厌",
    "不要", "不能", "记住", "别忘", "别催", "别这样", "别再说", "别生气",
    "以后", "上次", "约定", "边界",
)


def is_memorable(text: str) -> bool:
    value = (text or "").strip()
    return bool(value) and any(cue in value for cue in MEMORY_CUES)


BOUNDARY_CUES = ("不要", "不能", "不准", "别忘", "别催", "别这样", "别再说", "别生气", "拒绝", "边界")
PROMISE_CUES = ("答应", "承诺", "保证", "说好", "约定", "以后")
CONFLICT_CUES = ("吵", "生气", "不喜欢", "讨厌", "冲突", "上次")
PREFERENCE_CUES = ("喜欢", "偏好", "习惯", "讨厌")


def memory_importance(text: str) -> float:
    """1-10, mirroring the four categories this store keeps.

    Boundaries outrank promises, promises outrank conflicts, conflicts outrank
    preferences. The score only breaks ties after lexical relevance, so it can
    never drag an unrelated high-importance line into the prompt.
    """
    value = text or ""
    if any(cue in value for cue in BOUNDARY_CUES):
        return 9.0
    if any(cue in value for cue in PROMISE_CUES):
        return 8.0
    if any(cue in value for cue in CONFLICT_CUES):
        return 7.0
    if any(cue in value for cue in PREFERENCE_CUES):
        return 5.0
    return 2.0


# Borrowed from Generative Agents, but relevance-dominant: the memory has to be
# about the current turn before importance or recency get a vote.
RECALL_WEIGHTS = {"relevance": 0.5, "importance": 0.3, "recency": 0.2}
RECENCY_DECAY = 0.99
