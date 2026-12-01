# 每天 17:30，日报自己写好

> **一个帮打工人摆脱「每天憋日报」的 WorkBuddy Skill。**
> 它读你电脑版微信当天的聊天，归纳成工作日报，通过钉钉日志接口自动提交；
> 你只需偶尔纠正一句，它就会把这条纠正变成永久规则，越用越准。

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org/downloads/)
[![Platform: Windows](https://img.shields.io/badge/Platform-Windows%2010%2F11-0078D6.svg)](docs/INSTALL.md)
[![WorkBuddy Skill](https://img.shields.io/badge/WorkBuddy-Skill-purple.svg)](SKILL.md)

**仓库**：<https://github.com/f0raway/wechat-daily-report-agent> · **协议**：MIT · **语言**：中文

---

## 它能帮你省掉什么

每天下班前，你大概率要做这几件事：翻聊天记录回忆今天干了啥 → 挑出能写的 →
组织措辞 → 打开钉钉 → 填表单 → 提交。这个项目把整条链路自动化了：

| 之前 | 之后 |
| --- | --- |
| 翻微信回忆一天做了什么 | 17:30 自动读取当天聊天并归纳 |
| 纠结哪些算工作、哪些不能写 | 规则里剔除闲聊与私人事项，你纠正一次就永久生效 |
| 手敲钉钉表单、怕漏填 | 自动提交到「今日完成工作」，其余字段留空 |
| 节假日忘记/误发 | 自动判断法定工作日，放假日跳过、补班日照写 |

**长什么样**（脱敏示例）：

```
2026年12月1
1、完成 A 项目漏洞扫描复测，输出报告并同步代理商
2、与 B 客户确认下周验收范围与交付清单
3、整理 C 系统巡检结果，跟进两条待整改项闭环
```

只填「今日完成工作」；「明日计划」「工作心得体会」保持空白。

---

## 三步上手

> 全程约 15 分钟，其中一次性配置约 10 分钟。
> **零基础逐步图文指南 → [docs/INSTALL.md](docs/INSTALL.md)**

**① 下载并双击**

从 [GitHub 下载 ZIP](https://github.com/f0raway/wechat-daily-report-agent/archive/refs/heads/master.zip)
解压到固定目录，双击 **`setup.cmd`**。
它会自动装好 Python 环境、依赖、把 Skill 装进 WorkBuddy、注册后台密钥守护进程、
跑全面体检，并生成一份按你电脑路径写好的 **`NEXT_STEPS.md`**。
中途会弹**一次**管理员授权，点「是」即可（之后永久免授权）。

**② 接通钉钉日志（唯一需要申请凭证的一步）**

照 **[docs/DINGTALK-MCP.md](docs/DINGTALK-MCP.md)** 逐点击操作：
拿到 3 个凭证 → 运行 `python scripts/configure_dingtalk.py` 让向导自动写配置 →
在 WorkBuddy 连接器管理点「信任」。
> ⚠️ 钉钉日志接口需要**企业管理员权限**。不是管理员？文档里有一段可直接转发给管理员的话。

**③ 复制一句话，让 WorkBuddy 建好定时任务**

打开自动生成的 `AUTOMATION_PROMPT.local.md`，整段复制发给 WorkBuddy，
它会创建「工作日 17:30」的定时任务并告诉你下次运行时间。

然后**先人工跑一次、审阅草稿**，确认没问题就可以放手了。

---

## 哪些自动、哪些要你动手

项目按「能自动化就自动化，必须手工的写清楚每一步」设计：

| 环节 | 谁做 | 说明 |
| --- | --- | --- |
| Python / Node.js 检测、独立环境、依赖安装 | ✅ 自动 | `setup.cmd` |
| 安装 Skill 到 WorkBuddy、生成本地私有清单 | ✅ 自动 | 目录联接，改一处两边同步 |
| 注册密钥守护进程 | ✅ 自动 | 一次 UAC，之后微信升级也不用管 |
| 全面体检 + 生成专属待办清单 | ✅ 自动 | `python scripts/setup.py --check` |
| 生成钉钉 MCP 配置（合并、备份、不覆盖其它服务） | ✅ 自动 | `scripts/configure_dingtalk.py` |
| 生成带实际路径的定时任务话术 | ✅ 自动 | `AUTOMATION_PROMPT.local.md` |
| 安装 Python / Node.js | 📖 详细步骤 | [INSTALL.md 第 1、2 步](docs/INSTALL.md) |
| 申请钉钉企业内部应用凭证 | 📖 逐点击 | [DINGTALK-MCP.md](docs/DINGTALK-MCP.md) |
| 信任连接器、创建定时任务、首次审阅 | 📖 复制/点两下 | [AUTOMATION.md](docs/AUTOMATION.md) |

---

## 谁适合用 · 谁先别装

| ✅ 适合 | ❌ 暂时不适合 |
| --- | --- |
| Windows 10/11 + 电脑版微信 4.x | macOS / Linux |
| 公司用钉钉「日志」，且有日报模板 | 公司不用钉钉日志 |
| 已安装并登录 WorkBuddy | 不想在办公电脑读取本地聊天数据 |
| 能拿到钉钉企业管理员配合（一次性） | 所在公司明令禁止自建钉钉应用 / 读取 IM 数据 |

> 请先阅读 **[docs/PRIVACY.md](docs/PRIVACY.md)**：本工具会读取你本机的微信聊天记录，
> 仅限本人账号、本人电脑，且需符合单位 IT 与信息安全规定。

---

## 文档导航

| 我想… | 看这份 |
| --- | --- |
| 从零开始安装（没用过命令行也行） | **[docs/INSTALL.md](docs/INSTALL.md)** |
| 申请钉钉凭证、配置 MCP | **[docs/DINGTALK-MCP.md](docs/DINGTALK-MCP.md)** |
| 配置 / 改时间 / 停用定时任务 | **[docs/AUTOMATION.md](docs/AUTOMATION.md)** |
| 查常见问题 | **[docs/FAQ.md](docs/FAQ.md)** |
| 了解隐私、合规、免责、如何彻底删除数据 | **[docs/PRIVACY.md](docs/PRIVACY.md)** |
| 报错了逐条对照 | [docs/troubleshooting.md](docs/troubleshooting.md) |
| 手动部署 / 环境变量等细节 | [docs/setup.md](docs/setup.md) |
| 复制定时任务话术（通用模板） | [AUTOMATION_PROMPT.md](AUTOMATION_PROMPT.md) |
| 看日报格式样例 / 脱敏上下文 | [examples/](examples/) |

---

## 它是怎么工作的

```
定时任务 17:30
   ↓  ① 专属 CLI：wechat_cli.py fetch（取密钥 → 解密 → 结构化消息）
   ↓  ② Skill 提示词：按规则归纳「今日完成工作」
   ↓  ③ 钉钉日志 MCP：查模板字段 → 幂等检查 → 创建 → 回读校验
   ↓  ④ 结果落盘 runtime/<日期>/result.json
   ↓  ⑤ 新经验 / 你的纠正 → 回写 references/learnings.md
       └──────── 下次运行前先读，越用越准 ────────┘
```

三条设计原则：

1. **提示词是资产，代码是通道。** 「什么算工作」「哪些是私人事项」「今天该不该写」
   都在 `SKILL.md` + `references/` 里由 agent 判断，不写死成 Python 的 if-else。
2. **投递走 MCP，不碰桌面。** 不操作钉钉窗口、不用剪贴板/截图；
   幂等与成功校验都靠「查询已发日志」的数据，而不是 toast 提示。
3. **改规则不用改定时任务。** 定时任务只存一句「读 `SKILL.md`」的指针，
   你改任意 Markdown，下一次 17:30 立即生效。

<details>
<summary><strong>想了解技术细节（微信解密、守护进程、MCP 适配表）</strong></summary>

- 数据层：`wechat_cli.py` + `wechat_decrypt_core/`，支持微信 4.1.10–4.1.15 的
  `Config.Cipher` 内存密钥扫描，以及 4.0.x–4.1.9 旧版字面量扫描回退。
- 后台化：用「登录时启动 + 最高权限 + 无窗口」的 Windows 计划任务维持密钥，
  而不是 Session 0 系统服务（跨会话读微信进程会更麻烦）。
- 投递层：`references/dingtalk-mcp.md` 运行时发现工具，按
  「查模板 / 查我发出的日志 / 创建日志」三个能力适配不同实现。
- 输出契约：stdout 只有数据，stderr 是日志；失败返回结构化 JSON（exit 2）。
  详见 `references/wechat-cli.md`。
- 兼容性表、环境变量、CLI 速查见 `docs/setup.md` 与 `references/wechat-cli.md`。

</details>

---

## 目录结构

```
wechat-daily-report-agent/        ← 仓库根 = WorkBuddy Skill 目录
├── SKILL.md                      ★ Skill 入口（frontmatter + 第 0～6 步作业指导书）
├── setup.cmd                     ★ 双击它：一键安装
├── install-daemon.cmd            守护进程手动兜底（一次 UAC）
├── AUTOMATION_PROMPT.md          定时任务话术模板
├── references/                   ★ 提示词资产（改这里就能调行为）
│   ├── report-rules.md           格式 / 内容取舍 / 法定节假日表
│   ├── learnings.md              经验库：运行前必读，运行后回写
│   ├── feedback.md               迭代机制与写入模板
│   ├── dingtalk-mcp.md           MCP 工具发现 / 适配表 / 幂等与回读校验
│   ├── wechat-cli.md             专属 CLI 输出契约与错误码
│   └── automation.md             定时任务技术说明
├── scripts/
│   ├── setup.py                  ★ 一键安装 / 体检核心
│   ├── configure_dingtalk.py     ★ 钉钉 MCP 配置向导
│   ├── month_digest.py           批量补写时生成逐日上下文
│   └── check_repo.py             CI 资产完整性校验
├── config/
│   └── mcp.dingtalk.example.json  MCP 配置模板（占位符，勿直接用）
├── docs/                         ★ 面向普通用户的详细指南
│   ├── INSTALL.md / DINGTALK-MCP.md / AUTOMATION.md
│   ├── PRIVACY.md / FAQ.md / setup.md / troubleshooting.md
├── examples/                     脱敏样例
├── wechat_cli.py                 ① 专属 CLI（不随日报规则变动）
├── wechat_decrypt_core/          ① 密钥提取 / SQLCipher 解密 / 消息读取
├── private-topics.local.example.md  私人事项清单模板
├── CHANGELOG.md / LICENSE / CONTRIBUTING.md
└── .github/                      CI 与 Issue 模板
```

`wechat_keys.json`、`wechat_decrypted/`、`runtime/`、`*.local.md` 含真实聊天数据，
已被 `.gitignore` 排除，**绝不入库、不外发**。

---

## 日常使用

- 发现日报写得不对：直接说「XX 是私人项目不要写」「这条措辞改成…」，
  agent 会按 `references/feedback.md` 变成一条永久规则，下次自动生效。
- 一键体检：`python scripts/setup.py --check`（只读，不改文件）。
- 看今天跑没跑成功：`runtime/<日期>/result.json`。
- 临时停用 / 改时间：对 WorkBuddy 说一声即可，见 [AUTOMATION.md](docs/AUTOMATION.md)。

---

## 隐私与安全

- 全部聊天数据只留在**你本机**；离开电脑的只有「日报正文」这一小段文本，发到你自己的钉钉日志。
- 密钥提取是只读内存扫描，不注入、不改微信文件、不联网；守护进程不监听端口、不发网络请求。
- 公开仓库不含任何真实项目名、客户名、联系人姓名或群名，只有规则形态与脱敏样例。

**使用前请务必阅读 [docs/PRIVACY.md](docs/PRIVACY.md)**：含数据流向、公司合规提醒、
免责声明与彻底清除数据的步骤。排查问题时只贴 `error.code` / `error.hint`，
不要贴聊天记录、密钥或 Client Secret。

---

## 参与贡献

欢迎提 Issue / PR，尤其是：新的钉钉日志 MCP 实现适配、更好的日报规则、
文档里没写清楚的坑。请先读 [CONTRIBUTING.md](CONTRIBUTING.md)。
安装类问题请用 [安装求助模板](.github/ISSUE_TEMPLATE/install-help.yml) 并**脱敏**。

## License

MIT — 见 [LICENSE](LICENSE)。本项目「按原样」提供，详见 [PRIVACY.md](docs/PRIVACY.md) 免责声明。
