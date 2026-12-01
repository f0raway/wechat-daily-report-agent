"""CI guard: make sure the Skill assets (the real deliverable) stay intact.

Runs on any OS; no WeChat / DingTalk / admin rights needed.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

REQUIRED = [
    "SKILL.md",
    "README.md",
    "LICENSE",
    "CHANGELOG.md",
    "references/report-rules.md",
    "references/learnings.md",
    "references/feedback.md",
    "references/dingtalk-mcp.md",
    "references/wechat-cli.md",
    "references/automation.md",
    "docs/setup.md",
    "docs/troubleshooting.md",
    "scripts/check_repo.py",
    "scripts/month_digest.py",
    "private-topics.local.example.md",
    "wechat_cli.py",
    "wechat_decrypt_core/__init__.py",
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
]

GITIGNORE_MUST_CONTAIN = [
    "wechat_keys.json",
    "wechat_decrypted/",
    "runtime/",
    "*.local.md",
]

# v2.0 dropped GUI delivery entirely. These must not come back.
FORBIDDEN = [
    "tools/clipboard.py",
    "tools/win_input.py",
    "tools/submit_reports.py",
    "docs/computer-use.md",
    "agent/PROMPT.md",
]


def main() -> int:
    problems: list[str] = []
    for rel in REQUIRED:
        if not (ROOT / rel).is_file():
            problems.append(f"missing required file: {rel}")

    for rel in FORBIDDEN:
        if (ROOT / rel).exists():
            problems.append(f"obsolete GUI/prompt file still present: {rel}")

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
        for marker in ("钉钉日志 MCP", "wechat_cli.py", "不使用 computer use"):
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

    if problems:
        for line in problems:
            print(f"FAIL: {line}", file=sys.stderr)
        return 1
    print(
        f"OK: {len(REQUIRED)} required files, {len(SKILL_REFERENCES)} SKILL.md references, "
        f"{len(FORBIDDEN)} obsolete paths absent, frontmatter valid"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
