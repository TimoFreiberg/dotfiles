#!/usr/bin/env python3
"""Render a structured JSON review-brief spec into a self-contained HTML artifact."""

import argparse
import html
import json
import sys
from pathlib import Path

TAILWIND_SCRIPT = (
    '<script src="https://www.gstatic.com/antigravity/web/dev/tailwindcss.min.js"></script>'
)

LAVISH_DARK_THEME = """
    :root {
      --background: #0d1117;
      --card: #161b22;
      --border: #30363d;
      --foreground: #e6edf3;
      --muted-foreground: #8b949e;
      --code-foreground: #c9d1d9;
      --primary: #58a6ff;
      --primary-foreground: #0d1117;
      --secondary: #21262d;
      --secondary-foreground: #c9d1d9;
      --success: #3fb950;
      --warning: #d29922;
      --error: #f85149;
      --link: #58a6ff;
    }
""".strip()

SCHEMA_EXAMPLE = {
    "title": "Review Brief — org/repo#123",
    "scope": "org/repo#123 · TICKET-1",
    "diff_stats": "+120 / -15 · 6 files",
    "intent_match": "Yes",
    "intent_level": "ok",
    "headline": "One-sentence behavioral delta (`code` spans supported).",
    "strip": [
        {"label": "Verified", "tone": "ok", "text": "What code and tests establish."},
        {"label": "Open decision", "tone": "warn", "text": "Key trade-off or drift."},
        {"label": "Unverified", "tone": "err", "text": "Largest unverified assumption."},
    ],
    "hero": {
        "title": "Hero Visual Title",
        "subtitle": "Click any Q-pin to inspect its hunk and question below.",
        "views": [
            {
                "id": "flow",
                "label": "Runtime Flow",
                "kind": "flow",
                "note": "Optional caption below the flow.",
                "stages": [
                    {
                        "title": "1. Entry",
                        "sub": "Short stage summary",
                        "changed": True,
                        "pins": ["Q1"],
                    }
                ],
            },
            {
                "id": "matrix",
                "label": "Policy Matrix",
                "kind": "table",
                "columns": ["Case", "Before", "After"],
                "rows": [{"cells": ["A", "old", "new"], "pins": ["Q1"]}],
            },
            {
                "id": "custom",
                "label": "Custom Visual",
                "kind": "html",
                "html": "<div>Any custom HTML/SVG calling selectItem('Q1')</div>",
            },
        ],
    },
    "items": [
        {
            "id": "Q1",
            "severity": "High",
            "evidence": "Read in code · Unverified",
            "file": "path/to/file.c:10-20",
            "title": "Short issue headline",
            "question": "Specific question for the operator to answer.",
            "consequence": "What goes wrong if this is wrong.",
            "hunk": "+annotated diff hunk (<=15 lines)",
            "draft": "Optional copyable draft PR review comment.",
        }
    ],
    "off_path": [
        {"title": "Docs & Tests", "text": "Summary of off-path changes."},
        {"title": "Not Examined", "text": "What was skimmed or not executed."},
    ],
}


def render(data: dict, lavish: bool = False) -> str:
    template_path = Path(__file__).resolve().parent.parent / "references" / "template.html"
    template = template_path.read_text(encoding="utf-8")

    # Escape </script> inside JSON so inline script tag cannot terminate early.
    safe_json = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    title = html.escape(str(data.get("title") or data.get("scope") or "Review Brief"))

    out = template
    out = out.replace("__TITLE__", title)
    out = out.replace("__TAILWIND_SCRIPT__", "" if lavish else TAILWIND_SCRIPT)
    out = out.replace("__LAVISH_THEME__", LAVISH_DARK_THEME if lavish else "")
    out = out.replace("__DATA_JSON__", safe_json)
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", help="Path to brief JSON spec, or '-' for stdin")
    parser.add_argument("-o", "--output", help="Output HTML path (defaults to stdout)")
    parser.add_argument(
        "--lavish",
        action="store_true",
        help="Include standalone dark-mode CSS variables for lavish-axi / browser viewing",
    )
    parser.add_argument(
        "--schema",
        action="store_true",
        help="Print example JSON input schema and exit",
    )
    args = parser.parse_args()

    if args.schema:
        print(json.dumps(SCHEMA_EXAMPLE, indent=2))
        return 0

    if not args.input:
        parser.error("input JSON path (or '-') is required unless --schema is set")

    raw = sys.stdin.read() if args.input == "-" else Path(args.input).read_text(encoding="utf-8")
    data = json.loads(raw)
    if not isinstance(data, dict) or "items" not in data:
        print("error: input JSON must be an object containing an 'items' list", file=sys.stderr)
        return 2

    rendered = render(data, lavish=args.lavish)
    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
