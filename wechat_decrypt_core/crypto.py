from __future__ import annotations

import hashlib
import hmac
import os
import sqlite3
import struct
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable

from Crypto.Cipher import AES

from .constants import (
    HMAC_SIZE,
    IV_SIZE,
    KEY_SIZE,
    PAGE_SIZE,
    RESERVE_SIZE,
    SALT_SIZE,
    SQLITE_HEADER,
)
from .keys import get_key_info


ProgressFn = Callable[[str], None]


@dataclass(frozen=True)
class DatabaseFile:
    rel_path: str
    path: Path
    size: int
    salt: str
    page1: bytes


@dataclass(frozen=True)
class DecryptResult:
    rel_path: str
    source: Path
    output: Path
    ok: bool
    reason: str = ""


def derive_mac_key(enc_key: bytes, salt: bytes) -> bytes:
    mac_salt = bytes(b ^ 0x3A for b in salt)
    return hashlib.pbkdf2_hmac("sha512", enc_key, mac_salt, 2, dklen=KEY_SIZE)


def verify_enc_key(enc_key: bytes, db_page1: bytes) -> bool:
    if len(enc_key) != KEY_SIZE or len(db_page1) < PAGE_SIZE:
        return False

    salt = db_page1[:SALT_SIZE]
    mac_key = derive_mac_key(enc_key, salt)
    hmac_data = db_page1[SALT_SIZE : PAGE_SIZE - RESERVE_SIZE + IV_SIZE]
    stored_hmac = db_page1[PAGE_SIZE - HMAC_SIZE : PAGE_SIZE]
    digest = hmac.new(mac_key, hmac_data, hashlib.sha512)
    digest.update(struct.pack("<I", 1))
    return hmac.compare_digest(digest.digest(), stored_hmac)


def decrypt_page(enc_key: bytes, page_data: bytes, page_number: int) -> bytes:
    iv_start = PAGE_SIZE - RESERVE_SIZE
    iv = page_data[iv_start : iv_start + IV_SIZE]

    if page_number == 1:
        encrypted = page_data[SALT_SIZE : PAGE_SIZE - RESERVE_SIZE]
        decrypted = AES.new(enc_key, AES.MODE_CBC, iv).decrypt(encrypted)
        return SQLITE_HEADER + decrypted + (b"\x00" * RESERVE_SIZE)

    encrypted = page_data[: PAGE_SIZE - RESERVE_SIZE]
    decrypted = AES.new(enc_key, AES.MODE_CBC, iv).decrypt(encrypted)
    return decrypted + (b"\x00" * RESERVE_SIZE)


def collect_db_files(db_dir: str | os.PathLike[str]) -> list[DatabaseFile]:
    base = Path(db_dir)
    databases: list[DatabaseFile] = []
    for path in base.rglob("*.db"):
        if path.name.endswith(("-wal", "-shm")):
            continue
        size = path.stat().st_size
        if size < PAGE_SIZE:
            continue
        with path.open("rb") as f:
            page1 = f.read(PAGE_SIZE)
        rel = str(path.relative_to(base))
        databases.append(DatabaseFile(rel, path, size, page1[:SALT_SIZE].hex(), page1))
    return databases


def decrypt_database(
    db_path: str | os.PathLike[str],
    out_path: str | os.PathLike[str],
    enc_key: bytes | str,
    *,
    verify_sqlite: bool = True,
) -> bool:
    source = Path(db_path)
    target = Path(out_path)
    key = bytes.fromhex(enc_key) if isinstance(enc_key, str) else enc_key
    if len(key) != KEY_SIZE:
        raise ValueError("enc_key must be 32 bytes or 64 hex characters")

    file_size = source.stat().st_size
    if file_size < PAGE_SIZE:
        return False

    with source.open("rb") as fin:
        page1 = fin.read(PAGE_SIZE)

    if not verify_enc_key(key, page1):
        return False

    total_pages = (file_size + PAGE_SIZE - 1) // PAGE_SIZE
    target.parent.mkdir(parents=True, exist_ok=True)
    with source.open("rb") as fin, target.open("wb") as fout:
        for page_number in range(1, total_pages + 1):
            page = fin.read(PAGE_SIZE)
            if not page:
                break
            if len(page) < PAGE_SIZE:
                page += b"\x00" * (PAGE_SIZE - len(page))
            fout.write(decrypt_page(key, page, page_number))

    if verify_sqlite:
        try:
            conn = sqlite3.connect(str(target))
            conn.execute("SELECT name FROM sqlite_master LIMIT 1").fetchone()
            conn.close()
        except sqlite3.DatabaseError:
            return False
        finally:
            for suffix in ("-shm", "-wal"):
                residual = Path(str(target) + suffix)
                if residual.exists():
                    residual.unlink()

    return True


def decrypt_databases(
    db_dir: str | os.PathLike[str],
    out_dir: str | os.PathLike[str],
    keys: dict,
    *,
    incremental: bool = False,
    progress: ProgressFn | None = None,
) -> list[DecryptResult]:
    base = Path(db_dir)
    output_base = Path(out_dir)
    results: list[DecryptResult] = []

    for db in sorted(collect_db_files(base), key=lambda item: item.size):
        key_info = get_key_info(keys, db.rel_path)
        if not key_info:
            results.append(DecryptResult(db.rel_path, db.path, output_base / db.rel_path, False, "missing key"))
            continue

        out_path = output_base / db.rel_path
        if incremental and out_path.exists() and db.path.stat().st_mtime <= out_path.stat().st_mtime:
            results.append(DecryptResult(db.rel_path, db.path, out_path, True, "skipped unchanged"))
            continue

        if progress:
            progress(f"Decrypting {db.rel_path}")

        # Decrypt into a sibling temp file, then swap it in. A long-running
        # daemon and a CLI call can then overlap without a reader ever seeing a
        # half-written database; a locked destination is retried next cycle.
        tmp_path = out_path.with_name(out_path.name + ".tmp")
        try:
            ok = decrypt_database(db.path, tmp_path, key_info["enc_key"])
            if ok:
                out_path.parent.mkdir(parents=True, exist_ok=True)
                os.replace(tmp_path, out_path)
                results.append(DecryptResult(db.rel_path, db.path, out_path, True, ""))
            else:
                tmp_path.unlink(missing_ok=True)
                results.append(DecryptResult(db.rel_path, db.path, out_path, False, "decrypt failed"))
        except OSError as exc:
            tmp_path.unlink(missing_ok=True)
            results.append(DecryptResult(db.rel_path, db.path, out_path, False, f"locked: {exc.strerror or exc}"))

    return results


def group_salts(databases: Iterable[DatabaseFile]) -> dict[str, list[str]]:
    salt_to_dbs: dict[str, list[str]] = {}
    for db in databases:
        salt_to_dbs.setdefault(db.salt, []).append(db.rel_path)
    return salt_to_dbs
