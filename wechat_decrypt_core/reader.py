"""Read plaintext WeChat 4.x message databases into agent-friendly records."""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from contextlib import closing
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Iterable

from .paths import self_wxid_from_dir

try:  # optional: some messages are stored zstd-compressed
    import zstandard as _zstd
except Exception:  # pragma: no cover
    _zstd = None

_MAX_CONTENT_CHARS = 1200

_MSG_TYPE_TAGS = (
    ("img", "[图片]"),
    ("voicemsg", "[语音]"),
    ("videomsg", "[视频]"),
    ("emoji", "[表情]"),
    ("location", "[位置]"),
    ("voip", "[通话]"),
)
_HEX_GARBLED = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


@dataclass
class ChatMessage:
    session_id: str
    session_name: str
    is_group: bool
    sender_id: int
    sender_wxid: str
    sender_name: str
    is_self: bool
    timestamp: int
    content: str
    kind: str = "text"

    @property
    def time(self) -> str:
        return datetime.fromtimestamp(self.timestamp).strftime("%Y-%m-%d %H:%M:%S")

    def to_dict(self) -> dict:
        return {
            "session_id": self.session_id,
            "session_name": self.session_name,
            "is_group": self.is_group,
            "sender_name": self.sender_name,
            "sender_wxid": self.sender_wxid,
            "is_self": self.is_self,
            "timestamp": self.timestamp,
            "time": self.time,
            "kind": self.kind,
            "content": self.content,
        }


def _connect_readonly(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)


def load_meta(db_storage: str | Path) -> dict:
    """Metadata written by the CLI next to the decrypted databases."""
    path = Path(db_storage) / ".wechat-cli.json"
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _table_exists(conn: sqlite3.Connection, table: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)
    ).fetchone()
    return row is not None


def session_table_name(session_id: str) -> str:
    return "Msg_" + hashlib.md5(session_id.encode("utf-8")).hexdigest()


def load_contacts(db_storage: Path) -> dict[str, str]:
    contacts: dict[str, str] = {}
    path = db_storage / "contact" / "contact.db"
    if not path.exists():
        return contacts
    with closing(_connect_readonly(path)) as conn:
        if not _table_exists(conn, "contact"):
            return contacts
        for username, remark, nick_name in conn.execute(
            "SELECT username, remark, nick_name FROM contact"
        ):
            name = (remark or nick_name or "").strip()
            if name:
                contacts[username] = name
    return contacts


def load_session_titles(db_storage: Path, contacts: dict[str, str] | None = None) -> dict[str, str]:
    """Resolve chat display names.

    Priority (highest last): session summary (often just the last message, used
    only as a fallback) < explicit session_title < contact remark / nickname.
    Chat names live in `contact`, not in `session.SessionTable.summary`.
    """
    titles: dict[str, str] = {}
    session_db = db_storage / "session" / "session.db"
    if session_db.exists():
        with closing(_connect_readonly(session_db)) as conn:
            if _table_exists(conn, "SessionTable"):
                for username, summary in conn.execute("SELECT username, summary FROM SessionTable"):
                    if summary:
                        titles[username] = summary
            if _table_exists(conn, "SessionNoContactInfoTable"):
                for username, title in conn.execute(
                    "SELECT username, session_title FROM SessionNoContactInfoTable"
                ):
                    if title:
                        titles[username] = title
    for username, name in (contacts or {}).items():
        titles[username] = name
    return titles


def detect_self_wxid(db_storage: Path, contacts: dict[str, str]) -> str | None:
    meta_self = load_meta(db_storage).get("self_wxid")
    if meta_self:
        return meta_self
    hint = self_wxid_from_dir(db_storage)
    if not hint:
        return None
    if hint in contacts:
        return hint
    best = None
    for username in contacts:
        if username.startswith("wxid_") and hint.startswith(username):
            if best is None or len(username) > len(best):
                best = username
    return best


def _decompress(raw: bytes) -> bytes:
    if not raw or _zstd is None:
        return b""
    try:
        return _zstd.ZstdDecompressor().decompress(raw)
    except Exception:
        return b""


def _to_text(raw) -> str:
    if raw is None:
        return ""
    if isinstance(raw, bytes):
        return raw.decode("utf-8", errors="ignore")
    return str(raw)


def _normalize(text: str) -> str:
    text = _HEX_GARBLED.sub(" ", text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _is_garbled(text: str) -> bool:
    sample = text[:200]
    if not sample:
        return False
    readable = sum(
        1
        for ch in sample
        if ch.isspace() or ch.isalnum() or "\u4e00" <= ch <= "\u9fff" or ch in "，。！？：；、,.!?;:()[]{}<>/@#-_=+\"'`%…—·~"
    )
    return readable / len(sample) < 0.6


def parse_content(raw_text: str, *, max_chars: int = _MAX_CONTENT_CHARS) -> tuple[str, str]:
    """Return ``(text, kind)`` for a raw message body."""
    text = raw_text.strip()
    if not text:
        return "", "empty"

    if text.startswith("<"):
        title = re.search(r"<title>(.*?)</title>", text, re.S)
        if "<appmsg" in text:
            body = _normalize(title.group(1)) if title else ""
            return (body or "[链接/卡片]"), "link"
        for tag, label in _MSG_TYPE_TAGS:
            if f"<{tag}" in text:
                return label, tag
        text = _normalize(text)
        if not text:
            return "", "system"

    match = re.match(r"^\s*(wxid_[A-Za-z0-9_-]+)\s*:\s*(.*)$", text, re.S)
    if match:
        text = match.group(2).strip()
    else:
        # group messages are stored as "<sender_id>: <body>"; strip id-like prefixes only
        # (must contain a letter, so clock times such as "10:30" are left alone)
        prefix = re.match(r"^\s*([A-Za-z0-9_-]{3,40})\s*:\s*(.+)$", text, re.S)
        if prefix and re.search(r"[A-Za-z_]", prefix.group(1)):
            text = prefix.group(2).strip()

    if text.startswith("(/"):
        return "", "system"

    text = _normalize(text)
    if not text or _is_garbled(text):
        return "", "garbled"
    if len(text) > max_chars:
        text = text[:max_chars] + "…"
    return text, "text"


def _message_body(row) -> str:
    content_raw, compress_raw = row
    content = _to_text(content_raw)
    if content.strip():
        return content
    if isinstance(compress_raw, (bytes, bytearray)):
        return _to_text(_decompress(bytes(compress_raw)))
    return _to_text(compress_raw)


@dataclass
class ReadResult:
    messages: list[ChatMessage] = field(default_factory=list)
    total_matched: int = 0
    truncated: bool = False
    session_counts: dict[str, int] = field(default_factory=dict)


def read_messages(
    db_storage: str | Path,
    *,
    since_ts: int,
    until_ts: int,
    include_groups: bool = True,
    include_private: bool = True,
    session_filters: Iterable[str] = (),
    keyword: str = "",
    limit: int = 0,
    max_content_chars: int = _MAX_CONTENT_CHARS,
) -> ReadResult:
    base = Path(db_storage)
    contacts = load_contacts(base)
    titles = load_session_titles(base, contacts)
    self_wxid = detect_self_wxid(base, contacts)

    filters = [item.lower() for item in session_filters if item]
    keyword_lower = keyword.lower()
    collected: list[ChatMessage] = []
    session_counts: dict[str, int] = {}

    for db_path in sorted((base / "message").glob("message_*.db")):
        if not db_path.exists():
            continue
        with closing(_connect_readonly(db_path)) as conn:
            if not _table_exists(conn, "Name2Id"):
                continue
            id_to_name = {rowid: name for rowid, name in conn.execute("SELECT rowid, user_name FROM Name2Id")}
            sessions = [
                row[0] for row in conn.execute("SELECT user_name FROM Name2Id WHERE is_session=1")
            ]
            for session_id in sessions:
                if not session_id:
                    continue
                is_group = session_id.endswith("@chatroom")
                if is_group and not include_groups:
                    continue
                if not is_group and not include_private:
                    continue
                session_name = titles.get(session_id, session_id)
                if filters:
                    haystack = f"{session_id} {session_name}".lower()
                    if not any(item in haystack for item in filters):
                        continue
                table = session_table_name(session_id)
                if not _table_exists(conn, table):
                    continue
                rows = conn.execute(
                    f"""
                    SELECT create_time, real_sender_id, message_content, compress_content
                    FROM {table}
                    WHERE create_time BETWEEN ? AND ?
                    ORDER BY create_time ASC
                    """,
                    (since_ts, until_ts),
                )
                for create_time, sender_id, content_raw, compress_raw in rows:
                    text, kind = parse_content(
                        _message_body((content_raw, compress_raw)), max_chars=max_content_chars
                    )
                    if not text:
                        continue
                    if keyword_lower and keyword_lower not in text.lower():
                        continue
                    sender_wxid = id_to_name.get(int(sender_id or 0), "")
                    sender_name = contacts.get(sender_wxid) or sender_wxid or ""
                    collected.append(
                        ChatMessage(
                            session_id=session_id,
                            session_name=session_name,
                            is_group=is_group,
                            sender_id=int(sender_id or 0),
                            sender_wxid=sender_wxid,
                            sender_name=sender_name,
                            is_self=bool(self_wxid and sender_wxid == self_wxid),
                            timestamp=int(create_time),
                            content=text,
                            kind=kind,
                        )
                    )
                    session_counts[session_name] = session_counts.get(session_name, 0) + 1

    collected.sort(key=lambda item: (item.timestamp, item.session_id))
    total = len(collected)
    truncated = False
    if limit and total > limit:
        collected = collected[-limit:]
        truncated = True

    return ReadResult(
        messages=collected,
        total_matched=total,
        truncated=truncated,
        session_counts=dict(sorted(session_counts.items(), key=lambda kv: kv[1], reverse=True)),
    )


def list_sessions(db_storage: str | Path, *, limit: int = 0) -> list[dict]:
    base = Path(db_storage)
    contacts = load_contacts(base)
    titles = load_session_titles(base, contacts)
    counts: dict[str, int] = {}
    for db_path in sorted((base / "message").glob("message_*.db")):
        with closing(_connect_readonly(db_path)) as conn:
            if not _table_exists(conn, "Name2Id"):
                continue
            for (session_id,) in conn.execute("SELECT user_name FROM Name2Id WHERE is_session=1"):
                if not session_id:
                    continue
                table = session_table_name(session_id)
                if not _table_exists(conn, table):
                    continue
                count = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                counts[session_id] = counts.get(session_id, 0) + int(count)

    rows = [
        {
            "session_id": session_id,
            "session_name": titles.get(session_id, session_id),
            "is_group": session_id.endswith("@chatroom"),
            "message_count": count,
        }
        for session_id, count in counts.items()
    ]
    rows.sort(key=lambda item: item["message_count"], reverse=True)
    return rows[:limit] if limit else rows
