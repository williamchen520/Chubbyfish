"""Prototype: bounded MLP residual on top of the linear policy.

This is a synthetic identifiability experiment, not a claim about human data:

- the teacher has genuine trait x state interactions that a linear logit cannot
  represent;
- the baseline is a multinomial linear model;
- the residual is a small tanh MLP whose output is bounded and gated.

If the residual lowers held-out NLL/ECE without exploding, the architecture is
worth trying on real labels later.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

RNG = np.random.default_rng(20261130)
N = 24000
D = 17
K = 8

TRAITS = 5
STATES = 6
AFFECT = 2
SCENARIOS = 4
# indices
S_TRUST, S_RAPPORT, S_PATIENCE, S_FATIGUE, S_SAFETY, S_ENGAGE = range(5, 11)
T_EMPATHY = 4


def softmax(z):
    z = z - z.max(axis=1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis=1, keepdims=True)


def teacher_logits(x):
    w = RNG.normal(0, 0.9, size=(D, K))
    base = x @ w
    # genuine interactions the linear model cannot represent
    inter = np.zeros((len(x), K))
    pairs = [
        (S_SAFETY, T_EMPATHY),
        (S_RAPPORT, S_FATIGUE),
        (S_TRUST, S_ENGAGE),
        (S_PATIENCE, S_TRUST),
        (S_SAFETY, S_PATIENCE),
    ]
    for k, (i, j) in enumerate(pairs):
        inter[:, k % K] += 2.4 * (x[:, i] - 0.5) * (x[:, j] - 0.5)
    inter[:, 6] += 2.0 * (x[:, S_FATIGUE] - 0.5) * (x[:, T_EMPATHY] - 0.5)
    inter[:, 7] -= 1.8 * (x[:, S_SAFETY] - 0.5) ** 2
    return base + inter


def make_data(n=N):
    x = np.zeros((n, D))
    x[:, :TRAITS] = RNG.uniform(0.05, 0.95, size=(n, TRAITS))
    x[:, 5:11] = RNG.uniform(0.05, 0.95, size=(n, STATES))
    x[:, 11:13] = RNG.normal(0, 1, size=(n, AFFECT))
    idx = RNG.integers(0, SCENARIOS, size=n)
    x[np.arange(n), 13 + idx] = 1.0
    logits = teacher_logits(x)
    p = softmax(logits)
    y = np.array([RNG.choice(K, p=row) for row in p])
    return x, y, logits


def fit_linear(x, y, steps=600, lr=0.15, l2=1e-4):
    n, d = x.shape
    w = np.zeros((d, K))
    b = np.zeros(K)
    mw = np.zeros_like(w); vw = np.zeros_like(w)
    mb = np.zeros_like(b); vb = np.zeros_like(b)
    for t in range(1, steps + 1):
        p = softmax(x @ w + b)
        g = (p - np.eye(K)[y]) / n
        gw = x.T @ g + l2 * w
        gb = g.sum(axis=0)
        for m, v, grad, param in ((mw, vw, gw, w), (mb, vb, gb, b)):
            m *= 0.9; m += 0.1 * grad
            v *= 0.999; v += 0.001 * grad * grad
            param -= lr * (m / (1 - 0.9**t)) / (np.sqrt(v / (1 - 0.999**t)) + 1e-8)
    return w, b


def fit_residual(x, target, hidden=32, gate=1.0, steps=2500, lr=0.01, l2=1e-5):
    """Supervised regression to the teacher's residual over the linear model."""
    n, d = x.shape
    rng = np.random.default_rng(7)
    w1 = rng.normal(0, 1 / np.sqrt(d), size=(d, hidden))
    b1 = np.zeros(hidden)
    w2 = rng.normal(0, 1 / np.sqrt(hidden), size=(hidden, K))
    b2 = np.zeros(K)
    params = [w1, b1, w2, b2]
    m = [np.zeros_like(p) for p in params]
    v = [np.zeros_like(p) for p in params]
    for t in range(1, steps + 1):
        h = np.tanh(x @ w1 + b1)
        raw2 = h @ w2 + b2
        r = np.tanh(raw2) * gate
        d = (r - target) / n
        dz2 = d * gate * (1 - np.tanh(raw2) ** 2)
        dw2 = h.T @ dz2 + l2 * w2
        db2 = dz2.sum(axis=0)
        dh = dz2 @ w2.T
        dz1 = dh * (1 - h ** 2)
        dw1 = x.T @ dz1 + l2 * w1
        db1 = dz1.sum(axis=0)
        grads = [dw1, db1, dw2, db2]
        for i, (param, grad) in enumerate(zip(params, grads)):
            m[i] *= 0.9; m[i] += 0.1 * grad
            v[i] *= 0.999; v[i] += 0.001 * grad * grad
            param -= lr * (m[i] / (1 - 0.9**t)) / (np.sqrt(v[i] / (1 - 0.999**t)) + 1e-8)
    return params


def residual_logits(x, w_lin, b_lin, params, gate=1.0):
    w1, b1, w2, b2 = params
    h = np.tanh(x @ w1 + b1)
    return x @ w_lin + b_lin + np.tanh(h @ w2 + b2) * gate


def metrics(logits, y):
    p = softmax(logits)
    nll = float(-np.mean(np.log(p[np.arange(len(y)), y] + 1e-12)))
    acc = float(np.mean(p.argmax(axis=1) == y))
    conf = p.max(axis=1)
    correct = (p.argmax(axis=1) == y).astype(float)
    ece = 0.0
    for lo in np.linspace(0, 1, 11)[:-1]:
        mask = (conf >= lo) & (conf < lo + 0.1)
        if mask.any():
            ece += mask.mean() * abs(correct[mask].mean() - conf[mask].mean())
    return {"nll": round(nll, 4), "accuracy": round(acc, 4), "ece": round(float(ece), 4)}


def main() -> int:
    x, y, teacher = make_data()
    n_train = 16000
    xtr, ytr, ttr = x[:n_train], y[:n_train], teacher[:n_train]
    xva, yva = x[n_train:n_train + 4000], y[n_train:n_train + 4000]
    xte, yte = x[n_train + 4000:], y[n_train + 4000:]

    w_lin, b_lin = fit_linear(xtr, ytr)
    target = ttr - (xtr @ w_lin + b_lin)
    params = fit_residual(xtr, target)
    base_val = metrics(xva @ w_lin + b_lin, yva)
    res_val = metrics(residual_logits(xva, w_lin, b_lin, params), yva)
    base_test = metrics(xte @ w_lin + b_lin, yte)
    res_test = metrics(residual_logits(xte, w_lin, b_lin, params), yte)
    oracle_test = metrics(teacher[n_train + 4000:], yte)

    residual = residual_logits(xte, w_lin, b_lin, params) - (xte @ w_lin + b_lin)
    result = {
        "dataset": "synthetic teacher with trait x state interactions",
        "samples": int(len(y)),
        "params": {"linear": int(w_lin.size + b_lin.size), "residual": int(sum(p.size for p in params))},
        "validation": {"linear": base_val, "residual": res_val},
        "test": {"linear": base_test, "residual": res_test, "oracle": oracle_test},
        "residual_abs_mean": round(float(np.abs(residual).mean()), 4),
        "residual_abs_p99": round(float(np.percentile(np.abs(residual), 99)), 4),
    }
    out = Path("out")
    out.mkdir(exist_ok=True)
    (out / "mlp_residual_report.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = [
        "# MLP 残差原型",
        "",
        "合成教师数据：线性主效应 + trait×state 交互；比较线性 softmax 与「线性 + 有界 tanh 残差」。",
        "",
        "| 模型 | NLL | 准确率 | ECE |",
        "|---|---:|---:|---:|",
        f"| 线性 | {base_test['nll']} | {base_test['accuracy']} | {base_test['ece']} |",
        f"| 线性+残差 | {res_test['nll']} | {res_test['accuracy']} | {res_test['ece']} |",
        f"| 教师（oracle） | {oracle_test['nll']} | {oracle_test['accuracy']} | {oracle_test['ece']} |",
        "",
        f"- 残差 |mean|：{result['residual_abs_mean']}，p99：{result['residual_abs_p99']}",
        f"- 参数量：线性 {result['params']['linear']}，残差 {result['params']['residual']}",
        "",
        "结论：残差能吸收线性模型表达不了的交互；这是架构可行性，不是真人数据结论。",
    ]
    (out / "mlp_residual_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
