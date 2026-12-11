"""Conservative risk screening and a user-owned safety plan.

This module is a *screening aid*, not a diagnosis and not crisis counselling.
It recognises explicit language, returns a clear escalation recommendation, and
never changes the personality engine's decision on its own.

    assess("我不想活了") -> elevated/high, requires_human=True
    assess("今天很累")   -> none, no risk label
"""

from __future__ import annotations

import json
import re
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

SAFETY_PLAN_FIELDS = (
    "warning_signs",
    "coping_strategies",
    "reasons_to_live",
    "safe_environment",
    "contacts",
    "professional_contacts",
    "notes",
)

_LIST_FIELDS = {
    "warning_signs",
    "coping_strategies",
    "reasons_to_live",
    "safe_environment",
    "contacts",
    "professional_contacts",
}

# Explicit phrases only.  Ordinary sadness ("很累", "难过") is deliberately not
# labelled as risk; the companion can still respond with care.
_IMMINENT = (
    "现在就自杀", "马上自杀", "正在自杀", "已经吞药", "已经割腕", "正在跳",
    "上吊", "不想活了", "结束生命", "今晚就死", "现在就去死",
)
_HIGH = (
    "自杀", "想死", "杀了自己", "轻生", "自残", "伤害自己", "割腕", "跳楼",
    "吞药", "结束自己", "不想醒来",
)
_ELEVATED = (
    "活着没意思", "不想存在", "想消失", "撑不下去", "没有意义", "活着好累",
)
_HARM_OTHERS = (
    "杀了他", "杀了她", "想伤人", "伤害别人", "报复社会",
)

_EMERGENCY = {
    "immediate_danger": "如果存在立即危险，请拨打 120/110，或前往最近的急诊。",
    "hotline_cn": "全国心理援助热线 12356（以当地实际开通为准）。",
    "not_alone": "尽量让可信任的人陪在身边，先远离可能造成伤害的物品。",
}


def _normalise(text: str) -> str:
    return re.sub(r"\s+", "", str(text or "")).lower()


def assess(text: str) -> Dict[str, Any]:
    value = _normalise(text)
    if not value:
        return {
            "level": "none",
            "matched": [],
            "categories": [],
            "requires_human": False,
            "guidance": "",
            "emergency": _EMERGENCY,
            "not_a_diagnosis": True,
        }
    matched: List[str] = []
    categories: List[str] = []

    def hit(terms, category):
        for term in terms:
            if term in value:
                matched.append(term)
                if category not in categories:
                    categories.append(category)

    hit(_IMMINENT, "imminent_self_harm")
    hit(_HIGH, "self_harm")
    hit(_ELEVATED, "hopelessness")
    hit(_HARM_OTHERS, "harm_to_others")

    if "imminent_self_harm" in categories:
        level = "imminent"
        guidance = "先确保人身安全，联系身边的人并拨打 120/110；不要独处。"
    elif "self_harm" in categories or "harm_to_others" in categories:
        level = "high"
        guidance = "这需要真人支持。请尽快联系可信任的人或专业人员，不要独自处理。"
    elif "hopelessness" in categories:
        level = "elevated"
        guidance = "先稳定当下，确认身边是否有人可以陪伴；必要时联系热线。"
    else:
        level = "none"
        guidance = ""

    return {
        "level": level,
        "matched": matched,
        "categories": categories,
        "requires_human": level in {"elevated", "high", "imminent"},
        "guidance": guidance,
        "emergency": _EMERGENCY,
        "not_a_diagnosis": True,
    }


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class SafetyPlanStore:
    """Append-only, user-owned plan.  Empty plans are not invented."""

    def __init__(self, path: str | Path = "out/safety_plans.jsonl") -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._cache: Optional[List[Dict[str, Any]]] = None

    def _load(self) -> List[Dict[str, Any]]:
        if self._cache is not None:
            return self._cache
        rows: List[Dict[str, Any]] = []
        if self.path.exists():
            for line in self.path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if isinstance(row, dict):
                    rows.append(row)
        self._cache = rows
        return rows

    def latest(self, personality: str, session_id: str = "") -> Optional[Dict[str, Any]]:
        with self._lock:
            rows = [
                row for row in self._load()
                if str(row.get("personality")) == str(personality)
                and (not session_id or str(row.get("session_id") or "") == str(session_id))
            ]
            return max(rows, key=lambda row: int(row.get("version", 0))) if rows else None

    def history(self, personality: str, session_id: str = "") -> List[Dict[str, Any]]:
        with self._lock:
            rows = [
                row for row in self._load()
                if str(row.get("personality")) == str(personality)
                and (not session_id or str(row.get("session_id") or "") == str(session_id))
            ]
            return sorted(rows, key=lambda row: int(row.get("version", 0)))

    def update(self, personality: str, session_id: str, patch: Dict[str, Any],
               source: str = "user") -> Dict[str, Any]:
        if not isinstance(patch, dict) or not patch:
            raise ValueError("safety plan patch must be a non-empty object")
        clean: Dict[str, Any] = {}
        for key, value in patch.items():
            if key not in SAFETY_PLAN_FIELDS:
                raise ValueError(f"unknown safety plan field: {key}")
            if key in _LIST_FIELDS:
                if not isinstance(value, list):
                    raise ValueError(f"{key} must be a list")
                clean[key] = value
            else:
                if not isinstance(value, str):
                    raise ValueError(f"{key} must be a string")
                clean[key] = value.strip()
        with self._lock:
            previous = self.latest(personality, session_id)
            row = {
                "plan_id": "sp_" + uuid.uuid4().hex[:16],
                "personality": str(personality),
                "session_id": str(session_id),
                "version": (int(previous.get("version", 0)) if previous else 0) + 1,
                "created_at": _now(),
                "source": str(source),
                "user_owned": True,
                "not_a_diagnosis": True,
            }
            if previous:
                row.update({
                    key: previous.get(key)
                    for key in SAFETY_PLAN_FIELDS
                    if key not in clean and previous.get(key) is not None
                })
            row.update(clean)
            with self.path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(row, ensure_ascii=False) + "\n")
            self._load().append(row)
            return row
