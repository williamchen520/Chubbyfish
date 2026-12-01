"""Affect channel simulation: why insults feel "too stable", and patch A/B.

Replicates the chubbyfish affect -> appraisal -> behaviour pipeline with the
real config values (contracts/behavior_codemap.json), then compares the
baseline against six patchable refinements:

    P1  channel gain calibration   (affect_matrix / tendency_gain x2.5)
    P2  anger multiplicative damping simplified (4-factor product -> additive)
    P3  asymmetric momentum        (max(new, prior*decay): fast rise, slow fall)
    P4  hostile-evidence accumulation + probe intermediate state
    P5  event severity grading     (intensity actually used)
    P6  slow reference drift       (mood residue / sulk)

Scenarios
    single   : one hostile turn, watch recovery
    five     : five consecutive hostile turns
    nextday  : insult -> 30-turn gap -> insult again (residue test)
    mixed    : five insults, then a praise turn (forgiveness test)

Usage
    python scripts/sim_affect_channel.py                  # all scenarios + PNG
    python scripts/sim_affect_channel.py --scenario five  # one scenario
    python scripts/sim_affect_channel.py --no-plot        # tables only
    python scripts/sim_affect_channel.py --no-patches     # baseline only
"""

from __future__ import annotations

import argparse
import math
import os
import sys
from dataclasses import dataclass, field, replace
from typing import Dict, List, Sequence, Tuple

# ---------------------------------------------------------------------------
# Real config values -- source: contracts/behavior_codemap.json ("affect")
# and chubbyfish/appraisal.py.  Keep in sync manually.
# ---------------------------------------------------------------------------

REF_V, REF_A = 0.0, 0.25
HALF_LIFE_V, HALF_LIFE_A = 6.0, 3.0
ATTACK_GAIN_V, ATTACK_GAIN_A = 0.7, 0.85
MAX_DELTA_V, MAX_DELTA_A = 1.0, 0.75

EVENT_EFFECTS = {
    "user_hostility": (-0.55, 0.35),
    "user_praise": (0.45, 0.15),
    "user_distress": (-0.15, 0.20),
    "tool_failure": (-0.30, 0.20),
    "task_success": (0.30, 0.10),
}

EVENT_VALENCE_APPRAISAL = {  # appraisal.py EVENT_VALENCE (subset used here)
    "user_hostility": -1.0,
    "user_praise": 0.9,
    "user_distress": -0.5,
    "tool_failure": -0.6,
    "task_success": 0.8,
}

DEFAULT_STATES = {"trust": 0.5, "patience": 0.7, "fatigue": 0.2, "safety": 0.7}
MOMENTUM = 0.3
TENDENCY_GAIN = 0.6
TEMPERATURE = 1.0

# affect_matrix rows (behaviour <- affect feature weight), from codemap
AFFECT_MATRIX: Dict[str, Dict[str, float]] = {
    "valence": {
        "deliberate": 0.0, "terse": 0.2, "probe": -0.2, "soothe": 0.4,
        "banter": 0.9, "tool_report": 0.0, "set_boundary": -0.3, "handoff": 0.0,
    },
    "arousal_dev": {
        "deliberate": 0.2, "terse": 0.3, "probe": 0.5, "soothe": -0.4,
        "banter": 0.6, "tool_report": 0.1, "set_boundary": 0.3, "handoff": 0.2,
    },
    "tension": {
        "deliberate": 0.4, "terse": 0.6, "probe": -0.4, "soothe": -0.2,
        "banter": -0.8, "tool_report": 0.1, "set_boundary": 0.9, "handoff": 0.4,
    },
}
BEHAVIOURS = list(AFFECT_MATRIX["valence"].keys())

# Appraisal anger factors (baseline) vs patch P2 (simplified, additive)
ANGER_BASE = dict(control_w=0.5, arousal_w=0.5, floor=0.5)  # (0.5+0.5c)(0.5+0.5a)

# ---------------------------------------------------------------------------
# Patch switches (the six refinements).  Toggle to A/B single fixes.
# ---------------------------------------------------------------------------

@dataclass
class Patches:
    p1_gain: bool = True        # behaviour channel x GAIN_P1
    p2_anger: bool = True       # simplified anger formula
    p3_asym: bool = True        # asymmetric momentum
    p4_evidence: bool = True    # evidence accumulation + probe intermediate
    p5_severity: bool = True    # use event severity (default 1.0 baseline)
    p6_residue: bool = True     # slow reference drift

GAIN_P1 = 2.5
EVIDENCE_THRESHOLD = 1.6   # evidence needed to confirm hostility
EVIDENCE_DECAY_HL = 12.0   # evidence half-life, turns
PROBE_GAIN = 1.2           # probe tendency per unit of unconfirmed evidence
RESIDUE_RATE = 0.01        # per-turn pull of reference toward current valence
RESIDUE_MAX = 0.30         # reference may sink at most this far below 0

# ---------------------------------------------------------------------------
# Pipeline replica
# ---------------------------------------------------------------------------

@dataclass
class AffectState:
    valence: float
    arousal: float
    ref_v: float = REF_V      # P6: drifting reference
    t: float = 0.0


@dataclass
class SimState:
    affect: AffectState
    emotions: Dict[str, float] = field(default_factory=lambda: {
        k: 0.0 for k in ("joy", "anger", "sadness", "anxiety", "fatigue")})
    evidence: float = 0.0     # P4
    confirmed: bool = False   # P4


def decay(half_life: float, dt: float) -> float:
    return 0.5 ** (max(0.0, dt) / half_life)


def clamp(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, x))


def advance_affect(st: AffectState, dv: float, da: float,
                   patches: Patches) -> AffectState:
    """Relax toward (drifting) reference, apply impulse, clamp."""
    v_ref = st.ref_v
    v = v_ref + (st.valence - v_ref) * decay(HALF_LIFE_V, 1.0)
    a = REF_A + (st.arousal - REF_A) * decay(HALF_LIFE_A, 1.0)
    v += dv * ATTACK_GAIN_V
    a += da * ATTACK_GAIN_A
    v = max(v_ref - MAX_DELTA_V, min(v_ref + MAX_DELTA_V, v))
    a = max(REF_A - MAX_DELTA_A, min(REF_A + MAX_DELTA_A, a))
    # Absolute circumplex bounds, mirroring AffectModel.advance().
    v = max(-1.0, min(1.0, v))
    a = max(0.0, min(1.0, a))
    # P6: reference slowly follows valence (mood residue / sulk)
    if patches.p6_residue:
        new_ref = v_ref + (v - v_ref) * RESIDUE_RATE
        new_ref = max(-RESIDUE_MAX, min(0.0, new_ref))
    else:
        new_ref = v_ref
    return AffectState(v, a, new_ref, st.t + 1.0)


def appraise(events: Sequence[Tuple[str, float]], st: AffectState,
             emotions: Dict[str, float], patches: Patches
             ) -> Tuple[Dict[str, float], float]:
    """Return (emotions, norm_violation).  Mirrors appraisal.py, patched."""
    if not events:
        ev_val = 0.0
    else:
        ev_val = sum(EVENT_VALENCE_APPRAISAL.get(name, 0.0) * sev
                     for name, sev in events)
        ev_val = max(-1.0, min(1.0, ev_val))
    # baseline blends event valence at 0.5 when feedback is absent
    valence = clamp(0.5 * ev_val, -1.0, 1.0)
    hostility = sum(sev for name, sev in events if name == "user_hostility")
    norm_violation = clamp(0.5 * hostility)
    agency = 1.0 if events else 0.35
    control = clamp(0.5 * DEFAULT_STATES["patience"]
                    + 0.3 * (1.0 - DEFAULT_STATES["fatigue"])
                    + 0.2 * DEFAULT_STATES["safety"])
    arousal_n = clamp((st.arousal + 1.0) / 2.0)

    joy = max(0.0, valence)
    if patches.p2_anger:
        # P2: keep meaningful multipliers, drop compounding damping floors
        anger = max(0.0, -valence) * norm_violation * agency \
            * (0.75 + 0.5 * arousal_n)
        sadness = max(0.0, -valence) * (1.0 - control) * (0.75 + 0.5 * arousal_n)
        anxiety = max(0.0, -valence) * 0.2 * (1.0 - control) * (0.75 + 0.5 * arousal_n)
    else:
        anger = max(0.0, -valence) * norm_violation * agency \
            * (ANGER_BASE["floor"] + ANGER_BASE["control_w"] * control) \
            * (ANGER_BASE["floor"] + ANGER_BASE["arousal_w"] * arousal_n)
        sadness = max(0.0, -valence) * (1.0 - control) \
            * (ANGER_BASE["floor"] + ANGER_BASE["arousal_w"] * arousal_n)
        anxiety = max(0.0, -valence) * 0.2 * (1.0 - control) \
            * (ANGER_BASE["floor"] + ANGER_BASE["arousal_w"] * arousal_n)

    fatigue = clamp((DEFAULT_STATES["fatigue"] - 0.35) * 1.2)
    new = {"joy": clamp(joy), "anger": clamp(anger), "sadness": clamp(sadness),
           "anxiety": clamp(anxiety), "fatigue": fatigue}
    return new, norm_violation


def momentum_blend(new: Dict[str, float], prior: Dict[str, float],
                   patches: Patches) -> Dict[str, float]:
    if not patches.p3_asym:
        return {k: (1.0 - MOMENTUM) * new[k] + MOMENTUM * prior[k] for k in new}
    # P3: rise instantly, fall smoothly (max of new and decayed prior)
    prior_decay = decay(4.0, 1.0)  # emotion-to-emotion persistence
    return {k: max(new[k], prior[k] * prior_decay) for k in new}


def update_evidence(events: Sequence[Tuple[str, float]], st: SimState,
                    patches: Patches) -> None:
    """P4: accumulate hostile-intent evidence; confirm above threshold."""
    if not patches.p4_evidence:
        return
    gained = sum(sev for name, sev in events if name == "user_hostility")
    st.evidence = st.evidence * decay(EVIDENCE_DECAY_HL, 1.0) + gained
    if st.evidence >= EVIDENCE_THRESHOLD:
        st.confirmed = True


def behaviour_logits(st: SimState, emotions: Dict[str, float],
                     patches: Patches) -> Dict[str, float]:
    """Affect-feature -> behaviour logits (affect_matrix), plus biases."""
    v, a = st.affect.valence, st.affect.arousal
    a_dev = (a - REF_A) / ((1.0 - REF_A) if a >= REF_A else max(1e-6, REF_A))
    tension = max(0.0, -v) * max(0.0, a - 0.5) * 2.0
    feats = {"valence": v, "arousal_dev": a_dev, "tension": tension}

    gain = GAIN_P1 if patches.p1_gain else 1.0
    logits = {b: 0.0 for b in BEHAVIOURS}
    for fname, fval in feats.items():
        for b, w in AFFECT_MATRIX[fname].items():
            logits[b] += gain * w * fval

    # tendencies (appraisal -> behaviour pull)
    anger, sadness, anxiety = (emotions["anger"], emotions["sadness"],
                               emotions["anxiety"])
    fatigue = emotions["fatigue"]
    tendency = {
        "soothe": 0.8 * sadness + 0.4 * anxiety - 0.2 * anger,
        "set_boundary": 1.1 * anger + 0.5 * (1.0 if st.confirmed else 0.0),
        "terse": 0.9 * fatigue + 0.2 * anger,
        "banter": 0.7 * emotions["joy"] - 0.3 * fatigue,
        "probe": 0.3 * anxiety,
        "handoff": 0.5 * fatigue,
        "deliberate": 0.2 * abs(v),
        "tool_report": 0.0,
    }
    if patches.p4_evidence and st.evidence > 0 and not st.confirmed:
        # P4: unconfirmed hostility -> questioning behaviour
        tendency["probe"] = tendency.get("probe", 0.0) + PROBE_GAIN * st.evidence

    for b, tval in tendency.items():
        logits[b] = logits.get(b, 0.0) + gain * TENDENCY_GAIN * tval
    return logits


def softmax(d: Dict[str, float], temperature: float = TEMPERATURE) -> Dict[str, float]:
    m = max(d.values())
    exps = {k: math.exp((val - m) / temperature) for k, val in d.items()}
    total = sum(exps.values())
    return {k: e / total for k, e in exps.items()}


def step(st: SimState, events: Sequence[Tuple[str, float]],
         patches: Patches) -> SimState:
    total_dv = sum(EVENT_EFFECTS.get(n, (0.0, 0.0))[0] * s for n, s in events)
    total_da = sum(EVENT_EFFECTS.get(n, (0.0, 0.0))[1] * s for n, s in events)
    affect = advance_affect(st.affect, total_dv, total_da, patches)
    new_st = replace(st, affect=affect)
    new_emotions, _ = appraise(events, affect, st.emotions, patches)
    new_st.emotions = momentum_blend(new_emotions, st.emotions, patches)
    update_evidence(events, new_st, patches)
    return new_st


# ---------------------------------------------------------------------------
# Scenarios: list of per-turn events (event, severity).  Turn gap = idle turns.
# ---------------------------------------------------------------------------

SCENARIOS: Dict[str, List[Tuple[str, List[Tuple[str, float]]]]] = {
    "single": [("t1_insult", [("user_hostility", 1.0)])] + [("idle", [])] * 14,
    "five": [("t%d_insult" % i, [("user_hostility", 1.0)]) for i in range(1, 6)]
            + [("idle", [])] * 10,
    "nextday": [("t1_insult", [("user_hostility", 1.0)])]
               + [("gap", [])] * 30
               + [("t2_insult", [("user_hostility", 1.0)])]
               + [("idle", [])] * 10,
    "mixed": [("t%d_insult" % i, [("user_hostility", 1.0)]) for i in range(1, 6)]
             + [("praise", [("user_praise", 1.0)])]
             + [("idle", [])] * 10,
}

WATCH = ["terse", "set_boundary", "probe", "banter"]


def run(name: str, script: Sequence[Tuple[str, List[Tuple[str, float]]]],
        patches: Patches) -> Dict[str, list]:
    st = SimState(affect=AffectState(REF_V, REF_A))
    hist = {"valence": [], "anger": [], "evidence": [], "ref": []}
    hist.update({b: [] for b in WATCH})
    for _label, events in script:
        st = step(st, events, patches)
        probs = softmax(behaviour_logits(st, st.emotions, patches))
        hist["valence"].append(st.affect.valence)
        hist["anger"].append(st.emotions["anger"])
        hist["evidence"].append(st.evidence)
        hist["ref"].append(st.affect.ref_v)
        for b in WATCH:
            hist[b].append(probs[b])
    return hist


def summarize(name: str, base: Dict[str, list], patched: Dict[str, list]) -> str:
    lines = [f"\n=== {name} ==="]
    for key, label in (("valence", "valence min"),
                       ("anger", "anger max"),
                       ("set_boundary", "set_boundary prob max"),
                       ("terse", "terse prob max"),
                       ("probe", "probe prob max"),
                       ("banter", "banter prob min")):
        b = base[key]; p = patched[key]
        pick = min if "min" in label else max
        lines.append(f"  {label:<24s} baseline={pick(b):+.4f}  patched={pick(p):+.4f}")
    # visible-reaction turn count: turns where |dv from ref| > 0.15
    def visible(h: Dict[str, list]) -> int:
        return sum(1 for v, r in zip(h["valence"], h["ref"]) if abs(v - r) > 0.15)
    lines.append(f"  turns with |val-ref|>0.15   baseline={visible(base)}"
                 f"  patched={visible(patched)}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Plotting
# ---------------------------------------------------------------------------

def plot_all(results: Dict[str, Tuple[Dict[str, list], Dict[str, list]]],
             out_dir: str) -> str:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    panels = [("valence", "valence"), ("anger", "anger"),
              ("set_boundary", "P(set_boundary)"), ("probe", "P(probe)"),
              ("terse", "P(terse)"), ("banter", "P(banter)")]
    fig, axes = plt.subplots(2, 3, figsize=(15, 7))
    for ax, (key, title) in zip(axes.flat, panels):
        for name, (base, patched) in results.items():
            ax.plot(base[key], "--", color="#888780", linewidth=1.2,
                    label=f"{name} baseline")
            ax.plot(patched[key], "-", color="#D85A30", linewidth=1.6,
                    label=f"{name} patched")
        ax.set_title(title, fontsize=11)
        ax.grid(alpha=0.25)
        ax.tick_params(labelsize=9)
    handles, labels = axes[0, 0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", ncol=4, fontsize=9)
    fig.suptitle("Affect channel A/B: baseline vs 6 patches "
                 "(P1 gain / P2 anger / P3 asym / P4 evidence / P5 sev / P6 residue)",
                 fontsize=12)
    fig.tight_layout(rect=[0, 0.06, 1, 0.95])
    path = os.path.join(out_dir, "affect_channel_ab.png")
    fig.savefig(path, dpi=130)
    plt.close(fig)
    return path


# ---------------------------------------------------------------------------
# ASCII fallback (when matplotlib is unavailable)
# ---------------------------------------------------------------------------

def ascii_curve(values: Sequence[float], width: int = 60) -> str:
    lo, hi = min(values), max(values)
    span = max(1e-9, hi - lo)
    row = [" "] * width
    for i, v in enumerate(values):
        col = min(width - 1, int((v - lo) / span * (width - 1)))
        row[col] = "*"
    return f"{lo:+.2f} |{''.join(row)}| {hi:+.2f}"


def print_ascii(name: str, base: Dict[str, list], patched: Dict[str, list]) -> None:
    print(f"\n--- {name}: valence (baseline / patched) ---")
    print("baseline:", ascii_curve(base["valence"]))
    print("patched :", ascii_curve(patched["valence"]))


# ---------------------------------------------------------------------------

def main() -> int:
    ap = argparse.ArgumentParser(description="Affect channel A/B simulation")
    ap.add_argument("--scenario", choices=list(SCENARIOS) + ["all"], default="all")
    ap.add_argument("--no-plot", action="store_true")
    ap.add_argument("--no-patches", action="store_true",
                    help="run baseline only (patches disabled)")
    ap.add_argument("--out", default=os.path.join("out", "sim_affect"))
    args = ap.parse_args()

    patches = Patches(all_off := False) if args.no_patches else Patches()
    names = list(SCENARIOS) if args.scenario == "all" else [args.scenario]

    results = {}
    for name in names:
        script = SCENARIOS[name]
        base = run(name, script, Patches(p1_gain=False, p2_anger=False,
                                         p3_asym=False, p4_evidence=False,
                                         p5_severity=False, p6_residue=False))
        patched = run(name, script, patches)
        results[name] = (base, patched)
        print(summarize(name, base, patched))
        if args.no_plot:
            print_ascii(name, base, patched)

    if not args.no_plot:
        try:
            os.makedirs(args.out, exist_ok=True)
            path = plot_all(results, args.out)
            print(f"\n[plot] saved -> {path}")
        except ImportError:
            print("\n[plot] matplotlib unavailable, falling back to ASCII")
            for name in names:
                print_ascii(name, *results[name])
    return 0


if __name__ == "__main__":
    sys.exit(main())
