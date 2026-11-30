"""Learn the feedback weights and the mode gate from simulated sessions.

    python research/adaptive/learn_adaptive.py

Stage 1: recover the 3x6 feedback weight matrix by least squares on state
deltas (with and without observation noise).
Stage 2: fit a softmax gate P(mode | states, deltas, previous mode) and compare
it with a persistence baseline; then run it through a hysteresis wrapper and
compare transitions with the rule-based teacher.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from chubbyfish.config import contracts_dir, load_config

MODE_ORDER = ["normal", "defensive", "withdrawn", "warm"]


def softmax(z):
    z = z - z.max(axis=1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis=1, keepdims=True)


def fit_weights(data, cfg, noise=0.0, seed=0):
    rng = np.random.default_rng(seed)
    s0 = data["s0"].astype(np.float64)
    s1 = data["s1"].astype(np.float64)
    sp = data["sp"].astype(np.float64)
    u = data["u"].astype(np.float64)
    if noise > 0:
        s0 = s0 + rng.normal(0, noise, s0.shape)
        s1 = s1 + rng.normal(0, noise, s1.shape)
    g = float(cfg.adaptive_cfg["gain"])
    w_hat = np.zeros((3, s0.shape[1]))
    r2 = []
    for j, name in enumerate(cfg.adaptive_cfg["states"]):
        half = float(cfg.adaptive_cfg["states"][name]["half_life"])
        decay = 1 - 0.5 ** (1 / half)
        y = (s1[:, j] - s0[:, j]) + decay * (s0[:, j] - sp[:, j])
        X = np.column_stack([u, np.ones(len(u))])
        coef, *_ = np.linalg.lstsq(X, y, rcond=None)
        w_hat[:, j] = coef[:3] / g
        pred = X @ coef
        ss_res = float(np.sum((y - pred) ** 2))
        ss_tot = float(np.sum((y - y.mean()) ** 2)) or 1.0
        r2.append(1 - ss_res / ss_tot)
    return w_hat, r2


def fit_weights_windowed(data, cfg, window=5, noise=0.05, seed=1):
    """Fit on non-overlapping windows: per-turn noise averages out."""
    rng = np.random.default_rng(seed)
    s0 = data["s0"].astype(np.float64) + rng.normal(0, noise, data["s0"].shape)
    s1 = data["s1"].astype(np.float64) + rng.normal(0, noise, data["s1"].shape)
    sp = data["sp"].astype(np.float64)
    u = data["u"].astype(np.float64)
    session = data["session"]
    turn = data["turn"]
    g = float(cfg.adaptive_cfg["gain"])
    names = list(cfg.adaptive_cfg["states"])
    rows = {name: ([], []) for name in names}
    for i in range(len(u) - window):
        if session[i] != session[i + window] or turn[i + window] != turn[i] + window:
            continue
        for j, name in enumerate(names):
            half = float(cfg.adaptive_cfg["states"][name]["half_life"])
            d = 1 - 0.5 ** (1 / half)
            keep = (1 - d) ** window
            z = np.zeros(3)
            for k in range(window):
                z += ((1 - d) ** (window - 1 - k)) * u[i + k]
            y = (s1[i + window, j] - sp[i, j]) - (s0[i, j] - sp[i, j]) * keep
            rows[name][0].append(z)
            rows[name][1].append(y)
    w_hat = np.zeros((3, len(names)))
    r2 = []
    for j, name in enumerate(names):
        Z = np.array(rows[name][0]); Y = np.array(rows[name][1])
        coef, *_ = np.linalg.lstsq(Z, Y, rcond=None)
        w_hat[:, j] = coef / g
        pred = Z @ coef
        ss_res = float(np.sum((Y - pred) ** 2))
        ss_tot = float(np.sum((Y - Y.mean()) ** 2)) or 1.0
        r2.append(1 - ss_res / ss_tot)
    return w_hat, r2


def macro_f1(confusion):
    scores = []
    for i in range(len(confusion)):
        tp = confusion[i, i]
        fp = confusion[:, i].sum() - tp
        fn = confusion[i, :].sum() - tp
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        scores.append(2 * precision * recall / (precision + recall) if precision + recall else 0.0)
    return round(float(np.mean(scores)), 4)


def switch_scores(pred, true, tol=3):
    def indices(seq):
        return [i for i in range(1, len(seq)) if seq[i] != seq[i - 1]]
    p, t = indices(pred), indices(true)
    used = set()
    hits = 0
    for candidate in p:
        for j, target in enumerate(t):
            if j not in used and abs(candidate - target) <= tol:
                used.add(j)
                hits += 1
                break
    return hits, len(p), len(t)


def build_gate_features(data, cfg):
    states = list(cfg.adaptive_cfg["states"])
    s1 = data["s1"].astype(np.float64)
    delta = s1 - data["s0"].astype(np.float64)
    modes = data["mode"]
    session = data["session"]
    prev = np.empty(len(modes), dtype=object)
    for i in range(len(modes)):
        if i > 0 and session[i] == session[i - 1] and data["turn"][i] == data["turn"][i - 1] + 1:
            prev[i] = modes[i - 1]
        else:
            prev[i] = "normal"
    prev_idx = np.array([MODE_ORDER.index(str(m)) for m in prev])
    onehot = np.eye(4)[prev_idx]
    X = np.hstack([s1, delta, onehot])
    y = np.array([MODE_ORDER.index(str(m)) for m in modes])
    return X, y, prev_idx


def train_softmax(X, y, steps=4000, lr=0.1, l2=1e-3):
    n, k = X.shape
    W = np.zeros((k, 4))
    b = np.zeros(4)
    mW = np.zeros_like(W); vW = np.zeros_like(W)
    mb = np.zeros_like(b); vb = np.zeros_like(b)
    Y = np.eye(4)[y]
    for step in range(1, steps + 1):
        P = softmax(X @ W + b)
        G = (P - Y) / n
        gW = X.T @ G + l2 * W
        gb = G.sum(axis=0)
        for m, v, g, p in ((mW, vW, gW, W), (mb, vb, gb, b)):
            m *= 0.9; m += 0.1 * g
            v *= 0.999; v += 0.001 * g * g
            p -= lr * (m / (1 - 0.9**step)) / (np.sqrt(v / (1 - 0.999**step)) + 1e-8)
    return W, b


def hysteresis(probs, threshold=0.5, need=2, dwell=2, cooldown=2):
    modes = []
    current = "normal"
    age = 0
    candidate = None
    support = 0
    cool = 0
    for row in probs:
        top = int(np.argmax(row))
        name = MODE_ORDER[top]
        age += 1
        if cool > 0:
            cool -= 1
        if name != current and row[top] >= threshold:
            if candidate == name:
                support += 1
            else:
                candidate, support = name, 1
            if support >= need and age >= dwell and cool == 0:
                current = name
                age = 0
                support = 0
                candidate = None
                cool = cooldown
        else:
            candidate, support = None, 0
        modes.append(current)
    return modes


def main() -> int:
    cfg = load_config(contracts_dir() / "personalities" / "chubby_adaptive.json")
    data = np.load("out/adaptive_sessions.npz", allow_pickle=True)
    states = list(cfg.adaptive_cfg["states"])
    true_w = np.array([[float(cfg.adaptive_cfg["feedback_weights"][s].get(c, 0.0)) for s in states]
                       for c in ("explicit", "task", "text")])

    w_hat, r2 = fit_weights(data, cfg)
    corr = float(np.corrcoef(w_hat.ravel(), true_w.ravel())[0, 1])
    rmse = float(np.sqrt(np.mean((w_hat - true_w) ** 2)))
    w_noisy, r2_noisy = fit_weights(data, cfg, noise=0.05)
    corr_noisy = float(np.corrcoef(w_noisy.ravel(), true_w.ravel())[0, 1])
    w_win, r2_win = fit_weights_windowed(data, cfg, window=5, noise=0.05)
    corr_win = float(np.corrcoef(w_win.ravel(), true_w.ravel())[0, 1])

    X, y, prev_idx = build_gate_features(data, cfg)
    session_ids = data["session"]
    n_sessions = int(session_ids.max()) + 1
    train = session_ids < int(0.8 * n_sessions)
    Xtr, ytr = X[train], y[train]
    mu, sigma = Xtr.mean(axis=0), Xtr.std(axis=0) + 1e-9
    W, b = train_softmax((Xtr - mu) / sigma, ytr)
    P = softmax((X[~train] - mu) / sigma @ W + b)
    pred = P.argmax(axis=1)
    accuracy = float((pred == y[~train]).mean())
    persistence = float((prev_idx[~train] == y[~train]).mean())
    confusion = np.zeros((4, 4), dtype=int)
    for t, p in zip(y[~train], pred):
        confusion[t, p] += 1
    per_class = {}
    for i, name in enumerate(MODE_ORDER):
        tp = confusion[i, i]
        fp = confusion[:, i].sum() - tp
        fn = confusion[i, :].sum() - tp
        per_class[name] = {
            "precision": round(tp / (tp + fp), 3) if tp + fp else None,
            "recall": round(tp / (tp + fn), 3) if tp + fn else None,
            "support": int(confusion[i].sum()),
        }

    # closed-loop-ish: hysteresis over predicted probabilities, per test session
    test_sessions = sorted(set(int(s) for s in session_ids[~train]))
    test_rows = np.where(~train)[0]
    test_session_array = session_ids[~train]
    test_true = data["mode"][~train]
    test_prev = prev_idx[test_rows]
    gate_modes = []
    gate_hits = gate_pred = gate_true = 0
    pers_hits = pers_pred = pers_true = 0
    for sess in test_sessions:
        rows_in = np.where(test_session_array == sess)[0]
        smoothed = hysteresis(P[rows_in])
        true_seq = [MODE_ORDER.index(str(test_true[i])) for i in rows_in]
        prev_seq = [int(test_prev[i]) for i in rows_in]
        h, a, b = switch_scores(smoothed, true_seq)
        gate_hits += h; gate_pred += a; gate_true += b
        h, a, b = switch_scores(prev_seq, true_seq)
        pers_hits += h; pers_pred += a; pers_true += b
        gate_modes.extend(smoothed)
    gate_idx = np.array([MODE_ORDER.index(m) for m in gate_modes])
    gate_acc = float((gate_idx == np.array([MODE_ORDER.index(str(m)) for m in test_true])).mean())

    pers_conf = np.zeros((4, 4), dtype=int)
    for t, p in zip(y[~train], prev_idx[~train]):
        pers_conf[t, p] += 1

    # early warning: does P(switch) rise before the mode actually changes?
    current = prev_idx[~train]
    switch_soon = np.zeros(len(current))
    for i in range(len(current) - 1):
        if test_session_array[i] == test_session_array[i + 1] and test_true[i + 1] != test_true[i]:
            switch_soon[i] = 1.0
    p_switch = 1.0 - P[np.arange(len(P)), current]
    order = np.argsort(p_switch)
    ranks = np.empty_like(order, dtype=float)
    ranks[order] = np.arange(1, len(p_switch) + 1)
    n1 = switch_soon.sum()
    n0 = len(switch_soon) - n1
    auc = float((ranks[switch_soon == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0)) if n1 and n0 else None
    brier = float(np.mean((p_switch - switch_soon) ** 2))

    result = {
        "samples": int(len(data["mode"])),
        "weights": {
            "corr": round(corr, 4),
            "rmse": round(rmse, 4),
            "r2_per_state": {s: round(float(v), 4) for s, v in zip(states, r2)},
            "corr_with_state_noise_0.05": round(corr_noisy, 4),
            "r2_with_noise": {s: round(float(v), 4) for s, v in zip(states, r2_noisy)},
            "corr_window5_noise_0.05": round(corr_win, 4),
            "r2_window5_noise": {s: round(float(v), 4) for s, v in zip(states, r2_win)},
            "learned": {c: {s: round(float(w_hat[i, j]), 4) for j, s in enumerate(states)}
                        for i, c in enumerate(("explicit", "task", "text"))},
        },
        "gate": {
            "accuracy": round(accuracy, 4),
            "persistence_baseline": round(persistence, 4),
            "macro_f1": macro_f1(confusion),
            "persistence_macro_f1": macro_f1(pers_conf),
            "per_class": per_class,
            "confusion": confusion.tolist(),
            "hysteresis_accuracy": round(gate_acc, 4),
            "switch_precision": round(gate_hits / gate_pred, 4) if gate_pred else None,
            "switch_recall": round(gate_hits / gate_true, 4) if gate_true else None,
            "switches_true": gate_true,
            "switches_gate": gate_pred,
            "persistence_switch_recall": round(pers_hits / pers_true, 4) if pers_true else None,
            "early_warning_auc": round(auc, 4) if auc is not None else None,
            "early_warning_brier": round(brier, 4),
            "switch_base_rate": round(float(switch_soon.mean()), 4),
        },
    }
    Path("out/adaptive_learned.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
