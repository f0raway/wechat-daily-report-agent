# 环境准备（技术参考）

> **第一次使用请先看 [INSTALL.md](INSTALL.md)** —— 那份是零基础逐步指南，
> 且 `setup.cmd` 会把本文绝大多数步骤自动做完。本文保留给需要了解细节/手动部署的人。

文档导航：
[INSTALL.md](INSTALL.md) 零基础安装 ·
[DINGTALK-MCP.md](DINGTALK-MCP.md) 启用钉钉连接器 ·
[AUTOMATION.md](AUTOMATION.md) 定时任务 ·
[FAQ.md](FAQ.md) 常见问题 ·
[PRIVACY.md](PRIVACY.md) 隐私合规 ·
[troubleshooting.md](troubleshooting.md) 排错

## 自动化能覆盖哪些

| 环节 | 由谁完成 |
| --- | --- |
| Python 检测、建 venv、装依赖、安装 Skill、生成私有清单、注册守护进程、体检 | `setup.cmd` → `scripts/setup.py` |
| 检测钉钉连接器 / 登录态 / 模板，自动生成 `report.local.json`（含接收人） | `scripts/setup.py` |
| 草稿 → `dws report` 的 contents JSON | `scripts/build_contents.py` |
| 生成带实际路径的定时任务话术 | `setup.py` 输出 `AUTOMATION_PROMPT.local.md` |
| 安装 Python、启用钉钉连接器并登录、创建定时任务、首次审阅 | 人工，见上述文档 |

## 要求

| 项 | 要求 |
| --- | --- |
| 系统 | Windows 10 / 11（64 位） |
| 微信 | 4.x 已登录且正在运行 |
| 钉钉 | WorkBuddy「钉钉」连接器已连接并登录；企业里存在日报模板 |
| Python | 3.10+（实测 3.13） |
| 权限 | 一次本机管理员授权（用于读微信进程内存）；**钉钉侧无需企业管理员** |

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
| 投递配置 | `<仓库>/report.local.json` |

可用环境变量覆盖：`WECHAT_CLI_HOME`、`WECHAT_CLI_DB_DIR`、`WECHAT_CLI_DECRYPTED_DIR`、
`WECHAT_CLI_KEYS`、`WECHAT_CLI_FORMAT`。

## 验证数据层可用

```bash
python wechat_cli.py fetch --since 2026-11-30 --format md --limit 0
```

应输出 Markdown 格式的聊天记录（stdout 只有数据，日志在 stderr）。
若返回 `{"ok": false, "error": {...}}`，按 `error.code` 与 `error.hint` 处理，见 `troubleshooting.md`。

## 投递层：WorkBuddy 钉钉连接器

日报**只通过连接器提供的 `dws report` 提交**，不使用 computer use、桌面窗口、剪贴板或截图，
因此不再需要「桌面未锁屏 / 钉钉客户端已登录 / 主窗口坐标校准」这些前置条件。

启用方式（一次）：左下角「+」→ 连接器管理 → 启用「钉钉」→ 本人登录授权 → 重启 WorkBuddy。

验证：

```bash
dws doctor --format json
dws profile list --format json
dws report template list --format json
dws report template get --name "日报" --format json
dws report outbox list --format json
```

`dws --help` 的「Discovered MCP Services」里应列出 `report  钉钉日志（OA 周报应用 / 日志模版填报）`。

本地配置 `report.local.json`（安装器自动生成，不入库）：

```json
{
  "templateName": "日报",
  "toUserIds": ["<接收人 userId>"],
  "toChat": false
}
```

`--to-user-ids` 必填：无接收人时服务端返回成功但日志对任何人都不可见。
默认值来自 `dws contact user get-self` 的 `orgMasterUserId`，可改成直属上级
（用 `dws contact +lookup --name "姓名" --format json` 查 userId）。

> **不需要**：开放平台企业内部应用、Client ID / Client Secret / CorpId、
> `qyapi_report_query` / `qyapi_report_manage` 权限、Node.js、`~/.workbuddy/mcp.json`。
> 那些属于「自建应用直调 OpenAPI」的另一条通道，详见 `references/dingtalk-mcp.md` 第一节。

命令、字段动态查询、dry-run、回读校验的完整说明见 `references/dingtalk-mcp.md`。
连接不可用时 Skill 会记录失败原因并结束，**不会回退到桌面控制**。

## 安全

- `wechat_keys.json`、`wechat_decrypted/`、`runtime/`、`*.local.md`、`*.local.json` 含真实数据，已在 `.gitignore` 中忽略。
- 密钥提取是只读内存扫描，不注入、不修改微信文件、不联网。
- 守护进程不监听端口、不发网络请求。
- 钉钉连接器凭据由 WorkBuddy 托管，本项目不读取、不打印、不上传。
- 仅用于导出本人账号的本地数据。
