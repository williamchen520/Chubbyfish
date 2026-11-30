"""Field-level redaction for text that reaches audit or memory storage.

We keep the sentence readable (the model still needs the promise/boundary), but
mask credentials and direct identifiers. This is deliberately narrower than
encryption: no key management, and no loss of recall for ordinary Chinese text.
"""

from __future__ import annotations

import os
import re
from typing import Tuple

Pattern = Tuple[str, re.Pattern]

PATTERNS: Tuple[Pattern, ...] = (
    ("api_key", re.compile(r"\bsk-[A-Za-z0-9_-]{8,}\b")),
    ("github_token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{8,}\b")),
    ("slack_token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{8,}\b")),
    ("bearer", re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]{8,}")),
    ("email", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
    ("phone", re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")),
    ("id_card", re.compile(r"(?<!\d)\d{17}[\dXx](?!\d)")),
    ("hex_secret", re.compile(r"\b[A-Fa-f0-9]{32,}\b")),
)


def redact_text(text: str, enabled: bool | None = None) -> str:
    if not text:
        return text
    if enabled is None:
        enabled = os.environ.get("CHUBBYFISH_REDACT", "1") != "0"
    if not enabled:
        return text
    value = str(text)
    for kind, pattern in PATTERNS:
        value = pattern.sub(f"[redacted:{kind}]", value)
    return value
