# 工作流程 SOP

给人和 agent 共用的分步说明。`agent/PROMPT.md` 是它的「可执行压缩版」，两者必须保持一致；
改流程时先改 PROMPT.md，再同步本文件，并在 `CHANGELOG.md` 记版本。

## 一次运行的完整时序

| 步 | 谁做 | 动作 | 产物 |
| --- | --- | --- | --- |
| 0 | agent | 读 LEARNINGS / REPORT_RULES；判断法定工作日；幂等检查 | — |
| 1 | CLI | `wechat_cli.py fetch --since <TODAY> --format md --limit 0` | `runtime/<TODAY>/context.md` |
| 2 | agent | 阅读上下文，按规则归纳 | `runtime/<TODAY>/draft.md` |
| 3 | agent | 逐字自检格式与脱敏 | — |
| 4 | computer use | 钉钉写日志 → 只填「今日完成工作」→ 粘贴 → 读回校验 → 提交 | `runtime/<TODAY>/submitted.png` |
| 5 | agent | 写结果 | `runtime/<TODAY>/result.json` |
| 6 | agent | 有新经验则回写 | `agent/LEARNINGS.md` / `CHANGELOG.md` |

## 两种运行模式

**日常定时任务**：每天 17:30 自动跑一次，只处理当天，无需人工确认。运行留痕在 `runtime/<日期>/`，用户事后可审阅并纠正。

**人工批量补写**（本次项目已实战过 21 个工作日）：
1. 人明确指定日期范围，并**先审阅日报内容再确认提交**（这是补写场景的强制步骤，见 LEARNINGS L-010）。
2. 用 `tools/month_digest.py --month YYYY-MM --out runtime/digest` 生成逐日上下文，便于分段阅读。
3. agent 逐日归纳，汇总成一份审阅文档给人看；人确认后才进入投递。
4. 投递前先核对钉钉「我发出的」，**已存在真实日报的日期跳过**，避免重复。
5. 每份日报单独提交一次「写日志」，首行加日期（这就是「同一天提交多份今日日报」的补写方式）。

## 为什么归纳逻辑不写成代码

- 「这条算不算工作」「这个项目是不是私人的」是**语义判断**，每次都会有新边界；写死在 Python 里只能靠改代码来修正，而改提示词/经验库是零成本的。
- 微信会话、项目名、同事分工都在变，规则必须在**运行时**由 agent 结合最新 LEARNINGS 决定。
- 代码层只保证「稳定拿到干净的结构化数据」和「稳定把中文文本送进输入框」，这两件事才是确定性最强的部分。

## 迭代节奏建议

- 每次运行后：只记真正的新经验（见 `agent/FEEDBACK.md`）。
- 每周：人工扫一遍 `runtime/*/draft.md` 与 `result.json`，把反复出现的偏差提炼成一条通用规则。
- 每月：检查 LEARNINGS 是否过长、有无互相冲突的条目，合并去重并 bump 版本。
- 换季 / 新年份：更新 `REPORT_RULES.md` 里的法定节假日表。
