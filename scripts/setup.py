"""One-click installer / health check for wechat-daily-report.

Designed for people who have never used a terminal:

    Windows:  double-click setup.cmd  (this script is called automatically)
    Manual:   python scripts/setup.py
    Check:    python scripts/setup.py --check       (read-only, changes nothing)
    CI:       python scripts/setup.py --check --no-daemon

Everything that CAN be automated is automated here. The only steps left for a
human are listed at the end and written to NEXT_STEPS.md:
  1. enable the built-in DingTalk connector in WorkBuddy and sign in (one click,
     NO enterprise admin / app credentials / Node.js / mcp.json needed)
  2. ask WorkBuddy to create the 17:30 schedule (one sentence to paste)
  3. review the first draft before it goes live

No chat content is ever uploaded. This script only touches local files.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
IS_WIN = sys.platform == "win32"
SKILL_NAME = "wechat-daily-report"
VENV = ROOT / ".venv"
# On Windows the DingTalk connector exposes a .CMD launcher; resolve it once.
DWS = shutil.which("dws") or "dws"
DWS_AVAILABLE = shutil.which("dws") is not None

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


# --------------------------------------------------------------------------
# tiny output helpers
# --------------------------------------------------------------------------
def line(title: str) -> None:
    print(f"\n{'=' * 62}\n  {title}\n{'=' * 62}")


def ok(msg: str, detail: str = "") -> None:
    print(f"  [OK]    {msg}" + (f"  — {detail}" if detail else ""))


def skip(msg: str, detail: str = "") -> None:
    print(f"  [SKIP]  {msg}" + (f"  — {detail}" if detail else ""))


def warn(msg: str, detail: str = "") -> None:
    print(f"  [WARN]  {msg}" + (f"  — {detail}" if detail else ""))


def bad(msg: str, detail: str = "") -> None:
    print(f"  [FAIL]  {msg}" + (f"  — {detail}" if detail else ""))


def run(cmd: list[str], *, cwd: Path | None = None, timeout: int = 300) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(
            [str(c) for c in cmd],
            cwd=str(cwd or ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(cmd, 124, "", "timed out")
    except OSError as exc:
        return subprocess.CompletedProcess(cmd, 127, "", str(exc))


def dws(*args: str, timeout: int = 90) -> subprocess.CompletedProcess:
    return run([DWS, *args], timeout=timeout)


def dws_json(*args: str, timeout: int = 90) -> dict | list | None:
    r = dws(*args, "--format", "json", timeout=timeout)
    if r.returncode != 0:
        return None
    try:
        return json.loads(r.stdout)
    except Exception:
        return None


def tail(text: str, n: int = 6) -> str:
    lines = [ln for ln in (text or "").splitlines() if ln.strip()]
    return " | ".join(lines[-n:])[:600]


# --------------------------------------------------------------------------
# individual steps
# --------------------------------------------------------------------------
def check_python() -> bool:
    line("1/8  运行环境")
    if sys.version_info < (3, 10):
        bad("Python 版本过低", f"当前 {sys.version.split()[0]}，需要 3.10 或更高")
        print("       安装地址：https://www.python.org/downloads/")
        print("       安装时务必勾选 「Add python.exe to PATH」，然后重新双击 setup.cmd")
        return False
    ok("Python 版本", sys.version.split()[0])
    if not IS_WIN:
        warn("当前不是 Windows", "微信 4.x 桌面版与密钥提取仅支持 Windows 10/11")
        print("       本脚本仍可完成体检，但取数功能需要在 Windows 上运行。")
    else:
        ok("操作系统", "Windows")
    return True


def venv_python() -> Path | None:
    if IS_WIN:
        p = VENV / "Scripts" / "python.exe"
    else:
        p = VENV / "bin" / "python"
    return p if p.exists() else None


def prepare_venv(check_only: bool) -> Path | None:
    line("2/8  Python 独立环境（不会污染你电脑上其它软件）")
    py = venv_python()
    if py:
        ok("虚拟环境已存在", str(py))
        return py
    if check_only:
        warn("尚未创建虚拟环境", "体检暂用当前 Python；正式安装时会自动创建 .venv")
        return Path(sys.executable)
    print("       正在创建 .venv …（首次约 10~30 秒）")
    r = run([sys.executable, "-m", "venv", str(VENV)], timeout=180)
    py = venv_python()
    if r.returncode != 0 or not py:
        bad("创建虚拟环境失败", tail(r.stderr))
        print("       兜底：也可以使用系统 Python，见 docs/INSTALL.md「常见问题」。")
        return Path(sys.executable)
    ok("虚拟环境已创建", str(py))
    return py


def install_deps(py: Path | None, check_only: bool) -> bool:
    line("3/8  安装依赖")
    if py is None:
        skip("跳过（体检模式未找到解释器）")
        return False
    r = run([py, "-c", "import Crypto; print(Crypto.__version__)"], timeout=60)
    if r.returncode == 0:
        ok("依赖已安装", f"pycryptodome {r.stdout.strip()}")
        return True
    if check_only:
        warn("依赖未安装", "运行时会自动执行 pip install -r requirements.txt")
        return False
    print("       正在安装依赖 …（首次需要联网，约 10~60 秒）")
    r = run(
        [py, "-m", "pip", "install", "--disable-pip-version-check", "-r", str(ROOT / "requirements.txt")],
        timeout=300,
    )
    if r.returncode != 0:
        bad("依赖安装失败", tail(r.stderr))
        print("       常见原因：网络不通 / 公司代理。详见 docs/INSTALL.md「常见问题」。")
        return False
    ok("依赖已安装", "pycryptodome, zstandard")
    return True


def skills_dir() -> Path:
    return Path.home() / ".workbuddy" / "skills"


def skill_target() -> Path:
    return skills_dir() / SKILL_NAME


def is_link_to(path: Path, target: Path) -> bool:
    try:
        return path.resolve() == target.resolve()
    except OSError:
        return False


IGNORE = shutil.ignore_patterns(
    ".git", ".venv", "venv", "__pycache__", "*.pyc",
    "runtime", "wechat_decrypted", "wechat_keys.json",
    "daemon.log*", "daemon_status.json", "*.png", "*.jpg",
    "NEXT_STEPS.md", "*.local.md", "*.local.json",
)


def install_skill(check_only: bool) -> tuple[bool, Path]:
    """Return (installed_or_already_ok, effective_skill_root)."""
    line("4/8  把 Skill 安装到 WorkBuddy")
    dest = skill_target()
    if is_link_to(ROOT, dest):
        ok("本仓库已经位于 WorkBuddy 的 skills 目录", str(ROOT))
        return True, ROOT
    if is_link_to(dest, ROOT) or (dest / "SKILL.md").is_file():
        ok("Skill 已安装", str(dest))
        print("       （若需同步最新版本，删除该目录后重新双击 setup.cmd）")
        return True, dest

    if check_only:
        warn("Skill 尚未安装到 WorkBuddy", f"运行时会安装到 {dest}")
        return False, ROOT

    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        # A real folder that is not ours: never overwrite a user's data.
        warn("目标目录已存在且不是本仓库，未改动", str(dest))
        print("       如需安装，请手动删除/改名该目录后重跑，或直接把本仓库放进 skills 目录。")
        return False, ROOT

    # Prefer a directory junction: one real copy, edits visible in both places.
    if IS_WIN:
        r = run(["cmd", "/c", "mklink", "/J", str(dest), str(ROOT)], timeout=60)
        if r.returncode == 0:
            ok("Skill 已安装（目录联接，改任一处两边同步）", str(dest))
            return True, dest
        warn("目录联接失败，改用复制", tail(r.stderr) or tail(r.stdout))
    try:
        shutil.copytree(ROOT, dest, ignore=IGNORE)
        ok("Skill 已安装（复制模式）", str(dest))
        return True, dest
    except OSError as exc:
        bad("安装 Skill 失败", str(exc))
        return False, ROOT


def prepare_local_files(check_only: bool, skill_root: Path) -> None:
    line("5/8  本地私有文件（不会上传、不会进 GitHub）")
    private = skill_root / "private-topics.local.md"
    example = skill_root / "private-topics.local.example.md"
    if private.is_file():
        ok("私人事项清单已存在", str(private))
    elif check_only:
        warn("私人事项清单尚未生成", "运行时会自动从模板复制")
    elif example.is_file():
        shutil.copyfile(example, private)
        ok("已从模板生成私人事项清单", str(private))
        print("       稍后按 docs/INSTALL.md 第 3 步填入你自己的关键词即可。")
    else:
        warn("模板文件缺失，跳过", str(example))

    runtime = skill_root / "runtime"
    if runtime.is_dir():
        ok("运行产物目录已存在", str(runtime))
    elif check_only:
        skip("运行时自动创建 runtime/")
    else:
        runtime.mkdir(parents=True, exist_ok=True)
        ok("已创建运行产物目录", str(runtime))


def register_daemon(py: Path | None, check_only: bool, no_daemon: bool) -> bool:
    line("6/8  微信密钥守护进程（唯一一次管理员授权）")
    if not IS_WIN:
        skip("非 Windows，跳过")
        return False
    if py is None:
        skip("未找到 Python 解释器")
        return False

    if check_only:
        # Read-only health check: never shell out to the Task Scheduler here.
        import time
        installed = (ROOT / "daemon_install.json").is_file()
        status_file = ROOT / "daemon_status.json"
        alive = status_file.is_file() and (time.time() - status_file.stat().st_mtime) < 300
    else:
        status = run([py, str(ROOT / "wechat_cli.py"), "--format", "json", "service", "status"], timeout=90)
        installed = alive = False
        try:
            payload = json.loads(status.stdout)
            installed = bool(payload.get("installed"))
            alive = bool(payload.get("alive"))
        except Exception:
            pass

    if installed and alive:
        ok("守护进程已在运行", "无需再次授权")
        return True
    if check_only or no_daemon:
        warn("守护进程未安装", "双击 install-daemon.cmd 可完成一次性授权；不装则微信升级后需重新授权")
        return False

    print("       接下来 Windows 可能会弹出一次「用户账户控制」窗口，请点「是」。")
    print("       这是读取微信进程内存所必需的唯一一次授权，之后永久免授权。")
    r = run([py, str(ROOT / "wechat_cli.py"), "--format", "json", "service", "install", "--wait", "40"], timeout=240)
    # UAC child processes may write to their own console; never trust stdout alone.
    after = run([py, str(ROOT / "wechat_cli.py"), "--format", "json", "service", "status"], timeout=90)
    try:
        st = json.loads(after.stdout)
        installed, alive = bool(st.get("installed")), bool(st.get("alive"))
    except Exception:
        installed, alive = False, False
    if installed:
        ok("守护进程已注册", "已启动" if alive else "已注册，将在下次登录时启动")
        return True
    warn("未能自动注册守护进程", tail(r.stderr) or tail(r.stdout) or "请查看上面的输出")
    print("       手动兜底：双击本目录下的 install-daemon.cmd，弹窗点「是」。")
    print("       说明见 docs/INSTALL.md 第 2 步。")
    return False


def _read_report_config(skill_root: Path) -> dict | None:
    path = skill_root / "report.local.json"
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def check_dingtalk(check_only: bool, skill_root: Path) -> tuple[bool, bool]:
    """Return (connector_ready, report_config_ready).

    Uses the WorkBuddy DingTalk connector (dws), NOT a self-built enterprise
    app. No admin rights / app credentials / Node.js / mcp.json involved.
    """
    line("7/8  钉钉日志（WorkBuddy 钉钉连接器）")
    if not DWS_AVAILABLE:
        warn("未检测到 dws（钉钉连接器未启用）", f"PATH 里找不到 {DWS}")
        print("       打开 WorkBuddy 左下角「+」→ 连接器管理 → 启用「钉钉」并登录，然后重启 WorkBuddy。")
        print("       不需要企业管理员、不需要申请凭证、不需要装 Node.js。见 docs/DINGTALK-MCP.md。")
        return False, False

    ver = dws("--version", timeout=60)
    ok("dws 可用", (ver.stdout or "").strip().splitlines()[0] if ver.returncode == 0 else "已找到")

    doctor = dws("doctor", timeout=90)
    if doctor.returncode == 0 and "0 fail" in (doctor.stdout or ""):
        ok("钉钉登录与环境自检", "doctor 通过（0 fail）")
        doctor_ok = True
    else:
        warn("钉钉自检未通过", tail(doctor.stdout) or tail(doctor.stderr))
        print("       多半是登录态过期：在连接器里重新登录钉钉账号。")
        doctor_ok = False

    profile = dws_json("profile", "list")
    profile_ok = False
    if isinstance(profile, dict) and profile.get("currentProfile"):
        cur = profile["currentProfile"]
        item = next((p for p in profile.get("profiles", []) if p.get("profile") == cur), None)
        if item:
            ok("当前钉钉账号", f"{item.get('corpName', '')} / {item.get('userName', '')}")
            profile_ok = True
    if not profile_ok:
        warn("未读到活跃的钉钉 profile", "请在连接器里登录钉钉账号")

    templates = dws_json("report", "template", "list")
    template_name = "日报"
    templates_ok = False
    if isinstance(templates, dict) and isinstance(templates.get("items"), list):
        items = templates["items"]
        names = [str(i.get("report_template_name", "")) for i in items if isinstance(i, dict)]
        ok("日志模板可读", f"共 {len(names)} 个，例如 {', '.join(names[:3])}")
        if "日报" in names:
            template_name = "日报"
            templates_ok = True
        else:
            guess = next((n for n in names if "日报" in n), None)
            if guess:
                template_name = guess
                templates_ok = True
                print(f"       未找到名为「日报」的模板，将使用「{guess}」；如不对请改 report.local.json。")
            else:
                warn("没有找到日报类模板", "请让公司管理员在钉钉「日志 → 模板管理」建一个")
    else:
        warn("读不到日志模板列表", "确认钉钉连接器已连接且已登录")

    # Default receiver: the org master admin, readable from the address book.
    receiver = ""
    me = dws_json("contact", "user", "get-self")
    if isinstance(me, dict) and isinstance(me.get("result"), list) and me["result"]:
        model = (me["result"][0] or {}).get("orgEmployeeModel") or {}
        receiver = str(model.get("orgMasterUserId") or "")
    if receiver:
        ok("默认接收人已解析", "企业主管理员 userId（可在 report.local.json 改成直属上级）")
    else:
        warn("未能自动解析默认接收人", "稍后需手工填 report.local.json 的 toUserIds")

    cfg = _read_report_config(skill_root)
    if cfg is None:
        if check_only:
            warn("report.local.json 尚未生成", "正式安装时会自动生成（含模板名与接收人）")
            config_ok = False
        else:
            data = {
                "templateName": template_name,
                "toUserIds": [receiver] if receiver else [],
                "toChat": False,
            }
            try:
                (skill_root / "report.local.json").write_text(
                    json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
                )
                ok("已生成 report.local.json", f"模板「{template_name}」· 接收人 {'已填' if receiver else '待填'}")
                print("       该文件含你公司的 userId，已被 .gitignore 忽略，不会上传。")
            except OSError as exc:
                bad("写入 report.local.json 失败", str(exc))
                return False, False
            cfg = data
    else:
        ok("report.local.json 已存在（保留你改过的配置）", str(skill_root / "report.local.json"))

    ids = cfg.get("toUserIds") if isinstance(cfg, dict) else None
    config_ok = bool(isinstance(ids, list) and ids and all(str(x).strip() for x in ids))
    if not config_ok:
        warn("接收人未配置", "缺 toUserIds 会导致日志提交后谁都看不到")
        print("       查 userId：dws contact +lookup --name \"上级姓名\" --format json")
        print("       填好后写进 report.local.json 的 toUserIds。")
    if isinstance(cfg, dict) and not cfg.get("templateName"):
        warn("模板名未配置", "report.local.json 里应有 templateName")
        config_ok = False

    ready = doctor_ok and profile_ok and templates_ok and config_ok
    if ready:
        ok("钉钉日志投递层就绪", "可查模板、可查已发日志、接收人已配置")
    else:
        print("       逐项解决办法见 docs/DINGTALK-MCP.md（不需要管理员或任何凭证）。")
    return ready, config_ok


def run_doctor(py: Path | None, check_only: bool) -> dict:
    line("8/8  全面体检")
    if py is None:
        warn("无法运行体检（缺解释器）")
        return {}
    r = run([py, str(ROOT / "wechat_cli.py"), "--format", "json", "doctor"], timeout=180)
    try:
        payload = json.loads(r.stdout)
    except Exception:
        bad("体检输出无法解析", tail(r.stdout) or tail(r.stderr))
        return {}
    for c in payload.get("checks", []):
        name = c.get("name")
        good = c.get("ok")
        detail = c.get("detail", "")
        hint = c.get("hint", "")
        if name == "admin" and not good:
            skip("当前不是管理员终端", "守护进程已装时不需要管理员权限")
            continue
        (ok if good else warn)(name, detail + (f"  → {hint}" if hint and not good else ""))
    print(f"\n       数据层 ready = {payload.get('ready')}   （true 表示可以读到微信消息）")
    return payload


AUTOMATION_TEMPLATE = """把下面整段复制，发给 WorkBuddy 对话框即可，它会自动帮你建好定时任务：

-----------------------------------------------------------------
请在 WorkBuddy 里帮我创建一个定时自动化任务，配置如下：

名称：微信日报 Skill（工作日 17:30）
类型：recurring（重复执行）
规则：FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR;BYHOUR=17;BYMINUTE=30
状态：ACTIVE
工作目录（cwds）：{skill_root}

提示词（prompt）请原样使用下面这段：

你在 wechat-daily-report Skill 的根目录下工作（cwds 已指向它）。
第一步：读取 SKILL.md，把它作为本次运行的完整作业指导书，严格按其中第 0～6 步与「约束」逐条执行。该文件是项目核心资产，每次运行都要读最新版，不要依赖记忆或缓存的旧版本；读不到就写 runtime/<TODAY>/error.log 说明原因后结束。

执行要点（仅作提醒，以 SKILL.md 为准）：先读 references/learnings.md、references/report-rules.md、本地 private-topics.local.md 与 report.local.json，判断今天是否法定工作日、检查是否已提交；用 wechat_cli.py fetch 取数；按规则归纳出只含「今日完成工作」的日报写入 draft.md；投递走 WorkBuddy 钉钉连接器的 dws report：dws doctor / template list / template get 取准确字段名、outbox list 做幂等、scripts/build_contents.py 生成 contents.json、先 --dry-run 再 dws report entry submit --to-user-ids <接收人>、最后 +report-latest 回读校验；写 runtime/<TODAY>/result.json；最后按 references/feedback.md 把本次新经验回写 references/learnings.md。

投递只走钉钉连接器，不使用 computer use、桌面窗口、剪贴板或截图；连接器不可用时记录失败原因并结束，不要回退到桌面控制，也不要让用户去申请企业管理员权限或自建钉钉应用。提交必须带 --to-user-ids，缺接收人时停止。
用户事后的纠正（例如「XX 是私人项目不要写」）优先级最高：收到后立刻转成一条 learnings 规则。一次运行只提交一份当天日报，不自行批量补写历史日期。

创建好后把任务 ID 和下次运行时间告诉我。
-----------------------------------------------------------------

说明：定时任务里只放「读 SKILL.md」这个指针，不复制规则全文。
以后你想改日报写法，直接改仓库里的 SKILL.md 或 references/*.md，
下一次 17:30 自动生效，不用再改定时任务。

前置：WorkBuddy「钉钉」连接器已连接并登录，report.local.json 里有接收人。
不需要企业管理员、不需要申请凭证、不需要 Node.js、不需要 mcp.json。
"""


def write_next_steps(skill_root: Path, *, python_ok: bool, deps_ok: bool,
                     skill_ok: bool, daemon_ok: bool, dingtalk_ok: bool,
                     report_ok: bool, doctor_ready: bool) -> None:
    line("生成你的专属待办清单")
    steps: list[str] = []
    steps.append("# 接下来只需要做这几件事\n")
    steps.append(f"生成时间：{datetime.now():%Y-%m-%d %H:%M}\n")
    steps.append(f"Skill 目录：`{skill_root}`\n")

    done = []
    if python_ok: done.append("Python 环境")
    if deps_ok: done.append("依赖安装")
    if skill_ok: done.append("Skill 安装")
    if daemon_ok: done.append("密钥守护进程")
    if report_ok: done.append("日报接收人配置")
    steps.append("## 已经自动帮你做好的\n")
    steps.append("- " + ("、".join(done) if done else "（本次为体检模式，未做改动）") + "\n")

    steps.append("\n## 还需要你做的（按先后顺序）\n\n")
    n = 0
    if not dingtalk_ok or not report_ok:
        n += 1
        steps.append(f"""### 第 {n} 步 · 启用钉钉连接器（约 2 分钟，只需一次）

**不需要企业管理员、不需要申请任何凭证、不需要装 Node.js、不需要改 mcp.json。**

1. WorkBuddy 左下角「+」→「连接器管理」→ 找到「钉钉」→ 点「启用」。
2. 用你自己的钉钉账号扫码 / 登录授权，看到「已连接」后重启一次 WorkBuddy。
3. 重新运行 `python scripts/setup.py --check`（或直接双击 `setup.cmd`），
   脚本会自动检测并生成 `report.local.json`（含日报模板名与接收人）。
4. 详细逐点击步骤与报错对照见 `docs/DINGTALK-MCP.md`。

""")
    if not report_ok:
        n += 1
        steps.append(f"""### 第 {n} 步 · 确认日报发给谁

打开 `report.local.json`，确认 `toUserIds` 里至少有一个 userId（安装器通常已自动填好）。
**没有接收人时钉钉会返回「提交成功」但日志谁都看不到**，所以这一步不能省。
想改成直属上级：让 WorkBuddy 跑
`dws contact +lookup --name "上级姓名" --format json`，把查到的 userId 填进去。

""")
    n += 1
    steps.append(f"""### 第 {n} 步 · 让 WorkBuddy 帮你建定时任务（约 30 秒）

打开同目录下的 `AUTOMATION_PROMPT.local.md`，把里面整段话复制发给 WorkBuddy 对话框，
它会帮你创建「工作日 17:30 自动写日报」的定时任务，并把下次运行时间告诉你。
（路径已经帮你填好了，直接复制即可。）

""")
    n += 1
    steps.append(f"""### 第 {n} 步 · 第一次先人工过目（重要）

不要一上来就全自动。先对 WorkBuddy 说：

       「按 SKILL.md 跑一次今天的日报，先别提交，把草稿给我看」

它会生成 `runtime/<日期>/draft.md`。确认内容得体、私人事项没混进去之后，
再说「提交」。确认无误后，以后每天 17:30 就会自动跑。

""")

    steps.append("""## 日常使用

- 发现日报写得不对，直接说「XX 是私人项目不要写」「这条改成…」，
  agent 会把它变成一条永久规则，下次自动生效。不用改代码。
- 想临时停：让 WorkBuddy 把定时任务状态改成 PAUSED。
- 出问题看 `docs/FAQ.md` 与 `docs/troubleshooting.md`，
  或运行 `python scripts/setup.py --check` 做一键体检。

## 出问题时的自检命令

    python scripts/setup.py --check
    python wechat_cli.py doctor --format json
    dws doctor --format json
    dws report template list --format json

""")

    target = skill_root / "NEXT_STEPS.md"
    try:
        target.write_text("".join(steps), encoding="utf-8")
        ok("已生成", str(target))
    except OSError as exc:
        warn("待办清单写入失败", str(exc))

    prompt_target = skill_root / "AUTOMATION_PROMPT.local.md"
    try:
        prompt_target.write_text(AUTOMATION_TEMPLATE.format(skill_root=skill_root), encoding="utf-8")
        ok("已生成专属定时任务提示词", str(prompt_target))
    except OSError as exc:
        warn("定时任务提示词写入失败", str(exc))

    print(f"\n{'=' * 62}")
    print("  剩余步骤全部写在 NEXT_STEPS.md 里了。")
    print("  最简单路径：启用钉钉连接器 → 复制第 2 步那段话给 WorkBuddy。")
    print(f"{'=' * 62}\n")


# --------------------------------------------------------------------------
# main
# --------------------------------------------------------------------------
def main() -> int:
    ap = argparse.ArgumentParser(description="wechat-daily-report 一键安装 / 体检")
    ap.add_argument("--check", action="store_true", help="只体检，不改动任何文件")
    ap.add_argument("--yes", action="store_true", help="全自动，不询问（安装器默认即为全自动）")
    ap.add_argument("--no-daemon", action="store_true", help="跳过密钥守护进程注册")
    args = ap.parse_args()

    print("\n  wechat-daily-report · 一键安装 / 体检")
    print("  全部聊天数据只留在本机，不会上传到任何服务器。")
    print("  钉钉侧使用 WorkBuddy 内置连接器：无需企业管理员 / 凭证 / Node.js。\n")
    if args.check:
        print("  【体检模式】不会修改任何文件。\n")

    python_ok = check_python()
    py = prepare_venv(args.check)
    deps_ok = install_deps(py, args.check)
    skill_ok, skill_root = install_skill(args.check)
    prepare_local_files(args.check, skill_root)
    daemon_ok = register_daemon(py, args.check, args.no_daemon)
    dingtalk_ok, report_ok = check_dingtalk(args.check, skill_root)
    doctor = run_doctor(py, args.check)

    if not args.check:
        write_next_steps(
            skill_root,
            python_ok=python_ok,
            deps_ok=deps_ok,
            skill_ok=skill_ok,
            daemon_ok=daemon_ok,
            dingtalk_ok=dingtalk_ok,
            report_ok=report_ok,
            doctor_ready=bool(doctor.get("ready")),
        )
    else:
        line("体检结论")
        items = [
            ("Python 环境", python_ok),
            ("依赖", deps_ok),
            ("Skill 安装", skill_ok),
            ("密钥守护进程", daemon_ok),
            ("钉钉日志（连接器）", dingtalk_ok),
            ("接收人配置", report_ok),
            ("微信数据可读", bool(doctor.get("ready"))),
        ]
        for name, good in items:
            (ok if good else warn)(name, "就绪" if good else "未就绪")
        missing = [n for n, g in items if not g]
        if missing:
            print("\n  尚未就绪：" + "、".join(missing))
            print("  逐项解决办法见 docs/INSTALL.md 与 docs/DINGTALK-MCP.md。")
        else:
            print("\n  全部就绪，可以让 WorkBuddy 建定时任务了。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
