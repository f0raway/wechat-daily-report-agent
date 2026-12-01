---
name: wechat-daily-report
description: 从本机微信 4.x 聊天记录生成钉钉工作日报，并通过钉钉日志 MCP 提交。适用于工作日 17:30 的定时任务、用户要求「写今天的日报」「补写某月日报」，以及根据用户的纠正持续优化日报措辞与工作流程的场景。
agent_created: true
---

> 版本：v2.0 · 2026-12-01

# 微信工作日报 Skill

## 目的

把这个仓库当作一个 WorkBuddy Skill 使用：完成「读取微信消息 → 归纳成工作日报 → 提交到钉钉日志」的闭环，并让每次运行的偏差回流成规则，使下一轮更准。

代码只保留两件确定性的事：**专属 CLI 稳定输出结构化聊天数据**、**钉钉日志 MCP 稳定提交文本**。所有语义判断（今天是否该写、什么算工作、什么属于私人事项、怎么写得得体）由本文件与 `references/` 中的规则在运行时代理完成，不写死在 Python 里。

## 何时使用

- 工作日定时触发（WorkBuddy automation，默认 17:30）。
- 用户说「写今天的日报」「帮我补写 11 月日报」「这条不要写」「措辞改成…」。
- 需要审阅、纠正或迭代日报规则时。

## 前置条件（每次运行先确认）

1. **专属 CLI 工具**：仓库根下的 `wechat_cli.py` + `wechat_decrypt_core/`。用法与输出契约见 `references/wechat-cli.md`。已装密钥守护进程时无需管理员权限。
2. **钉钉日志 MCP**：必须有一个可用的钉钉日志 MCP 工具（创建日志 / 查询已发日志 / 查询模板）。发现与适配方法见 `references/dingtalk-mcp.md`。**不使用 computer use、不操作钉钉桌面窗口、不使用剪贴板或 Win32 输入**——投递一律走 MCP。
3. 若找不到任何钉钉日志 MCP 工具：在 `runtime/<TODAY>/result.json` 写明失败原因，按 `references/dingtalk-mcp.md` 的「连接与配置」提示用户，然后结束；**不要回退到桌面控制**。

## 工作流

`<TODAY>` 一律替换为运行当天日期 `YYYY-MM-DD`（以系统当前时间为准）。所有相对路径以本 SKILL.md 所在目录为根。

### 第 0 步 · 运行前必读

1. 读 `references/learnings.md` —— 历次运行沉淀的规则，**优先级高于本文件**；冲突时以 learnings 为准。
2. 读 `references/report-rules.md`（格式 / 内容取舍 / 法定工作日表）。
3. 读本地私有清单 `private-topics.local.md`（真实私人事项关键词，已 gitignore、不入库）。文件不存在时按 learnings 的规则形态判断，并在 `result.json` 的 `notes` 里提示。
4. 判断今天是否为**法定工作日**：默认周一至周五，扣除法定节假日、加上调休补班日（参考 `references/report-rules.md` 的官方放假表；表未覆盖的年份联网核对国务院办公厅通知）。非工作日：不取数、不提交，写 `runtime/<TODAY>/result.json` 记录 `{"skipped": true, "reason": "非法定工作日"}` 后结束。
5. 幂等检查：`runtime/<TODAY>/result.json` 已存在且 `submitted: true` 时直接结束，不重复提交。

### 第 1 步 · 取数（只用专属 CLI）

```bash
mkdir -p runtime/<TODAY>
python wechat_cli.py fetch --since <TODAY> --format md --limit 0 > runtime/<TODAY>/context.md
```

需要更宽上下文时加 `--lookback-hours 36`；需要结构化数据（含 `is_self`）时用 `--format json`。返回 `{"ok": false, ...}` 时按 `error.code` / `error.hint` 处理，把错误原文写进 `result.json` 后结束。stdout 只有数据、stderr 是日志。

### 第 2 步 · 归纳（本 Skill 的主责）

完整阅读 `runtime/<TODAY>/context.md`，按 `references/report-rules.md` 与 `references/learnings.md` 生成 `runtime/<TODAY>/draft.md`：

- 只写「今日完成工作」一个字段的内容；首行日期行形如 `2026年11月30`（**不带「日」**），之后每条一行、编号 `1、`。
- 只写本人实际完成 / 推进 / 协调 / 确认的工作事项，结果导向、每条一句话，通常 3–6 条（1–8 条）。以 CLI 输出里的 `is_self: true` / 「我：」为事实依据。
- 剔除闲聊寒暄、表情、纯确认短语、技术水群，以及 learnings 与 `private-topics.local.md` 列出的所有私人事项。
- 不臆造记录里没有的事；不出现联系人 ID、群名、手机号、精确金额。
- 当天消息稀疏时用保守表述兜底，不留空、不写「无」。

### 第 3 步 · 自检

逐字检查 `draft.md`：日期行格式、编号、脱敏、条数 1–8、无占位符与乱码。发现问题先改草稿再投递。

### 第 4 步 · 投递（钉钉日志 MCP）

严格按 `references/dingtalk-mcp.md` 执行，要点：

1. **发现工具**：列出当前可用的钉钉日志 MCP 工具，按适配表对应到「查询模板」「查询我发出的日志」「创建/提交日志」三个能力。找不到时按「连接与配置」处理并结束。
2. **确认字段**：调用查询模板能力，取到「今日完成工作」等字段的**准确字段名**；不要凭记忆猜字段。
3. **二次幂等**：调用「查询我发出的日志」核对当天是否已有日报，已存在则跳过并在 `result.json` 记录，避免同一天两份。
4. **提交**：把 `draft.md` 全文作为「今日完成工作」字段的值创建日志；「明日计划」「工作心得体会」保持空白（不传或传空字符串）。只提交当天一份，不自行批量补写历史日期。
5. **回读校验**：提交后再次查询已发日志，确认当天这条存在且内容与 `draft.md` 一致（这是 MCP 版本的「发送成功」确认，取代旧版的 toast 截图）。
6. 失败时 `submitted: false`，写明失败环节与错误原文，**最多重试 1 次**，不盲目循环。

### 第 5 步 · 记录结果

写 `runtime/<TODAY>/result.json`：

```json
{
  "date": "<TODAY>",
  "workday": true,
  "submitted": true,
  "chars": 128,
  "delivery": "dingtalk-mcp",
  "mcp_tool": "<实际调用的创建日志工具名>",
  "template": "<模板名>",
  "verified_by_query": true,
  "notes": ""
}
```

### 第 6 步 · 回写经验库（持续优化）

按 `references/feedback.md` 的模板执行：

- 出现新的边界情况、失败原因、用户纠正或更有效的措辞 / 步骤时，追加一条到 `references/learnings.md`。
- 涉及流程步骤变化时，同步更新本 `SKILL.md` 与 `references/automation.md`，在 `CHANGELOG.md` 记一行并把版本号 +1。
- 一切正常时不要凑数写 learning，只在 `CHANGELOG.md` 追加一行运行记录。
- 用户事后说「XX 不要写」「XX 应该是这样」属于最高优先级反馈：收到即转成一条 learnings 规则并注明来源日期，必要时同步 `references/report-rules.md` 与本地私有清单，并重新生成受影响的日报草稿。

## 人工批量补写模式

补写历史日期只在人**显式指定日期范围**时启用，且必须先生成汇总审阅文档、得到确认后才提交。逐日上下文可用 `python scripts/month_digest.py --month YYYY-MM --out runtime/digest` 生成。提交时每份日报单独创建一次日志，靠首行日期行区分；提交前用「查询我发出的日志」跳过已存在真实日报的日期。

## 约束

- 不修改 `wechat_cli.py` 与 `wechat_decrypt_core/`（稳定的数据层）。
- 不使用 computer use / 桌面窗口 / 剪贴板 / 截图来投递钉钉。
- 不把密钥、明文库、`runtime/` 下的聊天内容、`private-topics.local.md` 提交到 git。
- 不联网发送聊天内容；日报文本只投递到钉钉。
- 一次运行只提交一份当天日报。
