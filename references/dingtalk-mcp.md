# 钉钉日志投递：WorkBuddy 钉钉连接器 / `dws report`

> 投递层的唯一手册，对应 `SKILL.md` 第 4 步。
> **不使用 computer use、不操作钉钉桌面窗口、不使用剪贴板 / Win32 输入 / 截图**。
>
> 2026-12-01 实证修订：WorkBuddy 内置「钉钉」连接器已连接并登录后，
> 会提供 `dws`（DingTalk Workspace CLI）命令族，其中 `dws report` 就能查模板、
> 查已发日志、提交日志。**普通员工个人授权即可，不需要企业管理员、不需要开放平台
> 自建应用、不需要 AppKey/AppSecret、不需要 `qyapi_report_*` 权限、不需要 Node.js、
> 不需要手写 `~/.workbuddy/mcp.json`。**

---

## 一、先纠正一个常见误解

钉钉有**两条完全不同的调用通道**：

| | 通道 A · WorkBuddy 钉钉连接器（本项目用） | 通道 B · 自建应用直连 OpenAPI（本项目不用） |
| --- | --- | --- |
| 身份 | 以**当前登录用户**身份调用 | 以**企业内部应用**身份调用 |
| 前置 | WorkBuddy 左下角「+」启用钉钉 → 本人扫码/登录一次 | 企业管理员在 open.dingtalk.com 创建内部应用 |
| 凭证 | 连接器托管，凭据存在本机加密凭据后端 | 自己保管 Client ID / Client Secret / CorpId |
| 权限点 | 连接器侧已预置，**用户无需申请** | 需管理员申请 `qyapi_report_query` / `qyapi_report_manage` |
| 依赖 | 无（WorkBuddy 自带 `dws`） | 自建 MCP Server 通常还要 Node.js / `npx` |
| 调用方式 | `dws report ...` | 直接 HTTP 调 `topapi/report/*` 或 `dws api`（需要自有应用完整凭证对） |

`qyapi_report_query`（日志查询）与 `qyapi_report_manage`（日志管理）是**通道 B** 里
钉钉开放平台给企业自建应用分配的权限点 code，见
<https://open.dingtalk.com/document/app/log-api-use-cases>。
它们**确实存在**，但只适用于「自己写一个应用去调开放平台 API」的场景。

> ⚠️ **不要把通道 B 的门槛写成通道 A 的门槛。** v3.0 曾把「需要企业管理员 +
> 申请两个权限 + Client ID/Secret + Node.js」写进面向普通用户的文档，这是错的：
> WorkBuddy 钉钉连接器把这些都封装好了。已在本版本全面更正（见 `CHANGELOG.md` v3.1）。
>
> `dws api --help` 里那句「通过 MCP 默认凭证登录获取的加密 token 不支持 raw API 调用」
> 正是两条通道凭证体系不同的说明：**连接器登录态能跑 `dws report`，但不能拿去裸调 OpenAPI**。

---

## 二、连接方式（用户只需做一次）

1. WorkBuddy 左下角点「**+**」→「**连接器管理**」。
2. 找到「**钉钉**」，点「**启用**」，按提示用**你自己的钉钉账号**扫码 / 登录授权。
3. 看到状态 `已连接 / connected` 即可。若刚启用，重启一次 WorkBuddy。
4. 验证（只读，安全）：

```bash
dws doctor --format json                 # 5 pass / 0 fail
dws profile list --format json             # 有 isOrgCurrent: true 的活跃 profile
dws report template list --format json    # 能列出企业里的日志模板
```

`dws --help` 的「Discovered MCP Services」里应能看到 `report  钉钉日志（OA 周报应用 / 日志模版填报）`。
找不到 `dws` 或 `report` 服务 → 说明连接器未启用或版本过旧，按 `docs/DINGTALK-MCP.md` 处理。

> 唯一额外前置：钉钉里要**已存在日报模板**（常见名「日报」）。
> 这是企业管理员建模板时的事，不是权限申请；大多数公司本来就有。

---

## 三、命令清单（2026-12-01 在真实环境逐条验证）

| 能力 | 命令 | 说明 |
| --- | --- | --- |
| 环境自检 | `dws doctor --format json` | 登录态 / 钥匙串 / Runtime / 网络 / 版本 |
| 当前账号 | `dws profile list --format json` | 取 `corpId:userId`、`isOrgCurrent` |
| 我的资料 | `dws contact +me --format json` | 取本人 `userId` / 部门 / 组织 |
| 组织主管理员 | `dws contact user get-self --format json` | `orgMasterUserId`，可作默认接收人 |
| 模板列表 | `dws report template list --format json` | `items[].report_template_name` / `report_template_id` |
| 模板字段 | `dws report template get --name "日报" --format json` | `result.report_template_fields[]`：`field_name` / `field_sort` / `field_type` |
| 我发出的日志 | `dws report outbox list --format json` | 默认最近 20 天；可加 `--start` / `--end`（≤20 天跨度） |
| 最近一篇详情 | `dws report +report-latest --format json` | 返回 `data.report.fields[].value` |
| 单篇详情 | `dws report entry get --report-id <ID> --format json` | `result.report_content[]` |
| 提交日志 | `dws report entry submit --template-id <ID> --contents-file <json> --to-user-ids <ids> --format json --yes` | **写操作** |
| 预览不执行 | 上面加 `--dry-run` | 返回 `dry_run: true, executed: false`，用于校验参数 |

别名：`dws log` 等价 `dws report`。`dws schema report --compact` 可查看全部 11 个工具的说明与风险等级。

### 真实模板示例（某企业，仅示意，字段名以运行时返回为准）

```
「日报」模板 report_template_id = <每次由 template list 动态获取，不要写死>
  ├─ 今日完成工作   sort=0  type=1
  ├─ 明日计划       sort=1  type=1
  └─ 工作心得体会   sort=2  type=1

「日报（2026）」模板字段是「今日完成 / 明日计划 / 其他」—— 名字完全不同。
```

> **所以每次都必须 `template get` 拿字段名**，不能写死。L-022 仍然有效。

---

## 四、提交流程（第 4 步详解）

1. **连接自检**：`dws doctor` / `dws profile list`。失败 → `result.json` 记原因并结束，**不回退桌面控制**。
2. **读本地配置** `report.local.json`（安装器生成，不入库）：

   ```json
   {
     "templateName": "日报",
     "toUserIds": ["<接收人 userId>"],
     "toChat": false
   }
   ```

   `toUserIds` 默认取 `dws contact user get-self` 的 `orgMasterUserId`；想发给直属上级，
   用 `dws contact +lookup --name "<姓名>" --format json` 查到 userId 后改这里。
   **空数组 = 未配置，不要提交。**
3. **取模板**：`template list` 找 ID → `template get` 存 `runtime/<TODAY>/template.json`。
4. **二次幂等**：`outbox list` 按 `createTime` 筛当天；当天已有真实日报 → 跳过，记 `skipped: "already_exists"`。
5. **构造 contents**：`draft.md` 全文（含首行日期行与 `1、` 编号）作为「今日完成工作」的值，
   其余字段留空字符串。用薄工具生成，避免中文 / 换行在 shell 里转义出错：

   ```bash
   python scripts/build_contents.py \
     --draft runtime/<TODAY>/draft.md \
     --fields runtime/<TODAY>/template.json \
     --field-name "今日完成工作" \
     --out runtime/<TODAY>/contents.json
   ```

   生成的数组每项形如：

   ```json
   {"key":"今日完成工作","sort":"0","content":"<draft 全文>","contentType":"markdown","type":"1"}
   ```

   `type=1`（文本）时 `contentType=markdown`，其余类型用 `origin`；`contents[].key` 必须等于模板的 `field_name`。
   **长内容一律走 `--contents-file`**，不要拼进命令行。
6. **先 dry-run**：

   ```bash
   dws report entry submit --template-id <ID> \
     --contents-file runtime/<TODAY>/contents.json \
     --to-user-ids <ids> --dry-run --yes --format json
   ```

   确认返回里 `dry_run: true`、`executed: false`、`arguments.contents` 与预期一致。
7. **正式提交**：去掉 `--dry-run` 重跑一次。成功后返回里会带
   `dingtalkOpenUrl` / `dingtalkOpenMarkdownLink` 跳转链接，并自动反查详情。
8. **回读校验**：`dws report +report-latest --format json`，确认最新一篇的
   `data.report.fields[]` 里「今日完成工作」与 `draft.md` 逐字一致。
   **这是成功的唯一判据**，取代旧版的「绿色发送成功 toast + 截图」。
9. **失败处理**：`submitted: false`，写明失败环节、命令与错误原文；最多重试 1 次，
   不要盲目循环（重复提交会造成同一天两份）。

---

## 五、两个必须记住的坑

**① `--to-user-ids` 必填。**
`dws report entry submit --help` 明确写：无接收人时服务端仍返回成功，
但日志实际对任何人都不可见，所以 dws 在客户端强制要求至少一个接收人。
安装器会从通讯录自动取一个默认值并写进 `report.local.json`，用户可随时改。

**② 模板字段名 / 模板 ID 因企业而异。**
同一台机器上「日报」和「日报（2026）」字段名就不同（「今日完成工作」vs「今日完成」）。
模板改版后 ID 与字段也会变 —— 每次运行重新查，不缓存、不写死。

---

## 六、结果字段

`runtime/<TODAY>/result.json` 中与投递相关：

| 字段 | 说明 |
| --- | --- |
| `delivery` | 固定 `dingtalk-connector/dws-report` |
| `tool` | 固定 `dws report entry submit` |
| `template` | 模板名 / 实际字段名 |
| `report_id` | 提交返回里的日志 ID |
| `to_user_ids` | 本次使用的接收人 |
| `verified_by_query` | 是否通过回读校验确认成功 |
| `notes` | 失败环节 / 错误原文 / 跳过原因 |

> v1.x 的 `toast_confirmed` / `screenshot` / `fallback` 已废弃；
> v2.0 的 `mcp_tool`（猜工具名）也一并废弃 —— 现在通道唯一、命令确定。

---

## 七、排错速查

| 现象 | 原因 / 处理 |
| --- | --- |
| `'dws' 不是内部或外部命令` | 钉钉连接器未启用或 WorkBuddy 版本过旧；左下角「+」→ 连接器管理启用钉钉，重启 WorkBuddy |
| `dws doctor` 显示未登录 | 重新在连接器里登录钉钉账号；`dws auth login`（国际版加 `--intl`） |
| `report` 不在服务列表里 | 连接器版本过旧，`dws upgrade` 或更新 WorkBuddy |
| `template not found` | 企业里没有该名字的模板；`dws report template list` 看真实名字，改 `report.local.json` 的 `templateName` |
| 字段不存在 / 内容写进别的字段 | 没先 `template get`；按返回的 `field_name` 重新生成 `contents.json` |
| `toUserIds` 为空被拒 | 填 `report.local.json`；至少 1 个 userId |
| 提交返回成功但查不到 | 多半是没传接收人导致不可见；检查 `--to-user-ids` 与 `+report-latest` |
| `confirmation_required` | 按 `dingtalk-shared` 的确认契约处理，不要静默加 `--yes` 绕过 |
| 同一天两份日报 | 提交前没查 `outbox list`；检查 `runtime/<日期>/result.json` |
| 权限类报错 | **先确认你没走错通道**：本项目不需要开放平台应用权限。若确实报权限不足，看企业是否禁用了该员工提交日志，或模板是否停用了 |

完整用户向排错见 `docs/DINGTALK-MCP.md` 与 `docs/troubleshooting.md`。

---

## 八、安全

- 只提交日报正文，不提交聊天原文、联系人、群名、密钥。
- 不输出 / 不记录 token、refresh token、appSecret；连接器凭据由 WorkBuddy 托管。
- 不修改 `wechat_cli.py` 与 `wechat_decrypt_core/`。
- 连接不可用时如实记录失败并结束，**不回退 computer use**。
