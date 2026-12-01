# 参与贡献

谢谢你愿意让这个工具更好用。本项目最欢迎的贡献**不是代码，而是把坑写清楚**。

## 三类最有价值的贡献

1. **文档补坑**：你卡在哪一步、报错原文是什么、最后怎么解决的 —— 补进
   `docs/INSTALL.md` / `docs/DINGTALK-MCP.md` / `docs/FAQ.md`，能救下一个人。
2. **新的钉钉日志 MCP 实现适配**：把工具名与参数映射补进
   `references/dingtalk-mcp.md` 的适配表，并按 `references/feedback.md` 追加一条 learnings。
3. **更好的日报规则**：措辞、脱敏、私人事项判定、节假日数据更新
   （`references/report-rules.md` / `references/learnings.md`）。

## 提交前请自检

```bash
python -m compileall -q wechat_cli.py wechat_decrypt_core scripts
python scripts/check_repo.py
python scripts/setup.py --check          # 只读体检（Windows 上结果最完整）
```

并确认：

- [ ] 没有把 `wechat_keys.json`、`wechat_decrypted/`、`runtime/`、`*.local.md`、
      `mcp.json` 或任何真实凭证加进暂存区（`.gitignore` 已覆盖，但请再确认一次）。
- [ ] 文档里没有真实客户名、项目名、联系人姓名、群名、手机号、wxid、本机绝对路径。
- [ ] 文档之间的相对链接没有断链（`scripts/check_repo.py` 会检查）。
- [ ] 面向普通用户的步骤写清了「点哪里 / 输入什么 / 看到什么算成功 / 失败怎么办」。

## 边界

- `wechat_cli.py` 与 `wechat_decrypt_core/` 是**稳定的数据层**，除非是修 bug，
  尽量不要为了日报规则去改它 —— 规则应该写在 `SKILL.md` / `references/` 里。
- 投递层**只走钉钉日志 MCP**，不要重新引入 computer use / 窗口坐标 / 剪贴板 / 截图方案。
- 定时任务里只放「读 `SKILL.md`」的指针，不要把规则全文复制进 automation prompt。

## 提 Issue 时

请用 `.github/ISSUE_TEMPLATE/` 里的模板。
**重要**：不要粘贴聊天记录、密钥、Client Secret、真实姓名或含真实信息的截图。
只贴 `error.code` / `error.hint` 与脱敏后的报错文字，见 [docs/PRIVACY.md](docs/PRIVACY.md)。

## 本地开发

```bash
git clone https://github.com/f0raway/wechat-daily-report-agent.git
cd wechat-daily-report-agent
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
python scripts/setup.py --check
```

改完 `SKILL.md` 或 `references/*.md` 不需要重新部署，下一次运行自动生效 ——
这正是本项目把规则放在提示词里的原因。
