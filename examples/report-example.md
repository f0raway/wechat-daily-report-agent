# 日报样例（已脱敏）

> 只演示格式，人名 / 项目名 / 客户名均为虚构。

```
2026年11月30
1、A 项目：完成漏洞扫描，三份交付物已交付代理商
2、与代理商技术确认 DAST 测试范围与验收口径
3、跟进客户侧病毒事件的处置协调
```

要点：

- 首行日期行 `2026年11月30`，**不带「日」**。
- 只填钉钉「今日完成工作」；「明日计划」「工作心得体会」留空。
- 每条一行、编号 `1、`，一句话、结果导向，3–6 条。
- 不出现联系人 ID、群名、手机号、精确金额；不写私人事项。

对应的一份 `runtime/<日期>/result.json`：

```json
{
  "date": "2026-11-30",
  "workday": true,
  "submitted": true,
  "chars": 96,
  "delivery": "dingtalk-connector/dws-report",
  "tool": "dws report entry submit",
  "template": "日报 / 今日完成工作",
  "report_id": "<返回里的 reportId>",
  "verified_by_query": true,
  "notes": ""
}
```
