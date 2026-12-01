# 排错

按现象查表。所有 CLI 失败都会返回结构化 JSON（exit 2），先看 `error.code` 和 `error.hint`。

## 取数层

| 现象 | 原因 / 处理 |
| --- | --- |
| `not_elevated` / 密钥覆盖率不足 | 守护进程没装或没在跑。执行 `install-daemon.cmd`（一次授权），再 `service status` 确认 |
| `Cannot locate db_storage` | 微信数据目录自动发现失败。用 `--db-dir` 显式指定 `.../xwechat_files/<wxid>/db_storage`，或设 `WECHAT_CLI_DB_DIR` |
| 微信升级后读不到消息 | 密钥失效。`keys --force --elevate` 重取；装了守护进程会自动处理 |
| 只覆盖 20/26，消息不全 | 新建了 `message_1..5.db` 分片。守护进程或 `keys --force` 补齐后重新 `decrypt` |
| 当天最后几条消息缺失 | 微信 WAL 未 checkpoint。稍等几分钟重跑 `fetch`（默认每次全量解密） |
| `--format` 报未识别 | 它是**全局参数**，要写在子命令前面：`python wechat_cli.py fetch --format md ...` |
| JSON 里混进 Markdown | 用 `--format json`；`_markdown` 字段只在 md 模式输出 |
| 群消息里有 `wxid_xxx:` 前缀 / `is_self` 不对 | 见 LEARNINGS L-007 / L-008，确认用的是当前版本 `reader.py` |

## 投递层（钉钉日志 MCP）

| 现象 | 原因 / 处理 |
| --- | --- |
| 找不到任何钉钉日志 MCP 工具 | 投递层未接通。按 `references/dingtalk-mcp.md` 的「连接与配置」启用连接器或配置 `~/.workbuddy/mcp.json`；**不要回退到 computer use** |
| 提交报字段不存在 / 内容写进了别的字段 | 没先查模板详情。调用「查询模板详情」拿「今日完成工作」的准确字段名，不要凭记忆猜（L-022） |
| 工具名对不上适配表 | 换了一种实现。按运行时实际 schema 映射到「查模板 / 查已发 / 创建」三个能力，并把新工具名补进适配表（L-021） |
| 同一天出现两份日报 | 提交前没调用「查询已发日志」做幂等检查，见 L-010 / L-019 |
| 提交后不确定成没成功 | 再次查询当天已发日志，确认日志存在且「今日完成工作」与 `draft.md` 逐字一致；这是唯一判据（L-020） |
| 调用失败 / 超时 | `submitted: false`，记录工具名与错误原文，最多重试 1 次，不要盲目循环（L-015） |
| 权限不足 | 企业内部应用需 `qyapi_report_query` / `qyapi_report_manage` 权限，或对应连接器未完成授权 |

## 定时任务

| 现象 | 原因 / 处理 |
| --- | --- |
| 17:30 没触发 | 机器休眠 / 关机 / WorkBuddy 未运行；检查 automation 状态是否 `ACTIVE` |
| 触发了但没提交 | 看 `runtime/<日期>/result.json` 的 `notes` 与 `skipped` 字段 |
| 节假日前一天/后一天该不该写 | 由 agent 查 `references/report-rules.md` 的官方表判断；补班日要写、放假日不写 |
| 每次都重复提交 | `result.json` 被删了，或没调用「查询已发日志」做幂等检查。保留 `runtime/` 目录 |
| 改了 `SKILL.md` 但没生效 | 定时任务里存的是**指针**，改 `SKILL.md` 与 `references/*.md` 下一次运行即生效；若指针仍指向旧的 `agent/PROMPT.md`，需更新 automation 的 prompt 指向 `SKILL.md` |

## 日志位置

| 文件 | 内容 |
| --- | --- |
| `daemon.log` | 密钥守护进程运行日志（2MB 轮转） |
| `daemon_status.json` | 守护进程心跳与密钥覆盖 |
| `runtime/<日期>/context.md` | 当天微信原始上下文 |
| `runtime/<日期>/draft.md` | 日报草稿 |
| `runtime/<日期>/result.json` | 运行结果 / 跳过原因 / 失败信息（含 `mcp_tool` / `verified_by_query`） |
| `CHANGELOG.md` | 运行记录与提示词版本 |

> `runtime/` 含真实聊天内容，排查时不要把内容外发。
