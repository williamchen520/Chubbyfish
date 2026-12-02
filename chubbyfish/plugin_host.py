"""In-process plugin host for the plugin-ready core.

Phase 1 deliberately does not load third-party code.  It validates observations,
enforces limits, and converts them into attention percepts.  Out-of-process
plugins can use the same contract later.
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Tuple

from .plugin_api import ObservationError, observations_to_percepts, validate_observation
from .plugin_registry import PluginRegistry


class PluginHost:
    def __init__(self, registry: PluginRegistry | None = None, max_observations: int = 32):
        self.registry = registry or PluginRegistry()
        self.max_observations = max(1, int(max_observations))

    def ingest(self, raw: Any) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
        if raw is None:
            return [], []
        if not isinstance(raw, list):
            raise ObservationError("observations must be a list")
        if len(raw) > self.max_observations:
            raise ObservationError(f"too many observations (max {self.max_observations})")
        observations = [validate_observation(row) for row in raw]
        return observations, observations_to_percepts(observations)

    def register(self, manifest: Any) -> Dict[str, Any]:
        return self.registry.register(manifest)

    def manifests(self) -> List[Dict[str, Any]]:
        return self.registry.list()

    def status(self) -> Dict[str, Any]:
        return {
            "mode": "in-process",
            "max_observations": self.max_observations,
            "plugins": len(self.registry.list()),
        }
