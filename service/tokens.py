"""Bearer-token file, rotation state and creation."""

from __future__ import annotations

import json
import os
import secrets
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

DEFAULT_TOKEN_PATH = Path.home() / ".dsh" / "chubbyfish" / "sidecar.token"


def _write_secret(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    try:
        os.chmod(temporary, 0o600)
    except OSError:
        pass
    os.replace(temporary, path)


def _token_state_path(path: Path) -> Path:
    return path.with_name(path.name + ".previous.json")


def _read_token_state(path: Path) -> Dict[str, Any]:
    try:
        data = json.loads(_token_state_path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def _load_previous(path: Path) -> List[Dict[str, str]]:
    state = _read_token_state(path)
    now = datetime.now(timezone.utc)
    active = []
    for item in state.get("previous", []):
        if not isinstance(item, dict):
            continue
        token = str(item.get("token", ""))
        expires = str(item.get("expires_at", ""))
        try:
            when = datetime.fromisoformat(expires)
        except ValueError:
            continue
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
        if token and when > now:
            active.append({"token": token, "expires_at": expires})
    return active


def _save_token_state(path: Path, primary: str, previous: List[Dict[str, str]]) -> None:
    _write_secret(_token_state_path(path), json.dumps({
        "primary": primary,
        "previous": previous,
    }, ensure_ascii=False, indent=2) + "\n")


def _load_or_create_token(explicit: Optional[str], path: Path) -> str:
    if explicit is not None:
        return str(explicit)
    env = os.environ.get("CHUBBYFISH_TOKEN")
    if env:
        return env
    try:
        if path.exists():
            token = path.read_text(encoding="utf-8").strip()
            if token:
                return token
        state = _read_token_state(path)
        if state.get("primary"):
            token = str(state["primary"])
            _write_secret(path, token)
            return token
        token = secrets.token_urlsafe(24)
        _write_secret(path, token)
        return token
    except OSError:
        sys.stderr.write(
            "[chubbyfish] could not persist sidecar token; set CHUBBYFISH_TOKEN for clients\n"
        )
        return secrets.token_urlsafe(24)
