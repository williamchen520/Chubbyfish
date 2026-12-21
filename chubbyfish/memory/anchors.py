"""Conservative exact-anchor extraction for memory retrieval.

Anchors are technical strings that should survive compression and be easy to
match exactly: paths, URLs, commands in backticks, error codes, versions and
long identifiers.  Only hashes are persisted; the plaintext remains in the
encrypted memory text.
"""

from __future__ import annotations

import hashlib
import re
from typing import Iterable, List, Optional, Sequence, Set

_BACKTICK = re.compile(r"`([^`\n]{1,160})`")
_PATH = re.compile(
    r"(?<![A-Za-z0-9])(?:"
    r"https?://[^\s，。；;）)]+"
    r"|[A-Za-z]:[\\/][^\s，。；;）)]+"
    r"|/[\w.@+\-]+(?:/[\w.@+\-]+)+"
    r"|[\w.@+\-]+(?:[\\/][\w.@+\-]+)+"
    r"|%[A-Za-z_][A-Za-z0-9_]*%"
    r")"
)
_ERROR_CODE = re.compile(r"\b(?:ERR|WARN|HTTP|SQLITE|E|W)_[A-Za-z0-9_]+\b")
_UPPER_CODE = re.compile(r"\b[A-Z][A-Z0-9]*_[A-Z0-9_]+\b")
_VERSION = re.compile(r"\bv?\d+\.\d+(?:\.\d+){0,2}\b")
_IP = re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b")
_PORT = re.compile(r"(?:端口|port)\s*[:：=]?\s*(\d{2,5})\b", re.I)
_HEX = re.compile(r"\b(?:0x[0-9a-fA-F]+|[A-Fa-f0-9]{8,64})\b")
_FILENAME = re.compile(r"\b[A-Za-z_][A-Za-z0-9_]*\.[A-Za-z0-9_]+\b")



def normalize_anchor(value: object) -> str:
    text = str(value or "").strip().strip("`\"'“”‘’")
    text = text.strip("，。；;:：,.")
    return text.replace("\\", "/").lower()


def extract_anchors(text: str, limit: int = 32) -> List[str]:
    value = str(text or "")
    found: List[str] = []
    for pattern in (_BACKTICK, _PATH, _ERROR_CODE, _UPPER_CODE, _VERSION, _HEX, _FILENAME, _IP, _PORT):
        for match in pattern.finditer(value):
            raw = match.group(1) if match.lastindex else match.group(0)
            if _BACKTICK is pattern:
                # Backticked commands/paths are already explicit anchors.
                pass
            for part in re.split(r"[\s，。；;、]+", raw):
                anchor = normalize_anchor(part)
                if len(anchor) >= 3 and any(ch.isascii() and (ch.isalnum() or ch in "_./:%#-+@") for ch in anchor):
                    found.append(anchor)
    # Preserve order while deduplicating.
    seen: Set[str] = set()
    result: List[str] = []
    for anchor in found:
        if anchor not in seen:
            seen.add(anchor)
            result.append(anchor)
            if len(result) >= limit:
                break
    return result


def anchor_hash(value: object) -> str:
    return hashlib.sha256(normalize_anchor(value).encode("utf-8")).hexdigest()[:24]


def hash_anchors(values: Iterable[object]) -> List[str]:
    seen: Set[str] = set()
    result: List[str] = []
    for value in values:
        normalized = normalize_anchor(value)
        if not normalized or normalized in seen:
            continue
        seen.add(normalized)
        result.append(anchor_hash(normalized))
    return result


def row_anchor_hashes(row: dict, text: Optional[str] = None) -> List[str]:
    stored = row.get("anchor_hashes")
    if isinstance(stored, list) and stored:
        return [str(value) for value in stored]
    return hash_anchors(extract_anchors(text if text is not None else str(row.get("text", ""))))


def anchor_hits(query: str, row_hashes: Sequence[str]) -> int:
    query_hashes = set(hash_anchors(extract_anchors(query)))
    if not query_hashes:
        return 0
    return len(query_hashes.intersection({str(value) for value in row_hashes}))
