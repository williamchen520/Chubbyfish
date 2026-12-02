"""In-process plugin manifest registry.

This does not load third-party code.  It only records validated manifests so
the host can discover capabilities and audit plugin versions.
"""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

from .plugin_api import ObservationError, validate_manifest


class PluginRegistry:
    def __init__(self):
        self._lock = threading.RLock()
        self._plugins: Dict[str, Dict[str, Any]] = {}

    def register(self, manifest: Any) -> Dict[str, Any]:
        row = validate_manifest(manifest)
        with self._lock:
            if row["plugin_id"] in self._plugins:
                raise ObservationError(f"duplicate plugin_id: {row['plugin_id']}")
            self._plugins[row["plugin_id"]] = row
        return row

    def load_directory(self, path: str | Path) -> List[Dict[str, Any]]:
        loaded = []
        for file in sorted(Path(path).glob("*.json")):
            with file.open(encoding="utf-8") as handle:
                loaded.append(self.register(json.load(handle)))
        return loaded

    def get(self, plugin_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            row = self._plugins.get(plugin_id)
            return dict(row) if row else None

    def list(self) -> List[Dict[str, Any]]:
        with self._lock:
            return [dict(row) for row in self._plugins.values()]

    def remove(self, plugin_id: str) -> bool:
        with self._lock:
            return self._plugins.pop(plugin_id, None) is not None


class ManifestWatcher:
    """Detect manifest directory changes and rebuild a fresh registry."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self._snapshot = self._scan()

    def _scan(self) -> Dict[str, tuple]:
        rows = {}
        if self.path.is_dir():
            for file in sorted(self.path.glob("*.json")):
                stat = file.stat()
                rows[file.name] = (stat.st_mtime_ns, stat.st_size)
        return rows

    def changed(self) -> bool:
        return self._scan() != self._snapshot

    def reload(self) -> "PluginRegistry":
        registry = PluginRegistry()
        if self.path.is_dir():
            registry.load_directory(self.path)
        self._snapshot = self._scan()
        return registry
