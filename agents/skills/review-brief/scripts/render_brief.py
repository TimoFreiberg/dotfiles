#!/usr/bin/env python3
"""Render a structured JSON review-brief spec into a self-contained HTML artifact."""

import argparse
import html
import json
import sys
from pathlib import Path

VALID_SEVERITIES = {"critical", "high", "medium", "med", "low", "decision"}
VALID_VIEW_KINDS = {"flow", "table", "html"}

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
                "html": '<button type="button" data-select-item="Q1">Inspect Q1</button>',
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


def validate(data: object) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []

    if not isinstance(data, dict):
        return ["root JSON value must be an object"], warnings

    items = data.get("items")
    if not isinstance(items, list):
        return ["'items' must be a list (use [] for a clean review)"], warnings

    seen_ids: set[str] = set()
    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            errors.append(f"items[{idx}] must be an object")
            continue
        item_id = item.get("id")
        if not isinstance(item_id, str) or not item_id.strip():
            errors.append(f"items[{idx}].id must be a non-empty string")
        elif item_id in seen_ids:
            errors.append(f"duplicate item id: {item_id!r}")
        else:
            seen_ids.add(item_id)

        if not isinstance(item.get("title"), str) or not item["title"].strip():
            errors.append(f"items[{idx}].title must be a non-empty string")

        sev = str(item.get("severity", "")).strip().lower()
        if sev not in VALID_SEVERITIES:
            errors.append(
                f"items[{idx}].severity {item.get('severity')!r} not in {sorted(VALID_SEVERITIES)}"
            )

        hunk = item.get("hunk")
        if isinstance(hunk, str) and len(hunk.splitlines()) > 15:
            warnings.append(
                f"warning: {item_id or f'items[{idx}]'} hunk has {len(hunk.splitlines())} lines (recommended <= 15)"
            )

    hero = data.get("hero")
    if hero is not None:
        if not isinstance(hero, dict):
            errors.append("'hero' must be an object when present")
        else:
            views = hero.get("views", [])
            if not isinstance(views, list):
                errors.append("'hero.views' must be a list")
            else:
                for vidx, view in enumerate(views):
                    if not isinstance(view, dict):
                        errors.append(f"hero.views[{vidx}] must be an object")
                        continue
                    kind = view.get("kind")
                    if kind not in VALID_VIEW_KINDS:
                        errors.append(
                            f"hero.views[{vidx}].kind {kind!r} not in {sorted(VALID_VIEW_KINDS)}"
                        )
                        continue
                    if kind == "flow":
                        stages = view.get("stages", [])
                        if not isinstance(stages, list):
                            errors.append(f"hero.views[{vidx}].stages must be a list")
                            continue
                        for sidx, stage in enumerate(stages):
                            pins = stage.get("pins", []) if isinstance(stage, dict) else []
                            if not isinstance(pins, list):
                                errors.append(f"hero.views[{vidx}].stages[{sidx}].pins must be a list")
                                continue
                            for pin in pins:
                                if pin not in seen_ids:
                                    errors.append(
                                        f"dangling pin {pin!r} in hero.views[{vidx}].stages[{sidx}]"
                                    )
                    elif kind == "table":
                        rows = view.get("rows", [])
                        if not isinstance(rows, list):
                            errors.append(f"hero.views[{vidx}].rows must be a list")
                            continue
                        for ridx, row in enumerate(rows):
                            pins = row.get("pins", []) if isinstance(row, dict) else []
                            if not isinstance(pins, list):
                                errors.append(f"hero.views[{vidx}].rows[{ridx}].pins must be a list")
                                continue
                            for pin in pins:
                                if pin not in seen_ids:
                                    errors.append(
                                        f"dangling pin {pin!r} in hero.views[{vidx}].rows[{ridx}]"
                                    )

    for key in ("strip", "off_path"):
        val = data.get(key)
        if val is not None and not isinstance(val, list):
            errors.append(f"{key!r} must be a list when present")

    return errors, warnings


def render(data: dict, lavish: bool = False) -> str:
    template_path = Path(__file__).resolve().parent.parent / "references" / "template.html"
    template = template_path.read_text(encoding="utf-8")

    # Escape every '<' and JS line separators so inline JSON can never break out of <script>.
    safe_json = (
        json.dumps(data, ensure_ascii=False)
        .replace("<", "\\u003c")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )
    title = html.escape(str(data.get("title") or data.get("scope") or "Review Brief"))

    out = template
    out = out.replace("__TITLE__", title)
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
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        print(f"error: invalid JSON: {exc}", file=sys.stderr)
        return 2

    errors, warnings = validate(data)
    for w in warnings:
        print(w, file=sys.stderr)
    if errors:
        for e in errors:
            print(f"error: {e}", file=sys.stderr)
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
