"""Guided setup for the DingTalk log MCP.

Ordinary users should NOT have to hand-edit JSON. Run:

    python scripts/configure_dingtalk.py          # interactive wizard
    python scripts/configure_dingtalk.py --show  # inspect current config (secrets masked)
    python scripts/configure_dingtalk.py --remove dingtalk-log
    python scripts/configure_dingtalk.py --out my-mcp.json   # write a snippet only

It MERGES into ~/.workbuddy/mcp.json (never overwrites other MCP servers),
backs up the old file first, and never prints your credentials.

Getting the three credentials is a manual step (only you can log in to the
DingTalk open platform). Follow docs/DINGTALK-MCP.md section 1 step by step.
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import shutil
import sys
from datetime import datetime
from pathlib import Path

CFG = Path.home() / ".workbuddy" / "mcp.json"
SERVER_NAME = "dingtalk-log"

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def line(t: str) -> None:
    print(f"\n{'=' * 62}\n  {t}\n{'=' * 62}")


def ask(prompt: str, default: str = "") -> str:
    suffix = f" [直接回车用 {default}]" if default else ""
    try:
        value = input(f"  {prompt}{suffix}: ").strip()
    except (EOFError, KeyboardInterrupt):
        # Non-interactive / piped input: fall back to the default (often an env var).
        print()
        return default
    return value or default


def secret(prompt: str, env: str) -> str:
    from_env = os.environ.get(env, "")
    if from_env:
        return from_env
    try:
        return getpass.getpass(f"  {prompt}（粘贴后回车，屏幕不显示是正常的）: ").strip()
    except (EOFError, KeyboardInterrupt):
        print()
        return ""


def mask(value: str) -> str:
    if not value:
        return "(空)"
    if len(value) <= 8:
        return value[:2] + "****"
    return value[:4] + "*" * 8 + value[-4:]


def load() -> dict:
    if not CFG.is_file():
        return {"mcpServers": {}}
    try:
        data = json.loads(CFG.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        print(f"  [FAIL] {CFG} 不是合法 JSON：{exc}")
        print("         请先手动修复或改名备份该文件，再重跑本向导。")
        raise SystemExit(1)
    if not isinstance(data, dict):
        print("  [FAIL] mcp.json 顶层必须是对象 {}")
        raise SystemExit(1)
    data.setdefault("mcpServers", {})
    return data


def show(data: dict) -> None:
    line("当前 MCP 配置（凭证已打码）")
    print(f"  文件：{CFG}\n")
    servers = data.get("mcpServers", {})
    if not servers:
        print("  （还没有配置任何 MCP 服务）")
        return
    for name, conf in servers.items():
        print(f"  · {name}")
        print(f"      command = {conf.get('command', '(未设置)')}")
        print(f"      args    = {conf.get('args', [])}")
        env = conf.get("env", {}) or {}
        for k, v in env.items():
            print(f"      env.{k} = {mask(str(v))}")
        if conf.get("url"):
            print(f"      url     = {conf['url']}")


SERVERS = {
    "1": {
        "label": "dingtalk-log-mcp（社区 npm 实现，最常用）",
        "command": "npx",
        "args": ["-y", "dingtalk-log-mcp"],
        "env_keys": ["DINGTALK_APP_KEY", "DINGTALK_APP_SECRET", "DINGTALK_CORP_ID"],
        "doc": "https://www.npmjs.com/package/dingtalk-log-mcp",
    },
    "2": {
        "label": "dws-cli-mcp（钉钉工作区 CLI 的 MCP 封装）",
        "command": "npx",
        "args": ["-y", "dws-cli-mcp"],
        "env_keys": ["DINGTALK_APP_KEY", "DINGTALK_APP_SECRET", "DINGTALK_CORP_ID"],
        "doc": "以其官方 README 为准，环境变量名可能不同",
    },
}


def build_interactive() -> tuple[str, dict]:
    line("第 1 步 · 选择钉钉日志 MCP 的实现")
    print("  如果你在 WorkBuddy 连接器列表里直接看到了「钉钉」相关的官方连接器，")
    print("  请直接启用它并授权，不需要本向导（输入 0 退出）。\n")
    print("  1) dingtalk-log-mcp（社区 npm 实现，最常用）")
    print("  2) dws-cli-mcp（钉钉工作区 CLI 的 MCP 封装）")
    print("  3) 自定义（我自己填 command / args / env）")
    print("  0) 我用官方连接器，退出本向导\n")
    choice = ask("请输入 0/1/2/3", "1")
    if choice == "0":
        print("\n  好的。请到 WorkBuddy 左下角「+」→ 连接器管理 → 启用钉钉并授权。")
        print("  授权完成后运行 python scripts/setup.py --check 复核。")
        raise SystemExit(0)

    if choice in SERVERS:
        spec = SERVERS[choice]
        line("第 2 步 · 填写企业内部应用凭证")
        print("  这 3 个值从钉钉开放平台拿，逐点击步骤见 docs/DINGTALK-MCP.md 第一节。\n")
        print(f"  参考：{spec['doc']}\n")
        env = {}
        prompts = {
            "DINGTALK_APP_KEY": "AppKey（应用的 key）",
            "DINGTALK_APP_SECRET": "AppSecret（应用的密钥）",
            "DINGTALK_CORP_ID": "CorpId（企业 ID）",
        }
        for key in spec["env_keys"]:
            label = prompts.get(key, key)
            value = secret(label, key) if "SECRET" in key else ask(label, os.environ.get(key, ""))
            if not value:
                print(f"\n  [FAIL] {label} 没填，已取消（未改动任何文件）。")
                print("         拿到凭证后重新运行本向导即可。")
                raise SystemExit(1)
            env[key] = value

        line("第 3 步 · 可选：你的钉钉 userId")
        print("  不知道可以留空，多数实现会自动识别当前用户。")
        userid = ask("userId（可留空）", "")
        if userid:
            env["DINGTALK_USER_ID"] = userid

        return SERVER_NAME, {
            "command": spec["command"],
            "args": spec["args"],
            "env": env,
        }

    if choice == "3":
        line("自定义 MCP 配置")
        command = ask("command（例如 npx / uvx / python）")
        if not command:
            raise SystemExit("  [FAIL] command 不能为空")
        args_raw = ask("args（用空格分隔，例如 -y dingtalk-log-mcp）", "")
        args = args_raw.split() if args_raw else []
        env = {}
        print("\n  输入环境变量，格式为 KEY=VALUE；直接回车结束。")
        while True:
            pair = ask("  KEY=VALUE（回车结束）", "")
            if not pair:
                break
            if "=" not in pair:
                print("    格式不对，应为 KEY=VALUE，请重输。")
                continue
            k, v = pair.split("=", 1)
            env[k.strip()] = v.strip()
        name = ask("服务名（用于 mcpServers 的键）", SERVER_NAME)
        conf = {"command": command, "args": args}
        if env:
            conf["env"] = env
        return name, conf

    print(f"  [FAIL] 无法识别的选择：{choice}")
    raise SystemExit(1)


def write_config(data: dict, out: Path | None) -> Path:
    dest = out or CFG
    if dest == CFG and CFG.is_file():
        backup = CFG.with_name(f"mcp.json.bak.{datetime.now():%Y%m%d-%H%M%S}")
        shutil.copyfile(CFG, backup)
        print(f"  已备份原配置：{backup}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return dest


def main() -> int:
    ap = argparse.ArgumentParser(description="钉钉日志 MCP 配置向导")
    ap.add_argument("--show", action="store_true", help="只查看当前配置（凭证打码）")
    ap.add_argument("--remove", metavar="NAME", help="删除指定 MCP 服务")
    ap.add_argument("--out", type=Path, help="只把配置写到指定文件，不改动全局 mcp.json")
    ap.add_argument("--name", default=SERVER_NAME, help="服务名（默认 dingtalk-log）")
    args = ap.parse_args()

    data = load()

    if args.show:
        show(data)
        return 0

    if args.remove:
        if args.remove not in data["mcpServers"]:
            print(f"  没找到服务 {args.remove}，当前有：{', '.join(data['mcpServers']) or '(空)'}")
            return 1
        if CFG.is_file():
            backup = CFG.with_name(f"mcp.json.bak.{datetime.now():%Y%m%d-%H%M%S}")
            shutil.copyfile(CFG, backup)
            print(f"  已备份原配置：{backup}")
        del data["mcpServers"][args.remove]
        CFG.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"  [OK] 已删除 {args.remove}")
        return 0

    print("\n  钉钉日志 MCP 配置向导")
    print("  --------------------------------------------------------------")
    print("  本向导只在你本机写配置文件，不会上传任何内容。")
    print("  生成的 mcp.json 含有应用密钥，请不要发给别人、不要提交到 Git。")
    print("  --------------------------------------------------------------")

    name, conf = build_interactive()

    line("确认")
    print(f"  服务名：{name}")
    print(f"  command：{conf.get('command')} {conf.get('args', [])}")
    for k, v in (conf.get("env") or {}).items():
        print(f"  {k} = {mask(str(v))}")
    print(f"\n  目标文件：{args.out or CFG}")
    print("  已有的其它 MCP 服务会被完整保留。")

    if not args.out:
        confirm = ask("确认写入？[y/N]", "n").lower()
        if confirm not in ("y", "yes", "是"):
            print("  已取消，未改动任何文件。")
            return 0

    data["mcpServers"][name] = conf
    dest = write_config(data, args.out)

    line("写入完成")
    print(f"  配置已写入：{dest}\n")
    if not args.out:
        print("  接下来只需做两件事：\n")
        print("  1) 在 WorkBuddy 左下角「+」→ 连接器管理 → 右上角「自定义连接器」")
        print(f"     找到 {name}，点击「信任」启用。若没出现，重启一次 WorkBuddy。\n")
        print("  2) 运行体检确认：")
        print("       python scripts/setup.py --check\n")
        print("  如果第 7 项仍显示未配置，或调用时报权限不足，见 docs/DINGTALK-MCP.md 第四节。")
    else:
        print("  这是配置片段，请自行合并到 ~/.workbuddy/mcp.json 的 mcpServers 中。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
