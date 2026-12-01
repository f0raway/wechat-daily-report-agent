# 钉钉日志 MCP 投递

> 投递层的唯一手册。**不使用 computer use、不操作钉钉桌面窗口、不使用剪贴板 / Win32 输入 / 截图**。
> 钉钉日志的创建、查询、校验全部通过 MCP 工具调用完成。
> 对应 `SKILL.md` 第 4 步。

## 一、为什么改成 MCP

旧版（v1.x）用桌面控制操作已登录的钉钉客户端，依赖窗口句柄、绝对坐标、剪贴板中文粘贴、
「发送成功」toast 和截图留证，且 computer use 的隔离桌面无法复用主桌面的单实例钉钉。
钉钉日志有 MCP 之后，这些不确定性全部消失：

| 旧版痛点 | MCP 版本 |
| --- | --- |
| 单实例 / 顶下线确认框 | 无 GUI，直接调 API |
| 绝对坐标、窗口漂移、钉钉改版 | 无坐标，字段按模板名定位 |
| 中文 IME 乱码、剪贴板读回 | 文本直接作为 JSON 参数传递 |
| 「发送成功」toast + 截图判断 | **提交后查询已发日志**，用数据确认 |
| 人工核对「我发出的」避免重复 | **查询已发日志**做程序化幂等检查 |
| 需要桌面未锁屏、钉钉已登录 | 只需要 MCP 连接有效 |

## 二、运行时发现优先（不要写死工具名）

钉钉日志 MCP 有多个实现，工具名和参数各不相同。**每次运行先发现当前会话里实际可用的工具**，
再按下面的适配表对应到三个抽象能力，不要凭记忆假设某个工具一定存在：

| 抽象能力 | 用途 | 必需 |
| --- | --- | --- |
| `template` 查询模板 / 模板详情 | 拿到「今日完成工作」等字段的准确字段名 | 是 |
| `outbox` 查询我发出的日志 | 提交前幂等检查、提交后回读校验 | 是 |
| `create` 创建并提交日志 | 投递日报正文 | 是 |
| `save_draft` 保存草稿 | 可选，人工审阅模式下先存草稿 | 否 |

发现方式：列出当前会话可用的 MCP 工具（或用工具发现能力按 `dingtalk` / `report` / `日志` 检索），
从名称与描述中识别上述能力；工具的真实签名以其 schema 为准。

### 已知实现的适配表

> 下表来自各实现公开的工具说明，仅作**识别与映射参考**；实际调用一律以运行时工具 schema 为准。

**A. `dingtalk-log-mcp`（npm，社区实现）**

| 工具 | 对应能力 | 关键参数 |
| --- | --- | --- |
| `mcp_dingtalk-log_getTemplateList` | template | `userid`（可选）、`offset`、`size` |
| `mcp_dingtalk-log_getTemplateDetails` | template | `userid`、`template_name` |
| `mcp_dingtalk-log_getReportList` | outbox | `start_time` / `end_time`（ISO-8601）、`template_name`、`userid`、`cursor`、`size` |
| `mcp_dingtalk-log_createReport` | create | `userid`、`template_name`、`contents`（`{字段名: 内容}`）、`to_userids`、`to_cids`、`to_chat`、`dd_from` |
| `mcp_dingtalk-log_saveReportContent` | save_draft | `userid`、`template_name`、`contents` |

`createReport` 的 `contents` 形如：

```json
{
  "userid": "<本人 userId>",
  "template_name": "日报",
  "contents": {
    "今日完成工作": "2026年11月30\n1、A 项目：完成漏洞扫描，交付物已交付代理商\n2、与代理商确认测试范围与验收口径"
  }
}
```

**B. `dws-cli-mcp`（钉钉工作区 CLI 的 MCP 封装）**

| 工具 | 对应能力 | 关键参数 |
| --- | --- | --- |
| `dingtalk_report_create` | create | `template_name`、`contents`（JSON 字符串，与模板字段对应） |
| 模板列表 / 模板详情 / 已发日志列表类工具 | template / outbox | 以运行时 schema 为准 |

**C. 钉钉官方 `dws`（dingtalk-workspace-cli）经 `mcp__im__run` 暴露**

统一入口 `mcp__im__run`，参数 `{provider, args}`，`provider` 取 `dingtalk`：

```json
{"provider": "dingtalk", "args": ["report", "+create", "--template", "日报", "--content", "...", "--yes"]}
```

相关的 `report` 子命令还有 `+outbox-list`（列出我发出的日报）、`+inbox-list`、`+entry-get`、
`+template-list`、`+template-get`；写操作需要显式意图，必要时加 `--yes`，可先用 `--dry-run` 预览。

> 若运行时出现的是另一套实现，按「三个抽象能力」自行映射，并把新工具名补进本表（这属于流程知识，
> 按 `references/feedback.md` 追加一条 learnings 并在 `CHANGELOG.md` 记一行）。

## 三、提交流程（第 4 步详解）

1. **发现工具**：列出可用的钉钉日志 MCP 工具，映射出 `template` / `outbox` / `create`。
2. **取字段名**：调用 `template` 能力查「日报」模板详情，确认「今日完成工作」的**准确字段名**
   （不同企业模板可能叫「今日完成工作」「本日工作」「工作内容」等）。同时确认模板名。
3. **二次幂等**：调用 `outbox` 能力，查询 `<TODAY> 00:00:00` 至 `23:59:59`（带 +08:00 时区）我发出的日志。
   当天已有真实日报 → 跳过提交，`result.json` 记 `skipped: "already_exists"`，结束。
4. **构造内容**：把 `runtime/<TODAY>/draft.md` 全文（含首行日期行与 `1、` 编号）作为「今日完成工作」字段值。
   「明日计划」「工作心得体会」**不传或传空字符串**，不要填 `-` 或占位内容。
   `userid` / 接收人按模板与企业配置填写；不确定接收人时不要乱填，沿用企业默认配置。
5. **创建日志**：调用 `create` 能力，一次调用提交一份。记录返回中的日志 ID / 创建时间到 `result.json`。
6. **回读校验**：再次调用 `outbox` 能力查询当天已发日志，确认新日志存在且「今日完成工作」内容与
   `draft.md` 逐字一致。**这一步取代旧版的 toast + 截图**，是成功的唯一判据。
7. **失败处理**：`submitted: false`，写明失败环节、工具名、错误原文；最多重试 1 次；
   不要盲目循环，避免重复提交。

## 四、连接与配置（当前状态的如实说明）

> 2026-12-01 检查：本机 `~/.workbuddy/mcp.json` 不存在，已绑定连接器只有 GitHub 与腾讯文档，
> 会话可用工具中没有钉钉日志 MCP。也就是说**投递能力尚未接通**，Skill 会在第 0 步记录失败并结束，
> 不会回退到桌面控制。需要按下面任一方式接通一次。

**方式 A · 连接器**：聊天窗口左下角「+」→ 连接器管理 → 启用钉钉相关连接器并登录授权。
若列表中暂无钉钉日志连接器，改用方式 B。

**方式 B · 自定义 MCP**：按所选实现的官方文档，在 `~/.workbuddy/mcp.json` 的 `mcpServers` 中新增一项，
再到连接器管理页右上角「自定义连接器」入口点击「信任」启用。以 `dingtalk-log-mcp` 为例的结构
（**参数请以其官方 README 为准，不要照抄**）：

```json
{
  "mcpServers": {
    "dingtalk-log": {
      "command": "npx",
      "args": ["-y", "dingtalk-log-mcp"],
      "env": {
        "DINGTALK_APP_KEY": "<企业内部应用 AppKey>",
        "DINGTALK_APP_SECRET": "<AppSecret>",
        "DINGTALK_CORP_ID": "<CorpId>"
      }
    }
  }
}
```

该实现要求钉钉企业内部应用具备 `qyapi_report_query`（查询日志）与 `qyapi_report_manage`（管理日志）权限。
若使用钉钉官方 `dws`，按其工作区 CLI 的 MCP 配置说明接入。

接通后验证：能列出工具、能查到「日报」模板详情、能查到已发日志列表，即可认为投递层就绪。

## 五、结果字段

`runtime/<TODAY>/result.json` 中与投递相关的字段：

| 字段 | 说明 |
| --- | --- |
| `delivery` | 固定 `dingtalk-mcp` |
| `mcp_tool` | 实际调用的创建日志工具名（便于换实现后复盘） |
| `template` | 模板名与「今日完成工作」的实际字段名 |
| `report_id` | 创建成功后返回的日志 ID（若工具返回） |
| `verified_by_query` | 是否通过回读已发日志确认成功 |
| `notes` | 失败环节 / 错误原文 / 跳过原因 |

> 旧版的 `toast_confirmed`、`screenshot`、`fallback` 字段已废弃，不再写入。

## 六、安全

- 只提交日报正文，不提交聊天原文、联系人、群名、密钥。
- 不修改 `wechat_cli.py` 与 `wechat_decrypt_core/`。
- 不回退到 computer use；MCP 不可用时如实记录失败，由人决定何时接通。
