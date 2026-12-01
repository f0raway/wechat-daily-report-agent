# Changelog

## Skill 版本

- **v2.0 · 2026-12-01** — 按「项目本质是一个 Skill」重新定型：
  - 仓库根改造为 Skill 目录：新增 `SKILL.md`（frontmatter + 第 0～6 步作业指导书），
    `agent/` 与 `docs/` 中的提示词资产统一迁入 `references/`，`scripts/` 收纳脚本；
  - **投递层改为钉钉日志 MCP**：删除 computer use / Win32 输入 / 剪贴板 / 截图相关全部代码
    （`tools/win_input.py`、`tools/submit_reports.py`、`tools/clipboard.py`、`docs/computer-use.md`）；
  - 新增 `references/dingtalk-mcp.md`：运行时工具发现、三种已知实现的适配表、
    模板字段查询、用「查询已发日志」做幂等检查与提交后回读校验；
  - 定时任务提示词指针由 `agent/PROMPT.md` 改为 `SKILL.md`；
  - `references/learnings.md` 将 L-011～L-013 标注为已被取代，新增 L-018～L-023（MCP 投递规则）；
  - 本地私有清单移到仓库根 `private-topics.local.md`（仍不入库）；
  - `pyproject` / `requirements` 去掉 GUI 投递依赖 Pillow，CI 改为校验 Skill 资产。
- **v1.0 · 2026-11-30** — 首版提示词驱动架构。把 2026 年 11 月全月补写日报的实战经验固化为提示词资产：
  - 建立 `agent/PROMPT.md` 主提示词与五层工作流；
  - 沉淀 17 条 LEARNINGS（私人事项排除、日期行格式、稀疏日兜底、剪贴板校验、成功 toast、computer-use 隔离桌面坑等）；
  - 内置 2026 / 2027 国务院办公厅法定节假日表；
  - 建立 `FEEDBACK.md` 反馈闭环，运行偏差与用户纠正可回流成规则。
- **v0.x · 2026-11-30** — 前身：一次性补写脚本（21 个工作日、实际提交 17 份），逻辑硬编码在 Python 中，已废弃。

## 运行记录

> 定时任务启用后，每次运行在此追加一行；只有出现新经验时才另写 learnings。

```
- 2026-11-30 · 手动补写 11 月 17 份日报全部成功（当时用桌面控制 + toast 截图），并据此提炼 v1.0 规则
- 2026-11-30 · 定时任务已启用：工作日 17:30（周一至周五）；法定节假日与调休由 agent 运行时判断跳过
- 2026-12-01 · 架构定型为 Skill + 钉钉日志 MCP；投递层尚未接通 MCP（本机无 mcp.json / 无钉钉连接器），待用户连接后首次运行
```
