"""Optional embedding provider for semantic memory recall.

The engine is fully usable without this module.  When disabled, memory recall
stays lexical + ACT-R.  When enabled, each memory can carry a vector and recall
uses the larger of lexical relevance and cosine similarity.

Provider is OpenAI-compatible (``POST <base_url>/embeddings``).  Failures are
fail-open: the caller keeps lexical retrieval and the request is not broken.
"""

from __future__ import annotations

import json
import math
import os
import threading
import time
import urllib.error
import urllib.request
from typing import Any, Dict, Iterable, List, Optional, Sequence

_CACHE: Dict[tuple, List[float]] = {}
_LOCK = threading.Lock()


def _text(value: Any) -> str:
    return " ".join(str(value or "").split()).strip()


def enabled(cfg: Optional[Dict[str, Any]]) -> bool:
    return bool((cfg or {}).get("enabled", False))


def _key(cfg: Dict[str, Any], text: str) -> tuple:
    return (
        str(cfg.get("provider", "openai")),
        str(cfg.get("base_url", "")),
        str(cfg.get("model", "")),
        text,
    )


def _api_key(cfg: Dict[str, Any]) -> str:
    name = str(cfg.get("api_key_env") or "CHUBBYFISH_EMBEDDING_API_KEY")
    return os.environ.get(name) or os.environ.get("OPENAI_API_KEY") or ""


_LOCAL_MODELS: Dict[tuple, Any] = {}


def _local_model(cfg: Dict[str, Any]):
    try:
        from fastembed import TextEmbedding
    except Exception:
        return None
    key = (
        str(cfg.get("model") or "BAAI/bge-small-zh-v1.5"),
        str(cfg.get("cache_dir") or "models/embedding"),
        int(cfg.get("threads", 2) or 2),
    )
    with _LOCK:
        model = _LOCAL_MODELS.get(key)
    if model is not None:
        return model
    try:
        model = TextEmbedding(
            model_name=key[0],
            cache_dir=key[1],
            threads=key[2],
        )
    except Exception:
        return None
    with _LOCK:
        _LOCAL_MODELS[key] = model
    return model


def _request_local(cfg: Dict[str, Any], texts: List[str]) -> List[Optional[List[float]]]:
    model = _local_model(cfg)
    if model is None:
        return [None] * len(texts)
    try:
        vectors = list(model.embed(texts))
    except Exception:
        return [None] * len(texts)
    out: List[Optional[List[float]]] = []
    for vector in vectors:
        try:
            values = vector.tolist() if hasattr(vector, "tolist") else list(vector)
            out.append([float(x) for x in values])
        except (TypeError, ValueError):
            out.append(None)
    return out


def _request(cfg: Dict[str, Any], texts: List[str]) -> List[Optional[List[float]]]:
    if str(cfg.get("provider", "openai")).lower() == "local":
        return _request_local(cfg, texts)
    base = str(cfg.get("base_url") or "https://api.openai.com/v1").rstrip("/")
    key = _api_key(cfg)
    if not key:
        return [None] * len(texts)
    payload = json.dumps({
        "model": str(cfg.get("model") or "text-embedding-3-small"),
        "input": texts,
    }).encode("utf-8")
    req = urllib.request.Request(
        base + "/embeddings",
        data=payload,
        headers={
            "content-type": "application/json",
            "authorization": "Bearer " + key,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=float(cfg.get("timeout_s", 5.0))) as response:
            data = json.loads(response.read().decode("utf-8"))
    except (OSError, ValueError, urllib.error.URLError):
        return [None] * len(texts)
    out: List[Optional[List[float]]] = [None] * len(texts)
    for item in data.get("data") or []:
        try:
            index = int(item.get("index", 0))
            vector = [float(x) for x in item.get("embedding") or []]
        except (TypeError, ValueError):
            continue
        if 0 <= index < len(out) and vector:
            out[index] = vector
    return out


def embed_texts(cfg: Optional[Dict[str, Any]], texts: Iterable[str]) -> List[Optional[List[float]]]:
    """Return one vector per input; ``None`` means unavailable (fail-open)."""
    cfg = dict(cfg or {})
    if not enabled(cfg):
        return [None for _ in texts]
    values = [_text(text) for text in texts]
    out: List[Optional[List[float]]] = [None] * len(values)
    missing: List[str] = []
    for index, value in enumerate(values):
        if not value:
            continue
        with _LOCK:
            cached = _CACHE.get(_key(cfg, value))
        if cached is not None:
            out[index] = cached
        elif value not in missing:
            missing.append(value)
    if missing:
        batch = int(cfg.get("batch_size", 32) or 32)
        for start in range(0, len(missing), max(1, batch)):
            chunk = missing[start:start + max(1, batch)]
            vectors = _request(cfg, chunk)
            for text, vector in zip(chunk, vectors):
                if vector is None:
                    continue
                with _LOCK:
                    _CACHE[_key(cfg, text)] = vector
                    limit = int(cfg.get("cache_size", 256) or 256)
                    while len(_CACHE) > limit:
                        _CACHE.pop(next(iter(_CACHE)))
                for index, value in enumerate(values):
                    if value == text:
                        out[index] = vector
    return out


def cosine(a: Optional[Sequence[float]], b: Optional[Sequence[float]]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(float(x) * float(y) for x, y in zip(a, b))
    na = math.sqrt(sum(float(x) * float(x) for x in a))
    nb = math.sqrt(sum(float(y) * float(y) for y in b))
    if na <= 1e-9 or nb <= 1e-9:
        return 0.0
    return max(-1.0, min(1.0, dot / (na * nb)))


def clear_cache() -> None:
    with _LOCK:
        _CACHE.clear()
