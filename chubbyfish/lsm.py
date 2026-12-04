"""Chinese LSM function-word scale (I-08).

This is a measurement tool, not a generator. It counts nine function-word
categories and compares two speakers' category profiles with the standard
LSM formula:

    1 - |f1 - f2| / (f1 + f2 + 0.0001)

averaged over the nine categories. It does not make the pet imitate anyone.
"""

from __future__ import annotations

import re
from typing import Dict, Iterable, List, Tuple

CATEGORIES: Dict[str, Tuple[str, ...]] = {
    "first_person": (
        "我", "我们", "咱们", "咱", "俺", "自己", "本人", "自身",
        "我的", "我们的", "咱们的", "咱的", "俺的", "我自己", "我们自己",
        "咱们自己", "我方", "我这边", "我们这边", "我个人",
    ),
    "second_person": (
        "你", "你们", "您", "您们", "你的", "你们的", "您的", "您们的",
        "你自己", "你们自己", "您自己", "你俩", "你们俩", "你这边",
        "你们这边", "阁下", "你方", "你们方", "您方", "你个人",
    ),
    "third_person": (
        "他", "她", "它", "他们", "她们", "它们", "他的", "她的", "它的",
        "他们的", "她们的", "它们的", "他自己", "她自己", "它自己",
        "他们自己", "她们自己", "他人", "别人", "人家",
    ),
    "demonstrative": (
        "这", "那", "这个", "那个", "这些", "那些", "这样", "那样",
        "这么", "那么", "这种", "那种", "这里", "那里", "这边", "那边",
        "此", "该", "上述", "以下",
    ),
    "preposition": (
        "在", "从", "对", "对于", "把", "被", "给", "跟", "向", "往",
        "于", "为了", "关于", "按照", "根据", "通过", "由于", "除了",
        "沿着", "随着",
    ),
    "conjunction": (
        "和", "与", "跟", "及", "以及", "或者", "还是", "但是", "可是",
        "然而", "因为", "所以", "因此", "如果", "虽然", "尽管", "而且",
        "并且", "然后", "不过",
    ),
    "negation": (
        "不", "没", "没有", "别", "未", "无", "非", "莫", "勿", "不用",
        "不要", "不能", "不会", "不是", "并不", "从未", "未曾", "毫无",
        "并非", "绝不",
    ),
    "quantifier": (
        "一", "二", "三", "四", "五", "六", "七", "八", "九", "十",
        "几", "些", "每", "各", "多", "少", "全", "半", "所有", "一些",
    ),
    "adverb": (
        "很", "太", "都", "也", "就", "才", "又", "再", "还", "已经",
        "正在", "常", "总", "一直", "特别", "非常", "十分", "更", "最",
        "几乎",
    ),
}

_WORDS = sorted(
    ((word, name) for name, words in CATEGORIES.items() for word in words),
    key=lambda item: len(item[0]),
    reverse=True,
)
_CHINESE = re.compile(r"[\u4e00-\u9fff]+")


def _segments(text: str) -> List[str]:
    return _CHINESE.findall(str(text or ""))


def counts(text: str) -> Dict[str, int]:
    result = {name: 0 for name in CATEGORIES}
    for segment in _segments(text):
        index = 0
        while index < len(segment):
            for word, name in _WORDS:
                if segment.startswith(word, index):
                    result[name] += 1
                    index += len(word)
                    break
            else:
                index += 1
    return result


def shares(text: str) -> Dict[str, float]:
    raw = counts(text)
    total = sum(raw.values())
    if total <= 0:
        return {name: 0.0 for name in CATEGORIES}
    return {name: raw[name] / total for name in CATEGORIES}


def lsm(text_a: str, text_b: str) -> float:
    left = shares(text_a)
    right = shares(text_b)
    scores = []
    for name in CATEGORIES:
        f1, f2 = left[name], right[name]
        scores.append(1.0 - abs(f1 - f2) / (f1 + f2 + 0.0001))
    return round(sum(scores) / len(scores), 6)


def conversation_lsm(turns_a: Iterable[str], turns_b: Iterable[str]) -> float:
    return lsm(" ".join(str(x) for x in turns_a), " ".join(str(x) for x in turns_b))
