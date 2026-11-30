"""Estimate W and theta from the B2 real-LLM persona logs.

Compares the model-generated behaviour (48 personas x 60 turns) against the
simulated calibration and the configured weights.

    python research/stat_model/estimate_llm_W.py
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
from chubbyfish.types import TRAITS


def softmax(z):
    z = z - z.max(axis=-1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis=-1, keepdims=True)


def fit(X, sidx, acts, n_scen, n_act, steps=2000, lr=0.05, l2=1e-3):
    n = X.shape[0]
    beta = np.zeros((n_scen, n_act))
    W = np.zeros((X.shape[1], n_act))
    mb = np.zeros_like(beta); vb = np.zeros_like(beta)
    mw = np.zeros_like(W); vw = np.zeros_like(W)
    Y = np.eye(n_act)[acts]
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


def main() -> int:
    cfg = load_config(contracts_dir() / "personalities" / "chubby_calm.json")
    behaviors = list(cfg.behaviors)
    scenarios = list(cfg.scenario_ids)
    summary = json.loads(Path("out/persona_logs_48_summary.json").read_text(encoding="utf-8"))
    trait_of = {p["persona"]: [p["traits"][t] for t in TRAITS] for p in summary["personas"]}

    rows = [json.loads(line) for line in
            Path("out/llm_persona_logs.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    errors = [r for r in rows if r.get("behavior") == "error" or r.get("behavior") not in behaviors]
    rows = [r for r in rows if r.get("behavior") in behaviors]

    personas = sorted({r["persona"] for r in rows})
    pidx = {p: i for i, p in enumerate(personas)}
    X = np.array([trait_of[r["persona"]] for r in rows])
    sidx = np.array([scenarios.index(r["scenario"]) for r in rows])
    acts = np.array([behaviors.index(r["behavior"]) for r in rows])
    pid = np.array([pidx[r["persona"]] for r in rows])

    counts = {b: int((acts == i).sum()) for i, b in enumerate(behaviors)}
    majority = max(counts.values()) / len(acts)

    train = pid < int(0.8 * len(personas))
    beta_hat, W_hat = fit(X[train], sidx[train], acts[train], len(scenarios), len(behaviors))
    acc = accuracy(X[~train], sidx[~train], acts[~train], beta_hat, W_hat)

    gain = float(cfg.modulation.get("trait_gain", 1.0))
    W_truth = np.array([[cfg.modulation["trait_matrix"][t].get(b, 0.0) for b in behaviors]
                        for t in TRAITS]) * gain
    corr = float(np.corrcoef(W_hat.ravel(), W_truth.ravel())[0, 1])
    per_trait = {t: round(float(np.corrcoef(W_hat[i], W_truth[i])[0, 1]), 3)
                 for i, t in enumerate(TRAITS)}
    sign = float(np.mean(np.sign(W_hat) == np.sign(W_truth)))

    # per-persona theta, fixing W_hat and beta_hat
    theta = np.full((len(personas), 5), 0.5)
    Y = np.eye(len(behaviors))[acts]
    for _ in range(800):
        P = softmax(beta_hat[sidx] + theta[pid] @ W_hat)
        G = P - Y
        gb2 = np.zeros((len(personas), len(behaviors)))
        np.add.at(gb2, pid, G)
        cnt = np.bincount(pid, minlength=len(personas))[:, None]
        theta -= 0.08 * ((gb2 / cnt) @ W_hat.T + 0.01 * (theta - 0.5))
    truth_theta = np.array([trait_of[p] for p in personas])
    theta_corr = float(np.corrcoef(theta.ravel(), truth_theta.ravel())[0, 1])
    theta_rmse = float(np.sqrt(np.mean((theta - truth_theta) ** 2)))

    result = {
        "rows_used": len(rows),
        "rows_dropped": len(errors),
        "personas": len(personas),
        "turns_per_persona": round(len(rows) / len(personas), 1),
        "label_counts": counts,
        "majority_baseline": round(majority, 4),
        "holdout_accuracy": round(acc, 4),
        "W_corr": round(corr, 4),
        "W_sign_agreement": round(sign, 4),
        "per_trait_W_corr": per_trait,
        "theta_corr": round(theta_corr, 4),
        "theta_rmse": round(theta_rmse, 4),
        "reference": {"simulated_W_corr": 0.8777, "simulated_theta_corr": 0.876},
    }
    Path("out/llm_persona_estimate.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
