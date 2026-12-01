"""One-click installer / health check for wechat-daily-report.

Designed for people who have never used a terminal:

    Windows:  double-click setup.cmd  (this script is called automatically)
    Manual:   python scripts/setup.py
    Check:    python scripts/setup.py --check       (read-only, changes nothing)
    CI:       python scripts/setup.py --check --no-daemon

Everything that CAN be automated is automated here. The only steps left for a
human are listed at the end and written to NEXT_STEPS.md:
  1. connect a DingTalk log MCP (needs your own enterprise app credentials)
  2. ask WorkBuddy to create the 17:30 schedule (one sentence to paste)
  3. review the first draft before it goes live

No chat content is ever uploaded. This script only touches local files.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
IS_WIN = sys.platform == "win32"
SKILL_NAME = "wechat-daily-report"
VENV = ROOT / ".venv"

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


def tail(text: str, n: int = 6) -> str:
    lines = [ln for ln in (text or "").splitlines() if ln.strip()]
    return " | ".join(lines[-n:])[:600]


# --------------------------------------------------------------------------
# individual steps
# --------------------------------------------------------------------------
def check_python() -> tuple[bool, bool]:
    """Return (python_ok, node_ok)."""
    line("1/8  运行环境")
    python_ok = True
    if sys.version_info < (3, 10):
        bad("Python 版本过低", f"当前 {sys.version.split()[0]}，需要 3.10 或更高")
        print("       安装地址：https://www.python.org/downloads/")
        print("       安装时务必勾选 「Add python.exe to PATH」，然后重新双击 setup.cmd")
        python_ok = False
    else:
        ok("Python 版本", sys.version.split()[0])
    if not IS_WIN:
        warn("当前不是 Windows", "微信 4.x 桌面版与密钥提取仅支持 Windows 10/11")
        print("       本脚本仍可完成体检，但取数功能需要在 Windows 上运行。")
    else:
        ok("操作系统", "Windows")

    # npm-based DingTalk log MCP servers are launched with `npx`, which needs Node.js.
    node_ok = False
    node = run(["node", "--version"], timeout=30)
    if node.returncode == 0:
        ok("Node.js（钉钉日志 MCP 需要）", node.stdout.strip())
        node_ok = True
    else:
        warn("未检测到 Node.js", "npm 版钉钉日志 MCP 需要它")
        print("       安装地址：https://nodejs.org/  → 下载 LTS 版 → 一路下一步")
        print("       装完重启一次 WorkBuddy 再运行 python scripts/setup.py --check")
        print("       若你用的是 WorkBuddy 官方钉钉连接器，则不需要 Node.js。")
    return python_ok, node_ok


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
    "NEXT_STEPS.md",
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
        print("       稍后按 docs/INSTALL.md 第 4 步填入你自己的关键词即可。")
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
    # Always re-read the real task state.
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
    print("       说明见 docs/INSTALL.md 第 3 步。")
    return False


def check_mcp() -> bool:
    line("7/8  钉钉日志 MCP")
    cfg = Path.home() / ".workbuddy" / "mcp.json"
    if not cfg.is_file():
        warn("尚未配置钉钉日志 MCP", f"缺 {cfg}")
        return False
    try:
        data = json.loads(cfg.read_text(encoding="utf-8"))
        servers = data.get("mcpServers", {}) or {}
    except Exception as exc:
        bad("mcp.json 不是合法 JSON", str(exc))
        return False
    matched = [n for n in servers if any(k in n.lower() for k in ("dingtalk", "ding", "report", "日志"))]
    if matched:
        ok("检测到钉钉相关 MCP 配置", ", ".join(matched))
        print("       记得在 WorkBuddy「连接器管理」里点「信任」启用，见 docs/DINGTALK-MCP.md。")
        return True
    warn("mcp.json 存在但没有钉钉日志相关服务", ", ".join(servers) or "(空)")
    return False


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
执行要点（仅作提醒，以 SKILL.md 为准）：先读 references/learnings.md、references/report-rules.md 与本地 private-topics.local.md，判断今天是否法定工作日、检查是否已提交；用 wechat_cli.py fetch 取数；按规则归纳出只含「今日完成工作」的日报；按 references/dingtalk-mcp.md 发现钉钉日志 MCP 工具、查模板字段、查询已发日志做幂等、创建日志、回读校验；写 runtime/<TODAY>/result.json；最后按 references/feedback.md 把本次新经验回写 references/learnings.md。
投递只走钉钉日志 MCP，不使用 computer use、桌面窗口、剪贴板或截图；MCP 不可用时记录失败原因并结束，不要回退到桌面控制。
用户事后的纠正（例如「XX 是私人项目不要写」）优先级最高：收到后立刻转成一条 learnings 规则。一次运行只提交一份当天日报，不自行批量补写历史日期。

创建好后把任务 ID 和下次运行时间告诉我。
-----------------------------------------------------------------

说明：定时任务里只放「读 SKILL.md」这个指针，不复制规则全文。
以后你想改日报写法，直接改仓库里的 SKILL.md 或 references/*.md，
下一次 17:30 自动生效，不用再改定时任务。
"""


def write_next_steps(skill_root: Path, *, python_ok: bool, node_ok: bool, deps_ok: bool,
                     skill_ok: bool, daemon_ok: bool, mcp_ok: bool,
                     doctor_ready: bool) -> None:
    line("生成你的专属待办清单")
    steps: list[str] = []
    steps.append(f"# 接下来只需要做这几件事\n")
    steps.append(f"生成时间：{datetime.now():%Y-%m-%d %H:%M}\n")
    steps.append(f"Skill 目录：`{skill_root}`\n")

    done = []
    if python_ok: done.append("Python 环境")
    if node_ok: done.append("Node.js")
    if deps_ok: done.append("依赖安装")
    if skill_ok: done.append("Skill 安装")
    if daemon_ok: done.append("密钥守护进程")
    steps.append("## 已经自动帮你做好的\n")
    steps.append("- " + ("、".join(done) if done else "（本次为体检模式，未做改动）") + "\n")

    steps.append("\n## 还需要你做的（按先后顺序）\n\n")
    n = 0
    if not mcp_ok:
        n += 1
        extra = ""
        if not node_ok:
            extra = ("0. 先安装 Node.js（npm 版钉钉日志 MCP 需要它）：打开 "
                     "https://nodejs.org/ 下载 LTS 版，一路下一步即可；装完重启一次 WorkBuddy。\n"
                     "   如果你用的是 WorkBuddy 官方钉钉连接器，可跳过这一步。\n")
        steps.append(f"""### 第 {n} 步 · 接通钉钉日志 MCP（约 10 分钟，只需一次）

这是唯一需要申请凭证的地方，必须本人操作，我们无法代办。
**注意**：钉钉日志接口要求「企业管理员」权限。如果你不是管理员，
`docs/DINGTALK-MCP.md` 里有一段可以直接转发给管理员的话。

{extra}1. 打开 `docs/DINGTALK-MCP.md`，照着「申请企业内部应用」一步步点，
   拿到 3 个值：Client ID（旧称 AppKey）、Client Secret（旧称 AppSecret）、CorpId。
2. 回到本目录，在终端运行（会问你几个问题，粘贴刚才的 3 个值即可）：

       python scripts/configure_dingtalk.py

   它会自动写好 `~/.workbuddy/mcp.json`，不会覆盖你已有的其它配置。
3. 在 WorkBuddy 左下角「+」→ 连接器管理 → 右上角「自定义连接器」→ 点「信任」。
4. 不确定成没成功：运行 `python scripts/setup.py --check` 看第 7 项。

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
    python wechat_cli.py service status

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
    print("  还剩 3 件需要你动手的事，全部写在 NEXT_STEPS.md 里了。")
    print("  最简单路径：先按它第 1 步接通钉钉，再复制第 2 步那段话给 WorkBuddy。")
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
    print("  全部聊天数据只留在本机，不会上传到任何服务器。\n")
    if args.check:
        print("  【体检模式】不会修改任何文件。\n")

    python_ok, node_ok = check_python()
    py = prepare_venv(args.check)
    deps_ok = install_deps(py, args.check)
    skill_ok, skill_root = install_skill(args.check)
    prepare_local_files(args.check, skill_root)
    daemon_ok = register_daemon(py, args.check, args.no_daemon)
    mcp_ok = check_mcp()
    doctor = run_doctor(py, args.check)

    if not args.check:
        write_next_steps(
            skill_root,
            python_ok=python_ok,
            node_ok=node_ok,
            deps_ok=deps_ok,
            skill_ok=skill_ok,
            daemon_ok=daemon_ok,
            mcp_ok=mcp_ok,
            doctor_ready=bool(doctor.get("ready")),
        )
    else:
        line("体检结论")
        items = [
            ("Python 环境", python_ok),
            ("Node.js（npm 版 MCP 需要）", node_ok),
            ("依赖", deps_ok),
            ("Skill 安装", skill_ok),
            ("密钥守护进程", daemon_ok),
            ("钉钉日志 MCP", mcp_ok),
            ("微信数据可读", bool(doctor.get("ready"))),
        ]
        for name, good in items:
            (ok if good else warn)(name, "就绪" if good else "未就绪")
        missing = [n for n, g in items if not g]
        if missing:
            print("\n  尚未就绪：" + "、".join(missing))
            print("  逐项解决办法见 docs/INSTALL.md 与 docs/FAQ.md。")
        else:
            print("\n  全部就绪，可以让 WorkBuddy 建定时任务了。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
