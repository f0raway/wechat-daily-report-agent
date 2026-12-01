# 专属 CLI 工具契约

> 数据层：`wechat_cli.py` + `wechat_decrypt_core/`。**不要修改它们**（见 `SKILL.md` 约束）。
> 本文件说明 agent 如何调用、如何解析输出、失败怎么处理。对应 `SKILL.md` 第 1 步。

## 定位

这是一个 agent-friendly 的微信 4.x 消息读取 CLI：自动完成「取密钥 → 解密 SQLCipher 数据库 → 读消息」，
把结果以结构化数据输出。它**不做**任何日报判断，也不负责投递。

## 命令速查

```bash
python wechat_cli.py doctor                                   # 环境自检：进程 / 数据目录 / 密钥覆盖 / 解密状态
python wechat_cli.py fetch --since 2026-11-30 --format md --limit 0   # 一步取数（日常用它）
python wechat_cli.py messages --lookback-hours 24 --format json
python wechat_cli.py messages --session 项目关键词 --format md
python wechat_cli.py sessions --format md                     # 列出全部会话
python wechat_cli.py decrypt -i                              # 手动解密
python wechat_cli.py keys --force --elevate                  # 手动重取密钥（需 UAC）
python wechat_cli.py service status | install | remove | run # 密钥守护进程
python scripts/month_digest.py --month 2026-11 --out runtime/digest  # 批量补写：逐日上下文
```

`fetch` 常用参数：`--since` / `--until` / `--lookback-hours` / `--session` / `--keyword` /
`--limit` / `--no-groups` / `--no-private`。完整参数见 `python wechat_cli.py --help`。

## 输出契约（重要）

| 项 | 约定 |
| --- | --- |
| stdout | **只有数据**（Markdown / JSON / JSONL），可直接重定向到文件 |
| stderr | 日志、进度、告警 |
| 失败 | 结构化 JSON `{"ok": false, "error": {"code": "...", "message": "...", "hint": "..."}}`，exit code 2 |
| `--format` | **全局参数**，必须写在子命令**前面**：`python wechat_cli.py --format md fetch ...` 或 `fetch --format md ...`（以实际 help 为准） |
| Markdown 模式 | 输出 `_markdown` 渲染结果，不会混入 JSON 里 |
| JSON 模式 | 每条消息含 `is_self`、`session_name`、`time`、`sender_name`、`content` 等字段 |

> 曾踩过的坑：`--format` 放错位置、JSON 里混入 `_markdown`、`fetch` 误用不存在的参数。
> 出错先看 `error.code` 与 `error.hint`，不要把 stderr 当 JSON 解析（L-017）。

## 归纳时的事实依据

- **`is_self: true`（Markdown 里的「我：」）是判断「我做了什么」的唯一依据**，不要靠昵称猜（L-007）。
- 群消息内容里的 `wxid_xxx:` 前缀由 reader 剥离；`session.db.summary` 是消息摘要、**不是会话标题**（L-008）。
- 会话名优先级：联系人备注 / 群名 > 其他回退；不要用摘要当项目名。

## 密钥与权限

- 读 `Weixin.exe` 内存需要管理员权限。`install-daemon.cmd` 注册「登录时启动、最高权限、无窗口」的
  计划任务，只需授权一次；之后守护进程每 60s 体检、缺密钥才重扫、明文库增量刷新（L-016）。
- 定时任务**不要**尝试弹 UAC；装了守护进程后 CLI 无需管理员也能读明文库。
- 微信 4.1.10+ 密钥在 `Config.Cipher`，旧版 `x'...'` 明文扫描会自动回退；密钥需经 HMAC 校验才落盘（L-009）。
- 覆盖率不足（如 20/26）说明缺 `message_*.db` 分片，补齐后重新 `decrypt`，否则消息读不全。

## 默认路径与环境变量

CLI 默认路径按**脚本所在目录**解析（不是当前工作目录），因为计划任务工作目录是 `System32`：

| 内容 | 默认位置 |
| --- | --- |
| 密钥文件 | `<仓库>/wechat_keys.json` |
| 明文库 | `<仓库>/wechat_decrypted/` |
| 运行产物 | `<仓库>/runtime/` |

可覆盖：`WECHAT_CLI_HOME`、`WECHAT_CLI_DB_DIR`、`WECHAT_CLI_DECRYPTED_DIR`、
`WECHAT_CLI_KEYS`、`WECHAT_CLI_FORMAT`。

## 常见错误

| `error.code` / 现象 | 处理 |
| --- | --- |
| `not_elevated` / 密钥覆盖率不足 | 守护进程没装或没跑：执行 `install-daemon.cmd`，再 `service status` |
| `Cannot locate db_storage` | 用 `--db-dir` 显式指定 `.../xwechat_files/<wxid>/db_storage`，或设 `WECHAT_CLI_DB_DIR` |
| 微信升级后读不到消息 | 密钥失效：`keys --force --elevate`；守护进程会自动处理 |
| 当天最后几条缺失 | 微信 WAL 未 checkpoint，稍等几分钟重跑 `fetch` |
| JSON 里混进 Markdown | 用 `--format json`；`_markdown` 只在 md 模式输出 |

## 安全

`wechat_keys.json`、`wechat_decrypted/`、`runtime/` 等同于**全部聊天记录**，已 gitignore，绝不提交、不外发。
密钥提取是只读内存扫描，不注入、不修改微信文件、不联网。
