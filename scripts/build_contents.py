"""Build the --contents-file JSON for `dws report entry submit`.

Pure format conversion, no semantic judgement: it reads a draft and the
`dws report template get` response, then emits one entry per template field.
Only the field named by --field-name receives the draft text; every other
field stays an empty string (per REPORT_RULES).

    python scripts/build_contents.py \
        --draft  runtime/2026-12-01/draft.md \
        --fields runtime/2026-12-01/template.json \
        --field-name "今日完成工作" \
        --out    runtime/2026-12-01/contents.json

The generated file must be previewed with `dws report entry submit --dry-run`
before the real submission. See references/dingtalk-mcp.md.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def extract_fields(payload: object) -> list[dict]:
    """Accept the real `dws report template get` shape and a few tolerant variants."""
    if isinstance(payload, list):
        return [f for f in payload if isinstance(f, dict)]
    if not isinstance(payload, dict):
        return []
    for path in (
        ("result", "report_template_fields"),
        ("data", "report_template_fields"),
        ("result", "fields"),
        ("report_template_fields",),
    ):
        node: object = payload
        for key in path:
            if not isinstance(node, dict):
                node = None
                break
            node = node.get(key)
        if isinstance(node, list):
            return [f for f in node if isinstance(f, dict)]
    return []


def main() -> int:
    ap = argparse.ArgumentParser(description="生成 dws report entry submit 的 contents JSON")
    ap.add_argument("--draft", required=True, help="日报草稿 draft.md 路径")
    ap.add_argument("--fields", required=True, help="dws report template get --format json 的输出文件")
    ap.add_argument("--field-name", required=True, help="「今日完成工作」在模板里的准确字段名")
    ap.add_argument("--out", required=True, help="输出 contents.json 路径")
    args = ap.parse_args()

    draft_path = Path(args.draft)
    fields_path = Path(args.fields)
    out_path = Path(args.out)

    if not draft_path.is_file():
        print(f"FAIL: draft not found: {draft_path}", file=sys.stderr)
        return 2
    if not fields_path.is_file():
        print(f"FAIL: template JSON not found: {fields_path}", file=sys.stderr)
        return 2

    draft = draft_path.read_text(encoding="utf-8")
    try:
        payload = json.loads(fields_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        print(f"FAIL: template JSON invalid: {exc}", file=sys.stderr)
        return 2

    fields = extract_fields(payload)
    if not fields:
        print("FAIL: no report_template_fields found; run `dws report template get --name ...` first", file=sys.stderr)
        return 2

    names = [str(f.get("field_name", "")) for f in fields]
    if args.field_name not in names:
        print(
            f"FAIL: field {args.field_name!r} not in template. Available: {names}",
            file=sys.stderr,
        )
        return 2
    if any(n == "" for n in names):
        print("FAIL: template contains a field without field_name", file=sys.stderr)
        return 2

    contents = []
    for f in fields:
        name = str(f["field_name"])
        ftype = str(f.get("field_type", 1))
        contents.append(
            {
                "key": name,
                "sort": str(f.get("field_sort", 0)),
                "content": draft if name == args.field_name else "",
                "contentType": "markdown" if ftype == "1" else "origin",
                "type": ftype,
            }
        )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(contents, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"OK: wrote {out_path} ({len(contents)} fields, "
        f"draft {len(draft)} chars -> {args.field_name})"
    )
    print("    Next: dws report entry submit ... --dry-run --yes --format json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
