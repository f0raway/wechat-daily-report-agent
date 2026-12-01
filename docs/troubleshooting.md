# 排错

按现象查表。所有 CLI 失败都会返回结构化 JSON（exit 2），先看 `error.code` 和 `error.hint`。

**先跑一键体检**（只读、不改任何文件）：

```bash
python scripts/setup.py --check
```

零基础用户请看 [INSTALL.md](INSTALL.md) 末尾的常见问题、[FAQ.md](FAQ.md)；
钉钉连接器相关看 [DINGTALK-MCP.md](DINGTALK-MCP.md) 报错对照表。

文档导航：[INSTALL.md](INSTALL.md) · [DINGTALK-MCP.md](DINGTALK-MCP.md) ·
[AUTOMATION.md](AUTOMATION.md) · [FAQ.md](FAQ.md) · [PRIVACY.md](PRIVACY.md) · [setup.md](setup.md)

## 安装阶段

| 现象 | 原因 / 处理 |
| --- | --- |
| `setup.cmd` 一闪而过 | 多半是 Python 没装或没勾 `Add python.exe to PATH`；在文件夹地址栏输入 `cmd`，手动跑 `python scripts\setup.py` 看完整报错 |
| `Python was not found` | 装 Python 3.10+ 并勾选 PATH，装完**重新打开**命令行窗口（见 INSTALL.md 第 1 步） |
| `pip` 超时 / 网络错误 | 首次安装需联网；可换镜像 `python -m pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple` |
| UAC 弹窗点了「否」 | 守护进程没装上；双击 `install-daemon.cmd`，弹窗点「是」 |
| `mklink` 失败 / Skill 目录已存在 | 安装器会自动回退到复制模式；若目标目录非空且不是本仓库，不会覆盖，需手动删除/改名后重跑 |
| `'dws' 不是内部或外部命令` | 钉钉连接器未启用或 WorkBuddy 版本过旧；左下角「+」启用钉钉后重启 WorkBuddy |
| `dws doctor` 显示未登录 | 在连接器里重新登录钉钉账号 |
| 「钉钉日志（连接器）」体检 WARN | 按 [DINGTALK-MCP.md](DINGTALK-MCP.md) 第 1～3 步做一次，再跑 `--check` |
| `template not found` | 模板名不对；`dws report template list` 看真实名字，改 `report.local.json` 的 `templateName` |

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

## 投递层（钉钉连接器 / `dws report`）

| 现象 | 原因 / 处理 |
| --- | --- |
| `report` 不在 `dws --help` 的服务列表 | 连接器版本过旧；更新 WorkBuddy 或 `dws upgrade` |
| `confirmation_required` | 按 `dingtalk-shared` 的确认契约处理，不要静默加 `--yes` 绕过 |
| 提交报字段不存在 / 内容写进别的字段 | 没先 `template get`。用返回的 `field_name` 重新生成 `contents.json`（L-022 / L-026） |
| `contents` JSON 结构错误 | 用 `scripts/build_contents.py` 生成；先 `dws report entry submit ... --dry-run` 预览 |
| `--to-user-ids` 被拒 / 提交后查不到新日志 | 接收人为空或 userId 无效。查 `report.local.json`，用 `dws contact +lookup --name "姓名"` 取有效值（L-025） |
| 同一天出现两份日报 | 提交前没查 `dws report outbox list` 做幂等，见 L-010 / L-019 |
| 提交后不确定成没成功 | `dws report +report-latest` 回读，确认「今日完成工作」与 `draft.md` 逐字一致；这是唯一判据（L-020） |
| 调用失败 / 超时 | `submitted: false`，记录命令与错误原文，最多重试 1 次，不要盲目循环（L-015） |
| 报「权限不足」 | **先确认没走错通道**：本项目用连接器，不需要开放平台应用权限。再看企业是否禁用了该员工写日志、模板是否停用 |
| `dws` 命令漂移 / `unknown command` | 先 `dws schema report --compact` 核对，按 `references/feedback.md` 记一条 learnings |

## 定时任务

| 现象 | 原因 / 处理 |
| --- | --- |
| 17:30 没触发 | 机器休眠 / 关机 / WorkBuddy 未运行；检查 automation 状态是否 `ACTIVE` |
| 触发了但没提交 | 看 `runtime/<日期>/result.json` 的 `notes` 与 `skipped` 字段 |
| 节假日前一天/后一天该不该写 | 由 agent 查 `references/report-rules.md` 的官方表判断；补班日要写、放假日不写 |
| 每次都重复提交 | `result.json` 被删了，或没查已发日志做幂等。保留 `runtime/` 目录 |
| 改了 `SKILL.md` 但没生效 | 定时任务里存的是**指针**，改 `SKILL.md` 与 `references/*.md` 下一次运行即生效；若指针仍指向旧的 `agent/PROMPT.md`，需把 automation prompt 改为指向 `SKILL.md` |

## 日志位置

| 文件 | 内容 |
| --- | --- |
| `daemon.log` | 密钥守护进程运行日志（2MB 轮转） |
| `daemon_status.json` | 守护进程心跳与密钥覆盖 |
| `runtime/<日期>/context.md` | 当天微信原始上下文 |
| `runtime/<日期>/draft.md` | 日报草稿 |
| `runtime/<日期>/template.json` | 本次查到的模板字段定义 |
| `runtime/<日期>/contents.json` | 提交用的 contents JSON |
| `runtime/<日期>/result.json` | 运行结果 / 跳过原因 / 失败信息（含 `tool` / `report_id` / `verified_by_query`） |
| `CHANGELOG.md` | 运行记录与提示词版本 |

> `runtime/` 含真实聊天内容，排查时不要把内容外发。
