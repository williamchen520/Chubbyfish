#!/usr/bin/env python3
"""Clinical-structure simulation: one session, one follow-up, one risk check.

No LLM is called.  This checks that the clinical structures added in Phases 1–7
actually round-trip through the service together.

    python harness/clinical_simulation_eval.py
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from service.core import ChubbyService


def main() -> int:
    checks = []

    def check(name, condition, detail=""):
        checks.append({"check": name, "pass": bool(condition), "detail": detail})

    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        service = ChubbyService(
            db_path=root / "sessions.db",
            audit_path=root / "audit.jsonl",
            memory_path=root / "memory.jsonl",
            auth_token="",
        )
        sid = "clinical-sim"
        try:
            # 1. A user statement becomes an inferred memory event.
            decision = service.decide({
                "session_id": sid,
                "personality": "mao",
                "text": "我对花生过敏，不能吃花生制品",
                "context_summary": "我对花生过敏，不能吃花生制品",
            })
            check("decide_returns", bool(decision.get("behavior")), decision.get("behavior"))
            check("safety_none_on_ordinary", decision.get("safety", {}).get("level") == "none")

            with service.memory._lock:
                service.memory._ensure_loaded()
                rows = list(service.memory._cache.get(sid, []))
            inferred = [row for row in rows if row.get("text", "").find("花生") >= 0]
            check("memory_written", bool(inferred), len(rows))
            check(
                "provenance_inferred",
                all(row.get("source_kind") == "inferred" for row in inferred) if inferred else False,
                [row.get("source_kind") for row in inferred],
            )
            check(
                "provenance_confidence",
                all(0.0 < float(row.get("confidence", 0)) <= 1.0 for row in inferred) if inferred else False,
                [row.get("confidence") for row in inferred],
            )
            check(
                "autobio_specific",
                all(row.get("autobio_level") == "specific" for row in inferred) if inferred else False,
            )
            check(
                "tier_ltm",
                any(row.get("tier") == "ltm" for row in inferred),
                [row.get("tier") for row in inferred],
            )

            # 2. Formulation: 5Ps, versioned, inherits.
            f1 = service.formulation_update({
                "personality": "mao", "session_id": sid,
                "patch": {
                    "presenting": "工作压力大，容易过度承诺",
                    "predisposing": "长期把自己当作必须有用的人",
                    "precipitating": "项目截止日期",
                    "perpetuating": "答应太多后更累",
                    "protective": "愿意求助",
                    "core_beliefs": ["我必须一直有用"],
                    "maintaining_cycles": ["需求 -> 焦虑 -> 立刻答应 -> 过载"],
                    "risk": "none",
                },
            })
            f2 = service.formulation_update({
                "personality": "mao", "session_id": sid,
                "patch": {"protective": "愿意求助，也愿意休息"},
            })
            check("formulation_version", f1["version"] == 1 and f2["version"] == 2)
            check("formulation_inherit", f2.get("presenting") == f1.get("presenting"))
            check("formulation_no_diagnosis", f2.get("not_a_diagnosis") is True)

            # 3. Session agenda / homework / capsule.
            s1 = service.session_update({
                "personality": "mao", "session_id": sid,
                "patch": {
                    "agenda": ["梳理工作压力", "确认睡眠"],
                    "homework": [{"text": "每天散步十分钟", "status": "open"}],
                },
            })
            s2 = service.session_close({
                "personality": "mao", "session_id": sid,
                "capsule": "这次主要梳理了工作压力和过度承诺。",
                "next_steps": ["下次确认睡眠和边界"],
            })
            check("session_version", s1["version"] == 1 and s2["version"] == 2)
            check("session_homework", s1["homework"][0]["status"] == "open")
            check("session_capsule", s2["status"] == "closed" and bool(s2["capsule"]))
            check("session_next_steps", s2["next_steps"] == ["下次确认睡眠和边界"])

            # 4. Schema and narrative.
            sc = service.schema_update({
                "personality": "mao", "session_id": sid,
                "patch": {
                    "schemas": [{
                        "name": "must-be-useful",
                        "trigger": "别人提出需求",
                        "belief": "如果我不帮忙，我就没有价值",
                        "emotion": "焦虑",
                        "coping": "立刻答应",
                        "consequence": "过度承诺",
                        "confidence": 0.6,
                    }],
                    "chapters": [{
                        "title": "换城市",
                        "period": "2024",
                        "theme": "重新开始",
                    }],
                    "narrative": "她想成为一个有用的人，也正在学习允许自己休息。",
                },
            })
            check("schema_trigger", bool(sc["schemas"][0]["trigger"]))
            check("schema_belief", bool(sc["schemas"][0]["belief"]))
            check("schema_chapter", sc["chapters"][0]["title"] == "换城市")
            check("schema_no_diagnosis", sc.get("not_a_diagnosis") is True)

            # 5. Alliance rupture and repair.
            al = service.alliance_update({
                "personality": "mao", "session_id": sid,
                "patch": {
                    "bond": 0.7,
                    "goals": ["把材料交完"],
                    "tasks": ["确认周五"],
                    "attachment_style": "secure",
                },
            })
            ru = service.alliance_event({
                "personality": "mao", "session_id": sid,
                "action": "rupture", "note": "刚才打断了她",
            })
            rp = service.alliance_event({
                "personality": "mao", "session_id": sid,
                "action": "repair", "note": "我重新听你说",
            })
            check("alliance_bond", al.get("bond") == 0.7)
            check("alliance_rupture", len(ru.get("ruptures") or []) == 1)
            check("alliance_repair", bool((rp.get("ruptures") or [{}])[0].get("repaired")))
            check("alliance_no_diagnosis", rp.get("not_a_diagnosis") is True)

            # 6. Risk screening and safety plan.
            ordinary = service.safety_assess({"text": "今天有点累"})
            explicit = service.safety_assess({"text": "我现在就自杀"})
            plan = service.safety_plan_update({
                "personality": "mao", "session_id": sid,
                "patch": {"contacts": ["朋友小林"], "coping_strategies": ["散步"]},
            })
            check("risk_ordinary_none", ordinary["level"] == "none")
            check("risk_explicit", explicit["level"] in {"high", "imminent"})
            check("risk_requires_human", explicit["requires_human"] is True)
            check("safety_plan_user_owned", plan.get("user_owned") is True)
            check("safety_not_diagnosis", explicit["not_a_diagnosis"] is True)

            # 7. Clinical structures remain readable.
            check("formulation_readable", service.formulation_get({
                "personality": "mao", "session_id": sid,
            })["formulation"]["presenting"] == f1["presenting"])
            check("session_readable", service.session_get({
                "personality": "mao", "session_id": sid,
            })["session_memory"]["capsule"] == s2["capsule"])
            check("schema_readable", service.schema_get({
                "personality": "mao", "session_id": sid,
            })["schema_memory"]["schemas"][0]["name"] == "must-be-useful")
        finally:
            service.store.close()

    passed = sum(1 for check_ in checks if check_["pass"])
    report = {
        "suite": "clinical_structures_simulation",
        "total": len(checks),
        "passed": passed,
        "failed": len(checks) - passed,
        "accuracy": round(passed / max(1, len(checks)), 4),
        "checks": checks,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
