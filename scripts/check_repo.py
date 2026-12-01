"""CI guard: Skill assets, one-click installer, docs and links stay intact.

Runs on any OS; no WeChat / DingTalk / admin rights / credentials needed.
Also used by contributors before opening a PR:

    python scripts/check_repo.py
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

REQUIRED = [
    # Skill runtime assets
    "SKILL.md",
    "references/report-rules.md",
    "references/learnings.md",
    "references/feedback.md",
    "references/dingtalk-mcp.md",
    "references/wechat-cli.md",
    "references/automation.md",
    # One-click automation
    "setup.cmd",
    "scripts/setup.py",
    "scripts/build_contents.py",
    "AUTOMATION_PROMPT.md",
    "report.local.example.json",
    # Docs for non-technical users
    "docs/INSTALL.md",
    "docs/DINGTALK-MCP.md",
    "docs/AUTOMATION.md",
    "docs/PRIVACY.md",
    "docs/FAQ.md",
    "docs/setup.md",
    "docs/troubleshooting.md",
    # Repo metadata
    "README.md",
    "CHANGELOG.md",
    "CONTRIBUTING.md",
    "LICENSE",
    "private-topics.local.example.md",
    ".github/ISSUE_TEMPLATE/install-help.yml",
    ".github/ISSUE_TEMPLATE/bug-report.yml",
    ".github/workflows/ci.yml",
    # Stable data layer
    "wechat_cli.py",
    "wechat_decrypt_core/__init__.py",
    "scripts/month_digest.py",
    "scripts/check_repo.py",
]

# Files SKILL.md tells the agent to read / write. If one is renamed,
# SKILL.md must be updated too.
SKILL_REFERENCES = [
    "references/learnings.md",
    "references/report-rules.md",
    "references/feedback.md",
    "references/dingtalk-mcp.md",
    "references/wechat-cli.md",
    "private-topics.local.md",
    "report.local.json",
]

GITIGNORE_MUST_CONTAIN = [
    "wechat_keys.json",
    "wechat_decrypted/",
    "runtime/",
    "*.local.md",
    "*.local.json",
    "NEXT_STEPS.md",
]

# Obsolete delivery layers / misleading self-built-app config must not come back.
FORBIDDEN = [
    "tools/clipboard.py",
    "tools/win_input.py",
    "tools/submit_reports.py",
    "docs/computer-use.md",
    "agent/PROMPT.md",
    "scripts/configure_dingtalk.py",
    "config/mcp.dingtalk.example.json",
]

# Markdown files whose relative links must resolve (ordinary users follow these).
LINKED_DOCS = [
    "README.md", "CONTRIBUTING.md",
    "docs/INSTALL.md", "docs/DINGTALK-MCP.md", "docs/AUTOMATION.md",
    "docs/PRIVACY.md", "docs/FAQ.md", "docs/setup.md", "docs/troubleshooting.md",
    "SKILL.md", "AUTOMATION_PROMPT.md",
]

LINK_RE = re.compile(r"\[[^\]]*\]\(([^)\s]+)")


def check_links() -> list[str]:
    problems: list[str] = []
    for rel in LINKED_DOCS:
        path = ROOT / rel
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        for target in LINK_RE.findall(text):
            if target.startswith(("http://", "https://", "mailto:", "#")):
                continue
            clean = target.split("#", 1)[0]
            if not clean:
                continue
            resolved = (path.parent / clean).resolve()
            if not resolved.exists():
                problems.append(f"broken link in {rel}: {target}")
    return problems


def main() -> int:
    problems: list[str] = []
    for rel in REQUIRED:
        if not (ROOT / rel).is_file():
            problems.append(f"missing required file: {rel}")

    for rel in FORBIDDEN:
        if (ROOT / rel).exists():
            problems.append(f"obsolete / misleading file still present: {rel}")

    skill = ROOT / "SKILL.md"
    if skill.is_file():
        text = skill.read_text(encoding="utf-8")
        fm = re.match(r"^---\s*\n(.*?)\n---\s*\n", text, re.S)
        if not fm:
            problems.append("SKILL.md missing YAML frontmatter")
        else:
            block = fm.group(1)
            for key in ("name:", "description:", "agent_created: true"):
                if key not in block:
                    problems.append(f"SKILL.md frontmatter missing {key}")
        for rel in SKILL_REFERENCES:
            if rel not in text:
                problems.append(f"SKILL.md no longer references {rel}")
        for marker in ("dws report", "wechat_cli.py", "不使用 computer use"):
            if marker not in text:
                problems.append(f"SKILL.md lost its core instruction: {marker}")
    else:
        problems.append("missing SKILL.md")

    ignore = ROOT / ".gitignore"
    if ignore.is_file():
        content = ignore.read_text(encoding="utf-8")
        for token in GITIGNORE_MUST_CONTAIN:
            if token not in content:
                problems.append(f".gitignore must ignore {token}")
    else:
        problems.append("missing .gitignore")

    try:
        json.loads((ROOT / "report.local.example.json").read_text(encoding="utf-8"))
    except Exception as exc:
        problems.append(f"report.local.example.json invalid: {exc}")

    problems.extend(check_links())

    if problems:
        for line in problems:
            print(f"FAIL: {line}", file=sys.stderr)
        return 1
    print(
        f"OK: {len(REQUIRED)} required files, {len(SKILL_REFERENCES)} SKILL.md references, "
        f"{len(FORBIDDEN)} obsolete paths absent, frontmatter valid, "
        f"{len(LINKED_DOCS)} docs links checked, local config template valid JSON"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
