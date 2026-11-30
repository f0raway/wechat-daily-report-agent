"""Register the watchdog as an always-on background service.

Windows has two ways to make something "authorise once, run forever":

* a real service (``sc create``) — runs in session 0 as SYSTEM. Reading
  ``Weixin.exe`` memory then means a *cross-session* handle, plus SYSTEM would
  have to write key files into the user profile (ACL work). More moving parts,
  more to go wrong.
* a scheduled task registered with ``RunLevel=HighestAvailable`` — the Task
  Scheduler hands the process the user's *linked elevated token* at logon, so
  the watchdog runs in the same session as WeChat, already elevated, with no
  UAC prompt after the initial registration.

This module implements the second one. From the user's point of view it is a
service: starts at logon, runs in the background, one-time authorisation.
"""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
from pathlib import Path
from xml.sax.saxutils import escape

TASK_NAME = "WeChatAgentCliDaemon"
RECEIPT_NAME = "daemon_install.json"
CREATE_NO_WINDOW = 0x08000000


def _run(args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        args,
        capture_output=True,
        text=True,
        errors="replace",
        creationflags=CREATE_NO_WINDOW if os.name == "nt" else 0,
    )


def current_user() -> str:
    """``DOMAIN\\user`` as the Task Scheduler expects it."""
    try:
        completed = _run(["whoami"])
        value = (completed.stdout or "").strip()
        if value:
            return value
    except OSError:
        pass
    domain = os.environ.get("USERDOMAIN", "")
    user = os.environ.get("USERNAME", "")
    return f"{domain}\\{user}" if domain else user


def task_exists(name: str = TASK_NAME) -> bool:
    if os.name != "nt":
        return False
    try:
        return _run(["schtasks", "/Query", "/TN", name, "/XML"]).returncode == 0
    except OSError:
        return False


def query_raw(name: str = TASK_NAME) -> str:
    try:
        completed = _run(["schtasks", "/Query", "/TN", name, "/XML"])
        return (completed.stdout or "").strip() if completed.returncode == 0 else ""
    except OSError:
        return ""


def _task_xml(
    name: str,
    command: str,
    arguments: str,
    working_directory: str,
    description: str,
    user: str,
) -> str:
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo>
    <Author>{escape(user)}</Author>
    <Description>{escape(description)}</Description>
    <URI>\\{escape(name)}</URI>
  </RegistrationInfo>
  <Triggers>
    <LogonTrigger>
      <Enabled>true</Enabled>
      <UserId>{escape(user)}</UserId>
      <Delay>PT20S</Delay>
    </LogonTrigger>
  </Triggers>
  <Principals>
    <Principal id="Author">
      <UserId>{escape(user)}</UserId>
      <LogonType>InteractiveToken</LogonType>
      <RunLevel>HighestAvailable</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <AllowHardTerminate>true</AllowHardTerminate>
    <StartWhenAvailable>true</StartWhenAvailable>
    <RunOnlyIfNetworkAvailable>false</RunOnlyIfNetworkAvailable>
    <IdleSettings>
      <StopOnIdleEnd>false</StopOnIdleEnd>
      <RestartOnIdle>false</RestartOnIdle>
    </IdleSettings>
    <AllowStartOnDemand>true</AllowStartOnDemand>
    <Enabled>true</Enabled>
    <Hidden>false</Hidden>
    <RunOnlyIfIdle>false</RunOnlyIfIdle>
    <WakeToRun>false</WakeToRun>
    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
    <Priority>7</Priority>
    <RestartOnFailure>
      <Interval>PT1M</Interval>
      <Count>3</Count>
    </RestartOnFailure>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>{escape(command)}</Command>
      <Arguments>{escape(arguments)}</Arguments>
      <WorkingDirectory>{escape(working_directory)}</WorkingDirectory>
    </Exec>
  </Actions>
</Task>
"""


def create_task(
    command: str,
    arguments: str,
    working_directory: str,
    *,
    name: str = TASK_NAME,
    description: str = "Keeps WeChat SQLCipher keys fresh so wechat-cli needs no repeated UAC.",
) -> tuple[bool, str]:
    """Register (or overwrite) the logon task. Requires administrator rights."""
    xml = _task_xml(name, command, arguments, working_directory, description, current_user())
    handle, raw_path = tempfile.mkstemp(suffix=".xml", prefix="wechat-task-")
    os.close(handle)
    path = Path(raw_path)
    try:
        path.write_text(xml, encoding="utf-16")
        completed = _run(["schtasks", "/Create", "/TN", name, "/XML", str(path), "/F"])
        output = ((completed.stdout or "") + (completed.stderr or "")).strip()
        return completed.returncode == 0, output
    finally:
        path.unlink(missing_ok=True)


def run_task(name: str = TASK_NAME) -> tuple[bool, str]:
    completed = _run(["schtasks", "/Run", "/TN", name])
    output = ((completed.stdout or "") + (completed.stderr or "")).strip()
    return completed.returncode == 0, output


def end_task(name: str = TASK_NAME) -> tuple[bool, str]:
    completed = _run(["schtasks", "/End", "/TN", name])
    output = ((completed.stdout or "") + (completed.stderr or "")).strip()
    return completed.returncode == 0, output


def delete_task(name: str = TASK_NAME) -> tuple[bool, str]:
    completed = _run(["schtasks", "/Delete", "/TN", name, "/F"])
    output = ((completed.stdout or "") + (completed.stderr or "")).strip()
    return completed.returncode == 0, output


# -- install receipt -----------------------------------------------------

def save_receipt(home: Path, payload: dict) -> None:
    from .daemon import atomic_write_json

    atomic_write_json(Path(home) / RECEIPT_NAME, payload)


def load_receipt(home: Path) -> dict | None:
    try:
        return json.loads((Path(home) / RECEIPT_NAME).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def python_for_background(python_exe: str) -> str:
    """Prefer ``pythonw.exe`` so no console window pops up at logon."""
    path = Path(python_exe)
    candidate = path.with_name("pythonw.exe")
    return str(candidate) if candidate.exists() else str(path)
