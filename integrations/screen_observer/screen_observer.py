"""One-shot screen observer for Chubbyfish's explicit perception channel.

This deliberately does *not* take screenshots.  It reads the current foreground
window's app/title and posts a structured observation to Chubbyfish.  OCR and
screenshots are a later, separately consented layer.

Usage:
    python integrations/screen_observer/screen_observer.py \
      --session-id screen-demo --consent
"""

from __future__ import annotations

import argparse
import ctypes
import json
import shlex
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path
from typing import Any, Dict, Optional

DEFAULT_ENDPOINT = "http://127.0.0.1:8765"


def _clean(value: Any) -> str:
    return " ".join(str(value or "").split()).strip()


def build_observation(app: str, title: str, text: str = "") -> Dict[str, Any]:
    app = _clean(app)[:80]
    title = _clean(title)[:160]
    text = _clean(text)[:600]
    return {
        "app": app,
        "title": title,
        "text": text,
        "kind": "ocr" if text else "active_window",
        "salience": 0.65 if text else 0.55,
        "ttl_seconds": 120,
        "consent": "explicit",
    }


def _window_text(hwnd: int) -> str:
    length = ctypes.windll.user32.GetWindowTextLengthW(hwnd)
    if length <= 0:
        return ""
    buffer = ctypes.create_unicode_buffer(length + 1)
    ctypes.windll.user32.GetWindowTextW(hwnd, buffer, length + 1)
    return buffer.value


def _process_name(pid: int) -> str:
    try:
        import ctypes.wintypes as wt

        handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)
        if not handle:
            return ""
        try:
            buffer = ctypes.create_unicode_buffer(1024)
            size = ctypes.wintypes.DWORD(1024)
            if ctypes.windll.kernel32.QueryFullProcessImageNameW(
                handle, 0, buffer, ctypes.byref(size)
            ):
                return Path(buffer.value).name
            return ""
        finally:
            ctypes.windll.kernel32.CloseHandle(handle)
    except Exception:
        return ""


def _window_rect(hwnd: int):
    class RECT(ctypes.Structure):
        _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                    ("right", ctypes.c_long), ("bottom", ctypes.c_long)]
    rect = RECT()
    if not ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        return None
    return (rect.left, rect.top, rect.right, rect.bottom)


def capture_foreground() -> str:
    if sys.platform != "win32":
        raise RuntimeError("screen capture is Windows-only")
    try:
        from PIL import ImageGrab
    except Exception as exc:
        raise RuntimeError("Pillow is required for screen capture") from exc
    hwnd = ctypes.windll.user32.GetForegroundWindow()
    bounds = _window_rect(hwnd) if hwnd else None
    image = ImageGrab.grab(bbox=bounds, all_screens=True) if bounds else ImageGrab.grab(all_screens=True)
    handle, path = tempfile.mkstemp(prefix="chubbyfish-screen-", suffix=".png")
    import os
    os.close(handle)
    image.save(path, "PNG")
    return path


def run_ocr(image_path: str, command: str, timeout_s: float = 20.0) -> str:
    if not command.strip():
        return ""
    # The command is explicitly supplied by the operator; shell=True preserves
    # Windows quoting for paths such as "C:\Program Files\Tesseract-OCR\...".
    rendered = command.replace("{image}", image_path)
    result = subprocess.run(rendered, shell=True, capture_output=True, text=True,
                            timeout=max(1.0, float(timeout_s)))
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip()[:300] or f"ocr exited {result.returncode}")
    return result.stdout.strip()


def foreground_window() -> Dict[str, Any]:
    if sys.platform != "win32":
        return build_observation("unknown", "")
    hwnd = ctypes.windll.user32.GetForegroundWindow()
    if not hwnd:
        return build_observation("unknown", "")
    title = _window_text(hwnd)
    pid = ctypes.c_ulong()
    ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    app = _process_name(int(pid.value))
    return build_observation(app, title)


def post_observation(endpoint: str, token: str, session_id: str,
                     observation: Dict[str, Any]) -> Dict[str, Any]:
    body = json.dumps({
        "session_id": session_id,
        "action": "observe",
        "observation": observation,
    }).encode("utf-8")
    headers = {"content-type": "application/json"}
    if token:
        headers["authorization"] = "Bearer " + token
    request = urllib.request.Request(
        endpoint.rstrip("/") + "/v1/perception",
        data=body, headers=headers, method="POST",
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        return json.loads(response.read().decode("utf-8"))


def _token_from_file(path: Optional[str]) -> str:
    candidate = Path(path).expanduser() if path else Path.home() / ".dsh" / "chubbyfish" / "sidecar.token"
    try:
        return candidate.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def main(argv: Optional[list] = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--session-id", required=True)
    parser.add_argument("--endpoint", default=DEFAULT_ENDPOINT)
    parser.add_argument("--token-file", default=None)
    parser.add_argument("--consent", action="store_true",
                        help="confirm the user explicitly asked to look at the screen")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--ocr-command", default="",
                        help="optional OCR command, e.g. tesseract {image} stdout -l chi_sim+eng")
    parser.add_argument("--ocr-timeout", type=float, default=20.0)
    args = parser.parse_args(argv)
    if not args.consent:
        print("refused: pass --consent only after an explicit user request", file=sys.stderr)
        return 2
    observation = foreground_window()
    if not observation.get("app") and not observation.get("title"):
        print("no foreground window", file=sys.stderr)
        return 1
    image_path = ""
    try:
        if args.ocr_command:
            image_path = capture_foreground()
            text = run_ocr(image_path, args.ocr_command, args.ocr_timeout)
            observation = build_observation(observation.get("app", ""),
                                            observation.get("title", ""), text)
    except Exception as exc:
        print(f"ocr failed: {exc}", file=sys.stderr)
        return 1
    finally:
        if image_path:
            try:
                Path(image_path).unlink(missing_ok=True)
            except OSError:
                pass
    if args.dry_run:
        print(json.dumps(observation, ensure_ascii=False, indent=2))
        return 0
    token = _token_from_file(args.token_file)
    try:
        result = post_observation(args.endpoint, token, args.session_id, observation)
    except Exception as exc:
        print(f"perception post failed: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
