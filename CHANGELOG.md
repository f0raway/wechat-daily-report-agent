# Changelog

## Skill 版本

- **v3.0 · 2026-12-01** — 按「面向广大普通打工人的 GitHub 开源项目」重新打磨：
  **能自动化的全部自动化，必须手工的全部写清步骤**。
  - 新增 **`setup.cmd` + `scripts/setup.py`**：一键完成 Python/Node 检测、独立 venv、依赖安装、
    Skill 安装到 `~/.workbuddy/skills/`（优先目录联接）、本地私有清单生成、密钥守护进程注册、
    全面体检，并生成带本机实际路径的 `NEXT_STEPS.md`；支持 `--check` 只读体检。
  - 新增 **`scripts/configure_dingtalk.py`**：交互式向导自动生成并**合并** `~/.workbuddy/mcp.json`，
    自动备份、保留已有其它 MCP 服务、凭证不打印；支持 `--show`（打码查看）/ `--remove` / `--out`。
  - 新增 **`AUTOMATION_PROMPT.md`** 与自动生成的 `AUTOMATION_PROMPT.local.md`：
    复制一句话即可让 WorkBuddy 建好工作日 17:30 定时任务。
  - 新增 `config/mcp.dingtalk.example.json` 配置模板。
  - 新增 5 篇面向零基础的文档：`docs/INSTALL.md`（逐步「看到什么算成功」）、
    `docs/DINGTALK-MCP.md`（钉钉凭证逐点击 + 给管理员的话模板 + 报错对照表）、
    `docs/AUTOMATION.md`、`docs/PRIVACY.md`（数据流向 / 合规免责 / 彻底清除）、`docs/FAQ.md`；
    增强 `docs/setup.md` / `docs/troubleshooting.md` 的导航与安装类排错。
  - README 重写为产品首页：价值主张、效果示例、3 步上手、自动化 vs 手工清单、
    适用/不适用人群、文档导航；补 badges、`CONTRIBUTING.md`、2 个 Issue 表单。
  - 核实并固化钉钉日志 API 的真实前置条件：需企业管理员权限、
    `qyapi_report_query` / `qyapi_report_manage` 两个权限、新后台字段名为
    **Client ID / Client Secret**（旧称 AppKey / AppSecret）、npm 版需 Node.js、需已存在日报模板。
  - `scripts/check_repo.py` 增加新资产清单与文档相对链接检查；CI 增加 JSON 模板与向导可运行性校验；
    `.gitignore` 排除 `NEXT_STEPS.md` 与 `mcp.json.bak.*`。
  - **数据层 `wechat_cli.py` 与 `wechat_decrypt_core/` 未改动**；`SKILL.md` / `references/` 规则未改动。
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
- 2026-12-01 · v3.0 面向普通用户重做安装体验；本机验证 compileall / check_repo / setup --check / 配置向导均通过
```
