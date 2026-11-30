# wechat-daily-report-agent

用 AI agent 自动写钉钉工作日报：**CLI 取微信消息 → 提示词归纳 → computer use 填钉钉 → 定时任务 → 持续迭代提示词**。

> 这不是一个「把日报逻辑写死在 Python 里」的自动化脚本。
> 代码只做两件确定性的事：**稳定拿到结构化聊天数据**、**稳定把中文文本送进输入框**。
> 「什么算工作」「什么是私人事项」「今天该不该写」「怎么写得得体」全部交给 agent 的提示词，
> 并且每次运行后把新经验回流到经验库，越用越准。

## 五层架构

| 层 | 内容 | 位置 |
| --- | --- | --- |
| ① 基础 CLI | 取密钥、解密、读消息，输出 JSON / JSONL / Markdown | `wechat_cli.py` + `wechat_decrypt_core/` |
| ② Agent 提示词 | 主提示词、SOP、日报规则、经验库、反馈机制 | **`agent/`（核心资产）** |
| ③ Computer use | 用桌面控制能力操作已登录的钉钉，只填「今日完成工作」 | `docs/computer-use.md` + `tools/clipboard.py` |
| ④ 定时任务 | WorkBuddy automation，工作日 17:30 触发 | `docs/automation.md` |
| ⑤ 迭代闭环 | 运行偏差 / 用户纠正 → 追加 LEARNINGS → 下次运行前先读 | `agent/FEEDBACK.md` |

```mermaid
flowchart LR
    T[定时任务 17:30] --> C[CLI 取数]
    C --> P[Agent 按提示词归纳]
    P --> U[Computer use 填钉钉]
    U --> L[回写经验库]
    L -.下次运行前先读.-> P
```

## 快速开始

### 1. 环境与一次授权

要求 Windows 10/11、微信 4.x 已登录运行、Python 3.10+、钉钉已登录。

```bash
pip install -r requirements.txt
python wechat_cli.py doctor                       # 自检：进程 / 数据目录 / 密钥覆盖 / 解密状态
install-daemon.cmd                               # 双击，一次 UAC；之后密钥与明文库自动保持最新
```

`install-daemon.cmd` 注册的是「登录时启动、最高权限、无窗口」的计划任务，用起来像系统服务但避开了 Session 0 读不到微信内存的坑。详见 `docs/setup.md`。

### 2. 手动跑一次（先验证再上定时）

```bash
python wechat_cli.py fetch --since 2026-11-30 --format md --limit 0
```

拿到结构化聊天记录后，把 `agent/PROMPT.md` 交给 agent 执行一遍。**先人工确认日报内容**，再让它投递。

### 3. 配置定时任务

在 WorkBuddy 里创建 recurring automation：工作日（周一至周五）17:30，`cwds` 指向本仓库目录，
提示词用 `agent/PROMPT.md` 全文。配置说明与可直接复制的 rrule 见 `docs/automation.md`。

### 4. 之后只需要纠错

每次运行产物落在 `runtime/<日期>/`（`context.md` / `draft.md` / `result.json` / `submitted.png`）。
发现写得不对，直接说「XX 不要写」「日期格式应该是…」，agent 会按 `agent/FEEDBACK.md` 把它变成一条永久规则。
**你不需要改代码。**

## CLI 速查

```bash
python wechat_cli.py doctor                                  # 环境自检
python wechat_cli.py fetch --since 2026-11-30 --format md    # 取密钥→解密→读消息（一步）
python wechat_cli.py messages --lookback-hours 24 --format json
python wechat_cli.py messages --session 项目关键词 --format md
python wechat_cli.py sessions --format md                    # 列出全部会话
python wechat_cli.py service status                         # 守护进程健康度
python tools/month_digest.py --month 2026-11 --out runtime/digest   # 批量补写时生成逐日上下文
python tools/clipboard.py set --file runtime/2026-11-30/draft.md     # 中文进剪贴板
python tools/clipboard.py verify --file runtime/2026-11-30/draft.md  # 读回逐字校验
```

约定：stdout 只有数据，stderr 是日志；失败也返回结构化 JSON（`exit 2`）：

```json
{"ok": false, "error": {"code": "not_elevated", "message": "...", "hint": "..."}}
```

`--format` 是全局参数，要写在子命令**前面**；`fetch` 常用 `--since` / `--until` / `--lookback-hours` /
`--session` / `--keyword` / `--limit` / `--no-groups` / `--no-private`。完整参数见 `python wechat_cli.py --help`。

## 目录结构

```
wechat-daily-report-agent/
├── agent/                     ★ 核心资产（提示词，改这里就够了）
│   ├── PROMPT.md              主提示词：定时任务直接执行
│   ├── WORKFLOW.md            分步 SOP
│   ├── REPORT_RULES.md        格式 / 内容取舍 / 私人事项 / 法定节假日表
│   ├── LEARNINGS.md           经验库：运行前必读，运行后回写
│   └── FEEDBACK.md            迭代机制与写入模板
├── docs/
│   ├── setup.md               环境准备与一次授权
│   ├── computer-use.md        钉钉投递操作要点与兜底流程
│   ├── automation.md          工作日 17:30 定时任务配置
│   └── troubleshooting.md     排错
├── wechat_cli.py              ① 唯一 CLI 入口
├── wechat_decrypt_core/       ① 密钥提取 / SQLCipher 解密 / 消息读取
├── tools/
│   ├── clipboard.py           ③ Unicode 剪贴板写入 + 读回校验（薄工具）
│   ├── win_input.py           ③ 主桌面输入兜底（可选）
│   ├── submit_reports.py      ③ 批量补写参考实现（历史实战留存）
│   └── month_digest.py        批量补写时生成逐日上下文
├── examples/                  脱敏样例
├── scripts/check_repo.py      CI 用的资产完整性检查
├── runtime/                   运行产物（gitignore）
├── install-daemon.cmd         一次 UAC 授权
├── CHANGELOG.md               运行记录 + 提示词版本
└── LICENSE
```

## 设计原则

1. **提示词是资产，代码是通道。** 能用一句话规则解决的，不要写 if-else。
2. **规则在运行时生效。** agent 每次先读 LEARNINGS，所以新规则下一次运行立刻生效，不用重新部署。
3. **数据层保持稳定。** `wechat_cli.py` 与解密核心不随日报规则变动。
4. **一切留痕。** 每天的上下文、草稿、结果、截图都落盘，方便复盘和提炼规则。
5. **失败可见。** 不吞错、不盲目重试、不重复提交。

## 隐私与安全

- `wechat_keys.json`、`wechat_decrypted/`、`runtime/` 等同于**全部聊天记录**，已被 `.gitignore` 忽略，绝不提交、不外发。
- 私人事项的**真实项目名与联系人姓名**保存在 `agent/private-topics.local.md`（本地、已 gitignore），不进入公开仓库；仓库里只保留规则形态与占位符。
- 密钥提取只读扫描 `Weixin.exe` 内存，不注入、不修改微信文件、不联网。
- 守护进程只写密钥文件与明文库，不监听端口、不发网络请求。
- 日报文本只投递到钉钉；聊天内容不经过任何第三方服务。
- 仅用于导出**本人账号**的本地数据。`examples/` 均已脱敏。

## 兼容性

| 微信版本 | 密钥提取 |
| --- | --- |
| 4.1.10 – 4.1.15 | `Config.Cipher` 运行时只读扫描（默认） |
| 4.0.x – 4.1.9 | 旧版 `x'<key><salt>'` 内存字面量扫描（自动回退） |

微信仍在使用 WAL 时未 checkpoint 的消息可能读不到；升级/切换账号后密钥会失效，装了守护进程会自动重取。

## License

MIT — 见 [LICENSE](LICENSE)。
