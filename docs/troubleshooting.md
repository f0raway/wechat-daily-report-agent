# 排错

按现象查表。所有 CLI 失败都会返回结构化 JSON（exit 2），先看 `error.code` 和 `error.hint`。

**先跑一键体检**（只读、不改任何文件）：

```bash
python scripts/setup.py --check
```

零基础用户请看 [INSTALL.md](INSTALL.md) 末尾的常见问题、[FAQ.md](FAQ.md)；
钉钉凭证相关看 [DINGTALK-MCP.md](DINGTALK-MCP.md) 第五节报错对照表。

文档导航：[INSTALL.md](INSTALL.md) · [DINGTALK-MCP.md](DINGTALK-MCP.md) ·
[AUTOMATION.md](AUTOMATION.md) · [FAQ.md](FAQ.md) · [PRIVACY.md](PRIVACY.md) · [setup.md](setup.md)

## 安装阶段

| 现象 | 原因 / 处理 |
| --- | --- |
| `setup.cmd` 一闪而过 | 多半是 Python 没装或没勾 `Add python.exe to PATH`；在文件夹地址栏输入 `cmd`，手动跑 `python scripts\setup.py` 看完整报错 |
| `Python was not found` | 装 Python 3.10+ 并勾选 PATH，装完**重新打开**命令行窗口（见 INSTALL.md 第 1 步） |
| `pip` 超时 / 网络错误 | 首次安装需联网；可换镜像 `python -m pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple` |
| 未检测到 Node.js | npm 版钉钉日志 MCP 需要 Node.js LTS；装完**重启 WorkBuddy**（见 INSTALL.md 第 2 步） |
| UAC 弹窗点了「否」 | 守护进程没装上；双击 `install-daemon.cmd`，弹窗点「是」 |
| `mklink` 失败 / Skill 目录已存在 | 安装器会自动回退到复制模式；若目标目录非空且不是本仓库，不会覆盖，需手动删除/改名后重跑 |
| `mcp.json 不是合法 JSON` | 用 `python scripts/configure_dingtalk.py` 重新生成（会备份原文件），或 `python -m json.tool <路径>` 检查 |
| 装了 MCP 但工具列表里没有 | 没点「信任」/ 没重启 WorkBuddy / `mcp.json` 放错目录（应在 `C:\Users\<你>\.workbuddy\mcp.json`） |
| `permission deny` / `无权限调用该接口` | 钉钉应用缺 `qyapi_report_query` 或 `qyapi_report_manage`，见 DINGTALK-MCP.md B2 |
| 调用被 IP 白名单拒绝 | 关闭应用的 IP 白名单，或把当前公网出口 IP 加进去 |
| `template not found` | 钉钉里没有该模板或模板名不一致；到「日志 → 模板管理」核对准确名称 |
| `userid 不存在` / 日志发到别人名下 | 清掉 `DINGTALK_USER_ID` 让实现自动识别，或按 DINGTALK-MCP.md B4 重查 |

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
