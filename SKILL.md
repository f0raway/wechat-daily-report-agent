---
name: wechat-daily-report
description: 从本机微信 4.x 聊天记录生成钉钉工作日报，并通过 WorkBuddy 钉钉连接器（dws report）提交。适用于工作日 17:30 的定时任务、用户要求「写今天的日报」「补写某月日报」，以及根据用户的纠正持续优化日报措辞与工作流程的场景。
agent_created: true
---

> 版本：v3.1 · 2026-12-01

# 微信工作日报 Skill

## 目的

把这个仓库当作一个 WorkBuddy Skill 使用：完成「读取微信消息 → 归纳成工作日报 → 提交到钉钉日志」的闭环，并让每次运行的偏差回流成规则，使下一轮更准。

代码只保留两件确定性的事：**专属 CLI 稳定输出结构化聊天数据**、**钉钉连接器稳定提交文本**。所有语义判断（今天是否该写、什么算工作、什么属于私人事项、怎么写得得体）由本文件与 `references/` 中的规则在运行时代理完成，不写死在 Python 里。

## 何时使用

- 工作日定时触发（WorkBuddy automation，默认 17:30）。
- 用户说「写今天的日报」「帮我补写 11 月日报」「这条不要写」「措辞改成…」。
- 需要审阅、纠正或迭代日报规则时。

## 前置条件（每次运行先确认）

1. **专属 CLI 工具**：仓库根下的 `wechat_cli.py` + `wechat_decrypt_core/`。用法与输出契约见 `references/wechat-cli.md`。已装密钥守护进程时无需管理员权限。
2. **WorkBuddy 钉钉连接器**：在 WorkBuddy 里启用「钉钉」并登录自己的钉钉账号（一次即可）。它提供 `dws report` 命令族来查模板、查已发日志、提交日志。**不需要企业管理员、不需要开放平台自建应用、不需要 AppKey/AppSecret、不需要手写 `mcp.json`、不需要 Node.js**。完整命令见 `references/dingtalk-mcp.md`。
3. **本地投递配置** `report.local.json`（安装器自动生成，已 gitignore）：给出模板名与接收人 userId。**没有接收人时不要提交**——钉钉服务端会返回成功但日志对任何人都不可见。
4. 检查方式：`dws doctor`、`dws profile list`、`dws report template list`。任一失败：在 `runtime/<TODAY>/result.json` 写明失败原因，按 `references/dingtalk-mcp.md` 的「连接与排错」处理，然后结束；**不要回退到 computer use / 桌面窗口 / 剪贴板**。

## 工作流

`<TODAY>` 一律替换为运行当天日期 `YYYY-MM-DD`（以系统当前时间为准）。所有相对路径以本 SKILL.md 所在目录为根。

### 第 0 步 · 运行前必读

1. 读 `references/learnings.md` —— 历次运行沉淀的规则，**优先级高于本文件**；冲突时以 learnings 为准。
2. 读 `references/report-rules.md`（格式 / 内容取舍 / 法定工作日表）。
3. 读本地私有清单 `private-topics.local.md`（真实私人事项关键词，已 gitignore、不入库）。文件不存在时按 learnings 的规则形态判断，并在 `result.json` 的 `notes` 里提示。
4. 读 `report.local.json`（模板名 `templateName`、接收人 `toUserIds`）。缺 `toUserIds` 视为未配置，按第 4 步处理。
5. 判断今天是否为**法定工作日**：默认周一至周五，扣除法定节假日、加上调休补班日（参考 `references/report-rules.md` 的官方放假表；表未覆盖的年份联网核对国务院办公厅通知）。非工作日：不取数、不提交，写 `runtime/<TODAY>/result.json` 记录 `{"skipped": true, "reason": "非法定工作日"}` 后结束。
6. 幂等检查：`runtime/<TODAY>/result.json` 已存在且 `submitted: true` 时直接结束，不重复提交。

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

### 第 4 步 · 投递（WorkBuddy 钉钉连接器 / `dws report`）

严格按 `references/dingtalk-mcp.md` 执行，要点：

1. **确认连接**：`dws doctor --format json` 全绿、`dws profile list --format json` 有 `isOrgCurrent: true` 的活跃 profile。不通过就记录失败并结束。
2. **取模板**：`dws report template list --format json` 找到 `report.local.json` 里 `templateName` 对应的 `report_template_id`；再 `dws report template get --name "<模板名>" --format json` 取到 `report_template_fields`（含 `field_name` / `field_sort` / `field_type`）。**字段名以返回为准，不要凭记忆猜**。把结果存 `runtime/<TODAY>/template.json`。
3. **二次幂等**：`dws report outbox list --format json` 查「我发出的日志」，按 `createTime` 筛当天。当天已有真实日报 → 跳过提交，`result.json` 记 `skipped: "already_exists"`，结束。
4. **构造内容**：用 `scripts/build_contents.py` 把 `draft.md` 全文填进「今日完成工作」字段，其余字段留空字符串，生成 `runtime/<TODAY>/contents.json`。**先用 `--dry-run` 预览一次**，确认 JSON 结构与字段名正确。
5. **提交**：
   ```bash
   dws report entry submit \
     --template-id <templateId> \
     --contents-file runtime/<TODAY>/contents.json \
     --to-user-ids <report.local.json 里的 toUserIds，逗号分隔> \
     --format json --yes
   ```
   `--to-user-ids` **必填**；不填或乱填会导致日志对谁都不可见。只提交当天一份，不自行批量补写历史日期。
6. **回读校验**：`dws report +report-latest --format json`（或 `outbox list` + `entry get --report-id`）确认最新一篇存在、模板正确、且「今日完成工作」内容与 `draft.md` 逐字一致。**这是成功的唯一判据**。
7. 失败时 `submitted: false`，写明失败环节与错误原文，**最多重试 1 次**，不盲目循环。

### 第 5 步 · 记录结果

写 `runtime/<TODAY>/result.json`：

```json
{
  "date": "<TODAY>",
  "workday": true,
  "submitted": true,
  "chars": 128,
  "delivery": "dingtalk-connector/dws-report",
  "tool": "dws report entry submit",
  "template": "日报 / 今日完成工作",
  "report_id": "<返回里的 reportId>",
  "to_user_ids": ["<接收人 userId>"],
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

补写历史日期只在人**显式指定日期范围**时启用，且必须先生成汇总审阅文档、得到确认后才提交。逐日上下文可用 `python scripts/month_digest.py --month YYYY-MM --out runtime/digest` 生成。提交时每份日报单独创建一次日志，靠首行日期行区分；提交前用 `dws report outbox list` 跳过已存在真实日报的日期。

## 约束

- 不修改 `wechat_cli.py` 与 `wechat_decrypt_core/`（稳定的数据层）。
- 不使用 computer use / 桌面窗口 / 剪贴板 / 截图来投递钉钉。
- 不把密钥、明文库、`runtime/` 下的聊天内容、`private-topics.local.md`、`report.local.json` 提交到 git。
- 不联网发送聊天内容；日报文本只投递到钉钉。
- 一次运行只提交一份当天日报。
- 不要求、也不引导用户去申请企业管理员权限或自建钉钉应用 —— 那是另一条完全不同的通道，本项目不用。
