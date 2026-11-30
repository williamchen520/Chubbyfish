"""Pluggable policy backends: identical interface, hot-swappable implementation."""

from __future__ import annotations

from typing import List, Protocol, runtime_checkable

from ..config import Config
from ..types import PolicyFeatures


@runtime_checkable
class PolicyBackend(Protocol):
    """A backend only has to turn features into one logit per behaviour."""

    name: str

    def logits(self, feats: PolicyFeatures, cfg: Config) -> List[float]:  # pragma: no cover
        ...


__all__ = ["PolicyBackend"]
