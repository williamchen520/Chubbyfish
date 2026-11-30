"""Route B: a tiny MLP policy head (numpy-only inference).

Same contract as :class:`chubbyfish.backends.table.TablePolicy`: features in,
one logit per behaviour out.  The weights are trained offline by
``train/train_mlp.py``, frozen into ``.npz`` and never updated online.

Default shape: 24 -> 32 -> 32 -> 6  =  2,086 parameters (~8 KB float32).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

from ..config import Config
from ..types import PolicyFeatures


class MLPPolicy:
    name = "mlp"

    def __init__(self, path: str | Path) -> None:
        try:
            import numpy as np
        except ImportError as exc:  # pragma: no cover
            raise RuntimeError("Route B requires numpy; pip install numpy") from exc
        self._np = np
        self.path = Path(path)
        if not self.path.exists():
            raise FileNotFoundError(f"MLP weights not found: {self.path}")
        data = np.load(self.path)
        self.W1, self.b1 = data["W1"], data["b1"]
        self.W2, self.b2 = data["W2"], data["b2"]
        self.W3, self.b3 = data["W3"], data["b3"]
        self.feat_mean, self.feat_std = data["feat_mean"], data["feat_std"]
        self.n_scenarios = int(data["n_scenarios"])
        self.n_behaviors = int(data["n_behaviors"])
        self.param_count = int(self.W1.size + self.b1.size + self.W2.size + self.b2.size + self.W3.size + self.b3.size)

    def logits(self, feats: PolicyFeatures, cfg: Config) -> List[float]:
        np = self._np
        if len(cfg.behaviors) != self.n_behaviors:
            raise ValueError(
                f"weights expect {self.n_behaviors} behaviours, config has {len(cfg.behaviors)}"
            )
        if len(cfg.scenario_ids) != self.n_scenarios:
            raise ValueError(
                f"weights expect {self.n_scenarios} scenarios, config has {len(cfg.scenario_ids)}"
            )
        x = np.asarray(feats.vector(cfg.behaviors, self.n_scenarios), dtype=np.float64)
        if x.shape[0] != self.feat_mean.shape[0]:
            raise ValueError(f"feature dim mismatch: {x.shape[0]} vs {self.feat_mean.shape[0]}")
        x = (x - self.feat_mean) / self.feat_std
        h1 = np.tanh(x @ self.W1 + self.b1)
        h2 = np.tanh(h1 @ self.W2 + self.b2)
        z = h2 @ self.W3 + self.b3
        return [float(v) for v in z]

    def meta(self) -> Dict[str, Any]:
        return {
            "path": str(self.path),
            "param_count": self.param_count,
            "n_scenarios": self.n_scenarios,
            "n_behaviors": self.n_behaviors,
            "layers": [self.W1.shape[0], self.W1.shape[1], self.W2.shape[1], self.W3.shape[1]],
        }
