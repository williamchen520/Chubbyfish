"""Estimate the trait -> act weights W and per-persona traits from the logs.

Two questions:

1. Can W be recovered from 20 personas x 300 turns?  (calibration)
2. Given W, can each persona's trait vector be recovered?  (audit mode)

Run after generate_personas.py:
    python research/stat_model/estimate_from_logs.py
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from chubbyfish.affect import AffectModel, AffectState
from chubbyfish.config import contracts_dir, load_config
from chubbyfish.types import TRAITS


def softmax(z):
    z = z - z.max(axis=-1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis=-1, keepdims=True)


def load_logs(path: Path, affect_names, max_turns: int = 0):
    with path.open(encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    if max_turns:
        rows = [r for r in rows if int(r["turn"]) < max_turns]
    personas = sorted({r["persona"] for r in rows})
    scenarios = sorted({r["scenario"] for r in rows})
    behaviors = sorted({r["behavior"] for r in rows})
    model = AffectModel(load_config(contracts_dir() / "personalities" / "chubby_calm.json").affect_cfg)

    persona_index = {p: i for i, p in enumerate(personas)}
    scenario_index = {s: i for i, s in enumerate(scenarios)}
    behavior_index = {b: i for i, b in enumerate(behaviors)}

    traits = np.zeros((len(rows), 5))
    affect = np.zeros((len(rows), len(affect_names)))
    pidx = np.zeros(len(rows), dtype=int)
    sidx = np.zeros(len(rows), dtype=int)
    acts = np.zeros(len(rows), dtype=int)
    for n, row in enumerate(rows):
        traits[n] = [float(row[f"t_{t}"]) for t in TRAITS]
        state = AffectState(float(row["valence"]), float(row["arousal"]))
        affect[n] = model.features(state, affect_names)
        pidx[n] = persona_index[row["persona"]]
        sidx[n] = scenario_index[row["scenario"]]
        acts[n] = behavior_index[row["behavior"]]

    X = np.hstack([traits, affect])
    return X, pidx, sidx, acts, personas, scenarios, behaviors, traits


def fit(X, sidx, acts, n_scen, steps=1200, lr=0.05, l2=1e-3):
    n, k = X.shape
    B = int(acts.max()) + 1
    beta = np.zeros((n_scen, B))
    W = np.zeros((k, B))
    mb = np.zeros_like(beta); vb = np.zeros_like(beta)
    mw = np.zeros_like(W); vw = np.zeros_like(W)
    Y = np.eye(B)[acts]
    for step in range(1, steps + 1):
        P = softmax(beta[sidx] + X @ W)
        G = (P - Y) / n
        gb = np.zeros_like(beta)
        np.add.at(gb, sidx, G)
        gw = X.T @ G + l2 * W
        for m, v, g, p in ((mb, vb, gb, beta), (mw, vw, gw, W)):
            m *= 0.9; m += 0.1 * g
            v *= 0.999; v += 0.001 * g * g
            p -= lr * (m / (1 - 0.9**step)) / (np.sqrt(v / (1 - 0.999**step)) + 1e-8)
    return beta, W


def accuracy(X, sidx, acts, beta, W):
    return float((softmax(beta[sidx] + X @ W).argmax(axis=1) == acts).mean())


def fit_persona_traits(traits, pidx, sidx, acts, beta, W_trait, V, n_personas, steps=600, lr=0.08):
    n, k = traits.shape
    theta = np.full((n_personas, k), 0.5)
    B = beta.shape[1]
    Y = np.eye(B)[acts]
    for step in range(1, steps + 1):
        P = softmax(beta[sidx] + theta[pidx] @ W_trait + V)
        G = (P - Y)
        grad_b = np.zeros((n_personas, B))
        np.add.at(grad_b, pidx, G)
        counts = np.bincount(pidx, minlength=n_personas)[:, None]
        grad = (grad_b / counts) @ W_trait.T + 0.01 * (theta - 0.5)
        theta -= lr * grad
    return theta


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--logs", default="out/persona_logs.csv")
    ap.add_argument("--out", default="out/persona_estimate.json")
    ap.add_argument("--max-turns", type=int, default=0, help="power control: keep turns < N")
    args = ap.parse_args()

    cfg = load_config(contracts_dir() / "personalities" / "chubby_calm.json")
    affect_names = list(cfg.modulation["affect_features"])
    X, pidx, sidx, acts, personas, scenarios, behaviors, traits = load_logs(
        Path(args.logs), affect_names, args.max_turns
    )
    gain = float(cfg.modulation.get("trait_gain", 1.0))
    W_truth = np.array([[cfg.modulation["trait_matrix"][t].get(b, 0.0) for b in behaviors]
                        for t in TRAITS]) * gain
    V_truth = np.array([[cfg.modulation["affect_matrix"][a].get(b, 0.0) for b in behaviors]
                        for a in affect_names])

    # ground-truth intercepts: scenario base logits (trait centring goes into beta)
    beta_truth = np.array([[cfg.scenario(s)["base_logits"][b] for b in behaviors] for s in scenarios])
    beta_truth = beta_truth - 0.5 * (W_truth.sum(axis=0))[None, :]

    n = len(acts)
    split = int(0.8 * n)
    beta_hat, W_hat = fit(X[:split], sidx[:split], acts[:split], len(scenarios))
    corr = float(np.corrcoef(W_hat.ravel(), np.vstack([W_truth, V_truth]).ravel())[0, 1])
    rmse = float(np.sqrt(np.mean((W_hat - np.vstack([W_truth, V_truth])) ** 2)))
    acc_hat = accuracy(X[split:], sidx[split:], acts[split:], beta_hat, W_hat)
    acc_true = accuracy(X[split:], sidx[split:], acts[split:], beta_truth,
                        np.vstack([W_truth, V_truth]))

    theta_hat = fit_persona_traits(
        traits, pidx, sidx, acts, beta_truth, W_truth, X[:, 5:] @ V_truth, len(personas)
    )
    true_persona = np.array([[float(traits[pidx == p][0][i]) for i in range(5)] for p in range(len(personas))])
    theta_corr = float(np.corrcoef(theta_hat.ravel(), true_persona.ravel())[0, 1])
    theta_rmse = float(np.sqrt(np.mean((theta_hat - true_persona) ** 2)))

    theta_hat2 = fit_persona_traits(
        traits, pidx, sidx, acts, beta_hat, W_hat[:5], X[:, 5:] @ W_hat[5:], len(personas)
    )
    theta_corr2 = float(np.corrcoef(theta_hat2.ravel(), true_persona.ravel())[0, 1])

    per_trait = {
        name: round(float(np.corrcoef(W_hat[i], W_truth[i])[0, 1]), 3)
        for i, name in enumerate(TRAITS)
    }

    result = {
        "rows": int(n),
        "personas": len(personas),
        "turns_per_persona": int(n / len(personas)),
        "calibration": {
            "W_corr": round(corr, 4),
            "W_rmse": round(rmse, 4),
            "holdout_accuracy_fit": round(acc_hat, 4),
            "holdout_accuracy_truth": round(acc_true, 4),
            "chance": round(1 / len(behaviors), 4),
            "per_trait_W_corr": per_trait,
        },
        "audit_mode": {
            "theta_corr_truth_W": round(theta_corr, 4),
            "theta_rmse_truth_W": round(theta_rmse, 4),
            "theta_corr_estimated_W": round(theta_corr2, 4),
        },
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
