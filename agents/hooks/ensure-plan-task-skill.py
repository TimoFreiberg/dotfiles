#!/usr/bin/env python3
"""Ensure a planning skill (plan-brief or plan-task) is loaded when planning.

Polytoken uses a lightweight per-session marker file in the system temp
directory instead of parsing session logs:
- pre_model_turn: in `plan` facet, reminds the model to load `plan-brief` (or
  `plan-task`) until marked.
- pre_tool_use (skill): synchronously marks loaded when `plan-brief` or
  `plan-task` is invoked.
- pre_tool_use (write_plan): blocks `write_plan` in `plan` facet if neither
  skill is loaded yet.
- pre_user_prompt: marks loaded if the user explicitly attached `plan-brief`
  or `plan-task`.
- post_clear / post_compaction: clears the marker so the skill is reloaded.

Antigravity uses a `PreInvocation` hook:
- On `invocationNum == 0`, when `lastUserInput` invokes `/plan` or carries
  T3 Code's `## T3 Code interaction mode: Plan` header (and does not already
  attach `plan-brief` or `plan-task`), injects `plan-brief/SKILL.md` (or
  `plan-task/SKILL.md` if explicitly named in plain text) once per
  conversation via `injectSteps`.

Claude Code and Codex use `UserPromptSubmit` + `SessionStart` hooks:
- `UserPromptSubmit`: when `permission_mode`/`collaboration_mode` is `plan` or
  the prompt invokes `/plan` or carries T3 Code's Plan mode header (and does
  not already attach `plan-brief` or `plan-task`), injects
  `plan-brief/SKILL.md` (or `plan-task/SKILL.md` if explicitly named in plain
  text) once per `session_id` via `hookSpecificOutput.additionalContext`.
- `SessionStart`: clears the per-session marker on `compact` or `clear` so the
  skill is re-injected if planning continues afterward.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import sys
import tempfile

SKILL_NAME = "plan-brief"
ALT_SKILL_NAME = "plan-task"
PLAN_SKILLS = (SKILL_NAME, ALT_SKILL_NAME)
REMINDER = (
    f"You are in the `plan` facet and have not loaded `{SKILL_NAME}` or `{ALT_SKILL_NAME}` yet. "
    f"Call `skill(name=\"{SKILL_NAME}\")` (or `skill(name=\"{ALT_SKILL_NAME}\")` for a full "
    "reviewed plan) immediately before exploring, brainstorming, answering, or calling any other tool."
)
DENY_REASON = (
    f"Load `{SKILL_NAME}` (`skill(name=\"{SKILL_NAME}\")`) or `{ALT_SKILL_NAME}` "
    f"(`skill(name=\"{ALT_SKILL_NAME}\")`) before calling `write_plan`, and follow its instructions "
    "(including running `grill-me` before drafting)."
)
USER_REF_RE = re.compile(
    r"(?:@s(?:kill)?:plan-(?:task|brief)\b"
    r"|<polytoken-ref\b[^>]*\btype=[\"']skill[\"'][^>]*\bname=[\"']plan-(?:task|brief)[\"'])"
)
PLAN_CMD_RE = re.compile(r"(?:^|\s)/plan(?=\s|$|[.,!?:;])")
EXPLICIT_PLAN_SKILL_CMD_RE = re.compile(
    r"(?:^|\s)(?:[/$]|@s(?:kill)?:)plan-(?:task|brief)(?=\s|$|[.,!?:;])"
)
PLAIN_PLAN_SKILL_RE = re.compile(r"(?<![\w.-])(plan-(?:task|brief))(?![\w.-])")
T3_PLAN_MODE_RE = re.compile(r"(?:^|\n)## T3 Code interaction mode: Plan\b")
T3_INSTRUCTIONS_BLOCK_RE = re.compile(
    r"<t3_code_instructions>.*?</t3_code_instructions>", re.DOTALL
)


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


def skill_path_for(skill_name: str) -> Path | None:
    candidates = (
        Path.home() / ".agents" / "skills" / skill_name / "SKILL.md",
        Path(__file__).resolve().parents[1] / "skills" / skill_name / "SKILL.md",
    )
    for path in candidates:
        if path.is_file():
            return path
    return None


def session_marker_path(prefix: str, session_id: object) -> Path | None:
    if not isinstance(session_id, str) or not session_id.strip():
        return None
    safe_id = re.sub(r"[^A-Za-z0-9_.-]", "_", session_id.strip())
    return Path(tempfile.gettempdir()) / f"{prefix}-{safe_id}"


def load_skill(skill_name: str) -> tuple[Path, str] | None:
    skill_path = skill_path_for(skill_name)
    if skill_path is None:
        return None
    try:
        content = skill_path.read_text().strip()
    except OSError:
        return None
    if not content:
        return None
    return skill_path, content


def strip_t3_instructions(text: str) -> str:
    return T3_INSTRUCTIONS_BLOCK_RE.sub("", text)


def has_explicit_plan_skill_cmd(text: str) -> bool:
    return bool(EXPLICIT_PLAN_SKILL_CMD_RE.search(strip_t3_instructions(text)))


def requested_plain_plan_skill(text: str) -> str | None:
    match = PLAIN_PLAN_SKILL_RE.search(strip_t3_instructions(text))
    return match.group(1) if match else None


def is_claude_codex_plan_mode(payload: dict[str, object], prompt: str) -> bool:
    if payload.get("permission_mode") == "plan":
        return True
    collab = payload.get("collaboration_mode")
    if collab == "plan" or (isinstance(collab, dict) and collab.get("mode") == "plan"):
        return True
    return bool(PLAN_CMD_RE.search(prompt) or T3_PLAN_MODE_RE.search(prompt))


def handle_antigravity(payload: dict[str, object]) -> int:
    if payload.get("hookEventName") != "PreInvocation":
        return emit({})
    if payload.get("invocationNum") != 0:
        return emit({})

    last_input = payload.get("lastUserInput")
    if not isinstance(last_input, str):
        return emit({})
    marker = agy_marker_path(payload)
    if has_explicit_plan_skill_cmd(last_input):
        if marker is not None:
            try:
                marker.parent.mkdir(parents=True, exist_ok=True)
            except OSError:
                pass
            mark_loaded(marker)
        return emit({})
    in_slash_plan = bool(PLAN_CMD_RE.search(last_input))
    in_t3_plan = bool(T3_PLAN_MODE_RE.search(last_input))
    if not (in_slash_plan or in_t3_plan):
        return emit({})

    if is_loaded(marker):
        return emit({})

    target_skill = requested_plain_plan_skill(last_input) or SKILL_NAME
    loaded = load_skill(target_skill)
    if loaded is None:
        return emit({})
    skill_path, content = loaded

    if marker is not None:
        try:
            marker.parent.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass
        mark_loaded(marker)

    reason = (
        "auto-loaded because `/plan` was invoked"
        if in_slash_plan
        else "auto-loaded because T3 Code Plan mode is active"
    )
    message = (
        f"Loaded `{target_skill}` skill from `{skill_path}` ({reason}). "
        "Follow it alongside Plan mode.\n\n"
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


def handle_claude_or_codex(payload: dict[str, object]) -> int:
    event_name = payload.get("hook_event_name")
    marker = session_marker_path("agent-plan-task-injected", payload.get("session_id"))

    if event_name == "SessionStart":
        if payload.get("source") in ("compact", "clear"):
            clear_loaded(marker)
        return emit({})

    if event_name != "UserPromptSubmit":
        return emit({})

    prompt = prompt_text_from_payload(payload)
    if has_explicit_plan_skill_cmd(prompt):
        mark_loaded(marker)
        return emit({})

    if not is_claude_codex_plan_mode(payload, prompt):
        return emit({})

    if is_loaded(marker):
        return emit({})

    target_skill = requested_plain_plan_skill(prompt) or SKILL_NAME
    loaded = load_skill(target_skill)
    if loaded is None:
        return emit({})
    skill_path, content = loaded

    mark_loaded(marker)
    message = (
        f"Loaded `{target_skill}` skill from `{skill_path}` "
        "(auto-loaded because Plan mode is active). Follow it.\n\n"
        f"{content}"
    )
    return emit(
        {
            "hookSpecificOutput": {
                "hookEventName": "UserPromptSubmit",
                "additionalContext": message,
            }
        }
    )


def main() -> int:
    event = os.environ.get("POLYTOKEN_HOOK_EVENT", "")
    if not event:
        payload = read_payload()
        if payload.get("hookEventName"):
            return handle_antigravity(payload)
        if payload.get("hook_event_name"):
            return handle_claude_or_codex(payload)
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
            if skill_name_from_payload(payload) in PLAN_SKILLS:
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
