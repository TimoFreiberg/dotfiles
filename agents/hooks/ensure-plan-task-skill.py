#!/usr/bin/env python3
"""Ensure the plan-task skill is loaded when planning in Polytoken or Antigravity.

Polytoken uses a lightweight per-session marker file in the system temp
directory instead of parsing session logs:
- pre_model_turn: in `plan` facet, reminds the model to load `plan-task` until marked.
- pre_tool_use (skill): synchronously marks `plan-task` loaded when invoked.
- pre_tool_use (write_plan): blocks `write_plan` in `plan` facet if not yet loaded.
- pre_user_prompt: marks `plan-task` loaded if the user explicitly referenced it.
- post_clear / post_compaction: clears the marker so the skill is reloaded.

Antigravity uses a `PreInvocation` hook:
- On `invocationNum == 0`, when `lastUserInput` invokes `/plan` (and not
  `/plan-task`), injects `plan-task/SKILL.md` once per conversation via
  `injectSteps`.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import sys
import tempfile

SKILL_NAME = "plan-task"
REMINDER = (
    f"You are in the `plan` facet and have not loaded the `{SKILL_NAME}` skill yet. "
    f"Call `skill(name=\"{SKILL_NAME}\")` immediately before exploring, brainstorming, "
    "answering, or calling any other tool."
)
DENY_REASON = (
    f"Load the `{SKILL_NAME}` skill (`skill(name=\"{SKILL_NAME}\")`) before calling "
    "`write_plan`, and follow its instructions (including running `grill-me` before drafting)."
)
USER_REF_RE = re.compile(
    r"(?:@s(?:kill)?:plan-task\b|<polytoken-ref\b[^>]*\btype=[\"']skill[\"'][^>]*\bname=[\"']plan-task[\"'])"
)
AGY_PLAN_CMD_RE = re.compile(r"(?:^|\s)/plan(?=\s|$|[.,!?:;])")
AGY_PLAN_TASK_CMD_RE = re.compile(r"(?:^|\s)/plan-task(?=\s|$|[.,!?:;])")


def read_payload() -> dict[str, object]:
    try:
        data = json.load(sys.stdin)
        return data if isinstance(data, dict) else {}
    except (json.JSONDecodeError, OSError):
        return {}


def marker_path() -> Path | None:
    session_id = os.environ.get("POLYTOKEN_SESSION_ID", "").strip()
    if not session_id:
        return None
    safe_id = re.sub(r"[^A-Za-z0-9_.-]", "_", session_id)
    return Path(tempfile.gettempdir()) / f"polytoken-plan-task-loaded-{safe_id}"


def is_loaded(marker: Path | None) -> bool:
    return marker is not None and marker.is_file()


def mark_loaded(marker: Path | None) -> None:
    if marker is None:
        return
    try:
        marker.touch(exist_ok=True)
    except OSError:
        pass


def clear_loaded(marker: Path | None) -> None:
    if marker is None:
        return
    try:
        marker.unlink(missing_ok=True)
    except OSError:
        pass


def skill_name_from_payload(payload: dict[str, object]) -> str | None:
    for key in ("input", "tool_input", "arguments"):
        obj = payload.get(key)
        if isinstance(obj, dict):
            name = obj.get("name")
            if isinstance(name, str):
                return name
    return None


def prompt_text_from_payload(payload: dict[str, object]) -> str:
    for key in ("prompt", "text", "content", "message"):
        val = payload.get(key)
        if isinstance(val, str):
            return val
    return ""


def emit(obj: dict[str, object]) -> int:
    print(json.dumps(obj))
    return 0


def agy_marker_path(payload: dict[str, object]) -> Path | None:
    artifact_dir = payload.get("artifactDirectoryPath")
    if isinstance(artifact_dir, str) and artifact_dir.strip():
        return Path(artifact_dir) / "scratch" / ".plan-task-injected"
    conv_id = payload.get("conversationId")
    if isinstance(conv_id, str) and conv_id.strip():
        safe_id = re.sub(r"[^A-Za-z0-9_.-]", "_", conv_id.strip())
        return Path(tempfile.gettempdir()) / f"agy-plan-task-injected-{safe_id}"
    return None


def plan_task_skill_path() -> Path | None:
    candidates = (
        Path.home() / ".agents" / "skills" / SKILL_NAME / "SKILL.md",
        Path(__file__).resolve().parents[1] / "skills" / SKILL_NAME / "SKILL.md",
    )
    for path in candidates:
        if path.is_file():
            return path
    return None


def handle_antigravity(payload: dict[str, object]) -> int:
    if payload.get("hookEventName") != "PreInvocation":
        return emit({})
    if payload.get("invocationNum") != 0:
        return emit({})

    last_input = payload.get("lastUserInput")
    if not isinstance(last_input, str):
        return emit({})
    if not AGY_PLAN_CMD_RE.search(last_input) or AGY_PLAN_TASK_CMD_RE.search(last_input):
        return emit({})

    marker = agy_marker_path(payload)
    if is_loaded(marker):
        return emit({})

    skill_path = plan_task_skill_path()
    if skill_path is None:
        return emit({})
    try:
        content = skill_path.read_text().strip()
    except OSError:
        return emit({})
    if not content:
        return emit({})

    if marker is not None:
        try:
            marker.parent.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass
        mark_loaded(marker)

    message = (
        f"Loaded `{SKILL_NAME}` skill from `{skill_path}` "
        "(auto-loaded because `/plan` was invoked). Follow it alongside `/plan`.\n\n"
        f"{content}"
    )
    return emit(
        {
            "injectSteps": [
                {
                    "systemMessage": {
                        "systemMessage": message,
                    }
                }
            ]
        }
    )


def main() -> int:
    event = os.environ.get("POLYTOKEN_HOOK_EVENT", "")
    if not event:
        payload = read_payload()
        if payload.get("hookEventName"):
            return handle_antigravity(payload)
        return 0

    facet = os.environ.get("POLYTOKEN_FACET_NAME", "")
    marker = marker_path()

    if event == "pre_model_turn":
        if facet == "plan" and not is_loaded(marker):
            return emit({"outcome": "proceed", "additional_context": REMINDER})
        return emit({"outcome": "proceed"})

    if event == "pre_tool_use":
        payload = read_payload()
        tool_name = payload.get("tool_name") or os.environ.get("POLYTOKEN_HOOK_MATCHER_SUBJECT", "")
        if tool_name == "skill":
            if skill_name_from_payload(payload) == SKILL_NAME:
                mark_loaded(marker)
            return emit({"outcome": "allow"})
        if tool_name == "write_plan":
            if facet == "plan" and not is_loaded(marker):
                return emit({"outcome": "deny", "reason": DENY_REASON})
            return emit({"outcome": "allow"})
        return emit({"outcome": "allow"})

    if event == "pre_user_prompt":
        payload = read_payload()
        if USER_REF_RE.search(prompt_text_from_payload(payload)):
            mark_loaded(marker)
        return emit({"outcome": "accept"})

    if event in ("post_clear", "post_compaction"):
        clear_loaded(marker)
        return emit({"outcome": "allow"})

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
