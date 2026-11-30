"""Resident key watchdog — turns "authorise every time" into "authorise once".

Reading ``Weixin.exe`` memory needs a high-integrity token, which is why a plain
``wechat-cli keys`` call triggers UAC. This watchdog is started once at logon by
the Windows Task Scheduler with the highest available privileges, so the
elevated token is acquired a single time and then reused forever.

Duties
------
``keys``
    Watch ``db_storage`` for databases whose SQLCipher key is missing (a shard
    WeChat created after the last scan) or no longer valid (database recreated),
    and re-extract from memory whenever that happens.
``sync``
    Optionally keep the plaintext copy fresh, so ``wechat-cli messages`` never
    pays the decrypt cost.

Everything the agent needs is written to ``daemon_status.json`` next to the key
file: heartbeat, coverage, last scan result, last error.
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from .crypto import collect_db_files, decrypt_databases, verify_enc_key
from .keys import get_key_info, load_keys
from .paths import discover_db_dir, write_source_meta
from .scanner import enable_debug_privilege, extract_keys, is_admin, list_processes

LogFn = Callable[[str], None]

DEFAULT_INTERVAL = 60.0
DEFAULT_DECRYPT_INTERVAL = 300.0
SCAN_RETRY_BASE = 30.0
SCAN_RETRY_MAX = 900.0
NEEDS_ELEVATION_RETRY = 600.0
RESCAN_AFTER_STALL = 600.0


def now_iso() -> str:
    return datetime.now().strftime("%Y-%m-%dT%H:%M:%S")


def atomic_write_json(path: Path, payload: dict) -> None:
    """Write via temp file + replace so readers never see a partial document."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    for attempt in range(5):
        try:
            os.replace(tmp, path)
            return
        except OSError:
            if attempt == 4:
                tmp.unlink(missing_ok=True)
                raise
            time.sleep(0.2)


class FileLogger:
    """Tiny rotating logger; the daemon has no console under pythonw.exe."""

    def __init__(self, path: Path, max_bytes: int = 2 * 1024 * 1024):
        self.path = Path(path)
        self.max_bytes = max_bytes
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def __call__(self, message: str) -> None:
        line = f"{now_iso()} {message}\n"
        try:
            if self.path.exists() and self.path.stat().st_size > self.max_bytes:
                backup = self.path.with_suffix(self.path.suffix + ".1")
                backup.unlink(missing_ok=True)
                os.replace(self.path, backup)
            with self.path.open("a", encoding="utf-8") as handle:
                handle.write(line)
        except OSError:
            pass


class InstanceLock:
    """Prevent two watchdogs from fighting over the same key file."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self._handle = None

    def acquire(self) -> bool:
        try:
            import msvcrt

            self.path.parent.mkdir(parents=True, exist_ok=True)
            handle = self.path.open("a+b")
            handle.seek(0, os.SEEK_END)
            if handle.tell() == 0:
                handle.write(b"\0")
                handle.flush()
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            self._handle = handle
            return True
        except (OSError, ImportError):
            if self._handle is not None:
                self._handle.close()
                self._handle = None
            return False

    def release(self) -> None:
        if self._handle is None:
            return
        try:
            import msvcrt

            self._handle.seek(0)
            msvcrt.locking(self._handle.fileno(), msvcrt.LK_UNLCK, 1)
        except (OSError, ImportError):
            pass
        finally:
            self._handle.close()
            self._handle = None


def key_health(db_dir: Path, keys: dict) -> dict:
    """Which databases still lack a working key?

    ``missing`` — no key entry at all (new shard).
    ``stale``   — key entry exists but fails page-1 HMAC (database recreated).
    """
    files = collect_db_files(db_dir)
    missing: list[str] = []
    stale: list[str] = []
    good_salts: set[str] = set()
    all_salts: set[str] = set()

    for db in files:
        all_salts.add(db.salt)
        info = get_key_info(keys, db.rel_path)
        if not info or not info.get("enc_key"):
            missing.append(db.rel_path)
            continue
        try:
            ok = verify_enc_key(bytes.fromhex(info["enc_key"]), db.page1)
        except (ValueError, TypeError):
            ok = False
        if ok:
            good_salts.add(db.salt)
        else:
            stale.append(db.rel_path)

    return {
        "files": len(files),
        "salts_total": len(all_salts),
        "salts_covered": len(good_salts),
        "missing": missing,
        "stale": stale,
        "healthy": not missing and not stale,
    }


@dataclass
class WatchdogConfig:
    db_dir: Path | None
    keys_file: Path
    decrypted_dir: Path
    status_file: Path
    log_file: Path | None = None
    interval: float = DEFAULT_INTERVAL
    decrypt_interval: float = DEFAULT_DECRYPT_INTERVAL
    process_name: str = "Weixin.exe"
    verbose: bool = False
    log: LogFn | None = None


class Watchdog:
    def __init__(self, config: WatchdogConfig, mode: str = "daemon"):
        self.cfg = config
        self.mode = mode
        self._log: LogFn = config.log or (lambda _m: None)
        self.elevated = is_admin()
        self._next_scan_at = 0.0
        self._last_scan_at = 0.0
        self._next_decrypt_at = 0.0
        self._scan_failures = 0
        self._last_scan_missing: tuple[str, ...] = ()
        self._state_name = ""
        self._started_monotonic = time.monotonic()
        self.status: dict[str, Any] = {
            "pid": os.getpid(),
            "mode": mode,
            "started_at": now_iso(),
            "heartbeat_at": now_iso(),
            "elevated": self.elevated,
            "state": "starting",
            "state_detail": "",
            "interval": config.interval,
            "database": {"dir": str(config.db_dir) if config.db_dir else ""},
            "keys": {"file": str(config.keys_file), "entries": 0, "salts_covered": 0, "salts_total": 0,
                     "missing_files": [], "stale_files": []},
            "wechat": {"running": False, "pids": []},
            "last_scan": {},
            "decrypt": {"enabled": config.decrypt_interval > 0, "last_at": "", "failed": 0, "files": 0},
            "counters": {"cycles": 0, "scans": 0, "decrypts": 0},
            "errors": [],
        }

    # -- helpers ---------------------------------------------------------

    def _state(self, name: str, detail: str = "") -> None:
        if name != self._state_name:
            self._log(f"state -> {name}" + (f" ({detail})" if detail else ""))
            self._state_name = name
        self.status["state"] = name
        self.status["state_detail"] = detail

    def _error(self, message: str) -> None:
        self._log(f"ERROR {message}")
        errors = self.status.setdefault("errors", [])
        errors.insert(0, {"at": now_iso(), "message": message})
        del errors[20:]

    def _save(self) -> None:
        try:
            atomic_write_json(self.cfg.status_file, self.status)
        except OSError as exc:
            self._log(f"cannot write status file: {exc}")

    def _load_keys(self) -> dict:
        if not self.cfg.keys_file.exists():
            return {}
        try:
            return load_keys(self.cfg.keys_file)
        except (OSError, ValueError) as exc:
            self._error(f"key file unreadable ({exc}); treating as empty")
            return {}

    def _save_keys(self, keys: dict, db_dir: Path) -> None:
        merged = {k: v for k, v in keys.items() if not k.startswith("_")}
        payload = {"_db_dir": str(db_dir), **merged}
        atomic_write_json(self.cfg.keys_file, payload)

    # -- one pass --------------------------------------------------------

    def cycle(self) -> dict:
        started = time.monotonic()
        self.status["heartbeat_at"] = now_iso()
        self.status["uptime_seconds"] = int(started - self._started_monotonic)
        self.status["counters"]["cycles"] += 1
        # Publish the heartbeat before the (possibly slow) memory scan so
        # `service status` sees a live daemon within a second of launch.
        self._save()

        db_dir = self.cfg.db_dir
        if db_dir is None or not (db_dir / "message").is_dir():
            db_dir = discover_db_dir()
            self.cfg.db_dir = db_dir
        elif self.status["counters"]["cycles"] % 10 == 0:
            # Re-check every 10 cycles: a WeChat account switch moves db_storage.
            fresher = discover_db_dir()
            if fresher is not None and fresher != db_dir and (fresher / "message").is_dir():
                self._log(f"data directory moved: {db_dir} -> {fresher}")
                db_dir = fresher
                self.cfg.db_dir = fresher
        if db_dir is None:
            self._state("no_db_dir", "cannot locate WeChat db_storage")
            self._save()
            return self.snapshot()
        self.status["database"]["dir"] = str(db_dir)

        try:
            processes = list_processes(self.cfg.process_name)
        except Exception as exc:  # pragma: no cover - defensive
            processes = []
            self._error(f"cannot enumerate processes: {exc}")
        self.status["wechat"] = {
            "running": bool(processes),
            "pids": [p.pid for p in processes],
        }

        keys = self._load_keys()
        health = key_health(db_dir, keys)
        self.status["keys"].update(
            {
                "entries": len(keys),
                "salts_covered": health["salts_covered"],
                "salts_total": health["salts_total"],
                "files": health["files"],
                "missing_files": health["missing"][:10],
                "stale_files": health["stale"][:10],
                "healthy": health["healthy"],
            }
        )

        if not health["healthy"]:
            self._maybe_scan(db_dir, keys, health, processes)
        elif self.status["elevated"] is False:
            self._state("watching", "keys complete; not elevated is harmless until a new shard appears")
        else:
            self._state("watching")

        if self.cfg.decrypt_interval > 0 and self.status["keys"].get("healthy", health["healthy"]):
            self._maybe_decrypt(db_dir)

        self._save()
        return self.snapshot()

    def _maybe_scan(self, db_dir: Path, keys: dict, health: dict, processes: list) -> None:
        now = time.monotonic()
        if not processes:
            self._state("wechat_not_running", "keys incomplete, waiting for Weixin.exe")
            self._next_scan_at = now + max(self.cfg.interval, 30.0)
            return
        if not self.elevated:
            self._state(
                "needs_elevation",
                "keys incomplete and this process is not administrator — run `wechat-cli service install`",
            )
            self._next_scan_at = now + NEEDS_ELEVATION_RETRY
            return
        if now < self._next_scan_at:
            self._state("scan_pending", f"retry in {int(self._next_scan_at - now)}s")
            return
        signature = tuple(sorted(health["missing"] + health["stale"]))
        if (
            signature == self._last_scan_missing
            and self.status.get("last_scan", {}).get("at")
            and now - self._last_scan_at < RESCAN_AFTER_STALL
        ):
            self._state("scan_stalled", "same databases still uncovered; backing off")
            return

        self._state("scanning", f"{len(health['missing'])} missing / {len(health['stale'])} stale")
        enable_debug_privilege()
        self.status["counters"]["scans"] += 1
        try:
            fresh = extract_keys(
                db_dir,
                output=None,
                process_name=self.cfg.process_name,
                progress=self._log if self.cfg.verbose else None,
            )
        except Exception as exc:
            self._scan_failures += 1
            delay = min(SCAN_RETRY_MAX, SCAN_RETRY_BASE * (2 ** (self._scan_failures - 1)))
            self._next_scan_at = now + delay
            self._last_scan_at = now
            self._last_scan_missing = signature
            self.status["last_scan"] = {
                "at": now_iso(), "result": "failed", "detail": str(exc),
                "retry_in": int(delay), "failures": self._scan_failures,
            }
            self._error(f"key scan failed: {exc}")
            self._state("scan_failed", f"retrying in {int(delay)}s: {exc}"[:160])
            return

        merged = {k: v for k, v in keys.items() if not k.startswith("_")}
        merged.update(fresh)
        self._save_keys(merged, db_dir)
        added = len(fresh)

        # re-check so the status reflects reality right after the scan
        recheck = key_health(db_dir, merged)
        self.status["keys"].update(
            {
                "entries": len(merged),
                "salts_covered": recheck["salts_covered"],
                "salts_total": recheck["salts_total"],
                "missing_files": recheck["missing"][:10],
                "stale_files": recheck["stale"][:10],
                "healthy": recheck["healthy"],
            }
        )
        self._scan_failures = 0
        self._next_scan_at = now + self.cfg.interval
        self._last_scan_at = now
        self._last_scan_missing = tuple(sorted(recheck["missing"] + recheck["stale"]))
        self.status["last_scan"] = {
            "at": now_iso(),
            "result": "ok" if recheck["healthy"] else "partial",
            "added": added,
            "salts_covered": recheck["salts_covered"],
            "salts_total": recheck["salts_total"],
            "still_missing": recheck["missing"][:10],
            "failures": 0,
        }
        self._log(
            f"scan ok: {added} key(s) verified, "
            f"{recheck['salts_covered']}/{recheck['salts_total']} salts covered"
        )
        if recheck["healthy"]:
            self._state("watching")
        else:
            self._state(
                "keys_incomplete",
                f"{len(recheck['missing'])} database(s) still have no key "
                f"(they may be created later by WeChat)",
            )

    def _maybe_decrypt(self, db_dir: Path) -> None:
        now = time.monotonic()
        if now < self._next_decrypt_at:
            return
        keys = self._load_keys()
        self._next_decrypt_at = now + self.cfg.decrypt_interval
        try:
            self.cfg.decrypted_dir.mkdir(parents=True, exist_ok=True)
            results = decrypt_databases(db_dir, self.cfg.decrypted_dir, keys, incremental=True)
            write_source_meta(self.cfg.decrypted_dir, db_dir)
        except Exception as exc:
            self._error(f"decrypt sync failed: {exc}")
            return
        failed = [item for item in results if not item.ok]
        wrote = [item for item in results if item.ok and item.reason != "skipped unchanged"]
        self.status["decrypt"] = {
            "enabled": True,
            "last_at": now_iso(),
            "files": len(wrote),
            "skipped": len(results) - len(wrote) - len(failed),
            "failed": len(failed),
            "failed_files": [item.rel_path for item in failed][:10],
        }
        self.status["counters"]["decrypts"] += 1
        if wrote:
            self._log(f"decrypt sync: {len(wrote)} database(s) refreshed")

    # -- loop ------------------------------------------------------------

    def snapshot(self) -> dict:
        return json.loads(json.dumps(self.status, ensure_ascii=False))

    def run(self, stop: Callable[[], bool] | None = None) -> dict:
        self._log(
            f"watchdog start pid={os.getpid()} elevated={self.elevated} "
            f"interval={self.cfg.interval:g}s decrypt_interval={self.cfg.decrypt_interval:g}s"
        )
        try:
            while True:
                try:
                    self.cycle()
                except Exception as exc:  # keep the daemon alive no matter what
                    self._error(f"cycle failed: {type(exc).__name__}: {exc}")
                if stop and stop():
                    break
                self._sleep(self.cfg.interval, stop)
        finally:
            self._state("stopped")
            self._save()
            self._log("watchdog stop")
        return self.snapshot()

    def _sleep(self, seconds: float, stop: Callable[[], bool] | None) -> None:
        deadline = time.monotonic() + max(0.0, seconds)
        while time.monotonic() < deadline:
            if stop and stop():
                return
            time.sleep(min(1.0, max(0.05, deadline - time.monotonic())))


def read_status(path: Path) -> dict | None:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def pid_alive(pid: int | None) -> bool:
    """True when a process with this pid exists right now."""
    if not pid or os.name != "nt":
        return False
    import ctypes
    import ctypes.wintypes as wt

    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    STILL_ACTIVE = 259
    try:
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        handle = kernel.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
        if not handle:
            return False
        try:
            code = wt.DWORD()
            if kernel.GetExitCodeProcess(handle, ctypes.byref(code)):
                return code.value == STILL_ACTIVE
            return True
        finally:
            kernel.CloseHandle(handle)
    except Exception:
        return False


def status_age_seconds(status: dict | None) -> float | None:
    """Seconds since the last heartbeat, based on file content (clock-skew safe)."""
    if not status:
        return None
    stamp = status.get("heartbeat_at")
    if not stamp:
        return None
    try:
        then = datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%S")
    except ValueError:
        return None
    return max(0.0, (datetime.now() - then).total_seconds())
