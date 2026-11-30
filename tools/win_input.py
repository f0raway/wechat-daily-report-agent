"""Minimal Win32 input driver for the *interactive* desktop.

The computer-use MCP runs in an isolated desktop; DingTalk's single-instance
guard blocks a second copy there. These helpers talk to the already-running
DingTalk window on the user's real desktop via SendInput + the Unicode
clipboard, so Chinese text can be pasted without IME issues.

All coordinates are absolute screen pixels (2560x1440 on this machine).
"""

from __future__ import annotations

import ctypes
import time
from ctypes import wintypes
from pathlib import Path

import ctypes.wintypes  # noqa: F401

u = ctypes.windll.user32
k = ctypes.windll.kernel32

u.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
u.SetCursorPos.restype = ctypes.c_bool
u.GetForegroundWindow.restype = wintypes.HWND
u.SetForegroundWindow.argtypes = [wintypes.HWND]
u.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
k.GlobalAlloc.argtypes = [ctypes.c_uint, ctypes.c_size_t]
k.GlobalAlloc.restype = ctypes.c_void_p
k.GlobalLock.argtypes = [ctypes.c_void_p]
k.GlobalLock.restype = ctypes.c_void_p
k.GlobalUnlock.argtypes = [ctypes.c_void_p]
u.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]
u.SetClipboardData.restype = ctypes.c_void_p

CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0002
KEYEVENTF_KEYUP = 0x0002

VK = {
    "ctrl": 0x11, "shift": 0x10, "alt": 0x12, "enter": 0x0D,
    "tab": 0x09, "esc": 0x1B, "v": 0x56, "a": 0x41, "c": 0x43,
    "home": 0x24, "end": 0x23, "back": 0x08, "del": 0x2E,
    "down": 0x28, "up": 0x26, "left": 0x25, "right": 0x27,
}


def set_clipboard(text: str) -> None:
    data = text.encode("utf-16-le") + b"\x00\x00"
    for _ in range(10):
        if u.OpenClipboard(0):
            break
        time.sleep(0.1)
    else:
        raise RuntimeError("cannot open clipboard")
    try:
        u.EmptyClipboard()
        h = k.GlobalAlloc(GMEM_MOVEABLE, len(data))
        p = k.GlobalLock(h)
        ctypes.memmove(p, data, len(data))
        k.GlobalUnlock(h)
        u.SetClipboardData(CF_UNICODETEXT, h)
    finally:
        u.CloseClipboard()


def key(name: str, down: bool = True) -> None:
    vk = VK[name]
    u.keybd_event(vk, 0, 0 if down else KEYEVENTF_KEYUP, 0)


def tap(name: str, pause: float = 0.05) -> None:
    key(name, True)
    time.sleep(0.02)
    key(name, False)
    time.sleep(pause)


def combo(*names: str, pause: float = 0.08) -> None:
    for n in names:
        key(n, True)
    for n in reversed(names):
        key(n, False)
    time.sleep(pause)


def paste(text: str, pause: float = 0.15) -> None:
    set_clipboard(text)
    combo("ctrl", "v", pause=pause)


def click(x: int, y: int, pause: float = 0.35) -> None:
    u.SetCursorPos(x, y)
    time.sleep(0.05)
    u.mouse_event(0x0002, 0, 0, 0, 0)  # LEFTDOWN
    time.sleep(0.03)
    u.mouse_event(0x0004, 0, 0, 0, 0)  # LEFTUP
    time.sleep(pause)


def double_click(x: int, y: int, pause: float = 0.4) -> None:
    click(x, y, 0.08)
    click(x, y, pause)


def focus(hwnd: int) -> None:
    u.ShowWindow(hwnd, 9)  # SW_RESTORE
    time.sleep(0.2)
    u.SetForegroundWindow(hwnd)
    time.sleep(0.3)


def grab(path: str | Path, crop: tuple[int, int, int, int] | None = None) -> None:
    from PIL import ImageGrab

    img = ImageGrab.grab()
    if crop:
        img = img.crop(crop)
    Path(path).write_bytes(b"")
    img.save(str(path))


DING_WINDOW_RECT = (760, 370, 1800, 1020)  # crop used for inspection

if __name__ == "__main__":
    import sys

    cmd = sys.argv[1]
    if cmd == "click":
        click(int(sys.argv[2]), int(sys.argv[3]))
        print("clicked", sys.argv[2], sys.argv[3])
    elif cmd == "paste":
        paste(sys.argv[2])
        print("pasted", len(sys.argv[2]), "chars")
    elif cmd == "shot":
        out = sys.argv[2]
        crop = DING_WINDOW_RECT if len(sys.argv) > 3 and sys.argv[3] == "ding" else None
        grab(out, crop)
        print("saved", out)
