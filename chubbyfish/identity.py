"""Deterministic identity-slot extraction.

This is not a general NLP extractor.  It only recognizes explicit, short
self-identification phrases so the prompt can carry stable facts without
depending on memory retrieval:

    我叫阿澈 / 我的名字是阿澈 / 叫我阿澈
    你叫小鱼 / 你的名字是小鱼 / 你以后叫小鱼

Ambiguous questions such as "你叫什么名字？" are deliberately rejected.
"""

from __future__ import annotations

import re
from typing import Any, Dict, Optional

_NAME_RE = r"[^\s，。！？!?、,；;：:]{1,20}"
SELF_PATTERNS = (
    re.compile(rf"(?:你|你的名字|你以后|你从现在开始)(?:就|要)?(?:叫|叫做|名字是|名字叫)\s*({_NAME_RE})"),
    re.compile(rf"以后(?:就)?叫你\s*({_NAME_RE})"),
)
USER_PATTERNS = (
    re.compile(rf"(?:我|我的名字)(?:就|要)?(?:叫|叫做|名字是|名字叫)\s*({_NAME_RE})"),
    re.compile(rf"叫我\s*({_NAME_RE})"),
)
BAD_NAMES = ("什么", "啥", "谁", "哪", "吗", "呢")


def _clean(value: str) -> str:
    name = str(value or "").strip().strip("“”\"'《》「」【】")
    name = name.rstrip("。！？!?，,、；;：:吧呀啊哦嘛")
    if not name or len(name) > 20:
        return ""
    if any(bad in name for bad in BAD_NAMES):
        return ""
    return name


def extract(text: Any) -> Dict[str, Optional[str]]:
    value = " ".join(str(text or "").split()).strip()
    if not value or value.startswith("【") or len(value) > 200:
        return {"self_name": None, "user_name": None}
    self_name = None
    user_name = None
    for pattern in SELF_PATTERNS:
        match = pattern.search(value)
        if match:
            self_name = _clean(match.group(1))
            if self_name:
                break
    for pattern in USER_PATTERNS:
        match = pattern.search(value)
        if match:
            user_name = _clean(match.group(1))
            if user_name:
                break
    return {"self_name": self_name or None, "user_name": user_name or None}
