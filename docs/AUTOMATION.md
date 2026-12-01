# 配置定时任务（工作日 17:30 自动写日报）

> 让 WorkBuddy 每天下班前自动跑一次。只需配置一次。
> 两种做法：**复制一句话让 WorkBuddy 帮你建**（推荐），或自己在界面里填。

---

## 方式一 · 复制一句话（推荐，约 30 秒）

1. 双击 `setup.cmd` 后，项目目录里会自动生成 **`AUTOMATION_PROMPT.local.md`**，
   里面的**工作目录路径已经按你电脑填好了**。
2. 用记事本打开它，**全选复制**里面那段话。
3. 粘贴到 WorkBuddy 对话框，直接发送。
4. WorkBuddy 会创建好定时任务，并把**任务 ID 和下次运行时间**回复给你。

> 没有生成这个文件？用仓库里的通用模板 [`AUTOMATION_PROMPT.md`](../AUTOMATION_PROMPT.md)，
> 把其中的 `<把这里替换成 SKILL.md 所在的绝对路径>` 改成你的实际路径即可。
> 路径就是包含 `SKILL.md` 的那个文件夹，例如
> `C:\Users\你的用户名\.workbuddy\skills\wechat-daily-report`。

**看到什么算成功**：WorkBuddy 回复里给出任务 ID，并明确说出下次运行时间
（例如「下次运行 2026-12-01 17:30」）。

---

## 方式二 · 自己在界面里填

在 WorkBuddy 的「自动化 / 定时任务」界面新建一条，逐字段照抄：

| 字段 | 填什么 |
| --- | --- |
| 名称 | `微信日报 Skill（工作日 17:30）` |
| 类型 | **重复执行 / recurring**（不要选「单次」） |
| 重复规则 | `FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR;BYHOUR=17;BYMINUTE=30` |
| 状态 | `ACTIVE` |
| 工作目录（cwds） | 包含 `SKILL.md` 的文件夹绝对路径 |
| 提示词（prompt） | 下面这段，**原样复制** |

```
你在 wechat-daily-report Skill 的根目录下工作（cwds 已指向它）。
第一步：读取 SKILL.md，把它作为本次运行的完整作业指导书，严格按其中第 0～6 步与「约束」逐条执行。该文件是项目核心资产，每次运行都要读最新版，不要依赖记忆或缓存的旧版本；读不到就写 runtime/<TODAY>/error.log 说明原因后结束。

执行要点（仅作提醒，以 SKILL.md 为准）：先读 references/learnings.md、references/report-rules.md、本地 private-topics.local.md 与 report.local.json，判断今天是否法定工作日、检查是否已提交；用 wechat_cli.py fetch 取数；按规则归纳出只含「今日完成工作」的日报写入 draft.md；投递走 WorkBuddy 钉钉连接器的 dws report：dws doctor / template list / template get 取准确字段名、outbox list 做幂等、scripts/build_contents.py 生成 contents.json、先 --dry-run 再 dws report entry submit --to-user-ids <接收人>、最后 +report-latest 回读校验；写 runtime/<TODAY>/result.json；最后按 references/feedback.md 把本次新经验回写 references/learnings.md。

投递只走钉钉连接器，不使用 computer use、桌面窗口、剪贴板或截图；连接器不可用时记录失败原因并结束，不要回退到桌面控制，也不要让用户去申请企业管理员权限或自建钉钉应用。提交必须带 --to-user-ids，缺接收人时停止。
用户事后的纠正（例如「XX 是私人项目不要写」）优先级最高：收到后立刻转成一条 learnings 规则。一次运行只提交一份当天日报，不自行批量补写历史日期。
```

> ⚠️ **不要把整套日报规则复制进提示词**。定时任务保存的是创建时的 prompt 副本，
> 以后你改了 `SKILL.md` 或 `references/*.md`，任务里那份旧规则**不会跟着变**。
> 只放「读 SKILL.md」这个指针，改 Markdown 下一次运行立刻生效。

---

## 为什么节假日不会误发

重复规则只保证「周一至周五」。
**法定节假日与调休补班**由 agent 在运行时读 `references/report-rules.md` 里内置的
国务院办公厅放假表判断：放假日跳过、补班日照常写；表未覆盖的年份会联网核对。
判断放在提示词里而不是代码里，所以放假安排更新时只需改一个 Markdown 文件。

---

## 到点运行需要满足什么

| 条件 | 说明 |
| --- | --- |
| 电脑开机、未休眠 | 17:30 关机/睡眠就不会触发；可把电源设置改成不自动睡眠 |
| WorkBuddy 在运行 | 定时任务由它触发 |
| 钉钉连接器已连接 | 见 [DINGTALK-MCP.md](DINGTALK-MCP.md)；掉线会记录失败并结束，不会反复重试 |
| `report.local.json` 有接收人 | 缺接收人会停止提交，避免「成功但谁都看不到」 |
| 微信在运行（或明文库已是最新） | 取数前置；密钥守护进程正常时无需管理员权限 |
| Skill 目录没被移动/改名 | `cwds` 记的是绝对路径，移动后要同步改任务 |

任一条件不满足，agent 会在 `runtime/<日期>/result.json` 里写明原因后结束，**不会卡死、不会重复提交**。

---

## 常用操作（直接对 WorkBuddy 说就行）

| 想做什么 | 说什么 |
| --- | --- |
| 改成 18:00 | 「把微信日报定时任务的重复规则改成 `FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR;BYHOUR=18;BYMINUTE=0`」 |
| 临时停用（休假） | 「把微信日报定时任务状态改成 PAUSED」 |
| 恢复 | 「把微信日报定时任务状态改成 ACTIVE」 |
| 查下次运行时间 | 「看一下微信日报定时任务的下次运行时间和状态」 |
| 删除 | 「删除微信日报定时任务」 |
| 改日报写法 | **不用动定时任务**，直接改 `SKILL.md` 或 `references/*.md` |
| 补写历史日期 | 不要让定时任务做；人工按 `SKILL.md`「人工批量补写模式」走，且必须先审阅内容 |

---

## 验证一次完整链路

配置完成后，建议手动跑一次（不要等到第二天）：

> 按 SKILL.md 跑一次今天的日报，先别提交，把草稿给我看

确认 `runtime/<今天>/draft.md` 没问题后再说「提交」。
提交后看 `runtime/<今天>/result.json`：
`submitted: true`、`delivery: "dingtalk-connector/dws-report"`、`verified_by_query: true` 即为完整成功。

---

## 没触发 / 没提交怎么查

1. 让 WorkBuddy 查任务状态是否为 `ACTIVE`、下次运行时间是否正确。
2. 运行 `python scripts/setup.py --check` 看各项是否全绿。
3. 看 `runtime/<日期>/result.json` 的 `notes` / `skipped` 字段。
4. 逐项对照 [troubleshooting.md](troubleshooting.md)「定时任务」一节与 [FAQ.md](FAQ.md)。

> 技术细节（rrule 字段含义、指针式提示词的设计理由）见
> `references/automation.md`；那是给 agent 读的参考，普通用户看本文即可。
