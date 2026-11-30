"""Simulation check for the Chubbyfish state-space personality model.

Three questions, one script:

1. Can the trait -> act weights W be recovered from observed acts?
2. Can a slowly drifting trait vector be recovered window by window?
3. Does a static fit lose enough likelihood to make the drift detectable?

Run: python research/stat_model/recover.py
"""

from __future__ import annotations

import json

import numpy as np

S, B, K, E = 4, 8, 5, 2
rng = np.random.default_rng(7)


def softmax(z):
    z = z - z.max(axis=-1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis=-1, keepdims=True)


def sample_affect(T):
    """Discretised OU process with kappa=0.35, unit stationary variance."""
    kappa, sigma = 0.35, 0.8
    decay = np.exp(-kappa)
    noise = sigma * np.sqrt(1 - decay**2)
    e = np.zeros((T, E))
    for t in range(1, T):
        e[t] = decay * e[t - 1] + noise * rng.normal(size=E)
    return e


def generate(theta_path, W, beta, V, e, s):
    """theta_path: (T,K) trait at each step; s: (T,) scenario index."""
    logits = beta[s] + np.einsum("tk,kb->tb", theta_path, W) + np.einsum("te,eb->tb", e, V)
    probs = softmax(logits)
    u = rng.random(len(s))
    acts = (probs.cumsum(axis=1) < u[:, None]).sum(axis=1)
    acts = np.clip(acts, 0, B - 1)
    return acts, probs


def fit(acts, s, theta, e, V, steps=600, lr=0.05, l2=1e-3):
    """Fit beta (S,B) and W (K,B) by Adam on the multinomial log-likelihood."""
    beta = np.zeros((S, B))
    W = np.zeros((K, B))
    mb = np.zeros_like(beta); vb = np.zeros_like(beta)
    mw = np.zeros_like(W); vw = np.zeros_like(W)
    onehot = np.eye(B)[acts]
    for step in range(1, steps + 1):
        logits = beta[s] + theta @ W + e @ V
        P = softmax(logits)
        G = (P - onehot) / len(acts)
        gb = np.zeros_like(beta)
        np.add.at(gb, s, G)
        gw = theta.T @ G + l2 * W
        for m, v, g, p in ((mb, vb, gb, beta), (mw, vw, gw, W)):
            m *= 0.9; m += 0.1 * g
            v *= 0.999; v += 0.001 * g * g
            mhat = m / (1 - 0.9**step)
            vhat = v / (1 - 0.999**step)
            p -= lr * mhat / (np.sqrt(vhat) + 1e-8)
    return beta, W


def accuracy(acts, s, theta, e, V, beta, W):
    P = softmax(beta[s] + theta @ W + e @ V)
    return float((P.argmax(axis=1) == acts).mean())


def main() -> int:
    T = 6000
    theta_true = rng.normal(0, 0.7, size=K)
    theta0 = theta_true.copy()
    W_true = rng.normal(0, 0.6, size=(K, B))
    beta_true = rng.normal(0, 1.0, size=(S, B))
    V_true = rng.normal(0, 0.35, size=(E, B))
    e = sample_affect(T)
    s = rng.integers(0, S, size=T)

    # -- 1. static recovery -------------------------------------------------
    # W is identified by *between-person* variation: a single persona with a
    # constant trait vector would leave W confounded with the scenario
    # intercepts.  Twenty-four personas, centred traits.
    personas, per_persona = 24, 400
    thetas = rng.normal(0, 0.7, size=(personas, K))
    thetas -= thetas.mean(axis=0, keepdims=True)
    acts_list, s_list, e_list, theta_list = [], [], [], []
    for p in range(personas):
        ep = sample_affect(per_persona)
        sp = rng.integers(0, S, size=per_persona)
        ap, _ = generate(np.tile(thetas[p], (per_persona, 1)), W_true, beta_true, V_true, ep, sp)
        acts_list.append(ap); s_list.append(sp); e_list.append(ep)
        theta_list.append(np.tile(thetas[p], (per_persona, 1)))
    acts = np.concatenate(acts_list)
    s_all = np.concatenate(s_list)
    e_all = np.concatenate(e_list)
    theta_all = np.concatenate(theta_list)

    split = int(0.85 * len(acts))
    beta_hat, W_hat = fit(acts[:split], s_all[:split], theta_all[:split], e_all[:split], V_true)
    corr = float(np.corrcoef(W_hat.ravel(), W_true.ravel())[0, 1])
    rmse = float(np.sqrt(np.mean((W_hat - W_true) ** 2)))
    acc_holdout = accuracy(acts[split:], s_all[split:], theta_all[split:], e_all[split:], V_true, beta_hat, W_hat)
    acc_truth = accuracy(acts[split:], s_all[split:], theta_all[split:], e_all[split:], V_true, beta_true, W_true)

    # -- 2. drift recovery --------------------------------------------------
    drift = np.array([0.9, -0.6, 0.2, 0.0, 0.4]) / np.linalg.norm([0.9, -0.6, 0.2, 0.0, 0.4])
    theta_path = theta0[None, :] + (np.arange(T)[:, None] / T) * 0.8 * drift[None, :]
    acts_drift, _ = generate(theta_path, W_true, beta_true, V_true, e, s)

    windows = 12
    size = T // windows
    est, true_path = [], []
    for w in range(windows):
        lo, hi = w * size, (w + 1) * size
        _, Ww = fit(acts_drift[lo:hi], s[lo:hi], theta_path[lo:hi], e[lo:hi], V_true, steps=250)
        # fit theta for the window with W fixed at truth (isolates the drift)
        theta_w = theta0.copy()
        for _ in range(400):
            logits = beta_true[s[lo:hi]] + theta_w @ W_true + e[lo:hi] @ V_true
            P = softmax(logits)
            G = (P - np.eye(B)[acts_drift[lo:hi]]) / (hi - lo)
            grad = W_true @ G.sum(axis=0) + 0.01 * (theta_w - theta0)
            theta_w -= 0.05 * grad
        est.append(theta_w)
        true_path.append(theta_path[lo:hi].mean(axis=0))
    est = np.array(est); true_path = np.array(true_path)
    drift_corr = float(np.corrcoef(est.ravel(), true_path.ravel())[0, 1])
    drift_rmse = float(np.sqrt(np.mean((est - true_path) ** 2)))
    endpoint_error = float(np.linalg.norm(est[-1] - true_path[-1]))
    start_error = float(np.linalg.norm(est[0] - true_path[0]))

    # -- 3. static vs drift likelihood -------------------------------------
    def mean_ll(theta, acts, s, e):
        P = softmax(beta_true[s] + theta @ W_true + e @ V_true)
        return float(np.mean(np.log(P[np.arange(len(acts)), acts] + 1e-12)))

    ll_static = mean_ll(theta0, acts_drift, s, e)
    ll_true = float(np.mean([
        np.log(softmax(beta_true[s[t]] + theta_path[t] @ W_true + e[t] @ V_true)[acts_drift[t]] + 1e-12)
        for t in range(T)
    ]))

    result = {
        "static_recovery": {
            "W_corr": round(corr, 4),
            "W_rmse": round(rmse, 4),
            "holdout_accuracy_fit": round(acc_holdout, 4),
            "holdout_accuracy_true": round(acc_truth, 4),
        },
        "drift_recovery": {
            "window_corr": round(drift_corr, 4),
            "window_rmse": round(drift_rmse, 4),
            "start_error": round(start_error, 4),
            "endpoint_error": round(endpoint_error, 4),
            "true_endpoint_shift": 0.8,
        },
        "likelihood": {
            "mean_ll_static": round(ll_static, 4),
            "mean_ll_true_drift": round(ll_true, 4),
            "nats_lost_per_step": round(ll_true - ll_static, 4),
        },
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
