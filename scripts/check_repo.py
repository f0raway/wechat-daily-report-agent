"""CI guard: make sure the prompt assets (the real deliverable) stay intact.

Runs on any OS; no WeChat / DingTalk / admin rights needed.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

REQUIRED = [
    "README.md",
    "LICENSE",
    "CHANGELOG.md",
    "agent/PROMPT.md",
    "agent/WORKFLOW.md",
    "agent/REPORT_RULES.md",
    "agent/LEARNINGS.md",
    "agent/FEEDBACK.md",
    "docs/setup.md",
    "docs/computer-use.md",
    "docs/automation.md",
    "docs/troubleshooting.md",
    "tools/clipboard.py",
    "wechat_cli.py",
    "wechat_decrypt_core/__init__.py",
]

# Files the main prompt tells the agent to read / write. If one is renamed,
# PROMPT.md must be updated too.
PROMPT_REFERENCES = [
    "agent/LEARNINGS.md",
    "agent/REPORT_RULES.md",
    "agent/FEEDBACK.md",
    "agent/WORKFLOW.md",
    "docs/computer-use.md",
    "tools/clipboard.py",
]

GITIGNORE_MUST_CONTAIN = [
    "wechat_keys.json",
    "wechat_decrypted/",
    "runtime/",
    "agent/*.local.md",
]


def main() -> int:
    problems: list[str] = []
    for rel in REQUIRED:
        if not (ROOT / rel).is_file():
            problems.append(f"missing required file: {rel}")

    prompt = (ROOT / "agent/PROMPT.md")
    if prompt.is_file():
        text = prompt.read_text(encoding="utf-8")
        for rel in PROMPT_REFERENCES:
            if rel not in text:
                problems.append(f"PROMPT.md no longer references {rel}")
        if "LEARNINGS" not in text or "computer use" not in text.lower():
            problems.append("PROMPT.md lost its core instructions")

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
    print(f"OK: {len(REQUIRED)} required files, {len(PROMPT_REFERENCES)} prompt references verified")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
