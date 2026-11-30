"""Unicode clipboard helper for computer-use Chinese text input.

Why this exists: typing Chinese into DingTalk with synthetic keystrokes goes
through an IME and produces garbled text. Putting UTF-16 text on the clipboard
and pressing Ctrl+V is deterministic. ``verify`` reads it back so the agent
can prove the field contains exactly the draft before clicking 提交.

Usage:
    python tools/clipboard.py set --text "2026年11月30"
    python tools/clipboard.py set --file runtime/2026-11-30/draft.md
    python tools/clipboard.py get
    python tools/clipboard.py verify --file runtime/2026-11-30/draft.md

stdout: plain text / MATCH / MISMATCH. Errors go to stderr with exit 2.
"""

from __future__ import annotations

import argparse
import ctypes
import sys
import time
from ctypes import wintypes
from pathlib import Path

try:
    u = ctypes.windll.user32
    k = ctypes.windll.kernel32
except AttributeError:  # pragma: no cover - non-Windows
    u = None
    k = None

CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0002

if u is not None:  # pragma: no cover - Windows only
    u.OpenClipboard.argtypes = [wintypes.HWND]
    u.OpenClipboard.restype = wintypes.BOOL
    u.CloseClipboard.argtypes = []
    u.CloseClipboard.restype = wintypes.BOOL
    u.EmptyClipboard.argtypes = []
    u.EmptyClipboard.restype = wintypes.BOOL
    u.GetClipboardData.argtypes = [ctypes.c_uint]
    u.GetClipboardData.restype = ctypes.c_void_p
    u.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]
    u.SetClipboardData.restype = ctypes.c_void_p
    k.GlobalAlloc.argtypes = [ctypes.c_uint, ctypes.c_size_t]
    k.GlobalAlloc.restype = ctypes.c_void_p
    k.GlobalLock.argtypes = [ctypes.c_void_p]
    k.GlobalLock.restype = ctypes.c_void_p
    k.GlobalUnlock.argtypes = [ctypes.c_void_p]


def _require_windows() -> None:
    if u is None:  # pragma: no cover
        raise RuntimeError("clipboard helper requires Windows")


def _open() -> bool:
    for _ in range(10):
        if u.OpenClipboard(0):
            return True
        time.sleep(0.1)
    code = k.GetLastError() if k is not None else 0
    raise RuntimeError(
        f"cannot open clipboard (Win32 error {code}). "
        "Code 5 (ACCESS_DENIED) means this process is not allowed to touch the "
        "interactive clipboard (sandboxed / non-interactive session). "
        "Run the agent from the normal desktop session, or use computer-use GUI input."
    )


def set_clipboard(text: str) -> None:
    _require_windows()
    data = text.encode("utf-16-le") + b"\x00\x00"
    if not _open():
        raise RuntimeError("cannot open clipboard")
    try:
        u.EmptyClipboard()
        handle = k.GlobalAlloc(GMEM_MOVEABLE, len(data))
        ptr = k.GlobalLock(handle)
        ctypes.memmove(ptr, data, len(data))
        k.GlobalUnlock(handle)
        u.SetClipboardData(CF_UNICODETEXT, handle)
    finally:
        u.CloseClipboard()


def read_clip() -> str:
    _require_windows()
    if not _open():
        return ""
    try:
        handle = u.GetClipboardData(CF_UNICODETEXT)
        if not handle:
            return ""
        ptr = k.GlobalLock(handle)
        value = ctypes.c_wchar_p(ptr).value if ptr else ""
        k.GlobalUnlock(handle)
        return value or ""
    finally:
        u.CloseClipboard()


def _normalize(text: str) -> str:
    return (text or "").replace("\r\n", "\n").rstrip("\n")


def main() -> int:
    ap = argparse.ArgumentParser(description="Unicode clipboard set / get / verify")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_set = sub.add_parser("set")
    g = p_set.add_mutually_exclusive_group(required=True)
    g.add_argument("--text")
    g.add_argument("--file", type=Path)

    sub.add_parser("get")
    p_verify = sub.add_parser("verify")
    p_verify.add_argument("--file", type=Path, required=True)
    args = ap.parse_args()

    try:
        if args.cmd == "set":
            text = args.text if args.text is not None else args.file.read_text(encoding="utf-8")
            set_clipboard(text)
            print(f"OK: {len(text)} chars written to clipboard", flush=True)
        elif args.cmd == "get":
            print(read_clip(), end="", flush=True)
        else:
            expected = _normalize(args.file.read_text(encoding="utf-8"))
            actual = _normalize(read_clip())
            if expected == actual:
                print(f"MATCH: {len(expected)} chars", flush=True)
            else:
                print(f"MISMATCH: expected {len(expected)} chars, clipboard has {len(actual)}", file=sys.stderr)
                return 2
    except Exception as exc:  # noqa: BLE001
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
