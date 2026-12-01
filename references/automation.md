# 定时任务配置（工作日 17:30）

> 对应架构第 4 点。用 WorkBuddy 的 automation 能力触发这个 Skill，不是 Windows 计划任务
> （Windows 计划任务只用于数据层的密钥守护进程，见 `docs/setup.md`）。

## 配置值

| 字段 | 值 |
| --- | --- |
| `name` | 微信日报 Skill（工作日 17:30） |
| `scheduleType` | `recurring` |
| `rrule` | `FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR;BYHOUR=17;BYMINUTE=30` |
| `status` | `ACTIVE` |
| `cwds` | 本仓库根目录的绝对路径（即 `SKILL.md` 所在目录） |
| `prompt` | 指向 `SKILL.md` 的**短指针**，见下 |

`rrule` 只能表达「周一至周五」。**法定节假日与调休补班由 agent 在运行时判断**——
`SKILL.md` 第 0 步会读 `references/report-rules.md` 的官方放假表，非工作日直接跳过、不提交。
这就是为什么「判断工作日」放在提示词里而不是代码里。

## 提示词：指针式短版（实际配置给定时任务）

**定时任务里只放一个指针**，不把规则全文复制进去：

```
你在 wechat-daily-report Skill 的根目录下工作（cwds 已指向它）。

第一步：读取 SKILL.md，把它作为本次运行的完整作业指导书，严格按其中第 0～6 步与「约束」逐条执行。该文件是项目的核心资产，每次运行都要读最新版，不要依赖记忆或缓存的旧版本；读不到就写 runtime/<TODAY>/error.log 说明原因后结束，不要自行猜测流程。

执行要点（仅作提醒，以 SKILL.md 为准）：先读 references/learnings.md、references/report-rules.md、本地 private-topics.local.md 与 report.local.json，判断今天是否法定工作日并检查是否已提交；用 wechat_cli.py fetch 取数；按规则归纳出只含「今日完成工作」的日报写入 draft.md；投递走 WorkBuddy 钉钉连接器的 dws report：dws doctor / dws report template list / template get 取准确字段名、outbox list 做幂等、scripts/build_contents.py 生成 contents.json、先 --dry-run 再 dws report entry submit --to-user-ids <接收人>、最后 +report-latest 回读校验；写 runtime/<TODAY>/result.json；最后按 references/feedback.md 把本次新经验回写 references/learnings.md，涉及流程变化时同步更新 SKILL.md、本文件与 CHANGELOG.md。

投递只走钉钉连接器，不使用 computer use、桌面窗口、剪贴板或截图；连接器不可用时记录失败原因并结束，不要回退到桌面控制，也不要让用户去申请企业管理员权限或自建钉钉应用。提交必须带 --to-user-ids，缺接收人时停止。

用户事后的纠正（例如「XX 是私人项目不要写」）优先级最高：收到后立刻转成一条 learnings 规则，必要时同步 report-rules.md 与本地私有清单，并重新生成受影响的草稿。一次运行只提交一份当天日报，不自行批量补写历史日期。
```

> **为什么不把全文塞进定时任务**：定时任务保存的是**创建时的 prompt 副本**，
> 之后改 `SKILL.md` 不会自动同步过去。用「读文件」做指针，
> 迭代提示词就只需改仓库里的 Markdown，下一次运行立刻生效 —— 这正是第 5 点的要求。

## 运行前置条件

定时任务在 17:30 触发，届时机器需要满足：

- 电脑开机、WorkBuddy 在运行（**不再要求桌面未锁屏或钉钉客户端已登录**）；
- **WorkBuddy 钉钉连接器已连接且本人已登录**（`dws doctor` 全绿、`dws report template list` 可用），
  见 `references/dingtalk-mcp.md`；
- `report.local.json` 里有模板名与至少一个接收人 userId；
- 微信在运行（或明文库已是最新），密钥守护进程正常 —— 用 `python wechat_cli.py service status` 确认；
- 本仓库目录未被移动（`cwds` 指向它）。

任一条件不满足，agent 会按第 0 步记录失败后结束，不会卡住或反复重试。

## 常用操作

- 改时间：改 rrule 的 `BYHOUR` / `BYMINUTE`（如 `BYHOUR=18;BYMINUTE=0`）。
- 临时停用：把 `status` 设为 `PAUSED`。
- 补写历史日期：不要改定时任务，人工按 `SKILL.md` 的「人工批量补写模式」走，
  且**必须先审阅内容再提交**。
- 查看效果：看 `runtime/<日期>/result.json`（含 `tool` / `report_id` / `verified_by_query`）与 `CHANGELOG.md` 的运行记录。
- 迭代提示词：直接改 `SKILL.md` 或 `references/*.md`，无需改 automation。

> 旧版定时任务提示词指向 `agent/PROMPT.md`；v2.0 起统一指向 `SKILL.md`；
> v3.1 把「运行时发现 MCP 工具」改为已验证的 `dws report` 命令族。
