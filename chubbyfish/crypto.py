"""Field-level encryption at rest, with a small key-management surface.

Only sensitive text is encrypted (audit `context_summary`, memory `text`);
numeric policy fields stay readable for plotting and debugging.

Key resolution, in order:

1. `CHUBBYFISH_DATA_KEY` (Fernet key, urlsafe base64)
2. `CHUBBYFISH_DATA_KEY_FILE`
3. `~/.dsh/chubbyfish/data.key` (created with 0600 on first use)

Set `CHUBBYFISH_DISABLE_ENCRYPTION=1` for tests or migration only.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Optional

try:  # pragma: no cover - import failure is exercised by deployment, not tests
    from cryptography.fernet import Fernet, InvalidToken
except ImportError:  # pragma: no cover
    Fernet = None  # type: ignore[assignment]
    InvalidToken = Exception  # type: ignore[assignment]

PREFIX = "enc:v1:"
DEFAULT_KEY_PATH = Path.home() / ".dsh" / "chubbyfish" / "data.key"
_key_cache: Optional[bytes] = None
_warned = False


class CryptoError(RuntimeError):
    pass


def _key_path() -> Path:
    override = os.environ.get("CHUBBYFISH_DATA_KEY_FILE")
    return Path(override) if override else DEFAULT_KEY_PATH


def _write_key(path: Path, key: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_bytes(key)
    try:
        os.chmod(temporary, 0o600)
    except OSError:
        pass
    os.replace(temporary, path)


def load_key(create: bool = True) -> Optional[bytes]:
    global _key_cache, _warned
    if os.environ.get("CHUBBYFISH_DISABLE_ENCRYPTION") == "1":
        return None
    if _key_cache is not None:
        return _key_cache
    env = os.environ.get("CHUBBYFISH_DATA_KEY")
    if env:
        _key_cache = env.strip().encode("ascii")
        return _key_cache
    path = _key_path()
    try:
        if path.exists():
            _key_cache = path.read_bytes().strip()
            return _key_cache
        if not create:
            return None
        if Fernet is None:
            raise CryptoError("cryptography is not installed")
        _key_cache = Fernet.generate_key()
        _write_key(path, _key_cache)
        return _key_cache
    except OSError as exc:
        raise CryptoError(f"could not read/write data key: {exc}") from exc


def reset_cache() -> None:
    global _key_cache
    _key_cache = None


def is_encrypted(value: object) -> bool:
    return isinstance(value, str) and value.startswith(PREFIX)


def encrypt_text_with(value: str, key: bytes) -> str:
    if value is None or value == "":
        return value
    if is_encrypted(value):
        return value
    if Fernet is None:
        raise CryptoError("cryptography is not installed")
    token = Fernet(key).encrypt(str(value).encode("utf-8")).decode("ascii")
    return PREFIX + token


def decrypt_text_with(value: str, key: bytes) -> str:
    if not is_encrypted(value):
        return value
    if Fernet is None:
        raise CryptoError("cryptography is not installed")
    try:
        return Fernet(key).decrypt(value[len(PREFIX):].encode("ascii")).decode("utf-8")
    except InvalidToken as exc:
        raise CryptoError("data key does not match this ciphertext") from exc


def encrypt_text(value: str) -> str:
    if value is None or value == "":
        return value
    if is_encrypted(value):
        return value
    key = load_key(create=True)
    if key is None:
        return value
    return encrypt_text_with(value, key)


def decrypt_text(value: str) -> str:
    if not is_encrypted(value):
        return value
    key = load_key(create=False)
    if key is None:
        return value
    return decrypt_text_with(value, key)


def save_key(key: bytes, path: Optional[Path] = None) -> Path:
    target = path or _key_path()
    _write_key(target, key)
    if target == _key_path():
        reset_cache()
    return target
