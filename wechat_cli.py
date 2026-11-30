#!/usr/bin/env python3
"""wechat-cli — agent-friendly WeChat message reader.

One binary, six commands. Everything an AI agent needs to pull WeChat
conversations as structured data, then write the daily report itself.

    wechat-cli doctor                 environment self-check (JSON)
    wechat-cli keys                   extract DB keys from Weixin.exe memory
    wechat-cli decrypt                decrypt db_storage to plaintext SQLite
    wechat-cli sessions               list chats with message counts
    wechat-cli messages               read messages (json / jsonl / md)
    wechat-cli fetch                  one-shot: keys -> decrypt -> messages
    wechat-cli service install        register the background key watchdog (one UAC)
    wechat-cli service status         daemon health, key coverage, last scan
    wechat-cli service remove         unregister it

Design rules for agents:
  * stdout is machine-readable (JSON by default, never mixed with logs)
  * every failure is still JSON on stdout: {"ok": false, "error": {...}}
  * exit code 0 = ok, 2 = handled error, 1 = unexpected crash

Docs: see README.md.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

try:  # allow running as a plain script: python wechat_cli.py ...
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from wechat_decrypt_core.crypto import collect_db_files, decrypt_databases
    from wechat_decrypt_core.keys import load_keys
    from wechat_decrypt_core.paths import discover_db_dir, discover_db_dirs
    from wechat_decrypt_core.reader import list_sessions, read_messages
    from wechat_decrypt_core.scanner import extract_keys, is_admin, list_processes, require_windows
except ImportError as exc:  # pragma: no cover
    print(json.dumps({"ok": False, "error": {"code": "import_error", "message": str(exc)}}, ensure_ascii=False))
    raise SystemExit(1)

VERSION = "0.2.0"
DEFAULT_KEYS = "wechat_keys.json"
DEFAULT_DECRYPTED = "wechat_decrypted"
DEFAULT_STATUS = "daemon_status.json"
DEFAULT_LIMIT = 500
DEFAULT_LOOKBACK_HOURS = 24
DEFAULT_WAIT = 60.0


class CliError(RuntimeError):
    def __init__(self, code: str, message: str, hint: str = ""):
        super().__init__(message)
        self.code = code
        self.message = message
        self.hint = hint


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def safe_print(text: str, stream=None) -> None:
    """print() that survives pythonw.exe, where std handles may be invalid."""
    try:
        print(text, file=stream if stream is not None else sys.stdout, flush=True)
    except (OSError, ValueError, AttributeError):
        pass


def log(message: str) -> None:
    safe_print(message, stream=sys.stderr)


def env_path(name: str, default: str) -> Path:
    return Path(os.environ.get(name) or default)


def home_dir() -> Path:
    """Directory that owns the key file, plaintext copy and daemon state.

    Anchored to the script location (override with ``WECHAT_CLI_HOME``) instead
    of the current directory: the background watchdog is launched by the Task
    Scheduler, whose working directory is ``C:\\Windows\\System32``.
    """
    override = os.environ.get("WECHAT_CLI_HOME")
    if override:
        return Path(override).expanduser().resolve()
    return Path(__file__).resolve().parent


def resolve_db_dir(value: str | None) -> Path:
    if value:
        path = Path(value)
        if not (path / "message").is_dir():
            raise CliError("db_dir_invalid", f"not a WeChat db_storage directory: {path}")
        return path
    discovered = discover_db_dir()
    if discovered is None:
        raise CliError(
            "db_dir_not_found",
            "cannot locate WeChat db_storage automatically",
            "pass --db-dir, or set WECHAT_CLI_DB_DIR to .../xwechat_files/<wxid>/db_storage",
        )
    return discovered


def resolve_decrypted_dir(value: str | None) -> Path:
    return Path(value) if value else env_path("WECHAT_CLI_DECRYPTED_DIR", str(home_dir() / DEFAULT_DECRYPTED))


def resolve_keys_file(value: str | None) -> Path:
    return Path(value) if value else env_path("WECHAT_CLI_KEYS", str(home_dir() / DEFAULT_KEYS))


def status_file() -> Path:
    return home_dir() / DEFAULT_STATUS


def parse_moment(text: str) -> datetime:
    raw = text.strip()
    match = re.fullmatch(r"(\d+)\s*([hdm])", raw, re.IGNORECASE)
    if match:
        amount = int(match.group(1))
        unit = match.group(2).lower()
        delta = {"h": timedelta(hours=amount), "d": timedelta(days=amount), "m": timedelta(minutes=amount)}[unit]
        return datetime.now() - delta
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw):
        return datetime.strptime(raw, "%Y-%m-%d")
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00")).astimezone().replace(tzinfo=None)
    except ValueError as exc:
        raise CliError("bad_time", f"cannot parse time: {text}", "use ISO 8601 (2026-11-30T09:00), a date (2026-11-30), or 24h / 3d") from exc


def build_window(args: argparse.Namespace) -> tuple[datetime, datetime, float | None]:
    now = datetime.now()
    until = parse_moment(args.until) if getattr(args, "until", None) else now
    if getattr(args, "since", None):
        since = parse_moment(args.since)
        lookback = None
    else:
        lookback = args.lookback_hours if getattr(args, "lookback_hours", None) is not None else DEFAULT_LOOKBACK_HOURS
        since = until - timedelta(hours=lookback)
    if since >= until:
        raise CliError("bad_window", "since must be earlier than until")
    return since, until, lookback


def fmt_dt(value: datetime) -> str:
    return value.strftime("%Y-%m-%dT%H:%M:%S")


def emit(payload: dict, fmt: str) -> None:
    if fmt == "jsonl":
        for message in payload.get("messages", []):
            safe_print(json.dumps(message, ensure_ascii=False))
        if not payload.get("messages"):
            safe_print(json.dumps({"ok": payload.get("ok", True), "total": 0}, ensure_ascii=False))
        return
    if fmt == "md":
        safe_print(payload.pop("_markdown", None) or render_generic_md(payload))
        return
    payload.pop("_markdown", None)
    safe_print(json.dumps(payload, ensure_ascii=False, indent=2))


def render_generic_md(payload: dict) -> str:
    """Small markdown view for non-message commands (doctor / sessions / keys)."""
    command = payload.get("command", "")
    lines = [f"# wechat-cli {command}", ""]
    if command == "doctor":
        lines.append(f"ready: {payload.get('ready')}")
        for check in payload.get("checks", []):
            lines.append(f"- [{'OK' if check.get('ok') else 'FAIL'}] {check['name']}: {check.get('detail', '')}")
    elif command == "sessions":
        lines.append(f"共 {payload.get('total', 0)} 个会话")
        for item in payload.get("sessions", []):
            kind = "群" if item.get("is_group") else "私"
            lines.append(f"- [{kind}] {item.get('session_name')} — {item.get('message_count')} 条（{item.get('session_id')}）")
    elif command == "service":
        lines.append(f"action: {payload.get('action')}")
        if payload.get("action") == "status":
            lines.append(f"- 已注册计划任务: {payload.get('installed')}")
            lines.append(f"- 守护进程运行中: {payload.get('running')}（pid {payload.get('pid')}）")
            lines.append(f"- 状态: {payload.get('state')} — {payload.get('state_detail')}")
            lines.append(f"- 密钥覆盖: {payload.get('salts_covered')}/{payload.get('salts_total')}")
            last = payload.get("last_scan") or {}
            if last:
                lines.append(f"- 最近扫描: {last.get('at')} {last.get('result')} 新增 {last.get('added', 0)}")
            if payload.get("hint"):
                lines.append(f"- 建议: {payload['hint']}")
        else:
            for key in ("installed", "started", "task_name", "state", "hint"):
                if payload.get(key) not in (None, ""):
                    lines.append(f"- {key}: {payload.get(key)}")
    else:
        for key, value in payload.items():
            if key in {"ok", "command"} or isinstance(value, (dict, list)):
                continue
            lines.append(f"- {key}: {value}")
    return "\n".join(lines) + "\n"


def fail(code: str, message: str, hint: str = "", exit_code: int = 2) -> int:
    safe_print(
        json.dumps(
            {"ok": False, "error": {"code": code, "message": message, "hint": hint}},
            ensure_ascii=False,
            indent=2,
        )
    )
    return exit_code


# ---------------------------------------------------------------------------
# markdown rendering (token friendly for LLMs)
# ---------------------------------------------------------------------------

def render_markdown(result: dict) -> str:
    window = result["window"]
    lines = [
        "# 微信消息上下文",
        "",
        f"- 时间窗口：{window['since'].replace('T', ' ')} → {window['until'].replace('T', ' ')}"
        + (f"（最近 {window['lookback_hours']} 小时）" if window.get("lookback_hours") else ""),
        f"- 消息总数：{result['total']}" + ("（已截断为最新若干条）" if result.get("truncated") else ""),
        f"- 涉及会话：{len(result.get('sessions', []))}",
        "",
    ]
    groups: dict[str, list[dict]] = {}
    for message in result.get("messages", []):
        groups.setdefault(message["session_name"], []).append(message)

    multi_day = len({m["time"][:10] for m in result.get("messages", [])}) > 1
    for name, messages in groups.items():
        is_group = messages[0]["is_group"]
        lines.append(f"## {name}（{'群聊' if is_group else '私聊'}，{len(messages)} 条）")
        lines.append("")
        for message in messages:
            stamp = message["time"][5:16] if multi_day else message["time"][11:16]
            who = "我" if message.get("is_self") else (message.get("sender_name") or "未知")
            lines.append(f"- {stamp} {who}：{message['content']}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


# ---------------------------------------------------------------------------
# commands
# ---------------------------------------------------------------------------

@dataclass
class DecryptSummary:
    total: int
    decrypted: int
    skipped: int
    failed: list[dict]

    def to_dict(self) -> dict:
        return {
            "total": self.total,
            "decrypted": self.decrypted,
            "skipped": self.skipped,
            "failed": len(self.failed),
            "failed_files": self.failed[:10],
        }


def do_decrypt(db_dir: Path, decrypted_dir: Path, keys_file: Path, *, incremental: bool, verbose: bool) -> DecryptSummary:
    from wechat_decrypt_core.crypto import decrypt_databases as _decrypt

    if not keys_file.exists():
        raise CliError(
            "keys_missing",
            f"key file not found: {keys_file}",
            "run `wechat-cli keys` first (needs admin), or `wechat-cli fetch` which does keys + decrypt + read",
        )
    keys = load_keys(keys_file)
    progress = log if verbose else None
    results = _decrypt(db_dir, decrypted_dir, keys, incremental=incremental, progress=progress)
    failed = [
        {"file": item.rel_path, "reason": item.reason}
        for item in results
        if not item.ok
    ]
    skipped = sum(1 for item in results if item.ok and item.reason == "skipped unchanged")
    decrypted = sum(1 for item in results if item.ok and item.reason != "skipped unchanged")

    # remember where the data came from, so message reading can identify "me"
    from wechat_decrypt_core.paths import write_source_meta

    write_source_meta(decrypted_dir, db_dir)
    return DecryptSummary(total=len(results), decrypted=decrypted, skipped=skipped, failed=failed)


def key_coverage(db_dir: Path, keys: dict) -> tuple[int, int]:
    db_files = collect_db_files(db_dir)
    salts = {db.salt for db in db_files}
    have = {
        info["salt"]
        for info in keys.values()
        if isinstance(info, dict) and info.get("salt")
    }
    return len(salts & have), len(salts)


def coverage_warnings(decrypted_dir: Path) -> list[str]:
    """Warn when some message shards were never decrypted (missing keys)."""
    from wechat_decrypt_core.reader import load_meta

    source = load_meta(decrypted_dir).get("source_db_dir")
    if not source:
        return []
    source_dir = Path(source) / "message"
    if not source_dir.is_dir():
        return []
    expected = {path.name for path in source_dir.glob("message_*.db")}
    present = {path.name for path in (decrypted_dir / "message").glob("message_*.db")}
    missing = sorted(expected - present)
    if not missing:
        return []
    return [
        "部分聊天分片未解密：" + ", ".join(missing)
        + "（后台守护进程会自动补齐；未安装时执行 `wechat-cli service install` 一次性授权即可）"
    ]


# ---------------------------------------------------------------------------
# background key watchdog — the reason agents never need to see UAC twice
# ---------------------------------------------------------------------------

def read_daemon_status() -> dict | None:
    from wechat_decrypt_core.daemon import read_status

    return read_status(status_file())


def daemon_alive(status: dict | None = None) -> bool:
    from wechat_decrypt_core.daemon import pid_alive, status_age_seconds

    status = status if status is not None else read_daemon_status()
    if not status or status.get("mode") != "daemon":
        return False  # a one-shot `service run --once` must not look like a daemon
    if not pid_alive(status.get("pid")):
        return False
    age = status_age_seconds(status)
    if age is None:
        return False
    interval = float(status.get("interval") or 60)
    return age <= max(90.0, interval * 2.5)


def keys_state(db_dir: Path, keys_file: Path) -> tuple[dict, int, int]:
    keys = load_keys(keys_file) if keys_file.exists() else {}
    covered, total = key_coverage(db_dir, keys)
    return keys, covered, total


def ensure_keys(
    db_dir: Path,
    keys_file: Path,
    *,
    process_name: str = "Weixin.exe",
    wait_seconds: float = 0.0,
    verbose: bool = False,
    force: bool = False,
    allow_incomplete: bool = False,
) -> tuple[dict, dict]:
    """Return usable keys, letting the background watchdog close any gap.

    An agent should never hit a UAC prompt: when the watchdog is alive we just
    wait for it to publish the key for a newly created shard.
    """
    keys, covered, total = keys_state(db_dir, keys_file)
    info = {
        "reused": True,
        "salts_covered": covered,
        "salts_total": total,
        "waited_seconds": 0,
        "source": "key file",
    }
    if total and covered == total and not force:
        return keys, info

    started = time.time()
    if wait_seconds > 0 and not is_admin() and daemon_alive():
        if verbose:
            log(f"keys cover {covered}/{total}; waiting up to {int(wait_seconds)}s for the watchdog…")
        deadline = started + wait_seconds
        while time.time() < deadline and covered < total:
            time.sleep(2.0)
            keys, covered, total = keys_state(db_dir, keys_file)
        info.update(
            salts_covered=covered,
            salts_total=total,
            waited_seconds=round(time.time() - started, 1),
            source="key watchdog",
        )
        if total and covered == total:
            return keys, info

    if is_admin():
        if verbose:
            log(f"extracting keys from {process_name} (needs elevation, already have it)")
        keys = extract_keys(
            db_dir, output=keys_file, process_name=process_name, progress=log if verbose else None
        )
        covered, total = key_coverage(db_dir, keys)
        info.update(reused=False, salts_covered=covered, salts_total=total, source="memory scan")
        if total and covered == total:
            return keys, info

    if total and covered == total:
        return keys, info
    if allow_incomplete:
        # fetch can still work with whatever keys exist; it reports the gap
        return keys, info

    status = read_daemon_status()
    hint = (
        "run `wechat-cli service install` once (one UAC prompt) so the background watchdog "
        "keeps keys complete automatically"
    )
    if not daemon_alive(status):
        hint = "the background watchdog is not running; " + hint
    raise CliError(
        "keys_incomplete",
        f"keys cover {covered}/{total} databases" + (" (no key file)" if not keys_file.exists() else ""),
        hint,
    )


def wait_for_alive(timeout: float) -> dict | None:
    """Wait until the watchdog reports a live heartbeat (pid check included)."""
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        status = read_daemon_status()
        if status:
            last = status
            if daemon_alive(status):
                return status
        time.sleep(1.0)
    return last


def cmd_service_run(args: argparse.Namespace) -> dict:
    from wechat_decrypt_core.daemon import FileLogger, InstanceLock, Watchdog, WatchdogConfig

    home = home_dir()
    log_path = Path(args.log_file) if args.log_file else home / "daemon.log"
    logger = FileLogger(log_path)

    lock = InstanceLock(home / "daemon.lock")
    if not args.once and not lock.acquire():
        raise CliError(
            "already_running",
            "another watchdog already holds the daemon lock",
            "use `wechat-cli service status` to inspect it, or `service remove` to stop it",
        )

    config = WatchdogConfig(
        db_dir=Path(args.db_dir) if args.db_dir else None,
        keys_file=resolve_keys_file(args.keys),
        decrypted_dir=resolve_decrypted_dir(args.decrypted_dir),
        status_file=status_file(),
        log_file=log_path,
        interval=max(5.0, args.interval),
        decrypt_interval=0.0 if args.no_decrypt else max(30.0, args.decrypt_interval),
        process_name=args.process_name,
        verbose=args.verbose,
        log=logger,
    )
    watchdog = Watchdog(config, mode="once" if args.once else "daemon")

    if args.once:
        payload = watchdog.cycle()
        payload.update({"ok": True, "command": "service", "action": "run", "once": True,
                        "log_file": str(log_path)})
        return payload

    try:
        watchdog.run()
    except KeyboardInterrupt:  # pragma: no cover - manual Ctrl+C
        pass
    finally:
        lock.release()
    payload = watchdog.snapshot()
    payload.update({"ok": True, "command": "service", "action": "run", "stopped": True})
    return payload


def cmd_service_status(args: argparse.Namespace) -> dict:
    from wechat_decrypt_core import autostart
    from wechat_decrypt_core.daemon import status_age_seconds

    home = home_dir()
    status = read_daemon_status()
    age = status_age_seconds(status)
    interval = float((status or {}).get("interval") or 60)
    installed = autostart.task_exists(args.task_name)
    alive = daemon_alive(status)

    db_dir = None
    try:
        db_dir = resolve_db_dir(args.db_dir)
    except CliError:
        pass
    keys_file = resolve_keys_file(args.keys)
    covered, total = (0, 0)
    if keys_file.exists() and db_dir is not None:
        covered, total = key_coverage(db_dir, load_keys(keys_file))

    healthy = installed and alive
    if healthy:
        hint = ""
    elif not installed:
        hint = "run `wechat-cli service install` once to make key extraction fully automatic"
    else:
        hint = f"task is registered but no fresh heartbeat; see {home / 'daemon.log'}"

    return {
        "ok": True,
        "command": "service",
        "action": "status",
        "healthy": healthy,
        "installed": installed,
        "task_name": args.task_name,
        "running": alive,
        "heartbeat_age_seconds": round(age, 1) if age is not None else None,
        "pid": (status or {}).get("pid"),
        "elevated": (status or {}).get("elevated"),
        "state": (status or {}).get("state"),
        "state_detail": (status or {}).get("state_detail"),
        "interval": (status or {}).get("interval"),
        "keys_file": str(keys_file),
        "salts_covered": covered,
        "salts_total": total,
        "database_dir": str(db_dir) if db_dir else None,
        "last_scan": (status or {}).get("last_scan", {}),
        "decrypt": (status or {}).get("decrypt", {}),
        "counters": (status or {}).get("counters", {}),
        "errors": (status or {}).get("errors", [])[:3],
        "log_file": str(home / "daemon.log"),
        "receipt": autostart.load_receipt(home),
        "hint": hint,
    }


def cmd_service_install(args: argparse.Namespace) -> dict:
    from wechat_decrypt_core import autostart

    if sys.platform != "win32":
        raise CliError("unsupported", "the background watchdog needs Windows Task Scheduler")
    if not is_admin():
        raise CliError(
            "not_elevated",
            "registering the logon task requires administrator rights",
            "confirm the UAC prompt, or right-click install-daemon.cmd → run as administrator",
        )

    home = home_dir()
    script = Path(__file__).resolve()
    command = autostart.python_for_background(sys.executable)

    tokens = [
        str(script), "service", "run", "--quiet",
        "--interval", f"{args.interval:g}",
        "--decrypt-interval", f"{args.decrypt_interval:g}",
    ]
    if args.no_decrypt:
        tokens.append("--no-decrypt")
    if args.db_dir:
        tokens += ["--db-dir", str(Path(args.db_dir).resolve())]
    if args.keys:
        tokens += ["--keys", str(Path(args.keys).resolve())]
    if args.decrypted_dir:
        tokens += ["--decrypted-dir", str(Path(args.decrypted_dir).resolve())]
    if args.verbose:
        tokens.append("--verbose")
    arguments = " ".join(f'"{token}"' for token in tokens)

    ok, output = autostart.create_task(command, arguments, str(home), name=args.task_name)
    if not ok:
        raise CliError(
            "install_failed",
            f"could not register task {args.task_name}: {output or 'unknown error'}",
            "run `schtasks /Create /TN <name> /XML <file>` manually, or run as administrator",
        )

    autostart.save_receipt(
        home,
        {
            "task_name": args.task_name,
            "command": command,
            "arguments": arguments,
            "working_directory": str(home),
            "installed_at": fmt_dt(datetime.now()),
            "interval": args.interval,
            "decrypt_interval": 0 if args.no_decrypt else args.decrypt_interval,
            "registered_by": f"{VERSION}",
        },
    )

    started, run_output = autostart.run_task(args.task_name)
    status = wait_for_alive(args.wait)
    alive = daemon_alive(status)

    payload = {
        "ok": True,
        "command": "service",
        "action": "install",
        "installed": True,
        "task_name": args.task_name,
        "command_line": f'"{command}" {arguments}',
        "working_directory": str(home),
        "started": started and alive,
        "start_output": run_output if not started else "",
        "elevated": (status or {}).get("elevated"),
        "state": (status or {}).get("state"),
        "heartbeat_age_seconds": (status or {}).get("heartbeat_at"),
        "keys": (status or {}).get("keys", {}),
        "last_scan": (status or {}).get("last_scan", {}),
        "log_file": str(home / "daemon.log"),
        "hint": "" if alive else "task registered; it will start at next logon (or run `schtasks /Run` manually)",
    }
    return payload


def cmd_service_remove(args: argparse.Namespace) -> dict:
    from wechat_decrypt_core import autostart

    if sys.platform != "win32":
        raise CliError("unsupported", "the background watchdog needs Windows Task Scheduler")
    if not is_admin():
        raise CliError(
            "not_elevated",
            "removing the logon task requires administrator rights",
            "run in an Administrator terminal, or accept the UAC prompt",
        )

    exists = autostart.task_exists(args.task_name)
    ended, end_output = autostart.end_task(args.task_name)
    deleted, delete_output = autostart.delete_task(args.task_name)
    receipt_path = home_dir() / "daemon_install.json"
    receipt_path.unlink(missing_ok=True)
    return {
        "ok": deleted or not exists,
        "command": "service",
        "action": "remove",
        "task_name": args.task_name,
        "existed": exists,
        "stopped": ended,
        "deleted": deleted,
        "detail": (delete_output or end_output or "").strip(),
        "hint": "" if (deleted or not exists) else "delete the task manually: schtasks /Delete /TN "
        + args.task_name + " /F",
    }


SERVICE_ACTIONS = {
    "run": cmd_service_run,
    "status": cmd_service_status,
    "install": cmd_service_install,
    "remove": cmd_service_remove,
}


def cmd_service(args: argparse.Namespace) -> dict:
    handler = SERVICE_ACTIONS.get(args.action)
    if handler is None:  # pragma: no cover - argparse enforces choices
        raise CliError("bad_action", f"unknown service action: {args.action}")
    return handler(args)


def cmd_doctor(args: argparse.Namespace) -> dict:
    checks: list[dict] = []
    system = f"{sys.platform} {sys.version.split()[0]}"
    checks.append({"name": "runtime", "ok": sys.platform == "win32", "detail": system})

    admin = is_admin()
    checks.append(
        {
            "name": "admin",
            "ok": admin,
            "detail": "elevated" if admin else "not elevated (needed only for `keys`)",
            "hint": "" if admin else "run in an Administrator terminal, or use `--elevate`",
        }
    )

    processes = []
    if sys.platform == "win32":
        try:
            processes = list_processes(args.process_name)
        except Exception as exc:  # pragma: no cover
            checks.append({"name": "wechat_process", "ok": False, "detail": str(exc)})
    checks.append(
        {
            "name": "wechat_process",
            "ok": bool(processes),
            "detail": f"{len(processes)} process(es): " + ", ".join(str(p.pid) for p in processes) if processes else "Weixin.exe not running",
        }
    )

    db_dir = None
    try:
        db_dir = resolve_db_dir(args.db_dir)
        checks.append({"name": "db_dir", "ok": True, "detail": str(db_dir)})
    except CliError as exc:
        checks.append({"name": "db_dir", "ok": False, "detail": exc.message, "hint": exc.hint})
        other = [str(p) for p in discover_db_dirs()[1:]]
        if other:
            checks[-1]["candidates"] = other

    keys_file = resolve_keys_file(args.keys)
    coverage = (0, 0)
    if keys_file.exists():
        try:
            keys = load_keys(keys_file)
            if db_dir is not None:
                coverage = key_coverage(db_dir, keys)
            checks.append(
                {
                    "name": "keys_file",
                    "ok": coverage[1] == 0 or coverage[0] == coverage[1],
                    "detail": f"{keys_file} — {coverage[0]}/{coverage[1]} salts covered"
                    if coverage[1]
                    else f"{keys_file} — {len(keys)} entries",
                }
            )
        except Exception as exc:
            checks.append({"name": "keys_file", "ok": False, "detail": f"{keys_file}: {exc}"})
    else:
        checks.append(
            {
                "name": "keys_file",
                "ok": False,
                "detail": f"missing: {keys_file}",
                "hint": "run `wechat-cli keys` (admin) to create it",
            }
        )

    decrypted_dir = resolve_decrypted_dir(args.decrypted_dir)
    has_plain = (decrypted_dir / "message").is_dir() and any((decrypted_dir / "message").glob("message_*.db"))
    checks.append(
        {
            "name": "decrypted_dir",
            "ok": has_plain,
            "detail": str(decrypted_dir) + ("" if has_plain else " — not decrypted yet"),
        }
    )

    daemon_status = read_daemon_status()
    daemon_up = daemon_alive(daemon_status)
    checks.append(
        {
            "name": "key_watchdog",
            "ok": daemon_up,
            "detail": (
                f"running pid={daemon_status.get('pid')} state={daemon_status.get('state')}"
                if daemon_up
                else "not running — key extraction will need a UAC prompt again"
            ),
            "hint": "" if daemon_up else "run `wechat-cli service install` once",
        }
    )

    ready = all(check["ok"] for check in checks if check["name"] in {"runtime", "wechat_process", "db_dir", "keys_file"})
    return {"ok": True, "command": "doctor", "version": VERSION, "ready": ready, "checks": checks}


def cmd_keys(args: argparse.Namespace) -> dict:
    require_windows()
    db_dir = resolve_db_dir(args.db_dir)
    keys_file = resolve_keys_file(args.keys)
    keys, info = ensure_keys(
        db_dir,
        keys_file,
        process_name=args.process_name,
        wait_seconds=0 if args.force else args.wait,
        verbose=args.verbose,
        force=args.force,
    )
    complete = info["salts_total"] and info["salts_covered"] == info["salts_total"]
    return {
        "ok": True,
        "command": "keys",
        "keys_file": str(keys_file),
        "entries": len(keys),
        **info,
        "hint": ""
        if complete
        else "run `wechat-cli service install` once so the background watchdog keeps keys complete",
    }


def cmd_decrypt(args: argparse.Namespace) -> dict:
    require_windows()
    db_dir = resolve_db_dir(args.db_dir)
    decrypted_dir = resolve_decrypted_dir(args.decrypted_dir)
    summary = do_decrypt(
        db_dir, decrypted_dir, resolve_keys_file(args.keys),
        incremental=args.incremental, verbose=args.verbose,
    )
    payload = {
        "ok": not summary.failed,
        "command": "decrypt",
        "db_dir": str(db_dir),
        "decrypted_dir": str(decrypted_dir),
        **summary.to_dict(),
    }
    if summary.failed:
        payload["error"] = {
            "code": "decrypt_partial",
            "message": "some databases could not be decrypted (usually missing keys)",
            "hint": "re-run `wechat-cli keys --force --elevate`",
        }
    return payload


def cmd_sessions(args: argparse.Namespace) -> dict:
    decrypted_dir = resolve_decrypted_dir(args.decrypted_dir)
    if not (decrypted_dir / "message").is_dir():
        raise CliError(
            "not_decrypted",
            f"decrypted databases not found in {decrypted_dir}",
            "run `wechat-cli fetch` or `wechat-cli decrypt` first",
        )
    sessions = list_sessions(decrypted_dir, limit=args.limit or 0)
    return {
        "ok": True,
        "command": "sessions",
        "decrypted_dir": str(decrypted_dir),
        "total": len(sessions),
        "sessions": sessions,
    }


def cmd_messages(args: argparse.Namespace) -> dict:
    decrypted_dir = resolve_decrypted_dir(args.decrypted_dir)
    if not (decrypted_dir / "message").is_dir():
        raise CliError(
            "not_decrypted",
            f"decrypted databases not found in {decrypted_dir}",
            "run `wechat-cli fetch` or `wechat-cli decrypt` first",
        )
    since, until, lookback = build_window(args)
    result = read_messages(
        decrypted_dir,
        since_ts=int(since.timestamp()),
        until_ts=int(until.timestamp()),
        include_groups=args.groups,
        include_private=args.private,
        session_filters=args.session or [],
        keyword=args.keyword or "",
        limit=args.limit,
        max_content_chars=args.max_chars,
    )
    payload = {
        "ok": True,
        "command": "messages",
        "generated_at": fmt_dt(datetime.now()),
        "source": {"decrypted_dir": str(decrypted_dir)},
        "warnings": coverage_warnings(decrypted_dir),
        "window": {
            "since": fmt_dt(since),
            "until": fmt_dt(until),
            "lookback_hours": lookback,
        },
        "filters": {
            "sessions": args.session or [],
            "keyword": args.keyword or "",
            "include_groups": args.groups,
            "include_private": args.private,
            "limit": args.limit,
        },
        "total": result.total_matched,
        "returned": len(result.messages),
        "truncated": result.truncated,
        "sessions": [
            {"session_name": name, "count": count}
            for name, count in result.session_counts.items()
        ],
        "messages": [message.to_dict() for message in result.messages],
    }
    payload["_markdown"] = render_markdown(payload)
    return payload


def cmd_fetch(args: argparse.Namespace) -> dict:
    require_windows()
    db_dir = resolve_db_dir(args.db_dir)
    decrypted_dir = resolve_decrypted_dir(args.decrypted_dir)
    keys_file = resolve_keys_file(args.keys)

    steps: dict[str, dict] = {}
    _, keys_payload = ensure_keys(
        db_dir,
        keys_file,
        process_name=args.process_name,
        wait_seconds=0 if args.refresh_keys else args.wait,
        verbose=args.verbose,
        force=args.refresh_keys,
        allow_incomplete=True,
    )
    steps["keys"] = keys_payload
    if not keys_payload.get("salts_covered"):
        raise CliError(
            "keys_missing",
            "no usable database keys yet",
            "run install-daemon.cmd once (one UAC, permanent), or `wechat-cli fetch --elevate`",
        )

    summary = do_decrypt(db_dir, decrypted_dir, keys_file, incremental=args.incremental, verbose=args.verbose)
    steps["decrypt"] = summary.to_dict()

    since, until, lookback = build_window(args)
    result = read_messages(
        decrypted_dir,
        since_ts=int(since.timestamp()),
        until_ts=int(until.timestamp()),
        include_groups=args.groups,
        include_private=args.private,
        session_filters=args.session or [],
        keyword=args.keyword or "",
        limit=args.limit,
        max_content_chars=args.max_chars,
    )
    steps["read"] = {"messages": result.total_matched}

    warnings = coverage_warnings(decrypted_dir)
    if summary.failed:
        warnings.append(
            f"{len(summary.failed)} database(s) could not be decrypted (missing keys); "
            "run `wechat-cli keys --force --elevate` to cover them"
        )
    if keys_payload.get("salts_total") and keys_payload.get("salts_covered") != keys_payload.get("salts_total"):
        warnings.append(
            f"keys cover {keys_payload.get('salts_covered')}/{keys_payload.get('salts_total')} salts"
        )

    payload = {
        "ok": True,
        "command": "fetch",
        "partial": bool(summary.failed),
        "warnings": warnings,
        "generated_at": fmt_dt(datetime.now()),
        "source": {
            "db_dir": str(db_dir),
            "decrypted_dir": str(decrypted_dir),
            "keys_file": str(keys_file),
        },
        "steps": steps,
        "window": {"since": fmt_dt(since), "until": fmt_dt(until), "lookback_hours": lookback},
        "filters": {
            "sessions": args.session or [],
            "keyword": args.keyword or "",
            "include_groups": args.groups,
            "include_private": args.private,
            "limit": args.limit,
        },
        "total": result.total_matched,
        "returned": len(result.messages),
        "truncated": result.truncated,
        "sessions": [
            {"session_name": name, "count": count} for name, count in result.session_counts.items()
        ],
        "messages": [message.to_dict() for message in result.messages],
    }
    payload["_markdown"] = render_markdown(payload)
    return payload


# ---------------------------------------------------------------------------
# elevation (Windows UAC) — lets an agent ask for one click instead of a manual step
# ---------------------------------------------------------------------------

def ps_quote(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def write_result(path: str, payload: dict) -> None:
    try:
        Path(path).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        pass


def run_elevated(argv: list[str], timeout: int = 600) -> int:
    out_dir = Path(tempfile.mkdtemp(prefix="wechat-cli-"))
    result_file = out_dir / "result.json"
    # NOTE: --result-file is a global flag, so it must come before the subcommand
    child = [sys.executable, str(Path(__file__).resolve()), "--result-file", str(result_file), *argv]
    arg_list = ",".join(ps_quote(item) for item in child)
    script = (
        f"$p = Start-Process -FilePath {ps_quote(sys.executable)} "
        f"-ArgumentList @({arg_list}) -WorkingDirectory {ps_quote(os.getcwd())} "
        f"-Verb RunAs -PassThru -Wait; exit $p.ExitCode"
    )
    log("requesting administrator rights (confirm the UAC prompt)…")
    try:
        completed = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
            check=False,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise CliError("elevate_failed", f"elevation failed: {exc}", "run the command from an Administrator terminal instead") from exc

    if completed.returncode != 0 and not result_file.exists():
        detail = (completed.stderr or completed.stdout or "").strip().splitlines()
        reason = detail[-1] if detail else f"exit code {completed.returncode}"
        raise CliError(
            "elevate_cancelled",
            f"elevated run did not start ({reason})",
            "the UAC prompt was cancelled or blocked; run the command from an Administrator terminal",
        )

    deadline = time.time() + 10
    while time.time() < deadline and not result_file.exists():
        time.sleep(0.2)
    if result_file.exists():
        print(result_file.read_text(encoding="utf-8"), flush=True)
        return 0
    raise CliError("elevate_failed", "elevated process produced no result", "check the elevated window, or run from an Administrator terminal")


# ---------------------------------------------------------------------------
# argument parsing
# ---------------------------------------------------------------------------

def add_source_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--db-dir", help="WeChat db_storage (default: auto-discover)")
    parser.add_argument("--decrypted-dir", help=f"plaintext DB output dir (default: ./{DEFAULT_DECRYPTED})")
    parser.add_argument("--keys", help=f"key JSON path (default: ./{DEFAULT_KEYS})")
    parser.add_argument("--process-name", default="Weixin.exe", help="WeChat process image name")
    parser.add_argument("-v", "--verbose", action="store_true", help="progress logs on stderr")
    # allow `wechat-cli messages --format md` as well as the global flag
    parser.add_argument(
        "--format",
        choices=["json", "jsonl", "md"],
        default=argparse.SUPPRESS,
        help="output format (also accepted before the subcommand)",
    )


def add_read_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--since", help="start time: ISO 8601, YYYY-MM-DD, or relative like 24h / 3d")
    parser.add_argument("--until", help="end time (default: now)")
    parser.add_argument("--lookback-hours", type=float, help=f"hours to look back when --since is absent (default {DEFAULT_LOOKBACK_HOURS})")
    parser.add_argument("--session", action="append", metavar="NAME_OR_ID", help="only these chats (repeatable, substring match)")
    parser.add_argument("--keyword", help="only messages containing this text")
    parser.add_argument("--limit", type=int, default=DEFAULT_LIMIT, help=f"max messages, newest kept; 0 = no limit (default {DEFAULT_LIMIT})")
    parser.add_argument("--max-chars", type=int, default=1200, help="per-message content truncation")
    parser.add_argument("--no-groups", dest="groups", action="store_false", help="exclude group chats")
    parser.add_argument("--no-private", dest="private", action="store_false", help="exclude 1:1 chats")
    parser.set_defaults(groups=True, private=True)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="wechat-cli",
        description="Agent-friendly WeChat message reader (Windows, WeChat 4.x).",
    )
    parser.add_argument("--version", action="version", version=f"wechat-cli {VERSION}")
    parser.add_argument("--format", choices=["json", "jsonl", "md"], default=os.environ.get("WECHAT_CLI_FORMAT", "json"))
    parser.add_argument("--result-file", help=argparse.SUPPRESS)  # internal: elevated child mode
    sub = parser.add_subparsers(dest="command", required=True)

    doctor = sub.add_parser("doctor", help="self-check environment and data sources")
    add_source_args(doctor)
    doctor.set_defaults(func=cmd_doctor)

    keys = sub.add_parser("keys", help="extract database keys from Weixin.exe memory (admin)")
    add_source_args(keys)
    keys.add_argument("--force", action="store_true", help="re-extract even if the key file looks complete")
    keys.add_argument("--wait", type=float, default=DEFAULT_WAIT, help="seconds to wait for the background watchdog")
    keys.add_argument("--elevate", action="store_true", help="re-run this command elevated via UAC")
    keys.set_defaults(func=cmd_keys)

    decrypt = sub.add_parser("decrypt", help="decrypt db_storage into plaintext SQLite")
    add_source_args(decrypt)
    decrypt.add_argument("-i", "--incremental", action="store_true", help="skip unchanged databases (may miss WAL-only messages)")
    decrypt.set_defaults(func=cmd_decrypt)

    sessions = sub.add_parser("sessions", help="list chats with message counts")
    add_source_args(sessions)
    sessions.add_argument("--limit", type=int, default=0, help="0 = all")
    sessions.set_defaults(func=cmd_sessions)

    messages = sub.add_parser("messages", help="read messages from decrypted databases")
    add_source_args(messages)
    add_read_args(messages)
    messages.set_defaults(func=cmd_messages)

    fetch = sub.add_parser("fetch", help="one-shot: keys -> decrypt -> messages")
    add_source_args(fetch)
    add_read_args(fetch)
    fetch.add_argument("-i", "--incremental", action="store_true", help="skip unchanged databases (may miss WAL-only messages)")
    fetch.add_argument("--refresh-keys", action="store_true", help="re-extract keys even if the file exists")
    fetch.add_argument("--wait", type=float, default=DEFAULT_WAIT, help="seconds to wait for the background watchdog to supply missing keys")
    fetch.add_argument("--elevate", action="store_true", help="re-run this command elevated via UAC when keys are needed")
    fetch.set_defaults(func=cmd_fetch)

    service = sub.add_parser("service", help="background key watchdog: install once, no more UAC")
    add_source_args(service)
    service.add_argument("action", choices=["install", "status", "remove", "run"], help="install | status | remove | run")
    service.add_argument("--interval", type=float, default=60.0, help="seconds between health checks (default 60)")
    service.add_argument("--decrypt-interval", type=float, default=300.0, help="seconds between plaintext syncs (default 300)")
    service.add_argument("--no-decrypt", action="store_true", help="watch keys only, never refresh the plaintext copy")
    service.add_argument("--task-name", default="WeChatAgentCliDaemon", help="scheduled task name")
    service.add_argument("--wait", type=float, default=25.0, help="seconds to wait for the first heartbeat")
    service.add_argument("--once", action="store_true", help="run a single health-check cycle, then exit (testing)")
    service.add_argument("--log-file", help="daemon log path (default <home>/daemon.log)")
    service.add_argument("--quiet", action="store_true", help="write nothing to stdout (the scheduler uses this)")
    service.set_defaults(func=cmd_service)

    return parser


def service_child_args(args: argparse.Namespace) -> list[str]:
    """Rebuild the flags that must survive the trip through UAC."""
    child: list[str] = [
        "--interval", f"{args.interval:g}",
        "--decrypt-interval", f"{args.decrypt_interval:g}",
        "--task-name", args.task_name,
        "--wait", f"{args.wait:g}",
    ]
    if args.no_decrypt:
        child.append("--no-decrypt")
    if getattr(args, "db_dir", None):
        child += ["--db-dir", args.db_dir]
    if getattr(args, "keys", None):
        child += ["--keys", args.keys]
    if getattr(args, "decrypted_dir", None):
        child += ["--decrypted-dir", args.decrypted_dir]
    return child


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = build_parser()
    args = parser.parse_args(argv)

    if (
        args.command == "service"
        and args.action in {"install", "remove"}
        and sys.platform == "win32"
        and not is_admin()
    ):
        child_argv = ["--format", "json", "service", args.action, *service_child_args(args)]
        try:
            return run_elevated(child_argv)
        except CliError as exc:
            return fail(exc.code, exc.message, exc.hint)

    if args.command in {"keys", "fetch"} and getattr(args, "elevate", False) and sys.platform == "win32" and not is_admin():
        child_argv = [item for item in argv if item != "--elevate"]
        try:
            return run_elevated(child_argv)
        except CliError as exc:
            return fail(exc.code, exc.message, exc.hint)

    try:
        payload = args.func(args)
    except CliError as exc:
        if args.result_file:
            write_result(args.result_file, {"ok": False, "error": {"code": exc.code, "message": exc.message, "hint": exc.hint}})
        return fail(exc.code, exc.message, exc.hint)
    except Exception as exc:  # unexpected
        if getattr(args, "verbose", False):
            import traceback

            traceback.print_exc()
        if args.result_file:
            write_result(args.result_file, {"ok": False, "error": {"code": "unexpected_error", "message": f"{type(exc).__name__}: {exc}"}})
        return fail("unexpected_error", f"{type(exc).__name__}: {exc}", "re-run with --verbose for a traceback", exit_code=1)

    if args.result_file:
        write_result(args.result_file, payload)

    if not getattr(args, "quiet", False):
        emit(dict(payload), args.format)
    return 0 if payload.get("ok", True) else 2


if __name__ == "__main__":
    raise SystemExit(main())
