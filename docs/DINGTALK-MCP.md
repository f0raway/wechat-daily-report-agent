# 接通钉钉日志（一次授权，约 2 分钟）

> **不需要企业管理员，不需要申请凭证，不需要装 Node.js，不需要改配置文件。**
> WorkBuddy 里自带的「钉钉」连接器，用你自己的钉钉账号登录一次就能提交日志。

---

## 先说清楚：之前文档里那个「需要管理员」的说法是错的

旧版本曾写「钉钉日志 API 需要企业管理员权限，并申请 `qyapi_report_query` / `qyapi_report_manage`」。
那是**另一条通道**的要求，本项目不用它：

| | 本项目用的 | 旧文档误以为是 |
| --- | --- | --- |
| 通道 | **WorkBuddy 钉钉连接器**（官方集成） | 自己去钉钉开放平台建一个企业应用 |
| 身份 | 你本人登录钉钉 | 一个企业内部应用 |
| 凭证 | WorkBuddy 帮你保管，不用你管 | 要自己拿 Client ID / Client Secret / CorpId |
| 权限 | 连接器已经处理好 | 要管理员申请 `qyapi_report_query`（查日志）+ `qyapi_report_manage`（管日志） |
| 额外软件 | 无 | 自建 MCP 通常还要 Node.js / `npx` |

`qyapi_report_query` / `qyapi_report_manage` 是钉钉开放平台给**企业自建应用**分配的权限点 code
（官方文档：<https://open.dingtalk.com/document/app/log-api-use-cases>），
只有「自己写程序直接调开放平台 API」时才需要管理员开通。**普通员工用 WorkBuddy 连接器完全不涉及这些。**

> 如果你在别的项目里看到「必须管理员才能自动写日报」，那多半说的是上面那条自建应用通道。
> 本项目的门槛只有：你的 WorkBuddy 里能启用「钉钉」，且你在钉钉里能正常写日志。

---

## 第 1 步 · 启用钉钉连接器（点两下）

1. 看 WorkBuddy 聊天窗口**左下角**，点「**+**」。
2. 打开「**连接器管理**」（有的版本叫「连接器 / Connectors」）。
3. 找到「**钉钉**」，点「**启用**」。
4. 按提示用**你自己的钉钉账号**扫码或登录授权。
5. 看到状态变成「**已连接 / connected**」就成功了。
6. 如果刚启用，**重启一次 WorkBuddy**（让新能力加载进来）。

**看到什么算成功**：界面里「钉钉」显示已连接；下面第 3 步的三条命令都能正常返回。

> 找不到「钉钉」？先更新 WorkBuddy 到最新版。仍没有就说明你所在环境的连接器列表被管理员限制了，
> 可以提 Issue 反馈；**不需要**为此去申请开放平台应用凭证。

---

## 第 2 步 · 确认钉钉里有「日报」模板

打开钉钉 →「工作台」→「日志」，看有没有一个叫「**日报**」的模板（有的公司叫「工作日报」「日报（2026）」等）。

- 有：记下**准确名字**，第 3 步会用到。
- 没有：请公司管理员在钉钉日志里建一个模板 —— 这是「建模板」，不是「申请 API 权限」，一般公司本来就有。

> 模板里通常有「今日完成工作」「明日计划」「工作心得体会」这类字段。
> 字段名不用你抄，Skill 每次运行会自己查。

---

## 第 3 步 · 三条命令验证（可让 WorkBuddy 帮你跑）

在项目文件夹地址栏输入 `cmd` 回车（会打开命令行并定位到当前目录），依次运行：

```bash
dws doctor --format json
dws profile list --format json
dws report template list --format json
```

| 命令 | 看到什么算成功 |
| --- | --- |
| `dws doctor` | `5 pass · 0 fail`，登录状态「已登录」 |
| `dws profile list` | 有一条 `status: active`、`isOrgCurrent: true`，能看到你的公司和姓名 |
| `dws report template list` | `success: true`，`items` 里有「日报」这个名字和一串 `report_template_id` |

也可以直接对 WorkBuddy 说：

> 帮我跑一下 `dws doctor`、`dws profile list` 和 `dws report template list`，告诉我钉钉日志能不能用

**不需要**去开放平台、不需要拿任何密钥、不需要改 `mcp.json`。

---

## 第 4 步 · 确认日报发给谁（安装器已自动填好）

钉钉日志必须指定接收人，否则「提交成功」但谁都看不到。
`setup.cmd` 会自动从通讯录取一个默认值，写进项目目录里的 **`report.local.json`**：

```json
{
  "templateName": "日报",
  "toUserIds": ["一串数字，接收人的 userId"],
  "toChat": false
}
```

- 默认值是**企业主管理员**的 userId（多数情况下能看到日志）。
- 想发给自己的直属上级：对 WorkBuddy 说
  > 用 `dws contact +lookup --name "上级姓名" --format json` 查一下 userId，帮我写进 `report.local.json` 的 `toUserIds`
- `templateName` 要和第 2 步看到的模板名**一字不差**。

> `report.local.json` 含你公司的 userId，已被 `.gitignore` 忽略，不会上传到 GitHub。
> 模板 ID、字段名不用填 —— Skill 每次运行会动态查，模板改版也不会失效。

一键体检可以随时复核：

```bash
python scripts/setup.py --check
```

第 7 项「钉钉日志（连接器）」显示 `[OK]` 就说明这一层通了。

---

## 验证与验收（首次使用建议全做一遍）

| # | 操作 | 通过标准 |
| --- | --- | --- |
| 1 | `python scripts/setup.py --check` | 「钉钉日志（连接器）」`[OK]` |
| 2 | `dws report template get --name "日报" --format json` | 返回 `report_template_fields`，能看到「今日完成工作」 |
| 3 | `dws report outbox list --format json` | 能返回列表（哪怕是空的，说明查询通了） |
| 4 | 对 WorkBuddy 说「按 SKILL.md 跑一次今天的日报，先别提交，把草稿给我看」 | 生成 `runtime/<日期>/draft.md` |
| 5 | 确认草稿没问题后说「提交」 | `result.json` 里 `submitted: true`、`verified_by_query: true` |

第 4、5 步的**第一次人工审阅很重要**：确认没把私人事项、群名、手机号写进去，再放手让它每天自动跑。

---

## 报错对照表

| 报错 / 现象 | 原因 | 怎么办 |
| --- | --- | --- |
| `'dws' 不是内部或外部命令` | 钉钉连接器没启用，或 WorkBuddy 版本过旧 | 左下角「+」→ 连接器管理启用钉钉，重启 WorkBuddy |
| `dws doctor` 显示未登录 / 钥匙串异常 | 登录态过期 | 在连接器里重新登录钉钉账号 |
| `report` 不在 `dws --help` 的服务列表里 | 连接器版本过旧 | 更新 WorkBuddy；或让 WorkBuddy 执行 `dws upgrade` |
| `template not found` / 模板名对不上 | 模板名写错了 | `dws report template list` 看真实名字，改 `report.local.json` 的 `templateName` |
| 字段不存在 / 内容写进别的字段 | 模板字段和常见名字不同 | Skill 会 `template get` 拿真实字段名；仍报错就让 agent 把实际字段打印出来，按 `references/feedback.md` 记一条经验 |
| `--to-user-ids` 被拒 / 查不到新日志 | 没填接收人，或 userId 无效 | 检查 `report.local.json`；用 `dws contact +lookup --name "姓名"` 查有效 userId |
| `confirmation_required` | 写操作需要确认 | 按提示确认一次，不要盲目加 `--yes` 绕过 |
| 同一天出现两份日报 | 提交前没查「我发出的」 | Skill 会用 `dws report outbox list` 做幂等；检查 `runtime/<日期>/result.json` |
| 提示「权限不足」 | 多半是走了自建应用通道，或企业禁用了你提交日志 | **先确认没去申请 AppKey/Secret**；本项目用连接器，不需要那些。再看企业是否给你开了「写日志」权限 |

更多见 [troubleshooting.md](troubleshooting.md) 与 [FAQ.md](FAQ.md)。

---

## 安全须知

- 连接器凭据由 WorkBuddy 保存在**本机加密凭据后端**，本项目不读取、不打印、不上传。
- 唯一离开电脑的内容是「日报正文」这一段文字，发到你自己的钉钉日志。
- 本项目**不需要**你创建钉钉企业内部应用，也就不需要保管 Client Secret。
- 详见 [PRIVACY.md](PRIVACY.md)。

---

## 附：给开发者的一条说明（普通用户可跳过）

钉钉确实还有一条「企业自建应用 + OpenAPI」通道，需要管理员申请
`qyapi_report_query` / `qyapi_report_manage`、保管 Client ID / Client Secret。
如果你是在别的运行环境（没有 WorkBuddy 钉钉连接器）里想复用本项目的提示词，
那属于自行接入的范畴，可参考 `references/dingtalk-mcp.md` 第一节的通道对比自行适配；
**本项目主流程不依赖它，也不要求普通用户配置它。**
