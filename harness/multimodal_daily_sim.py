#!/usr/bin/env python3
"""Simulated multimodal days: video/audio signals plus self-report.

No camera, microphone or thermal sensor is read.  The inputs are synthetic
percepts used to test fusion and appraisal.

    python harness/multimodal_daily_sim.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from chubbyfish.multimodal import fuse


SCENARIOS = [
    {
        "name": "warm_quiet_evening",
        "observations": [
            {"modality": "visual", "channel": "light_cct_k", "value": 2700},
            {"modality": "visual", "channel": "illuminance_lux", "value": 220},
            {"modality": "visual", "channel": "motion", "value": 0.2},
            {"modality": "audio", "channel": "noise_db", "value": 34},
            {"modality": "audio", "channel": "speech_rate", "value": 2.4},
            {"modality": "audio", "channel": "energy", "value": 0.3},
        ],
        "expect": {"comfort_min": 0.6, "overload_max": 0.5, "no_temperature": True},
    },
    {
        "name": "cold_noisy_focus",
        "observations": [
            {"modality": "visual", "channel": "light_cct_k", "value": 6500},
            {"modality": "visual", "channel": "illuminance_lux", "value": 700},
            {"modality": "visual", "channel": "motion", "value": 0.8},
            {"modality": "audio", "channel": "noise_db", "value": 76},
            {"modality": "audio", "channel": "speech_rate", "value": 8.0},
            {"modality": "audio", "channel": "energy", "value": 0.9},
        ],
        "expect": {"comfort_max": 0.6, "overload_min": 0.6, "no_temperature": True},
    },
    {
        "name": "user_reports_cold_and_pain",
        "observations": [
            {"modality": "visual", "channel": "light_cct_k", "value": 6500},
            {"modality": "self_report", "channel": "temperature_c", "value": 16},
            {"modality": "self_report", "channel": "cold", "value": 0.9},
            {"modality": "self_report", "channel": "pain", "value": 0.7},
            {"modality": "self_report", "channel": "comfort", "value": 0.2},
        ],
        "expect": {"comfort_max": 0.45, "temperature": 16},
    },
    {
        "name": "quiet_but_sad_voice",
        "observations": [
            {"modality": "audio", "channel": "noise_db", "value": 32},
            {"modality": "audio", "channel": "speech_rate", "value": 2.0},
            {"modality": "audio", "channel": "energy", "value": 0.15},
            {"modality": "audio", "channel": "sigh", "value": 0.7},
            {"modality": "visual", "channel": "blink_rate", "value": 24},
        ],
        "expect": {"fatigue_min": 0.25, "temperature_absent": True},
    },
]


def main() -> int:
    results = []
    for scenario in SCENARIOS:
        report = fuse(scenario["observations"])
        appraisal = report["appraisal"]
        expect = scenario["expect"]
        passed = True
        if "comfort_min" in expect:
            passed = passed and appraisal.get("comfort", 0) >= expect["comfort_min"]
        if "comfort_max" in expect:
            passed = passed and appraisal.get("comfort", 1) <= expect["comfort_max"]
        if "overload_min" in expect:
            passed = passed and appraisal.get("overload", 0) >= expect["overload_min"]
        if "overload_max" in expect:
            passed = passed and appraisal.get("overload", 1) <= expect["overload_max"]
        if "fatigue_min" in expect:
            passed = passed and appraisal.get("fatigue", 0) >= expect["fatigue_min"]
        if "temperature" in expect:
            passed = passed and report["self_report"].get("temperature_c") == expect["temperature"]
        if expect.get("no_temperature"):
            passed = passed and "temperature_c" not in appraisal
        if expect.get("temperature_absent"):
            passed = passed and "temperature_c" not in report["self_report"]
        results.append({
            "scenario": scenario["name"],
            "pass": passed,
            "appraisal": appraisal,
            "self_report": report["self_report"],
            "summary": report["summary"],
        })
    passed = sum(1 for result in results if result["pass"])
    output = {
        "suite": "multimodal_daily_simulation",
        "total": len(results),
        "passed": passed,
        "failed": len(results) - passed,
        "results": results,
    }
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
