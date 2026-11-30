"""Offline training of the Route B MLP policy head (numpy only).

    python train/train_mlp.py --data out/chubby_dataset.npz --out out/mlp_policy.npz

The head learns the *distribution* produced by Route A (KL divergence), not a
hard label, so it keeps the "exceptions are normal" property of the table
version.  Weights are frozen after training; the online path only runs forward
passes.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Dict, Tuple

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def softmax(z: np.ndarray) -> np.ndarray:
    z = z - z.max(axis=1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis=1, keepdims=True)


def init_params(d_in: int, h1: int, h2: int, d_out: int, rng: np.random.Generator) -> Dict[str, np.ndarray]:
    def xavier(fan_in: int, fan_out: int) -> np.ndarray:
        return rng.normal(0.0, np.sqrt(2.0 / (fan_in + fan_out)), size=(fan_in, fan_out))

    return {
        "W1": xavier(d_in, h1), "b1": np.zeros(h1),
        "W2": xavier(h1, h2), "b2": np.zeros(h2),
        "W3": xavier(h2, d_out), "b3": np.zeros(d_out),
    }


def forward(p: Dict[str, np.ndarray], X: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    h1 = np.tanh(X @ p["W1"] + p["b1"])
    h2 = np.tanh(h1 @ p["W2"] + p["b2"])
    z = h2 @ p["W3"] + p["b3"]
    return h1, h2, z


def loss_and_grads(
    p: Dict[str, np.ndarray], X: np.ndarray, P: np.ndarray, l2: float
) -> Tuple[float, Dict[str, np.ndarray]]:
    n = X.shape[0]
    h1, h2, z = forward(p, X)
    Q = softmax(z)
    logq = np.log(np.clip(Q, 1e-12, 1.0))
    kl = float(np.sum(P * (np.log(np.clip(P, 1e-12, 1.0)) - logq)) / n)
    reg = 0.5 * l2 * sum(float(np.sum(p[k] ** 2)) for k in ("W1", "W2", "W3"))
    loss = kl + reg

    dz = (Q - P) / n                      # dKL/dlogits
    g: Dict[str, np.ndarray] = {}
    g["W3"] = h2.T @ dz + l2 * p["W3"]
    g["b3"] = dz.sum(axis=0)
    dh2 = (dz @ p["W3"].T) * (1.0 - h2 ** 2)
    g["W2"] = h1.T @ dh2 + l2 * p["W2"]
    g["b2"] = dh2.sum(axis=0)
    dh1 = (dh2 @ p["W2"].T) * (1.0 - h1 ** 2)
    g["W1"] = X.T @ dh1 + l2 * p["W1"]
    g["b1"] = dh1.sum(axis=0)
    return loss, g


def evaluate(p: Dict[str, np.ndarray], X: np.ndarray, P: np.ndarray) -> Dict[str, float]:
    _, _, z = forward(p, X)
    Q = softmax(z)
    kl = float(np.mean(np.sum(P * (np.log(np.clip(P, 1e-12, 1.0)) - np.log(np.clip(Q, 1e-12, 1.0))), axis=1)))
    top1 = float(np.mean(Q.argmax(axis=1) == P.argmax(axis=1)))
    # Calibration of the *distribution*, not of a hard label: how close is the
    # student's confidence to the teacher's probability for the same branch?
    idx = Q.argmax(axis=1)
    teacher_p = P[np.arange(len(P)), idx]
    pred_p = Q[np.arange(len(Q)), idx]
    prob_gap = float(np.mean(np.abs(pred_p - teacher_p)))
    return {
        "kl": round(kl, 6),
        "top1_agreement": round(top1, 4),
        "mean_abs_prob_error": round(prob_gap, 4),
        "mean_max_prob": round(float(pred_p.mean()), 4),
        "mean_teacher_prob": round(float(teacher_p.mean()), 4),
    }


def train(
    X: np.ndarray,
    P: np.ndarray,
    hidden: Tuple[int, int] = (32, 32),
    epochs: int = 300,
    batch: int = 128,
    lr: float = 1e-3,
    l2: float = 1e-5,
    seed: int = 0,
    patience: int = 30,
    verbose: bool = True,
) -> Tuple[Dict[str, np.ndarray], Dict[str, object]]:
    rng = np.random.default_rng(seed)
    n, d_in = X.shape
    d_out = P.shape[1]
    idx = rng.permutation(n)
    n_val = max(1, int(0.15 * n))
    val_idx, tr_idx = idx[:n_val], idx[n_val:]
    Xtr, Ptr = X[tr_idx], P[tr_idx]
    Xva, Pva = X[val_idx], P[val_idx]

    mean = Xtr.mean(axis=0)
    std = Xtr.std(axis=0)
    std[std < 1e-8] = 1.0
    Xtr_s, Xva_s = (Xtr - mean) / std, (Xva - mean) / std

    p = init_params(d_in, hidden[0], hidden[1], d_out, rng)
    m = {k: np.zeros_like(v) for k, v in p.items()}
    v = {k: np.zeros_like(vv) for k, vv in p.items()}
    b1, b2, eps = 0.9, 0.999, 1e-8

    best_kl, best_epoch, best = float("inf"), 0, {k: vv.copy() for k, vv in p.items()}
    history = []
    t0 = time.time()
    for epoch in range(1, epochs + 1):
        perm = rng.permutation(len(tr_idx))
        for start in range(0, len(perm), batch):
            sel = perm[start:start + batch]
            _, g = loss_and_grads(p, Xtr_s[sel], Ptr[sel], l2)
            for k in p:
                m[k] = b1 * m[k] + (1 - b1) * g[k]
                v[k] = b2 * v[k] + (1 - b2) * (g[k] ** 2)
                mhat = m[k] / (1 - b1 ** epoch)
                vhat = v[k] / (1 - b2 ** epoch)
                p[k] -= lr * mhat / (np.sqrt(vhat) + eps)

        val = evaluate(p, Xva_s, Pva)
        history.append({"epoch": epoch, **val})
        if val["kl"] < best_kl - 1e-7:
            best_kl, best_epoch = val["kl"], epoch
            best = {k: vv.copy() for k, vv in p.items()}
        if verbose and (epoch == 1 or epoch % 20 == 0):
            print(f"epoch {epoch:3d}  val_kl={val['kl']:.6f}  top1={val['top1_agreement']:.3f}")
        if epoch - best_epoch >= patience:
            if verbose:
                print(f"early stop at epoch {epoch} (best {best_epoch})")
            break

    best["feat_mean"] = mean
    best["feat_std"] = std
    meta = {
        "best_epoch": best_epoch,
        "val": evaluate(best, Xva_s, Pva),
        "train_samples": int(len(tr_idx)),
        "val_samples": int(len(val_idx)),
        "hidden": list(hidden),
        "activation": "tanh",
        "loss": "KL(teacher||student) + l2",
        "lr": lr,
        "batch": batch,
        "l2": l2,
        "train_s": round(time.time() - t0, 2),
        "param_count": int(sum(v.size for k, v in best.items() if k.startswith("W") or k.startswith("b"))),
        "history_tail": history[-5:],
    }
    return best, meta


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="out/chubby_dataset.npz")
    ap.add_argument("--out", default="out/mlp_policy.npz")
    ap.add_argument("--hidden", default="48,48")
    ap.add_argument("--epochs", type=int, default=300)
    ap.add_argument("--lr", type=float, default=1e-3)
    ap.add_argument("--batch", type=int, default=128)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--metrics", default="out/mlp_metrics.json")
    args = ap.parse_args()

    data = np.load(args.data)
    X, Y = data["X"], data["Y"]
    ds_meta = json.loads(str(data["meta"]))
    hidden = tuple(int(x) for x in args.hidden.split(","))
    params, meta = train(X, Y, hidden=hidden, epochs=args.epochs, lr=args.lr, batch=args.batch, seed=args.seed)

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        out,
        **params,
        n_scenarios=np.array(len(ds_meta["scenarios"])),
        n_behaviors=np.array(len(ds_meta["behaviors"])),
        meta=np.array(json.dumps({**ds_meta, **meta}, ensure_ascii=False)),
    )
    Path(args.metrics).write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({**meta, "weights": str(out)}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
