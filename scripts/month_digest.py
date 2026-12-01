"""Build per-day digests of WeChat messages for a month.

Usage:
    python scripts/month_digest.py --month 2026-11 [--out runtime/november]

The digest is what an agent reads to reconstruct a person's work log: noise
sessions and pure acknowledgements are dropped, everything else keeps speaker
+ time so the work narrative stays verifiable.
"""

from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from wechat_decrypt_core.reader import ChatMessage, read_messages  # noqa: E402

# 噪声群名属于个人信息，不写进公开仓库。
# 把真实群名按行写入 runtime/noise-sessions.local.txt（已被 gitignore），每行一个，# 开头为注释。
def _load_noise_sessions() -> set[str]:
    path = Path(__file__).resolve().parents[1] / "runtime" / "noise-sessions.local.txt"
    if not path.exists():
        return set()
    return {
        line.strip()
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    }


NOISE_SESSIONS = _load_noise_sessions()

ACKS = {
    "好", "好的", "好滴", "好哒", "行", "可以", "收到", "嗯", "嗯嗯", "哦", "哦哦",
    "ok", "OK", "Ok", "OK的", "谢谢", "谢了", "感谢", "哈哈", "哈哈哈", "哈哈哈哈",
    "1", "1.", "?", "？", "在", "在的", "对的", "是的", "了解", "明白", "稍等",
    "辛苦了", "辛苦", "👍", "[表情]", "[图片]", "[动画表情]", "[链接]", "[视频]",
}

WEEKDAY_CN = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]


def is_noise(msg: ChatMessage) -> bool:
    text = (msg.content or "").strip()
    if not text:
        return True
    if msg.session_name in NOISE_SESSIONS:
        return True
    if len(text) <= 6 and text.strip("。，!.~ ") in {a.strip("。，!.~ ") for a in ACKS}:
        return True
    if text in ACKS:
        return True
    return False


def clean(text: str, width: int = 160) -> str:
    text = " ".join((text or "").split())
    if len(text) > width:
        text = text[:width] + "…"
    return text


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--month", default=datetime.now().strftime("%Y-%m"))
    ap.add_argument("--decrypted-dir", default="wechat_decrypted")
    ap.add_argument("--out", default="runtime/month-digest")
    ap.add_argument("--width", type=int, default=160)
    args = ap.parse_args()

    year, month = (int(x) for x in args.month.split("-"))
    start = datetime(year, month, 1)
    end = datetime(year + (month == 12), month % 12 + 1, 1)

    result = read_messages(
        Path(args.decrypted_dir),
        since_ts=int(start.timestamp()),
        until_ts=int(end.timestamp()),
        limit=0,
    )

    by_day: dict[str, list[ChatMessage]] = defaultdict(list)
    for msg in result.messages:
        day = datetime.fromtimestamp(msg.timestamp).strftime("%Y-%m-%d")
        by_day[day].append(msg)

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    index_lines = ["# 月度消息索引", ""]
    for day in sorted(by_day):
        msgs = sorted(by_day[day], key=lambda m: m.timestamp)
        keep = [m for m in msgs if not is_noise(m)]
        dt = datetime.strptime(day, "%Y-%m-%d")
        sessions: dict[str, list[ChatMessage]] = defaultdict(list)
        for m in keep:
            sessions[m.session_name].append(m)

        lines = [
            f"# {day} {WEEKDAY_CN[dt.weekday()]}",
            f"总计 {len(msgs)} 条，保留 {len(keep)} 条，会话 {len(sessions)} 个",
            "",
        ]

        mine = [m for m in keep if m.is_self]
        if mine:
            lines.append(f"## 我发出的（{len(mine)} 条）")
            for m in mine:
                lines.append(f"- {m.time[11:16]} [{m.session_name}] {clean(m.content, args.width)}")
            lines.append("")

        lines.append("## 按会话")
        for name, items in sorted(sessions.items(), key=lambda kv: -len(kv[1])):
            mine_n = sum(1 for i in items if i.is_self)
            lines.append(f"### {name}（{len(items)} 条，我 {mine_n} 条）")
            for m in items:
                who = "我" if m.is_self else (m.sender_name or "?")
                lines.append(f"- {m.time[11:16]} {who}：{clean(m.content, args.width)}")
            lines.append("")

        path = out_dir / f"{day}.md"
        path.write_text("\n".join(lines), encoding="utf-8")
        index_lines.append(
            f"- {day} {WEEKDAY_CN[dt.weekday()]}：{len(msgs)} 条 / 保留 {len(keep)} / 我 {len(mine)} / 会话 {len(sessions)}"
        )

    (out_dir / "index.md").write_text("\n".join(index_lines), encoding="utf-8")
    print("\n".join(index_lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
