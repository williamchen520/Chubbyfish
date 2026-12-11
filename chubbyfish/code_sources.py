"""Official-source HTTP adapters for the code curator.

Only JSON APIs and archive downloads are used.  No page scraping, no login,
no execution and no dependency installation.
"""

from __future__ import annotations

import http.client
import json
import os
import random
import shutil
import tarfile
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from .code_structure import parse_structure
from .code_versions import classify, parse_file

USER_AGENT = "ChubbyfishCurator/0.1"


class RateLimitError(RuntimeError):
    """GitHub API budget is exhausted; do not retry this source now."""
MAX_FILE_MB = 5
MAX_FILES = 300


def _headers(token: str = "", accept: str = "application/json") -> Dict[str, str]:
    headers = {"accept": accept, "user-agent": USER_AGENT}
    if token:
        headers["authorization"] = "Bearer " + token
    return headers


def get_json(url: str, token: str = "", timeout: float = 20.0,
             attempts: int = 3, retry_base: float = 0.5) -> Dict[str, Any]:
    last_error: Optional[Exception] = None
    for attempt in range(max(1, int(attempts))):
        request = urllib.request.Request(url, headers=_headers(token))
        try:
            with urllib.request.urlopen(request, timeout=max(5.0, timeout)) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            last_error = exc
            if exc.code == 403 and str(exc.headers.get("x-ratelimit-remaining", "")) == "0":
                raise RateLimitError(
                    f"github rate limit reset={exc.headers.get('x-ratelimit-reset', '')}"
                ) from exc
            if exc.code in (429, 500, 502, 503, 504) and attempt + 1 < attempts:
                retry_after = 0.0
                try:
                    retry_after = float(exc.headers.get("Retry-After", "0") or 0)
                except (TypeError, ValueError):
                    pass
                delay = max(float(retry_base) * (2 ** attempt), min(30.0, retry_after))
                time.sleep(delay + random.uniform(0.0, max(0.0, float(retry_base))))
                continue
            raise
        except (urllib.error.URLError, TimeoutError) as exc:
            last_error = exc
            if attempt + 1 < attempts:
                delay = max(float(retry_base), 0.0) * (2 ** attempt)
                time.sleep(delay + random.uniform(0.0, max(0.0, float(retry_base))))
                continue
            raise
    if last_error:
        raise last_error
    raise RuntimeError("request failed")


def download(url: str, destination: Path, max_bytes: int,
             token: str = "", accept: str = "application/octet-stream",
             attempts: int = 3, retry_base: float = 0.5) -> int:
    destination.parent.mkdir(parents=True, exist_ok=True)
    last_error: Optional[Exception] = None
    for attempt in range(max(1, int(attempts))):
        request = urllib.request.Request(url, headers=_headers(token, accept))
        try:
            total = 0
            with urllib.request.urlopen(request, timeout=60) as response:
                length = response.headers.get("content-length")
                if length and int(length) > max_bytes:
                    raise ValueError(f"artifact exceeds max size: {length}")
                with destination.open("wb") as handle:
                    while True:
                        chunk = response.read(65536)
                        if not chunk:
                            break
                        total += len(chunk)
                        if total > max_bytes:
                            raise ValueError("artifact exceeds max size")
                        handle.write(chunk)
            return total
        except urllib.error.HTTPError as exc:
            last_error = exc
            destination.unlink(missing_ok=True)
            if exc.code == 403 and str(exc.headers.get("x-ratelimit-remaining", "")) == "0":
                raise RateLimitError(
                    f"github rate limit reset={exc.headers.get('x-ratelimit-reset', '')}"
                ) from exc
            if exc.code in (429, 500, 502, 503, 504) and attempt + 1 < attempts:
                retry_after = 0.0
                try:
                    retry_after = float(exc.headers.get("Retry-After", "0") or 0)
                except (TypeError, ValueError):
                    pass
                delay = max(float(retry_base) * (2 ** attempt), min(30.0, retry_after))
                time.sleep(delay + random.uniform(0.0, max(0.0, float(retry_base))))
                continue
            raise
        except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.IncompleteRead) as exc:
            last_error = exc
            destination.unlink(missing_ok=True)
            if attempt + 1 < attempts:
                delay = max(float(retry_base), 0.0) * (2 ** attempt)
                time.sleep(delay + random.uniform(0.0, max(0.0, float(retry_base))))
                continue
            raise
    if last_error:
        raise last_error
    raise RuntimeError("download failed")


def github_search(query: str, limit: int = 10, token: str = "",
                  sort: str = "updated") -> List[Dict[str, Any]]:
    params = urllib.parse.urlencode({
        "q": query, "per_page": max(1, min(50, int(limit))), "sort": sort,
    })
    data = get_json("https://api.github.com/search/repositories?" + params, token=token)
    out = []
    for item in data.get("items") or []:
        if not isinstance(item, dict) or not item.get("full_name"):
            continue
        out.append({
            "source": "github",
            "identifier": str(item["full_name"]),
            "url": str(item.get("html_url") or ""),
            "description": str(item.get("description") or ""),
            "language": str(item.get("language") or ""),
            "license": str((item.get("license") or {}).get("spdx_id") or ""),
            "pushed_at": str(item.get("pushed_at") or ""),
            "default_branch": str(item.get("default_branch") or "main"),
            "size_kb": int(item.get("size") or 0),
        })
    return out


def github_commit(identifier: str, branch: str = "main", token: str = "") -> str:
    path = urllib.parse.quote(identifier, safe="/")
    ref = urllib.parse.quote(branch, safe="")
    data = get_json(f"https://api.github.com/repos/{path}/commits/{ref}", token=token)
    return str(data.get("sha") or "")


def github_archive(identifier: str, sha: str) -> str:
    path = urllib.parse.quote(identifier, safe="/")
    return f"https://api.github.com/repos/{path}/zipball/{urllib.parse.quote(sha, safe='')}"


def zenodo_search(query: str, limit: int = 10) -> List[Dict[str, Any]]:
    params = urllib.parse.urlencode({
        "q": query, "size": max(1, min(50, int(limit))), "sort": "newest",
    })
    data = get_json("https://zenodo.org/api/records?" + params)
    out = []
    for item in (data.get("hits") or {}).get("hits") or []:
        if not isinstance(item, dict):
            continue
        metadata = item.get("metadata") or {}
        files = item.get("files") or []
        out.append({
            "source": "zenodo",
            "identifier": str(item.get("id") or ""),
            "url": str(item.get("links", {}).get("self_html") or item.get("links", {}).get("self") or ""),
            "title": str(metadata.get("title") or ""),
            "license": str((metadata.get("license") or {}).get("id") or metadata.get("license") or ""),
            "version": str(metadata.get("version") or ""),
            "published": str(metadata.get("publication_date") or metadata.get("publication_date") or ""),
            "files": files,
        })
    return out


def safe_extract(archive: Path, destination: Path, max_bytes: int) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    if zipfile.is_zipfile(archive):
        with zipfile.ZipFile(archive) as handle:
            total = 0
            for member in handle.infolist():
                if member.is_dir():
                    continue
                mode = (member.external_attr >> 16) & 0o170000
                if mode == 0o120000:
                    continue
                target = (destination / member.filename).resolve()
                if not str(target).startswith(str(destination.resolve()) + os.sep):
                    raise ValueError("zip path traversal")
                total += int(member.file_size)
                if total > max_bytes:
                    raise ValueError("archive exceeds max extracted size")
                target.parent.mkdir(parents=True, exist_ok=True)
                with handle.open(member) as source, target.open("wb") as output:
                    shutil.copyfileobj(source, output)
    elif tarfile.is_tarfile(archive):
        with tarfile.open(archive) as handle:
            total = 0
            for member in handle.getmembers():
                if not member.isfile():
                    continue
                target = (destination / member.name).resolve()
                if not str(target).startswith(str(destination.resolve()) + os.sep):
                    raise ValueError("tar path traversal")
                total += int(member.size)
                if total > max_bytes:
                    raise ValueError("archive exceeds max extracted size")
                target.parent.mkdir(parents=True, exist_ok=True)
                source = handle.extractfile(member)
                if source is None:
                    continue
                with source, target.open("wb") as output:
                    shutil.copyfileobj(source, output)
    else:
        raise ValueError("unsupported archive format")


def parse_tree(root: Path, max_files: int = MAX_FILES) -> List[Dict[str, Any]]:
    files = []
    for path in sorted(root.rglob("*")):
        if len(files) >= max_files:
            break
        if not path.is_file() or path.is_symlink():
            continue
        relative = path.relative_to(root)
        if any(part in {".git", "node_modules", "vendor", "__pycache__"} for part in relative.parts):
            continue
        if path.stat().st_size > MAX_FILE_MB * 1024 * 1024:
            continue
        if classify(path)["kind"] == "unknown":
            continue
        files.append({
            "path": str(relative).replace("\\", "/"),
            "version": parse_file(path),
            "structure": parse_structure(path),
        })
    return files


def download_zenodo_file(item: Dict[str, Any], destination: Path,
                         max_bytes: int) -> Optional[Path]:
    candidates = []
    for file in item.get("files") or []:
        name = str(file.get("key") or file.get("filename") or "")
        link = str((file.get("links") or {}).get("self") or "")
        if link:
            candidates.append((name, link))
    if not candidates:
        return None
    preferred = next(
        (pair for pair in candidates
         if pair[0].lower().endswith((".zip", ".tar.gz", ".tgz", ".py", ".r", ".sh"))),
        candidates[0],
    )
    suffix = Path(preferred[0]).suffix or ".bin"
    target = destination / ("zenodo" + suffix)
    download(preferred[1], target, max_bytes, accept="*/*")
    return target
