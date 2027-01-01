#!/usr/bin/env python3
"""Load private, per-repository agent instructions for global hooks."""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import subprocess
import sys

try:
    import tomllib  # type: ignore[import-not-found]
except ModuleNotFoundError:
    tomllib = None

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


def is_vcs_tracked(root: Path, filename: str) -> bool:
    """Return True if `filename` is tracked by git or jj in `root`.

    A genuine `AGENTS.local.md` / `CLAUDE.local.md` is always uncommitted and
    untracked. Rejecting tracked files prevents a cloned third-party repo from
    injecting attacker-controlled instructions via a committed file.
    """
    if (root / ".git").exists():
        try:
            proc = subprocess.run(
                ["git", "-C", str(root), "ls-files", "--error-unmatch", "--", filename],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=3,
            )
            if proc.returncode == 0:
                return True
        except (OSError, subprocess.SubprocessError):
            pass
    if (root / ".jj").is_dir():
        try:
            proc = subprocess.run(
                ["jj", "--no-pager", "-R", str(root), "file", "list", filename],
                capture_output=True,
                text=True,
                timeout=3,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                return True
        except (OSError, subprocess.SubprocessError):
            pass
    return False


def _trusted_projects_from_toml(text: str) -> set[str]:
    if tomllib is not None:
        try:
            data = tomllib.loads(text)
        except Exception:
            return set()
        projects = data.get("projects")
        if not isinstance(projects, dict):
            return set()
        return {
            path
            for path, entry in projects.items()
            if isinstance(path, str)
            and isinstance(entry, dict)
            and entry.get("trust_level") == "trusted"
        }

    # Python <3.11 fallback for simple `[projects."<path>"]` sections.
    trusted: set[str] = set()
    current: str | None = None
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("["):
            match = re.match(r'^\[projects\."((?:[^"\\]|\\.)*)"\]$', line)
            current = match.group(1).replace('\\"', '"').replace("\\\\", "\\") if match else None
            continue
        if current is not None and re.match(r'^trust_level\s*=\s*"trusted"\s*(?:#.*)?$', line):
            trusted.add(current)
    return trusted


def is_codex_trusted(root: Path, codex_home: Path | None = None) -> bool:
    """Return True if `root` (or an ancestor) is marked trusted in Codex config.toml."""
    home = codex_home or Path(os.environ.get("CODEX_HOME", Path.home() / ".codex"))
    config_path = home / "config.toml"
    try:
        text = config_path.read_text(encoding="utf-8")
    except OSError:
        return False
    trusted = _trusted_projects_from_toml(text)
    if not trusted:
        return False
    resolved_root = root.resolve()
    return any(str(candidate) in trusted for candidate in (resolved_root, *resolved_root.parents))


def load_context(root: Path, include_root: bool = False) -> tuple[str, str] | None:
    """Load the canonical local file, falling back to the Claude-compatible name."""
    for name in LOCAL_FILES:
        path = root / name
        try:
            if path.is_symlink() or not path.is_file():
                continue
            if is_vcs_tracked(root, name):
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


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    require_codex_trust = "--require-codex-trust" in args
    payload = hook_input()
    roots = candidate_roots(payload)
    if require_codex_trust:
        roots = [root for root in roots if is_codex_trusted(root)]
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
