# 定时任务配置（工作日 17:30）

> ④ 层。用 WorkBuddy 的 automation 能力，不是 Windows 计划任务
> （Windows 计划任务只用于①层的密钥守护进程，见 `docs/setup.md`）。

## 配置值

| 字段 | 值 |
| --- | --- |
| `name` | 微信日报 Agent（工作日 17:30） |
| `scheduleType` | `recurring` |
| `rrule` | `FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR;BYHOUR=17;BYMINUTE=30` |
| `status` | `ACTIVE` |
| `cwds` | 本仓库根目录的绝对路径 |
| `prompt` | `agent/PROMPT.md` 全文（自包含，见下） |

rrule 只能表达「周一至周五」。**法定节假日与调休补班由 agent 在运行时判断**——
`agent/PROMPT.md` 第 0 步会读 `REPORT_RULES.md` 的官方放假表，非工作日直接跳过、不提交。
这就是为什么「判断工作日」放在提示词里而不是代码里。

## 提示词：指针式短版（实际配置给定时任务）

**定时任务里只放一个指针**，不把规则全文复制进去：

```
你在 wechat-daily-report-agent 仓库根目录下工作（cwds 已指向它）。

第一步：读取 agent/PROMPT.md，把它作为本次运行的完整作业指导书，严格按其中第 0～6 步与「约束」逐条执行。该文件是项目核心资产，每次运行都要读最新版，不要依赖记忆或缓存的旧版本；读不到就写 runtime/<TODAY>/error.log 说明原因后结束，不要自行猜测流程。

执行要点（仅作提醒，以 PROMPT.md 为准）：法定工作日判断、fetch 取数、按 LEARNINGS/REPORT_RULES 归纳、用 computer use 填钉钉、写 result.json、把新经验按 FEEDBACK.md 回写 agent/LEARNINGS.md 并在需要时更新 PROMPT.md/WORKFLOW.md/CHANGELOG.md。

用户事后的纠正（例如「XX 是私人项目不要写」）优先级最高：收到后立刻转成一条 LEARNINGS 规则，必要时同步 REPORT_RULES.md，并重新生成受影响的草稿。
```

> **为什么不把全文塞进定时任务**：定时任务保存的是**创建时的 prompt 副本**，
> 之后改 `agent/PROMPT.md` 不会自动同步过去。用「读文件」做指针，
> 迭代提示词就只需改仓库里的 Markdown，下一次运行立刻生效 —— 这正是第 5 点的要求。

## 提示词全文（备份 / 手动执行时用）

```
你是「工作日报助理」。工作目录即本仓库根目录（cwds 已设置）。

先读 agent/LEARNINGS.md 和 agent/REPORT_RULES.md，以 LEARNINGS 为最高优先级规则。

0) 判断今天是否为法定工作日（默认周一至周五，扣除法定节假日、加上调休补班日，
   参考 REPORT_RULES.md 的国务院办公厅放假表；表未覆盖的年份联网核对）。
   不是工作日就写 runtime/<TODAY>/result.json 记录 {"skipped":true,"reason":"非法定工作日"} 后结束。
   若 result.json 已有 submitted:true，直接结束，避免重复提交。
   确认钉钉已登录、主窗口可用、桌面未锁屏；不可用则记录失败后结束。

1) 取数：mkdir -p runtime/<TODAY> 后执行
   python wechat_cli.py fetch --since <TODAY> --format md --limit 0 > runtime/<TODAY>/context.md
   <TODAY> 用运行当天日期 YYYY-MM-DD。若返回 ok:false，按 error.code/hint 处理并把错误写进 result.json 后结束。

2) 归纳：完整阅读 context.md，按 REPORT_RULES.md 生成日报，写入 runtime/<TODAY>/draft.md。
   只写「今日完成工作」，首行日期行形如 2026年11月30（不带「日」），之后每条一行、编号 1、；
   只写本人实际完成/推进的工作事项，3–6 条，结果导向；剔除闲聊、噪声群、私人事项（见 LEARNINGS）；
   不臆造、不出现联系人 ID/群名/手机号/精确金额；当天消息稀疏时用保守表述兜底，不留空。

3) 自检：逐字检查 draft.md 的日期行、编号、脱敏、条数（1–8），发现问题先改草稿。

4) 投递：使用 WorkBuddy 的 computer use 桌面控制能力操作已登录的钉钉主窗口
   （不要启动第二个实例）。进入「日志」→「写日志」，只点「今日完成工作」输入框并 Ctrl+A 清空；
   用剪贴板粘贴 draft.md 全文（python tools/clipboard.py set --file ... 后在输入框 Ctrl+V）；
   再 Ctrl+A/Ctrl+C 读回，用 python tools/clipboard.py verify --file ... 逐字校验；
   「明日计划」「工作心得体会」留空；滚到底点「提交」，确认出现绿色「发送成功」提示；
   截图存 runtime/<TODAY>/submitted.png。
   若 computer use 的隔离桌面无法触达主窗口，按 docs/computer-use.md 的兜底流程操作，
   并在 result.json 记 fallback:true。

5) 写 runtime/<TODAY>/result.json：date/workday/submitted/chars/toast_confirmed/screenshot/fallback/notes。
   失败时 submitted:false，写明失败环节与错误原文，最多重试 1 次，不要盲目循环。

6) 回写经验库：本次若有新的边界情况、失败原因或更有效的步骤，按 agent/FEEDBACK.md 模板
   追加一条到 agent/LEARNINGS.md；若涉及流程步骤变化，同步更新 agent/PROMPT.md 与 agent/WORKFLOW.md
   并在 CHANGELOG.md 记版本。一切正常则只在 CHANGELOG.md 追加一行运行记录，不要凑数写 learning。

约束：不改 wechat_cli.py 与 wechat_decrypt_core/；不提交密钥、明文库、runtime/ 下聊天内容；
日报文本只投递钉钉；一次运行只提交一份当天日报，不自行批量补写历史日期。
```

## 运行前置条件

定时任务在 17:30 触发，届时机器需要满足：

- 电脑开机、未休眠、**桌面未锁屏**（computer use 需要可交互桌面）；
- 钉钉已登录且主窗口存在；
- 微信在运行（或明文库已是最新），密钥守护进程正常 —— 用 `python wechat_cli.py service status` 确认；
- 本仓库目录未被移动（`cwds` 指向它）。

任一条件不满足，agent 会按第 0 步记录失败后结束，不会卡住或反复重试。

## 常用操作

- 改时间：改 rrule 的 `BYHOUR` / `BYMINUTE`（如 `BYHOUR=18;BYMINUTE=0`）。
- 临时停用：把 `status` 设为 `PAUSED`。
- 补写历史日期：不要改定时任务，人工按 `agent/WORKFLOW.md` 的「人工批量补写」流程走，
  且**必须先审阅内容再提交**。
- 查看效果：看 `runtime/<日期>/result.json` 与 `submitted.png`，以及 `CHANGELOG.md` 的运行记录。
