"""Windows-only WeChat 4.x database key extraction.

Two read-only memory scan strategies are supported:

* ``config_cipher`` (WeChat 4.1.10+, verified on 4.1.15.x): newer builds no
  longer keep the raw SQLCipher key as a plain ``x'<key><salt>'`` literal in
  memory. They keep a ``com.Tencent.WCDB.Config.Cipher`` object whose blob is
  XOR-obfuscated. We locate the string object, walk the pointer chain, decode
  the blob and verify each candidate key against page-1 HMAC of the real DB.
* ``legacy_hex`` (WeChat 4.0.x - 4.1.9): plain ``x'...'`` literal scan.

Only keys that pass HMAC verification are ever written to disk.

The Config.Cipher scanning algorithm is adapted from
TANGandXUE/wcdb-key-tool (MIT licence), see https://github.com/TANGandXUE/wcdb-key-tool
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import os
import platform
import re
import struct
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .crypto import DatabaseFile, collect_db_files, group_salts, verify_enc_key
from .keys import dump_keys

ProgressFn = Callable[[str], None]

PROCESS_QUERY_INFORMATION = 0x0400
PROCESS_VM_READ = 0x0010
MEM_COMMIT = 0x1000
PAGE_NOACCESS = 0x01
PAGE_GUARD = 0x100
READABLE_PROTECTS = {0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80}
TH32CS_SNAPPROCESS = 0x00000002
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value
CHUNK_SIZE = 16 * 1024 * 1024
OVERLAP_SIZE = 256

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True) if os.name == "nt" else None


class MEMORY_BASIC_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("BaseAddress", ctypes.c_size_t),
        ("AllocationBase", ctypes.c_size_t),
        ("AllocationProtect", wt.DWORD),
        ("RegionSize", ctypes.c_size_t),
        ("State", wt.DWORD),
        ("Protect", wt.DWORD),
        ("Type", wt.DWORD),
    ]


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wt.DWORD),
        ("cntUsage", wt.DWORD),
        ("th32ProcessID", wt.DWORD),
        ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", wt.DWORD),
        ("cntThreads", wt.DWORD),
        ("th32ParentProcessID", wt.DWORD),
        ("pcPriClassBase", wt.LONG),
        ("dwFlags", wt.DWORD),
        ("szExeFile", wt.WCHAR * 260),
    ]


if kernel32 is not None:
    kernel32.CreateToolhelp32Snapshot.argtypes = [wt.DWORD, wt.DWORD]
    kernel32.CreateToolhelp32Snapshot.restype = wt.HANDLE
    kernel32.Process32FirstW.argtypes = [wt.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
    kernel32.Process32FirstW.restype = wt.BOOL
    kernel32.Process32NextW.argtypes = [wt.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
    kernel32.Process32NextW.restype = wt.BOOL
    kernel32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
    kernel32.OpenProcess.restype = wt.HANDLE
    kernel32.VirtualQueryEx.argtypes = [
        wt.HANDLE,
        wt.LPCVOID,
        ctypes.POINTER(MEMORY_BASIC_INFORMATION),
        ctypes.c_size_t,
    ]
    kernel32.VirtualQueryEx.restype = ctypes.c_size_t
    kernel32.ReadProcessMemory.argtypes = [
        wt.HANDLE,
        wt.LPCVOID,
        wt.LPVOID,
        ctypes.c_size_t,
        ctypes.POINTER(ctypes.c_size_t),
    ]
    kernel32.ReadProcessMemory.restype = wt.BOOL
    kernel32.CloseHandle.argtypes = [wt.HANDLE]
    kernel32.CloseHandle.restype = wt.BOOL


@dataclass(frozen=True)
class ProcessInfo:
    pid: int
    name: str


@dataclass(frozen=True)
class FoundKey:
    salt: str
    enc_key: str
    pid: int
    address: int
    databases: list[str]


def require_windows() -> None:
    if os.name != "nt" or platform.system().lower() != "windows":
        raise RuntimeError("This package is Windows-only")


def is_admin() -> bool:
    """Return True when the current process can read other processes' memory."""
    if os.name != "nt":
        return False
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


SE_DEBUG_NAME = "SeDebugPrivilege"
TOKEN_ADJUST_PRIVILEGES = 0x0020
TOKEN_QUERY = 0x0008
SE_PRIVILEGE_ENABLED = 0x0002


class _LUID(ctypes.Structure):
    _fields_ = [("LowPart", wt.DWORD), ("HighPart", wt.LONG)]


class _LUID_AND_ATTRIBUTES(ctypes.Structure):
    _fields_ = [("Luid", _LUID), ("Attributes", wt.DWORD)]


class _TOKEN_PRIVILEGES(ctypes.Structure):
    _fields_ = [("PrivilegeCount", wt.DWORD), ("Privileges", _LUID_AND_ATTRIBUTES * 1)]


def enable_debug_privilege() -> bool:
    """Enable SeDebugPrivilege on the current token.

    An elevated token carries the privilege but leaves it disabled; explicit
    enabling makes ``OpenProcess(PROCESS_VM_READ)`` reliable even when WeChat
    happens to run with a restrictive DACL. Long-running daemons must do this
    once per process, not once per scan.
    """
    if os.name != "nt":
        return False
    try:
        advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)

        token = wt.HANDLE()
        if not advapi32.OpenProcessToken(
            kernel.GetCurrentProcess(), TOKEN_ADJUST_PRIVILEGES | TOKEN_QUERY, ctypes.byref(token)
        ):
            return False
        try:
            luid = _LUID()
            if not advapi32.LookupPrivilegeValueW(None, SE_DEBUG_NAME, ctypes.byref(luid)):
                return False
            privileges = _TOKEN_PRIVILEGES()
            privileges.PrivilegeCount = 1
            privileges.Privileges[0].Luid = luid
            privileges.Privileges[0].Attributes = SE_PRIVILEGE_ENABLED
            ok = advapi32.AdjustTokenPrivileges(
                token, False, ctypes.byref(privileges), 0, None, None
            )
            # AdjustTokenPrivileges reports success even for ERROR_NOT_ALL_ASSIGNED
            return bool(ok) and ctypes.get_last_error() == 0
        finally:
            kernel.CloseHandle(token)
    except Exception:
        return False


def list_processes(process_name: str = "Weixin.exe") -> list[ProcessInfo]:
    require_windows()
    assert kernel32 is not None

    snapshot = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if snapshot == INVALID_HANDLE_VALUE:
        raise ctypes.WinError(ctypes.get_last_error())

    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
        processes: list[ProcessInfo] = []
        if not kernel32.Process32FirstW(snapshot, ctypes.byref(entry)):
            return processes
        while True:
            name = entry.szExeFile
            if name.lower() == process_name.lower():
                processes.append(ProcessInfo(int(entry.th32ProcessID), name))
            if not kernel32.Process32NextW(snapshot, ctypes.byref(entry)):
                break
        return processes
    finally:
        kernel32.CloseHandle(snapshot)


def open_process(pid: int) -> int:
    assert kernel32 is not None
    handle = kernel32.OpenProcess(PROCESS_QUERY_INFORMATION | PROCESS_VM_READ, False, pid)
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    return handle


def enum_readable_regions(handle: int) -> list[tuple[int, int]]:
    regions: list[tuple[int, int]] = []
    address = 0
    mbi = MEMORY_BASIC_INFORMATION()
    max_address = 0x7FFF_FFFF_FFFF

    while address < max_address:
        size = kernel32.VirtualQueryEx(
            handle,
            ctypes.c_void_p(address),
            ctypes.byref(mbi),
            ctypes.sizeof(mbi),
        )
        if not size:
            break

        protect = int(mbi.Protect)
        base = int(mbi.BaseAddress)
        region_size = int(mbi.RegionSize)
        base_protect = protect & 0xFF
        readable = (
            int(mbi.State) == MEM_COMMIT
            and base_protect in READABLE_PROTECTS
            and not (protect & PAGE_GUARD)
            and base_protect != PAGE_NOACCESS
            and region_size > 0
        )
        if readable:
            regions.append((base, region_size))

        next_address = base + region_size
        if next_address <= address:
            break
        address = next_address

    return regions


def read_memory(handle: int, address: int, size: int) -> bytes | None:
    if size <= 0:
        return None
    buffer = ctypes.create_string_buffer(size)
    bytes_read = ctypes.c_size_t(0)
    ok = kernel32.ReadProcessMemory(
        handle,
        ctypes.c_void_p(address),
        buffer,
        size,
        ctypes.byref(bytes_read),
    )
    if not ok or bytes_read.value == 0:
        return None
    return buffer.raw[: bytes_read.value]


def iter_region_chunks(handle: int, regions: list[tuple[int, int]], overlap: int = 0):
    """Yield ``(data_base, data)`` for readable chunks with optional overlap."""
    for base, size in regions:
        offset = 0
        tail = b""
        while offset < size:
            requested = min(CHUNK_SIZE, size - offset)
            chunk = read_memory(handle, base + offset, requested)
            if chunk:
                data_base = base + offset - len(tail) if tail else base + offset
                data = tail + chunk
                yield data_base, data
                tail = data[-overlap:] if overlap else b""
            else:
                tail = b""
            offset += requested


# ---------------------------------------------------------------------------
# Strategy 1: WeChat 4.1.10+ Config.Cipher runtime scan
# ---------------------------------------------------------------------------

CONFIG_CIPHER_NAME = b"com.Tencent.WCDB.Config.Cipher"
CONFIG_XOR_MASK = bytes.fromhex(
    "d2c7442458020000004889442450488b"
    "450048844c2448488944254048584c24"
)
CONFIG_BLOB_MAX = 1024
MAX_USER_ADDRESS = 0x0000_8000_0000_0000
CONFIG_LITERAL_RE = re.compile(rb"[xX]'([0-9a-fA-F]{64,192})'")


def _u64(data: bytes, offset: int) -> int:
    if offset < 0 or offset + 8 > len(data):
        return 0
    return struct.unpack_from("<Q", data, offset)[0]


def _xor_repeat(data: bytes, mask: bytes) -> bytes:
    return bytes(value ^ mask[index % len(mask)] for index, value in enumerate(data))


def _looks_like_key(data: bytes) -> bool:
    return (
        len(data) == 32
        and len(set(data)) >= 15
        and data not in {b"\x00" * 32, b"\xff" * 32}
    )


def _find_bytes(handle: int, regions: list[tuple[int, int]], needle: bytes) -> set[int]:
    addresses: set[int] = set()
    for data_base, haystack in iter_region_chunks(handle, regions, overlap=len(needle) - 1):
        pos = haystack.find(needle)
        while pos >= 0:
            addresses.add(data_base + pos)
            pos = haystack.find(needle, pos + 1)
    return addresses


def _config_key_candidates(blob: bytes) -> list[tuple[str, str | None]]:
    """Decode an obfuscated Config.Cipher blob into (enc_key_hex, salt_hex)."""
    if not blob or len(blob) > CONFIG_BLOB_MAX:
        return []
    decoded = _xor_repeat(blob, CONFIG_XOR_MASK)
    out: list[tuple[str, str | None]] = []
    seen: set[tuple[str, str | None]] = set()
    for match in CONFIG_LITERAL_RE.finditer(decoded):
        run = match.group(1).decode("ascii").lower()
        starts = [0]
        if len(run) > 96:
            starts.extend(range(0, len(run) - 63, 32))
            starts.append(len(run) - 64)
        for start in dict.fromkeys(starts):
            if start < 0 or start + 64 > len(run):
                continue
            enc_key_hex = run[start : start + 64]
            try:
                enc_key = bytes.fromhex(enc_key_hex)
            except ValueError:
                continue
            if not _looks_like_key(enc_key):
                continue
            embedded_salt = run[start + 64 : start + 96] if start + 96 <= len(run) else None
            item = (enc_key_hex, embedded_salt)
            if item not in seen:
                seen.add(item)
                out.append(item)
    return out


def _record_candidate(
    enc_key_hex: str,
    embedded_salt: str | None,
    address: int,
    pid: int,
    db_files: list[DatabaseFile],
    salt_to_dbs: dict[str, list[str]],
    found: dict[str, FoundKey],
    remaining_salts: set[str],
    progress: ProgressFn | None,
) -> int:
    if not remaining_salts:
        return 0
    try:
        enc_key = bytes.fromhex(enc_key_hex)
    except ValueError:
        return 0
    if not _looks_like_key(enc_key):
        return 0

    targets = [embedded_salt] if embedded_salt in remaining_salts else list(remaining_salts)
    matched = 0
    for salt_hex in targets:
        if salt_hex not in remaining_salts:
            continue
        for db in db_files:
            if db.salt == salt_hex and verify_enc_key(enc_key, db.page1):
                found[salt_hex] = FoundKey(
                    salt=salt_hex,
                    enc_key=enc_key_hex,
                    pid=pid,
                    address=address,
                    databases=salt_to_dbs[salt_hex],
                )
                remaining_salts.discard(salt_hex)
                matched += 1
                if progress:
                    progress(f"verified key for salt {salt_hex[:12]}... ({', '.join(salt_to_dbs[salt_hex][:3])})")
                break
    return matched


def scan_config_cipher(
    handle: int,
    regions: list[tuple[int, int]],
    pid: int,
    db_files: list[DatabaseFile],
    salt_to_dbs: dict[str, list[str]],
    found: dict[str, FoundKey],
    remaining_salts: set[str],
    progress: ProgressFn | None = None,
) -> dict:
    stats = {"needle_occurrences": 0, "nodes": 0, "candidates": 0, "matched": 0}
    needle_addresses = _find_bytes(handle, regions, CONFIG_CIPHER_NAME)
    stats["needle_occurrences"] = len(needle_addresses)
    if not needle_addresses:
        return stats

    pair_patterns = [
        struct.pack("<Q", addr) + struct.pack("<Q", len(CONFIG_CIPHER_NAME))
        for addr in needle_addresses
    ]
    seen: set[tuple[str, str | None]] = set()

    for data_base, data in iter_region_chunks(handle, regions, overlap=0x80):
        if not remaining_salts:
            break
        for pattern in pair_patterns:
            pos = data.find(pattern)
            while pos >= 0:
                qaddr = data_base + pos
                node = read_memory(handle, qaddr - 0x10, 0x50)
                if node and len(node) >= 0x40:
                    if (
                        _u64(node, 0x10) in needle_addresses
                        and _u64(node, 0x18) == len(CONFIG_CIPHER_NAME)
                    ):
                        config_ptr = _u64(node, 0x28)
                        if 0x10000 <= config_ptr < MAX_USER_ADDRESS:
                            stats["nodes"] += 1
                            obj = read_memory(handle, config_ptr + 0x88, 0x28)
                            if obj and len(obj) >= 0x18:
                                data_ptr = _u64(obj, 0x08)
                                data_len = _u64(obj, 0x10)
                                if (
                                    0 < data_len <= CONFIG_BLOB_MAX
                                    and 0x10000 <= data_ptr < MAX_USER_ADDRESS
                                ):
                                    blob = read_memory(handle, data_ptr, int(data_len))
                                    if blob and len(blob) == data_len:
                                        for enc_hex, salt_hex in _config_key_candidates(blob):
                                            item = (enc_hex, salt_hex)
                                            if item in seen:
                                                continue
                                            seen.add(item)
                                            stats["candidates"] += 1
                                            stats["matched"] += _record_candidate(
                                                enc_hex,
                                                salt_hex,
                                                data_ptr,
                                                pid,
                                                db_files,
                                                salt_to_dbs,
                                                found,
                                                remaining_salts,
                                                progress,
                                            )
                pos = data.find(pattern, pos + 1)
    return stats


# ---------------------------------------------------------------------------
# Strategy 2: legacy plain x'...' literal scan (WeChat 4.0.x - 4.1.9)
# ---------------------------------------------------------------------------

LEGACY_HEX_RE = re.compile(rb"x'([0-9a-fA-F]{64,192})'")


def scan_legacy_hex(
    handle: int,
    regions: list[tuple[int, int]],
    pid: int,
    db_files: list[DatabaseFile],
    salt_to_dbs: dict[str, list[str]],
    found: dict[str, FoundKey],
    remaining_salts: set[str],
    progress: ProgressFn | None = None,
) -> dict:
    stats = {"candidates": 0, "matched": 0}
    for data_base, data in iter_region_chunks(handle, regions, overlap=OVERLAP_SIZE):
        if not remaining_salts:
            break
        for match in LEGACY_HEX_RE.finditer(data):
            hex_str = match.group(1).decode("ascii").lower()
            address = data_base + match.start()
            candidates: list[tuple[str, str | None]] = []
            if len(hex_str) == 64:
                candidates.extend((hex_str, db.salt) for db in db_files if db.salt in remaining_salts)
            elif len(hex_str) == 96:
                candidates.append((hex_str[:64], hex_str[64:]))
            elif len(hex_str) > 96 and len(hex_str) % 2 == 0:
                candidates.append((hex_str[:64], hex_str[-32:]))

            for enc_hex, salt_hex in candidates:
                stats["candidates"] += 1
                stats["matched"] += _record_candidate(
                    enc_hex,
                    salt_hex,
                    address,
                    pid,
                    db_files,
                    salt_to_dbs,
                    found,
                    remaining_salts,
                    progress,
                )
    return stats


def cross_verify_keys(
    db_files: list[DatabaseFile],
    salt_to_dbs: dict[str, list[str]],
    found: dict[str, FoundKey],
) -> None:
    """One key can be shared by several databases with different salts."""
    missing_salts = set(salt_to_dbs) - set(found)
    for salt_hex in list(missing_salts):
        db_page = next((db.page1 for db in db_files if db.salt == salt_hex), None)
        if db_page is None:
            continue
        for known in list(found.values()):
            if verify_enc_key(bytes.fromhex(known.enc_key), db_page):
                found[salt_hex] = FoundKey(
                    salt=salt_hex,
                    enc_key=known.enc_key,
                    pid=known.pid,
                    address=known.address,
                    databases=salt_to_dbs[salt_hex],
                )
                break


def build_key_map(db_files: list[DatabaseFile], found: dict[str, FoundKey], db_dir: Path) -> dict:
    result: dict = {"_db_dir": str(db_dir)}
    for db in db_files:
        item = found.get(db.salt)
        if item:
            result[db.rel_path] = {
                "enc_key": item.enc_key,
                "salt": db.salt,
                "size_mb": round(db.size / 1024 / 1024, 1),
                "pid": item.pid,
                "address": f"0x{item.address:016X}",
            }
    return result


def extract_keys(
    db_dir: str | os.PathLike[str],
    *,
    output: str | os.PathLike[str] | None = None,
    process_name: str = "Weixin.exe",
    progress: ProgressFn | None = None,
    strategies: tuple[str, ...] = ("config_cipher", "legacy_hex"),
) -> dict:
    """Extract verified database keys from the running WeChat process.

    Raises RuntimeError when no (or only partial) keys could be verified.
    Reading another process' memory normally requires an elevated process.
    """
    require_windows()
    assert kernel32 is not None

    base = Path(db_dir)
    db_files = collect_db_files(base)
    if not db_files:
        raise RuntimeError(f"No .db files found under {base}")

    salt_to_dbs = group_salts(db_files)
    remaining_salts = set(salt_to_dbs)
    found: dict[str, FoundKey] = {}

    processes = list_processes(process_name)
    if not processes:
        raise RuntimeError(f"{process_name} is not running")

    scan_stats: list[dict] = []
    for process in processes:
        if progress:
            progress(f"scanning {process.name} pid={process.pid}")
        try:
            handle = open_process(process.pid)
        except OSError as exc:
            if progress:
                progress(f"cannot open pid={process.pid}: {exc}")
            continue
        try:
            regions = enum_readable_regions(handle)
            for strategy in strategies:
                if not remaining_salts:
                    break
                if strategy == "config_cipher":
                    stats = scan_config_cipher(
                        handle, regions, process.pid, db_files, salt_to_dbs,
                        found, remaining_salts, progress,
                    )
                elif strategy == "legacy_hex":
                    stats = scan_legacy_hex(
                        handle, regions, process.pid, db_files, salt_to_dbs,
                        found, remaining_salts, progress,
                    )
                else:
                    continue
                stats["strategy"] = strategy
                stats["pid"] = process.pid
                scan_stats.append(stats)
        finally:
            kernel32.CloseHandle(handle)
        if not remaining_salts:
            break

    cross_verify_keys(db_files, salt_to_dbs, found)
    result = build_key_map(db_files, found, base)
    if len(result) == 1:
        raise RuntimeError(
            "No verified keys were extracted. Make sure WeChat is logged in and "
            "the CLI runs with administrator rights (reading Weixin.exe memory)."
        )

    if output:
        dump_keys(result, output)

    return result
