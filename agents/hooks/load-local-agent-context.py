#!/usr/bin/env python3
"""Load private, per-repository agent instructions for global hooks."""

from __future__ import annotations

import json
import os
from pathlib import Path
import sys

LOCAL_FILES = ("AGENTS.local.md", "CLAUDE.local.md")


def repo_root(start: Path) -> Path | None:
    """Find the repository root containing the current working directory.

    In a secondary jj workspace, `.jj/repo` is a file pointing to the main
    repository's `.jj/repo` directory; follow it so the main checkout's
    `AGENTS.local.md` is loaded without copying it into each workspace.
    """
    for directory in (start.resolve(), *start.resolve().parents):
        jj_repo = directory / ".jj" / "repo"
        if jj_repo.is_file():
            try:
                target = jj_repo.read_text().strip()
            except OSError:
                target = ""
            if target:
                resolved_repo = (jj_repo.parent / target).resolve()
                if (
                    resolved_repo.is_dir()
                    and resolved_repo.name == "repo"
                    and resolved_repo.parent.name == ".jj"
                ):
                    return resolved_repo.parent.parent
            return directory
        if jj_repo.is_dir() or (directory / ".git").exists():
            return directory
    return None


def load_context(root: Path, include_root: bool = False) -> tuple[str, str] | None:
    """Load the canonical local file, falling back to the Claude-compatible name."""
    for name in LOCAL_FILES:
        path = root / name
        try:
            if not path.is_file():
                continue
            content = path.read_text().strip()
        except OSError:
            continue
        if content:
            location = f"`{path}`" if include_root else f"`{name}` in the current repository checkout"
            context = (
                "## Local (uncommitted) project instructions\n\n"
                f"Loaded from {location}. These are "
                "this developer's private setup instructions; follow them with the "
                "same weight as committed project instructions.\n\n"
                f"{content}"
            )
            return context, name
    return None


def is_antigravity_payload(payload: dict[str, object] | None) -> bool:
    if not payload:
        return False
    return any(
        key in payload
        for key in ("hookEventName", "conversationId", "workspacePaths", "artifactDirectoryPath")
    )


def candidate_roots(payload: dict[str, object]) -> list[Path]:
    candidates: list[Path] = []
    cwd_value = payload.get("cwd")
    if isinstance(cwd_value, str) and cwd_value:
        candidates.append(Path(cwd_value))

    workspace_paths = payload.get("workspacePaths")
    if isinstance(workspace_paths, list):
        for entry in workspace_paths:
            if isinstance(entry, str) and entry:
                candidates.append(Path(entry))

    if not candidates:
        candidates.append(Path(os.environ.get("POLYTOKEN_PROJECT_DIR", os.getcwd())))

    roots: list[Path] = []
    seen: set[Path] = set()
    for candidate in candidates:
        root = repo_root(candidate)
        if root is not None and root not in seen:
            seen.add(root)
            roots.append(root)
    return roots


def hook_input() -> dict[str, object]:
    try:
        payload = json.load(sys.stdin)
        return payload if isinstance(payload, dict) else {}
    except (json.JSONDecodeError, OSError):
        return {}


def emit(context: str | None, payload: dict[str, object] | None = None) -> None:
    hook_event = os.environ.get("POLYTOKEN_HOOK_EVENT")
    if hook_event:
        result: dict[str, object] = {"outcome": "allow"}
        context_field = {
            "session_start": "additional_context",
            "post_clear": "additional_context",
            "post_compaction": "append_to_output",
        }.get(hook_event)
        if context and context_field:
            result[context_field] = context
    elif is_antigravity_payload(payload):
        if context:
            result = {
                "injectSteps": [
                    {
                        "systemMessage": {
                            "systemMessage": context,
                        }
                    }
                ]
            }
        else:
            result = {}
    elif context:
        result = {
            "hookSpecificOutput": {
                "hookEventName": "SessionStart",
                "additionalContext": context,
            }
        }
    else:
        result = {}
    print(json.dumps(result))


def main() -> int:
    payload = hook_input()
    roots = candidate_roots(payload)
    include_root = len(roots) > 1
    sections: list[str] = []
    for root in roots:
        loaded = load_context(root, include_root=include_root)
        if loaded:
            sections.append(loaded[0])
    emit("\n\n".join(sections) if sections else None, payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
