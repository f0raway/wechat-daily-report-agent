# 环境准备（技术参考）

> **第一次使用请先看 [INSTALL.md](INSTALL.md)** —— 那份是零基础逐步指南，
> 且 `setup.cmd` 会把本文绝大多数步骤自动做完。本文保留给需要了解细节/手动部署的人。

文档导航：
[INSTALL.md](INSTALL.md) 零基础安装 ·
[DINGTALK-MCP.md](DINGTALK-MCP.md) 钉钉凭证逐点击 ·
[AUTOMATION.md](AUTOMATION.md) 定时任务 ·
[FAQ.md](FAQ.md) 常见问题 ·
[PRIVACY.md](PRIVACY.md) 隐私合规 ·
[troubleshooting.md](troubleshooting.md) 排错

## 自动化能覆盖哪些

| 环节 | 由谁完成 |
| --- | --- |
| Python/Node 检测、建 venv、装依赖、安装 Skill、生成私有清单、注册守护进程、体检 | `setup.cmd` → `scripts/setup.py` |
| 生成并合并 `~/.workbuddy/mcp.json` | `scripts/configure_dingtalk.py` |
| 生成带实际路径的定时任务话术 | `setup.py` 输出 `AUTOMATION_PROMPT.local.md` |
| 安装 Python / Node.js、申请钉钉凭证、信任连接器、创建定时任务、首次审阅 | 人工，见上述文档 |

## 要求

| 项 | 要求 |
| --- | --- |
| 系统 | Windows 10 / 11（64 位） |
| 微信 | 4.x 已登录且正在运行 |
| 钉钉日志 MCP | 已连接可用：能查询模板、查询已发日志、创建日志（见 `references/dingtalk-mcp.md`） |
| Python | 3.10+（实测 3.13） |
| 权限 | 一次管理员授权（用于读微信进程内存） |

## 安装

```bash
pip install -r requirements.txt
python wechat_cli.py doctor
```

`doctor` 会检查微信进程、数据目录、密钥覆盖率、解密状态、守护进程。
正常应看到 `salts_covered == salts_total`（本次为 26/26）。

## 一次授权，之后不用管

读 `Weixin.exe` 内存必须高权限，但**只需授权一次**：

```bash
install-daemon.cmd          # 双击，或在管理员终端里执行
```

它注册一个「登录时启动、最高权限、无窗口」的计划任务（`pythonw.exe`），启动后守护进程每 60 秒体检一次，
只在确实缺密钥时才重扫内存；明文库每 5 分钟增量刷新。失败按 30s → 15min 退避。

```bash
python wechat_cli.py service status     # 健康度 / 密钥覆盖 / 最近扫描
python wechat_cli.py service remove     # 卸载（需管理员）
```

**为什么不是 `sc create` 系统服务**：服务跑在 Session 0，跨会话打开微信进程句柄、
SYSTEM 往用户目录写密钥文件的 ACL 都很麻烦。计划任务用「当前用户 + 最高权限」在登录时启动，
和微信同会话、天然有权限 —— 用起来像服务，坑少得多。

> 定时任务（17:30 写日报）**不要**尝试弹 UAC。密钥由守护进程维持，
> CLI 在没有管理员权限时也能正常读明文库。

## 默认路径

CLI 的所有默认路径按**脚本所在目录**解析（不是当前工作目录），因为计划任务的工作目录是 `System32`：

| 内容 | 默认位置 |
| --- | --- |
| 密钥文件 | `<仓库>/wechat_keys.json` |
| 明文库 | `<仓库>/wechat_decrypted/` |
| 运行产物 | `<仓库>/runtime/` |

可用环境变量覆盖：`WECHAT_CLI_HOME`、`WECHAT_CLI_DB_DIR`、`WECHAT_CLI_DECRYPTED_DIR`、
`WECHAT_CLI_KEYS`、`WECHAT_CLI_FORMAT`。

## 验证数据层可用

```bash
python wechat_cli.py fetch --since 2026-11-30 --format md --limit 0
```

应输出 Markdown 格式的聊天记录（stdout 只有数据，日志在 stderr）。
若返回 `{"ok": false, "error": {...}}`，按 `error.code` 与 `error.hint` 处理，见 `docs/troubleshooting.md`。

## 投递层：接通钉钉日志 MCP

日报**只通过钉钉日志 MCP 提交**，不使用 computer use、桌面窗口、剪贴板或截图，因此
不再需要「桌面未锁屏 / 钉钉客户端已登录 / 主窗口坐标校准」这些前置条件。

两种方式任选其一：

1. 聊天窗口左下角「+」→ 连接器管理 → 启用钉钉相关连接器并授权；
2. 按所选实现的官方文档，在 `~/.workbuddy/mcp.json` 的 `mcpServers` 中新增一项，
   再到连接器管理页右上角「自定义连接器」入口点击「信任」启用。

已知实现（工具名不同，Skill 在运行时发现并适配）：`dingtalk-log-mcp`、`dws-cli-mcp`、
钉钉官方 `dws` 经 `mcp__im__run`。完整适配表与配置示例见 `references/dingtalk-mcp.md`。

接通后的验证标准：能列出工具、能查到「日报」模板详情（拿到「今日完成工作」的准确字段名）、
能查到已发日志列表。三者通过即视为投递层就绪。
MCP 不可用时 Skill 会记录失败原因并结束，**不会回退到桌面控制**。

> 2026-12-01 检查：本机 `~/.workbuddy/mcp.json` 不存在、无钉钉连接器、会话内无钉钉日志工具，
> 投递层尚未接通，需要按上面任一方式连接一次。

## 安全

- `wechat_keys.json`、`wechat_decrypted/`、`runtime/` 等同于全部聊天记录，已在 `.gitignore` 中忽略。
- 密钥提取是只读内存扫描，不注入、不修改微信文件、不联网。
- 守护进程不监听端口、不发网络请求。
- 仅用于导出本人账号的本地数据。
