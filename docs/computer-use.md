# 用 computer use 填写钉钉日报

> ③ 层的操作手册。主路径是 **WorkBuddy 的 computer use 桌面控制能力**；
> 兜底脚本只在隔离桌面触达不到主窗口时才用。

## 主路径：桌面控制

前置：钉钉**已登录且主窗口打开**、桌面未锁屏、屏幕分辨率与校准时一致（或已重新校准）。

| 步 | 操作 | 要点 |
| --- | --- | --- |
| 1 | 聚焦钉钉主窗口 | **不要启动第二个实例**：钉钉单实例，第二个会被「顶下线」确认框挡住 |
| 2 | 进入「日志」→ 点「写日志」 | 每次提交都新建一份当日日报；补写就是同一天提交多份 |
| 3 | 点「今日完成工作」输入框，`Ctrl+A` 清空 | 只填这一个字段 |
| 4 | 粘贴日报全文 | 中文**必须剪贴板粘贴**，逐字键盘输入会因 IME 乱码 |
| 5 | `Ctrl+A` / `Ctrl+C` 读回校验 | 与 `draft.md` 逐字比对，不一致重贴一次 |
| 6 | 「明日计划」「工作心得体会」留空 | 留空显示 `-`，正常 |
| 7 | 滚到底部点「提交」 | 等待 webview 稳定 |
| 8 | 确认绿色「发送成功」提示 | 没看到就不算成功，截图留证 |

中文进剪贴板 / 读回：

```bash
python tools/clipboard.py set --file runtime/<日期>/draft.md
# 在输入框 Ctrl+V 后
python tools/clipboard.py get
python tools/clipboard.py verify --file runtime/<日期>/draft.md
```

`verify` 会读回剪贴板并与文件逐字比对，返回 `MATCH` 或 `MISMATCH`，适合在提交前做最后一道闸门。

## 已知坑（来自 LEARNINGS）

- **隔离桌面起不来钉钉**：computer use 运行在独立桌面时，无法复用主桌面已登录的钉钉实例；
  单实例保护 + 顶下线确认框不可达。此时改用下面的主桌面兜底流程，并在 `result.json` 记 `fallback: true`。
- **任务声称完成但没提交**：曾出现只点了按钮、实际未成功的情况。必须看「发送成功」toast + 截图，不能只凭动作判断。
- **重复提交**：补写前先核对钉钉「我发出的」，已存在真实日报的日期跳过（L-010）。
- **失败重试**：最多 1 次，记录失败环节与截图（L-015）。

## 兜底流程（主桌面 Win32 输入）

仅当 computer use 无法触达主窗口时使用。`tools/win_input.py` 用 `SendInput` + Unicode 剪贴板直接驱动
主桌面上**已运行**的窗口，`tools/submit_reports.py` 是 2026-11 批量补写 17 份日报时验证过的参考实现。

```bash
python tools/submit_reports.py --only 2026-11-02       # 单份
python tools/submit_reports.py --start-from 2026-11-10 # 断点续跑
```

注意它们是**历史实战留存**，不是通用逻辑：

- `HWND`、`WRITE_BTN` / `FIELD` / `SUBMIT_BTN` / `TOAST_BOX` 都是当时那台机器（2560×1440）的绝对值；
  换机器、换分辨率、钉钉窗口移动或改版后必须重新校准。
- 日报来源写死为 `runtime/nov/reports.json`；复用时改成读 `runtime/<日期>/draft.md`。
- 校准方法：截图主桌面，确认钉钉窗口矩形，量出三个按钮与输入框的中心坐标，
  再更新脚本里的常量；`win_input.py` 的 `shot` 命令可快速出图。

> 长期方向是把这些坐标也交给 computer use 的**视觉定位**判断，而不是写死常量。
> 一旦 computer use 能稳定操作主桌面窗口，就应废弃兜底脚本。
