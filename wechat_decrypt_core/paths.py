"""Locate WeChat 4.x data directories without hard-coded paths."""

from __future__ import annotations

import os
import re
from pathlib import Path

_WXID_RE = re.compile(r"^(wxid_[A-Za-z0-9_-]+?)(?:_[A-Za-z0-9]{4,8})?$")


def _read_ini_root(ini: Path) -> Path | None:
    for encoding in ("utf-8", "utf-16", "gbk"):
        try:
            text = ini.read_text(encoding=encoding).strip()
        except (UnicodeDecodeError, OSError):
            continue
        if text and Path(text).is_dir():
            return Path(text)
    return None


def _data_roots() -> list[Path]:
    roots: list[Path] = []
    appdata = os.environ.get("APPDATA")
    if appdata:
        config_dir = Path(appdata) / "Tencent" / "xwechat" / "config"
        if config_dir.is_dir():
            for ini in sorted(config_dir.glob("*.ini")):
                root = _read_ini_root(ini)
                if root and root not in roots:
                    roots.append(root)
    documents = Path.home() / "Documents"
    if documents.is_dir() and documents not in roots:
        roots.append(documents)
    return roots


def discover_db_dirs() -> list[Path]:
    """Return candidate ``db_storage`` directories, most recently used first."""
    candidates: list[Path] = []
    for root in _data_roots():
        try:
            matches = list(root.glob("xwechat_files/*/db_storage"))
        except OSError:
            continue
        for match in matches:
            if (match / "message").is_dir() and match not in candidates:
                candidates.append(match)

    def _recent(path: Path) -> float:
        try:
            return max((p.stat().st_mtime for p in path.rglob("*.db")), default=0.0)
        except OSError:
            return 0.0

    candidates.sort(key=_recent, reverse=True)
    return candidates


def discover_db_dir() -> Path | None:
    candidates = discover_db_dirs()
    return candidates[0] if candidates else None


def self_wxid_from_dir(db_storage: str | os.PathLike[str]) -> str | None:
    """Infer the logged-in account wxid from the account folder name.

    WeChat stores data under ``xwechat_files/<wxid>_<hash>/db_storage``.
    """
    name = Path(db_storage).parent.name
    match = _WXID_RE.match(name)
    return match.group(1) if match else None


META_NAME = ".wechat-cli.json"


def write_source_meta(decrypted_dir: str | os.PathLike[str], db_dir: str | os.PathLike[str]) -> None:
    """Remember which db_storage a plaintext copy came from.

    The reader needs this to infer the account's own wxid (so it can flag
    ``is_self`` on every message) and to warn about shards it never decrypted.
    """
    import json
    from datetime import datetime

    target = Path(decrypted_dir)
    target.mkdir(parents=True, exist_ok=True)
    payload = {
        "source_db_dir": str(db_dir),
        "self_wxid": self_wxid_from_dir(db_dir) or "",
        "updated_at": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
    }
    (target / META_NAME).write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
