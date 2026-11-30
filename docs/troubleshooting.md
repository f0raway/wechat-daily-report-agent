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

## 投递层（computer use）

| 现象 | 原因 / 处理 |
| --- | --- |
| 隔离桌面启不来钉钉 | 单实例限制，见 `docs/computer-use.md` 兜底流程；不要反复尝试启动 |
| 粘贴后是乱码 / 空 | 中文必须走剪贴板，别用逐字键盘输入；用 `tools/clipboard.py set --file` |
| 读回内容不一致 | 重贴一次；仍不一致就截图并记失败，不要提交（L-012 / L-015） |
| 点了提交但没「发送成功」 | 不算成功。截图留证、`submitted: false`，最多重试 1 次 |
| 坐标点偏了（兜底脚本） | 分辨率 / 窗口位置变了，按 `docs/computer-use.md` 重新校准 |
| 同一天出现两份日报 | 补写前没核对「我发出的」，见 L-010 |

## 定时任务

| 现象 | 原因 / 处理 |
| --- | --- |
| 17:30 没触发 | 机器休眠 / 关机 / WorkBuddy 未运行；检查 automation 状态是否 `ACTIVE` |
| 触发了但没提交 | 看 `runtime/<日期>/result.json` 的 `notes` 与 `skipped` 字段 |
| 节假日前一天/后一天该不该写 | 由 agent 查 `REPORT_RULES.md` 的官方表判断；补班日要写、放假日不写 |
| 每次都重复提交 | `result.json` 被删了。保留 `runtime/` 目录，它是幂等依据 |
| 提示词改了但没生效 | 定时任务里存的是**创建时的 prompt 副本**，需要同步更新 automation 的 prompt |

## 日志位置

| 文件 | 内容 |
| --- | --- |
| `daemon.log` | 密钥守护进程运行日志（2MB 轮转） |
| `daemon_status.json` | 守护进程心跳与密钥覆盖 |
| `runtime/<日期>/context.md` | 当天微信原始上下文 |
| `runtime/<日期>/draft.md` | 日报草稿 |
| `runtime/<日期>/result.json` | 运行结果 / 跳过原因 / 失败信息 |
| `runtime/<日期>/submitted.png` | 提交后截图 |
| `CHANGELOG.md` | 运行记录与提示词版本 |

> `runtime/` 含真实聊天内容，排查时截图片段不要外发。
