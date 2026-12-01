# 零基础安装指南

> 这份文档假设你**没用过命令行、没装过 Python、不懂钉钉连接器**。
> 每一步都写清楚了「点哪里」「输入什么」「看到什么算成功」「失败了怎么办」。
> 全程约 10 分钟，之后每天 17:30 日报自己写好。

---

## 先看这里：谁适合用

| 条件 | 说明 |
| --- | --- |
| 电脑 | **Windows 10 / 11**（macOS / Linux 暂不支持，因为要读 Windows 版微信的本地数据库） |
| 微信 | 电脑版 **微信 4.x**，且已登录、平时开着 |
| 钉钉 | 公司用钉钉「日志」功能，并且**已经有一个日报模板**（一般叫「日报」） |
| WorkBuddy | 已安装并登录；能启用「钉钉」连接器；定时任务由它触发 |
| 权限 | 装 `setup.cmd` 时会弹**一次本机管理员授权**（读微信内存用）。**钉钉侧不需要企业管理员权限** |

不满足上面任意一条，建议先别装，避免白折腾。

---

## 自动化 vs 需要你动手

我们把能自动的全部做进 `setup.cmd` 了：

| 环节 | 谁来做 |
| --- | --- |
| 检测 Python、创建独立 Python 环境 | ✅ 自动 |
| 安装 Python 依赖 | ✅ 自动 |
| 把 Skill 装进 WorkBuddy 的 skills 目录 | ✅ 自动 |
| 生成本地私有文件、运行目录 | ✅ 自动 |
| 检测钉钉连接器、查模板、**自动填好日报接收人** | ✅ 自动 |
| 注册微信密钥守护进程 | ✅ 自动（会弹**一次**管理员授权，点「是」即可） |
| 全面体检、生成你的专属待办清单 | ✅ 自动 |
| 生成定时任务配置话术 | ✅ 自动（路径已填好，复制粘贴即可） |
| 安装 Python | 📖 手工，见下面第 1 步（有详细步骤） |
| 启用钉钉连接器并登录 | 📖 手工，点两下，见 [DINGTALK-MCP.md](DINGTALK-MCP.md) |
| 让 WorkBuddy 建定时任务 | 📖 手工，复制一句话，见 [AUTOMATION.md](AUTOMATION.md) |
| 第一次审阅日报草稿 | 📖 手工，强烈建议做一次 |

> **不需要**：申请钉钉企业内部应用凭证、找企业管理员、装 Node.js、手写 `mcp.json`。
> 这几项曾被旧版文档误写成必需步骤，v3.1 已更正。

---

## 第 0 步 · 把项目放到电脑上

两种方式任选其一：

**方式 A：下载 ZIP（最简单，不用装 Git）**

1. 打开项目主页：<https://github.com/f0raway/wechat-daily-report-agent>
2. 点绿色的 **`Code`** 按钮 → 点 **`Download ZIP`**
3. 下载完成后，右键 ZIP → **「全部解压缩」**
4. 把解压出来的文件夹放到一个**不会随便移动**的位置，例如
   `C:\Users\你的用户名\wechat-daily-report-agent`
   > ⚠️ 不要放在桌面后随手改名/移动，定时任务记的是绝对路径，移动后就不触发了。
5. 打开这个文件夹，能看到 `setup.cmd`、`SKILL.md`、`README.md` 就对了。

**方式 B：用 Git（如果你已经装了）**

```bash
git clone https://github.com/f0raway/wechat-daily-report-agent.git
```

---

## 第 1 步 · 安装 Python（已装可跳过）

**怎么判断已装**：按 `Win + R`，输入 `cmd` 回车，在黑窗口里输入 `python --version` 再回车。
- 看到 `Python 3.13.x` 之类的版本号 → 已装，跳到第 2 步。
- 看到「'python' 不是内部或外部命令」或跳出了微软商店 → 没装，继续下面。

**安装步骤**

1. 打开 <https://www.python.org/downloads/>
2. 点黄色大按钮 **Download Python 3.x.x**（Windows）
3. 双击下载好的 `.exe`
4. ⚠️ **最关键的一步**：安装窗口最下面有一个
   **`Add python.exe to PATH`** 的复选框，**务必勾上**，再点 `Install Now`
   > 不勾这个，后面所有命令都会报「找不到 python」。
5. 看到 `Setup was successful` 就完成了，点 `Close`
6. **关掉之前开着的黑窗口，重新开一个**（环境变量要重新加载），再输一次
   `python --version` 确认能看到版本号。

> 只需要 Python。**不用装 Node.js**，钉钉日志走 WorkBuddy 自带的连接器。

---

## 第 2 步 · 双击 `setup.cmd`（大部分事情在这里自动完成）

1. 打开第 0 步解压出来的文件夹
2. **双击 `setup.cmd`**
3. 会弹出一个黑窗口，自动依次做 8 件事，每件事后面会显示：
   - `[OK]` 成功
   - `[SKIP]` 本来就不用做
   - `[WARN]` 需要你留意（后面会写明怎么补）
   - `[FAIL]` 失败（后面会写明怎么办）
4. 中途 **Windows 可能弹出一次「用户账户控制」窗口**，问「是否允许此应用对你的设备进行更改」：
   👉 **点「是」**。这是读取微信进程内存所必需的**唯一一次**管理员授权，以后永久不用再点。
   > 为什么必须授权：微信把聊天数据库加密了，密钥只存在于正在运行的微信进程内存里，
   > 读取它一次需要高权限。之后守护进程会维持密钥，日常读消息不需要管理员权限。
5. 跑完窗口最后会提示你去看 **`NEXT_STEPS.md`**。

**看到什么算成功**：窗口里「全面体检」出现 `数据层 ready = true`，
并且 `keys_file` 那一行显示 `26/26 salts covered`（数字可能不同，前后两个数一样就行）；
「钉钉日志（连接器）」那一节显示 `[OK]`。
如果 `ready = false`，看窗口里 `[WARN]` 那几行的提示，或翻到本文最后一节。

> 安装器会自动检测钉钉连接器、读取你的通讯录，并生成 `report.local.json`
> （含日报模板名与接收人）。这个文件含你公司的 userId，已被 `.gitignore` 忽略，不会上传。

> `NEXT_STEPS.md` 是脚本**按你电脑的实际路径**生成的专属清单，里面只剩 2～3 件事要做。

---

## 第 3 步 · 填一下「哪些事不能写进日报」（推荐，2 分钟）

安装脚本已经帮你从模板复制了一份 `private-topics.local.md`。
用记事本打开它，按里面的说明填入你自己的私人事项关键词，例如：

```
# 私人项目
<某个副业项目名>+对接

# 私人合同事项（姓名 + 合同 同时命中才剔除）
<某个朋友姓名>+合同
```

规则：一行一条，`+` 表示两个词**同时出现**才算私人事项。
这样以后 agent 归纳日报时会自动跳过这些内容。

> 这个文件只在你本机，不会被提交到 GitHub，也不会发给任何人。
> 不想填也可以，agent 会靠 `references/learnings.md` 里的通用规则判断。

---

## 第 4 步 · 启用钉钉连接器（约 2 分钟）

👉 **照着 [DINGTALK-MCP.md](DINGTALK-MCP.md) 做**，那一篇是逐点击的。

简单说只有三下：

1. WorkBuddy 左下角「**+**」→「**连接器管理**」→ 找到「**钉钉**」→ 点「**启用**」
2. 用**你自己的钉钉账号**扫码 / 登录授权
3. 看到「已连接」，重启一次 WorkBuddy

然后让 WorkBuddy 帮你跑（或自己在 `cmd` 里跑）三条验证命令：

```bash
dws doctor --format json
dws profile list --format json
dws report template list --format json
```

三条都正常返回就通了。**不需要管理员、不需要任何凭证、不需要装 Node.js。**

> 如果 `setup.cmd` 当时显示「钉钉日志（连接器）」是 `[WARN]`，说明你还没做这一步；
> 启用后重新跑一次 `python scripts/setup.py --check` 即可，安装器会自动补生成 `report.local.json`。

---

## 第 5 步 · 让 WorkBuddy 帮你建定时任务

👉 **照着 [AUTOMATION.md](AUTOMATION.md) 做**。最省事的做法：

打开安装脚本生成的 `AUTOMATION_PROMPT.local.md`，**把里面整段话复制**，
直接粘贴到 WorkBuddy 对话框发送。它会帮你创建「工作日 17:30 自动写日报」的任务，
并把下次运行时间告诉你。路径脚本已经填好了，不用你改。

---

## 第 6 步 · 第一次先人工过目（重要）

不要一上来就全自动。先对 WorkBuddy 说：

> 按 SKILL.md 跑一次今天的日报，先别提交，把草稿给我看

它会生成 `runtime/<今天日期>/draft.md`，你在记事本里打开看一遍：
- 日期行是不是 `2026年12月1` 这种格式（不带「日」）
- 有没有混入私人事项、群名、手机号
- 措辞是否得体

确认没问题，再说「提交」。第一次人工确认过，以后就可以放手让它每天自动跑了。

---

## 装好之后

- 每天 17:30 自动取数、归纳、提交；非法定工作日自动跳过（含调休补班日会写）。
- 发现写得不对，直接说「XX 是私人项目不要写」「这条改成…」，
  agent 会把它变成一条永久规则，下次自动生效，**不用改代码、不用改定时任务**。
- 想临时停：让 WorkBuddy 把定时任务状态改成 `PAUSED`。
- 一键体检（任何时候都能跑，不改动任何文件）：

```bash
python scripts/setup.py --check
```

---

## 常见问题（安装阶段）

<details>
<summary><strong>双击 setup.cmd 窗口一闪就没了</strong></summary>

多半是 Python 没装或没勾 `Add python.exe to PATH`。
先按第 1 步重装 Python；然后在文件夹地址栏输入 `cmd` 回车，
手动运行 `python scripts\setup.py` 就能看到完整报错。
</details>

<details>
<summary><strong>提示「Python was not found on this computer」</strong></summary>

回到第 1 步。注意安装时一定要勾选 `Add python.exe to PATH`，
并且装完后**重新打开**命令行窗口。
</details>

<details>
<summary><strong>pip 安装依赖卡住 / 报网络超时</strong></summary>

首次安装需要联网。公司网络可能需要代理，或换国内镜像：

```bash
python -m pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
```

然后重新双击 `setup.cmd`（已装好的会显示 `[OK]`，不会重复下载）。
</details>

<details>
<summary><strong>弹了管理员授权，我点了「否」/ 没弹</strong></summary>

不影响其它步骤，只是密钥守护进程没装上。
手动双击同目录下的 **`install-daemon.cmd`**，弹窗点「是」即可。
不装的后果：微信升级后需要再授权一次才能读到消息。
</details>

<details>
<summary><strong>体检里「钉钉日志（连接器）」显示 WARN</strong></summary>

说明钉钉连接器还没启用或没登录。按第 4 步做一次，再跑
`python scripts/setup.py --check`。
如果提示 `'dws' 不是内部或外部命令`，重启一次 WorkBuddy 再试。
见 [DINGTALK-MCP.md](DINGTALK-MCP.md) 报错对照表。
</details>

<details>
<summary><strong>体检里 wechat_process 显示 WARN / Weixin.exe not running</strong></summary>

把电脑版微信打开并登录，再跑一次 `python scripts/setup.py --check`。
微信不用一直盯着，但进程要在。
</details>

<details>
<summary><strong>db_dir 显示找不到 / Cannot locate db_storage</strong></summary>

说明微信数据目录不在默认位置。见 [troubleshooting.md](troubleshooting.md)「取数层」，
用环境变量 `WECHAT_CLI_DB_DIR` 指向 `...\xwechat_files\<你的wxid>\db_storage`。
</details>

<details>
<summary><strong>定时任务到点没反应</strong></summary>

依次检查：电脑是否开机/未休眠、WorkBuddy 是否在运行、任务状态是否 `ACTIVE`、
钉钉连接器是否还连着、Skill 目录有没有被移动。见 [AUTOMATION.md](AUTOMATION.md)。
</details>

更多问题见 [FAQ.md](FAQ.md) 与 [troubleshooting.md](troubleshooting.md)。

---

## 不想用了 / 彻底卸载

1. 让 WorkBuddy 把定时任务删除或改成 `PAUSED`。
2. 在 WorkBuddy「连接器管理」里停用「钉钉」（可选）。
3. 删除密钥守护进程：管理员终端里运行
   `python wechat_cli.py service remove`
4. 删除整个项目文件夹（聊天数据 `wechat_keys.json`、`wechat_decrypted/`、`runtime/`、
   `report.local.json` 都在这个文件夹里，删掉即彻底清除）。

隐私与合规说明见 [PRIVACY.md](PRIVACY.md)。
