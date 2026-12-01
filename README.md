# wechat-daily-report · WorkBuddy Skill

从微信聊天生成钉钉工作日报的 **WorkBuddy Skill**：**专属 CLI 取微信消息 → Skill 提示词归纳日报 → 钉钉日志 MCP 提交 → 定时任务 → 持续迭代提示词**。

> 这不是一个把日报逻辑写死在 Python 里的自动化脚本，也不是一套 GUI 自动化。
> 仓库根本身就是 Skill 目录（`SKILL.md` + `references/` + `scripts/`）。
> 代码只做一件确定性的事：**稳定拿到结构化聊天数据**；
> 「什么算工作」「什么是私人事项」「今天该不该写」「怎么写得得体」全部交给 Skill 的规则，
> 投递交给**钉钉日志 MCP**，并且每次运行后把新经验回流到经验库，越用越准。

## 五层架构

| 层 | 内容 | 位置 |
| --- | --- | --- |
| ① 专属 CLI 工具 | 取密钥、解密、读消息，输出 JSON / Markdown | `wechat_cli.py` + `wechat_decrypt_core/` |
| ② Skill 提示词 | 主作业指导书、日报规则、经验库、反馈机制 | **`SKILL.md` + `references/`（核心资产）** |
| ③ 钉钉日志 MCP | 查模板、查已发日志（幂等/校验）、创建日志；**不用 computer use** | `references/dingtalk-mcp.md` |
| ④ 定时任务 | WorkBuddy automation，工作日 17:30 触发 | `references/automation.md` |
| ⑤ 迭代闭环 | 运行偏差 / 用户纠正 → 追加 learnings → 下次运行前先读 | `references/feedback.md` |

```mermaid
flowchart LR
    T[定时任务 17:30] --> C[专属 CLI 取数]
    C --> S[Skill 按提示词归纳]
    S --> M[钉钉日志 MCP 提交]
    M --> Q[查询已发日志回读校验]
    Q --> L[回写经验库]
    L -.下次运行前先读.-> S
```

## 快速开始

### 1. 作为 Skill 安装

把本仓库放到 WorkBuddy 的 skills 目录（用户级，跨项目可用）：

```bash
# 例如在 WorkBuddy 的 skills 目录下 clone
git clone <仓库URL> ~/.workbuddy/skills/wechat-daily-report
```

也可以直接在本仓库目录里让 agent 读取 `SKILL.md`；定时任务的 `cwds` 指向这个目录即可。
`SKILL.md` 的 frontmatter 含 `agent_created: true`，可被 Skill 管理识别。

### 2. 数据层环境与一次授权

要求 Windows 10/11、微信 4.x 已登录运行、Python 3.10+。

```bash
pip install -r requirements.txt
python wechat_cli.py doctor                       # 自检：进程 / 数据目录 / 密钥覆盖 / 解密状态
install-daemon.cmd                               # 双击，一次 UAC；之后密钥与明文库自动保持最新
```

`install-daemon.cmd` 注册的是「登录时启动、最高权限、无窗口」的计划任务，用起来像系统服务但避开了 Session 0 读不到微信内存的坑。详见 `docs/setup.md`。

### 3. 接通钉钉日志 MCP（**必做**）

投递**只走钉钉日志 MCP**：不使用 computer use、不操作钉钉客户端窗口、不用剪贴板或截图。

- 聊天窗口左下角「+」→ 连接器管理 → 启用钉钉相关连接器；或
- 按所选实现的官方文档在 `~/.workbuddy/mcp.json` 的 `mcpServers` 中新增一项，再到连接器管理页「信任」启用。

已知实现（工具名不同，Skill 在运行时发现并适配）：`dingtalk-log-mcp`、`dws-cli-mcp`、钉钉官方 `dws` 经 `mcp__im__run`。
完整适配表、模板字段查询、幂等与回读校验流程见 `references/dingtalk-mcp.md`。

> 2026-12-01 检查：本机尚未配置任何钉钉日志 MCP（无 `~/.workbuddy/mcp.json`、无钉钉连接器）。
> 未接通时 Skill 会记录失败原因并结束，**不会回退到桌面控制**。

验证数据层：

```bash
python wechat_cli.py fetch --since 2026-11-30 --format md --limit 0
```

### 4. 手动跑一次（先审阅再上定时）

把 `SKILL.md` 交给 agent 执行一遍，先人工确认 `runtime/<日期>/draft.md` 的内容，再让它投递。

### 5. 配置定时任务

在 WorkBuddy 里创建 recurring automation：工作日（周一至周五）17:30，`cwds` 指向本仓库目录，
提示词用指向 `SKILL.md` 的**短指针**（不要复制规则全文）。配置说明与可直接复制的 rrule 见 `references/automation.md`。

### 6. 之后只需要纠错

每次运行产物落在 `runtime/<日期>/`（`context.md` / `draft.md` / `result.json`）。
发现写得不对，直接说「XX 不要写」「日期格式应该是…」，agent 会按 `references/feedback.md` 把它变成一条永久规则。
**你不需要改代码，也不需要改定时任务。**

## CLI 速查

```bash
python wechat_cli.py doctor                                  # 环境自检
python wechat_cli.py fetch --since 2026-11-30 --format md    # 取密钥→解密→读消息（一步）
python wechat_cli.py messages --lookback-hours 24 --format json
python wechat_cli.py messages --session 项目关键词 --format md
python wechat_cli.py sessions --format md                    # 列出全部会话
python wechat_cli.py service status                         # 守护进程健康度
python scripts/month_digest.py --month 2026-11 --out runtime/digest   # 批量补写时生成逐日上下文
python scripts/check_repo.py                               # Skill 资产完整性自检
```

约定：stdout 只有数据，stderr 是日志；失败也返回结构化 JSON（`exit 2`）：

```json
{"ok": false, "error": {"code": "not_elevated", "message": "...", "hint": "..."}}
```

完整参数与输出契约见 `references/wechat-cli.md`。

## 目录结构

```
wechat-daily-report/                ← 仓库根 = Skill 目录
├── SKILL.md                        ★ Skill 入口（frontmatter + 第 0～6 步作业指导书）
├── references/                     ★ 提示词资产（改这里就够了）
│   ├── report-rules.md             格式 / 内容取舍 / 私人事项规则形态 / 法定节假日表
│   ├── learnings.md                经验库：运行前必读，运行后回写
│   ├── feedback.md                 迭代机制与写入模板
│   ├── dingtalk-mcp.md             ★ 钉钉日志 MCP：工具发现 / 适配表 / 幂等与回读校验
│   ├── wechat-cli.md               专属 CLI 的输出契约与错误码
│   └── automation.md               工作日 17:30 定时任务配置
├── scripts/
│   ├── month_digest.py             批量补写时生成逐日上下文
│   └── check_repo.py               CI 用的 Skill 资产完整性检查
├── wechat_cli.py                   ① 专属 CLI 入口（不随日报规则变动）
├── wechat_decrypt_core/            ① 密钥提取 / SQLCipher 解密 / 消息读取
├── docs/
│   ├── setup.md                    环境准备与一次授权
│   └── troubleshooting.md          排错
├── examples/                       脱敏样例
├── private-topics.local.example.md 本地私有清单模板
├── private-topics.local.md         本地真实清单（已 gitignore，不入库）
├── install-daemon.cmd              一次 UAC 授权
├── runtime/                        运行产物（gitignore）
├── CHANGELOG.md                    运行记录 + Skill 版本
└── LICENSE
```

## 设计原则

1. **提示词是资产，代码是通道。** 能用一句话规则解决的，不要写 if-else。
2. **Skill 是形态。** 仓库根即 Skill 目录，可被 WorkBuddy 直接加载；定时任务只存一个指向 `SKILL.md` 的指针。
3. **投递走 MCP。** 不用桌面控制，幂等与成功校验都靠查询已发日志的数据，而不是 toast 与截图。
4. **规则在运行时生效。** agent 每次先读 learnings，所以新规则下一次运行立刻生效，不用重新部署。
5. **数据层保持稳定。** `wechat_cli.py` 与解密核心不随日报规则变动。
6. **一切留痕、失败可见。** 每天的上下文、草稿、结果都落盘；不吞错、不盲目重试、不重复提交。

## 隐私与安全

- `wechat_keys.json`、`wechat_decrypted/`、`runtime/` 等同于**全部聊天记录**，已被 `.gitignore` 忽略，绝不提交、不外发。
- 私人事项的**真实项目名与联系人姓名**保存在 `private-topics.local.md`（本地、已 gitignore），不进入公开仓库；仓库里只保留规则形态与占位符。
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
