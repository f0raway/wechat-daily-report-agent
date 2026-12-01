# 让 WorkBuddy 帮你建定时任务（复制即可）

> 双击 `setup.cmd` 后，会在同目录自动生成 **`AUTOMATION_PROMPT.local.md`**，
> 里面的路径已经填好，**优先用那个**。本文件是通用模板，供手动配置或查阅。

## 用法

把下面整段复制，直接发给 WorkBuddy 对话框。它会创建好定时任务，并把任务 ID 与下次运行时间告诉你。

```
请在 WorkBuddy 里帮我创建一个定时自动化任务，配置如下：

名称：微信日报 Skill（工作日 17:30）
类型：recurring（重复执行）
规则：FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR;BYHOUR=17;BYMINUTE=30
状态：ACTIVE
工作目录（cwds）：<把这里替换成 SKILL.md 所在的绝对路径，例如 C:\Users\你的用户名\.workbuddy\skills\wechat-daily-report>

提示词（prompt）请原样使用下面这段：

你在 wechat-daily-report Skill 的根目录下工作（cwds 已指向它）。
第一步：读取 SKILL.md，把它作为本次运行的完整作业指导书，严格按其中第 0～6 步与「约束」逐条执行。该文件是项目核心资产，每次运行都要读最新版，不要依赖记忆或缓存的旧版本；读不到就写 runtime/<TODAY>/error.log 说明原因后结束。
执行要点（仅作提醒，以 SKILL.md 为准）：先读 references/learnings.md、references/report-rules.md 与本地 private-topics.local.md，判断今天是否法定工作日、检查是否已提交；用 wechat_cli.py fetch 取数；按规则归纳出只含「今日完成工作」的日报；按 references/dingtalk-mcp.md 发现钉钉日志 MCP 工具、查模板字段、查询已发日志做幂等、创建日志、回读校验；写 runtime/<TODAY>/result.json；最后按 references/feedback.md 把本次新经验回写 references/learnings.md。
投递只走钉钉日志 MCP，不使用 computer use、桌面窗口、剪贴板或截图；MCP 不可用时记录失败原因并结束，不要回退到桌面控制。
用户事后的纠正（例如「XX 是私人项目不要写」）优先级最高：收到后立刻转成一条 learnings 规则。一次运行只提交一份当天日报，不自行批量补写历史日期。

创建好后把任务 ID 和下次运行时间告诉我。
```

## 为什么提示词这么短

定时任务保存的是**创建时的 prompt 副本**。如果把整套规则复制进去，以后你改了
`SKILL.md` 或 `references/*.md`，定时任务里那份旧规则不会跟着变。

所以这里只放一句「读 `SKILL.md`」的指针：以后想改日报写法，直接改仓库里的
Markdown，下一次 17:30 自动生效，不用重新配置定时任务。

## 想自己手动建

在 WorkBuddy 的自动化 / 定时任务界面按下面填：

| 字段 | 值 |
| --- | --- |
| 名称 | 微信日报 Skill（工作日 17:30） |
| 类型 | 重复执行（recurring） |
| 重复规则 | `FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR;BYHOUR=17;BYMINUTE=30` |
| 状态 | ACTIVE |
| 工作目录 | `SKILL.md` 所在的绝对路径 |
| 提示词 | 上面代码块里「提示词」之后那一段 |

> 「周一至周五」由重复规则保证；**法定节假日与调休补班**由 agent 在运行时读
> `references/report-rules.md` 的国务院放假表判断，非工作日自动跳过、不会误发。

## 常用调整

| 想做什么 | 怎么改 |
| --- | --- |
| 改成 18:00 | 把 `BYHOUR=17;BYMINUTE=30` 改为 `BYHOUR=18;BYMINUTE=0` |
| 临时停用 | 把状态改成 `PAUSED` |
| 改日报措辞 | 直接改 `SKILL.md` / `references/*.md`，**不用动定时任务** |
| 补写历史日期 | 不要让定时任务做；人工按 `SKILL.md`「人工批量补写模式」走，且必须先审阅内容 |

更多说明见 `references/automation.md`、`docs/AUTOMATION.md`。
