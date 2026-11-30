"""Batch-submit backfilled DingTalk daily reports on the interactive desktop.

Uses Win32 SendInput + the Unicode clipboard against the *already running*
DingTalk window (single-instance safe). Each cycle:
  写日志 -> clear 今日完成工作 -> paste report -> verify via clipboard ->
  scroll to bottom -> 提交 -> detect the green "发送成功" toast.

Usage:
  python tools/submit_reports.py                 # 17 missing workdays
  python tools/submit_reports.py --include-existing   # all 21 workdays
  python tools/submit_reports.py --only 2026-11-02
"""

from __future__ import annotations

import argparse
import ctypes
import json
import sys
import time
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from win_input import click, combo, focus, grab, paste, tap  # noqa: E402
from PIL import Image  # noqa: E402

u = ctypes.windll.user32
k = ctypes.windll.kernel32
u.GetClipboardData.argtypes = [ctypes.c_uint]
u.GetClipboardData.restype = ctypes.c_void_p
k.GlobalLock.argtypes = [ctypes.c_void_p]
k.GlobalLock.restype = ctypes.c_void_p
k.GlobalUnlock.argtypes = [ctypes.c_void_p]
CF_UNICODETEXT = 13

HOME = Path(__file__).resolve().parent.parent
HWND = 594228
WRITE_BTN = (1005, 306)
FIELD = (1200, 575)
SUBMIT_BTN = (1041, 675)
TOAST_BOX = (1150, 180, 1400, 250)   # green "发送成功" toast region
CROP = (740, 140, 1800, 840)
LOG_DIR = HOME / "runtime" / "submit_log"

# Dates that already have a genuine daily report in DingTalk (verified in 我发出的).
EXISTING = {"2026-11-09", "2026-11-12", "2026-11-16", "2026-11-25"}


def read_clip() -> str:
    for _ in range(10):
        if u.OpenClipboard(0):
            break
        time.sleep(0.1)
    else:
        return ""
    try:
        h = u.GetClipboardData(CF_UNICODETEXT)
        if not h:
            return ""
        p = k.GlobalLock(h)
        value = ctypes.c_wchar_p(p).value if p else ""
        k.GlobalUnlock(h)
        return value or ""
    finally:
        u.CloseClipboard()


def wheel(count: int, up: bool, x: int = 1400, y: int = 600) -> None:
    u.SetCursorPos(x, y)
    for _ in range(count):
        u.mouse_event(0x0800, 0, 0, 120 if up else -120, 0)
        time.sleep(0.05)


def toast_seen(path: Path) -> bool:
    """The success toast has a bright green circle; count green-ish pixels."""
    img = Image.open(path).convert("RGB").crop(TOAST_BOX)
    green = 0
    for r, g, b in img.getdata():
        if g > 140 and g > r + 25 and g > b + 25:
            green += 1
    return green > 30


def build_text(report: dict) -> str:
    d = date.fromisoformat(report["date"])
    lines = [f"2026年{d.month}月{d.day}"]
    lines += [f"{i}、{item}" for i, item in enumerate(report["items"], 1)]
    return "\n".join(lines)


def submit_one(report: dict, index: int, total: int) -> dict:
    name = report["date"]
    text = build_text(report)
    LOG_DIR.mkdir(parents=True, exist_ok=True)

    focus(HWND)
    time.sleep(0.25)
    click(*WRITE_BTN, pause=0.8)          # open a new form
    time.sleep(2.5)                       # wait for the webview
    wheel(20, True)                       # guarantee we are at the form top

    click(*FIELD, pause=0.3)
    combo("ctrl", "a")
    tap("back")
    paste(text, pause=0.4)
    time.sleep(0.5)

    # verify exactly what landed in the rich-text field
    combo("ctrl", "a")
    combo("ctrl", "c")
    time.sleep(0.3)
    got = read_clip()
    if got != text:
        # one retry: clear and re-paste
        click(*FIELD, pause=0.25)
        combo("ctrl", "a")
        tap("back")
        paste(text, pause=0.4)
        time.sleep(0.6)
        combo("ctrl", "a")
        combo("ctrl", "c")
        time.sleep(0.3)
        got = read_clip()
    if got != text:
        grab(LOG_DIR / f"{name}-FIELD_MISMATCH.png", CROP)
        raise RuntimeError(f"{name}: field content mismatch ({len(got)} vs {len(text)} chars)")

    tap("end")                            # deselect, keep the text
    wheel(20, False)                      # down to the 提交 button
    time.sleep(0.6)
    click(*SUBMIT_BTN, pause=0.5)
    time.sleep(1.6)

    full = LOG_DIR / f"{name}-full.png"
    grab(full)
    ok = toast_seen(full)
    grab(LOG_DIR / f"{name}.png", CROP)
    print(f"[{index}/{total}] {name}: {'OK' if ok else 'NO_TOAST'} ({len(text)} chars)", flush=True)
    return {"date": name, "ok": ok, "chars": len(text)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--include-existing", action="store_true", help="also submit the 4 dates that already have a report")
    ap.add_argument("--only", help="submit a single date, e.g. 2026-11-02")
    ap.add_argument("--start-from", help="skip dates before this one (resume)")
    args = ap.parse_args()

    reports = json.loads((HOME / "runtime" / "nov" / "reports.json").read_text(encoding="utf-8"))
    if args.only:
        reports = [r for r in reports if r["date"] == args.only]
    elif not args.include_existing:
        reports = [r for r in reports if r["date"] not in EXISTING]
    if args.start_from:
        reports = [r for r in reports if r["date"] >= args.start_from]

    print(f"submitting {len(reports)} report(s): {', '.join(r['date'] for r in reports)}", flush=True)
    results = []
    for i, report in enumerate(reports, 1):
        try:
            results.append(submit_one(report, i, len(reports)))
        except Exception as exc:
            print(f"[{i}/{len(reports)}] {report['date']}: ERROR {exc}", flush=True)
            results.append({"date": report["date"], "ok": False, "error": str(exc)})
            break
        time.sleep(0.6)
        # periodic longer pause so the DingTalk webview can settle
        if i % 5 == 0:
            time.sleep(1.5)

    (HOME / "runtime" / "nov" / "submit-results.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    ok_count = sum(1 for r in results if r.get("ok"))
    print(f"DONE: {ok_count}/{len(results)} submitted", flush=True)
    return 0 if ok_count == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
