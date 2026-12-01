"""Export Chubbyfish experiment logs into analysis-friendly CSV/JSON.

Inputs:
  out/plugin_audit.jsonl      one decision per line
  out/mao_events.jsonl        interaction / idle / affect_drift / errors
  experiments/daily_survey.csv
  experiments/manifest.json

Outputs (default out/experiment/):
  decisions.csv
  events.csv
  daily.csv
  summary.json

No third-party dependencies.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

ROOT = Path(__file__).resolve().parents[1]
NEGATIVE = {"anger", "sadness", "anxiety", "loneliness"}


def read_jsonl(path: Path) -> List[Dict[str, Any]]:
    if not path.exists():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(row, dict):
            rows.append(row)
    return rows


def parse_ts(value: Any) -> Optional[datetime]:
    if not isinstance(value, str) or not value:
        return None
    text = value.replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    return dt.astimezone() if dt.tzinfo else dt


def date_of(value: Any) -> str:
    dt = parse_ts(value)
    return dt.date().isoformat() if dt else ""


def num(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def unresolved_count(episodes: Any) -> int:
    count = 0
    for row in episodes or []:
        if not isinstance(row, dict):
            continue
        if str(row.get("name")) in NEGATIVE and num(row.get("felt_intensity")) >= 0.15:
            count += 1
    return count


def decision_row(row: Dict[str, Any]) -> Dict[str, Any]:
    affect = row.get("affect") or {}
    adaptive = row.get("adaptive") or {}
    states = adaptive.get("states") or {}
    echo = row.get("echo") or {}
    repair = row.get("repair") or {}
    rumination = row.get("rumination") or {}
    drivers = {
        str(item.get("source"))
        for item in row.get("affect_drivers") or []
        if isinstance(item, dict) and item.get("source")
    }
    relief = row.get("emotion_relief") or []
    return {
        "timestamp": row.get("timestamp"),
        "date": date_of(row.get("timestamp")),
        "run_id": row.get("run_id"),
        "personality_id": row.get("personality_id"),
        "config_digest": row.get("config_digest"),
        "turn": row.get("turn"),
        "scenario": row.get("scenario"),
        "behavior": row.get("behavior") or row.get("sampled"),
        "sampled_raw": row.get("sampled_raw"),
        "valence": round(num(affect.get("valence")), 6),
        "arousal": round(num(affect.get("arousal")), 6),
        "affect_label": row.get("affect_label"),
        "trust": round(num(states.get("trust")), 6),
        "rapport": round(num(states.get("rapport")), 6),
        "safety": round(num(states.get("safety")), 6),
        "patience": round(num(states.get("patience")), 6),
        "engagement": round(num(states.get("engagement")), 6),
        "emotion_episodes": len(row.get("emotion_episodes") or []),
        "unresolved": unresolved_count(row.get("emotion_episodes")),
        "echo_strength": round(num(echo.get("strength")), 6),
        "relief_count": len(relief) if isinstance(relief, list) else 0,
        "repair_count": len(repair.get("repaired") or []),
        "closed_count": len(repair.get("closed") or []),
        "rumination": bool(rumination.get("active")),
        "drivers": ",".join(sorted(drivers)),
        "behavior_override": row.get("behavior_override"),
    }


def event_row(row: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "timestamp": row.get("ts"),
        "date": date_of(row.get("ts")),
        "session_id": row.get("session_id"),
        "kind": row.get("kind"),
        "interaction": row.get("interaction"),
        "latency_ms": row.get("latency_ms"),
        "behavior": row.get("behavior"),
        "expression": row.get("expression"),
        "motion": row.get("motion"),
        "text_length": row.get("text_length"),
        "reply_length": row.get("reply_length"),
        "spoken": row.get("spoken"),
        "error": row.get("message"),
    }


def load_survey(path: Path) -> Dict[str, Dict[str, Any]]:
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    out = {}
    for row in rows:
        date = str(row.get("date") or "").strip()
        if not date:
            continue
        out[date] = row
    return out


def load_manifest(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def build_daily(decisions: List[Dict[str, Any]], events: List[Dict[str, Any]],
                surveys: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
    days: Dict[str, Dict[str, Any]] = defaultdict(lambda: {
        "decisions": 0,
        "interactions": 0,
        "idle": 0,
        "affect_drift": 0,
        "errors": 0,
        "behaviors": Counter(),
        "valence": [],
        "arousal": [],
        "trust": [],
        "rapport": [],
        "safety": [],
        "episodes": [],
        "unresolved": [],
        "echo": [],
        "relief": 0,
        "repairs": 0,
        "closed": 0,
        "rumination": 0,
        "latencies": [],
    })
    for row in decisions:
        date = row.get("date") or ""
        if not date:
            continue
        day = days[date]
        day["decisions"] += 1
        day["behaviors"][str(row.get("behavior") or row.get("sampled") or "unknown")] += 1
        for key in ("valence", "arousal", "trust", "rapport", "safety"):
            day[key].append(num(row.get(key)))
        day["episodes"].append(int(num(row.get("emotion_episodes"), 0)))
        day["unresolved"].append(int(num(row.get("unresolved"), 0)))
        day["echo"].append(num(row.get("echo_strength")))
        day["relief"] += int(num(row.get("relief_count"), 0))
        day["repairs"] += int(num(row.get("repair_count"), 0))
        day["closed"] += int(num(row.get("closed_count"), 0))
        day["rumination"] += 1 if row.get("rumination") else 0
    for row in events:
        date = row.get("date") or ""
        if not date:
            continue
        day = days[date]
        kind = str(row.get("kind") or "")
        if kind == "interaction":
            day["interactions"] += 1
        elif kind == "idle":
            day["idle"] += 1
        elif kind == "affect_drift":
            day["affect_drift"] += 1
        elif kind == "error":
            day["errors"] += 1
        latency = row.get("latency_ms")
        if latency is not None:
            day["latencies"].append(num(latency))
    out = []
    for date in sorted(days):
        day = days[date]
        survey = surveys.get(date, {})
        out.append({
            "date": date,
            "decisions": day["decisions"],
            "interactions": day["interactions"],
            "idle": day["idle"],
            "affect_drift": day["affect_drift"],
            "errors": day["errors"],
            "behaviors": json.dumps(dict(day["behaviors"]), ensure_ascii=False, sort_keys=True),
            "valence_mean": round(sum(day["valence"]) / len(day["valence"]), 6) if day["valence"] else "",
            "valence_min": round(min(day["valence"]), 6) if day["valence"] else "",
            "valence_max": round(max(day["valence"]), 6) if day["valence"] else "",
            "arousal_mean": round(sum(day["arousal"]) / len(day["arousal"]), 6) if day["arousal"] else "",
            "trust_mean": round(sum(day["trust"]) / len(day["trust"]), 6) if day["trust"] else "",
            "trust_min": round(min(day["trust"]), 6) if day["trust"] else "",
            "rapport_mean": round(sum(day["rapport"]) / len(day["rapport"]), 6) if day["rapport"] else "",
            "safety_min": round(min(day["safety"]), 6) if day["safety"] else "",
            "episodes_max": max(day["episodes"]) if day["episodes"] else 0,
            "unresolved_max": max(day["unresolved"]) if day["unresolved"] else 0,
            "echo_events": sum(1 for value in day["echo"] if value > 0),
            "relief": day["relief"],
            "repairs": day["repairs"],
            "closed": day["closed"],
            "rumination": day["rumination"],
            "latency_ms_mean": round(sum(day["latencies"]) / len(day["latencies"]), 1) if day["latencies"] else "",
            "naturalness": survey.get("naturalness", ""),
            "continuity": survey.get("continuity", ""),
            "emotional_fit": survey.get("emotional_fit", ""),
            "notes": survey.get("notes", ""),
        })
    return out


def write_csv(path: Path, rows: List[Dict[str, Any]], fields: List[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def summary(decisions: List[Dict[str, Any]], events: List[Dict[str, Any]],
            daily: List[Dict[str, Any]], surveys: Dict[str, Dict[str, Any]],
            manifest: Dict[str, Any]) -> Dict[str, Any]:
    dates = [row["date"] for row in daily if row.get("date")]
    return {
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "manifest": manifest,
        "date_range": {"first": min(dates), "last": max(dates)} if dates else None,
        "days_with_data": len(dates),
        "decisions": len(decisions),
        "events": len(events),
        "survey_rows": len(surveys),
        "missing_survey_dates": [row["date"] for row in daily if row["date"] not in surveys],
        "config_digests": sorted({
            str(row.get("config_digest")) for row in decisions if row.get("config_digest")
        }),
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--audit", default=str(ROOT / "out/plugin_audit.jsonl"))
    parser.add_argument("--events", default=str(ROOT / "out/mao_events.jsonl"))
    parser.add_argument("--survey", default=str(ROOT / "experiments/daily_survey.csv"))
    parser.add_argument("--manifest", default=str(ROOT / "experiments/manifest.json"))
    parser.add_argument("--out", default=str(ROOT / "out/experiment"))
    args = parser.parse_args(argv)

    audit_rows = [decision_row(row) for row in read_jsonl(Path(args.audit))]
    event_rows = [event_row(row) for row in read_jsonl(Path(args.events))]
    surveys = load_survey(Path(args.survey))
    manifest = load_manifest(Path(args.manifest))
    daily = build_daily(audit_rows, event_rows, surveys)

    out = Path(args.out)
    write_csv(out / "decisions.csv", audit_rows, list(audit_rows[0].keys()) if audit_rows else [
        "timestamp", "date", "run_id", "personality_id", "config_digest", "turn", "scenario", "behavior", "sampled_raw",
        "valence", "arousal", "affect_label", "trust", "rapport", "safety",
        "patience", "engagement", "emotion_episodes", "unresolved",
        "echo_strength", "relief_count", "repair_count", "closed_count",
        "rumination", "drivers", "behavior_override",
    ])
    write_csv(out / "events.csv", event_rows, list(event_rows[0].keys()) if event_rows else [
        "timestamp", "date", "session_id", "kind", "interaction", "latency_ms",
        "behavior", "expression", "motion", "text_length", "reply_length",
        "spoken", "error",
    ])
    write_csv(out / "daily.csv", daily, list(daily[0].keys()) if daily else [
        "date", "decisions", "interactions", "idle", "affect_drift", "errors",
    ])
    (out / "summary.json").write_text(
        json.dumps(summary(audit_rows, event_rows, daily, surveys, manifest),
                   ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"exported {len(audit_rows)} decisions, {len(event_rows)} events, {len(daily)} days to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
