from __future__ import annotations

import importlib.machinery
import importlib.util
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch


SCRIPT = Path(__file__).parents[1] / "agents" / "hooks" / "ensure-plan-task-skill.py"
LOADER = importlib.machinery.SourceFileLoader("ensure_plan_task_hook", str(SCRIPT))
SPEC = importlib.util.spec_from_loader(LOADER.name, LOADER)
assert SPEC
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[LOADER.name] = MODULE
LOADER.exec_module(MODULE)


class EnsurePlanTaskHookTests(unittest.TestCase):
    def run_hook(self, payload: dict[str, object], env: dict[str, str] | None = None) -> dict[str, object]:
        output = StringIO()
        with patch.dict(os.environ, env or {}, clear=True):
            with patch.object(sys, "stdin", StringIO(json.dumps(payload))):
                with redirect_stdout(output):
                    rc = MODULE.main()
        self.assertEqual(rc, 0)
        return json.loads(output.getvalue())

    def test_antigravity_pre_invocation_injects_plan_brief_by_default_once(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            artifact_dir = Path(tmp) / "artifacts"
            payload = {
                "hookEventName": "PreInvocation",
                "invocationNum": 0,
                "conversationId": "conv-1",
                "artifactDirectoryPath": str(artifact_dir),
                "lastUserInput": "/plan refactor the widget cache",
            }
            first = self.run_hook(payload)
            steps = first["injectSteps"]
            self.assertEqual(len(steps), 1)
            msg = steps[0]["systemMessage"]["systemMessage"]
            self.assertIn("Loaded `plan-brief` skill from `", msg)
            self.assertIn("SKILL.md`", msg)
            self.assertIn("grill-me", msg)

            # Second turn in the same conversation does not re-inject.
            second = self.run_hook(payload)
            self.assertEqual(second, {})

    def test_antigravity_skips_followup_invocations_in_turn(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            payload = {
                "hookEventName": "PreInvocation",
                "invocationNum": 1,
                "conversationId": "conv-2",
                "artifactDirectoryPath": tmp,
                "lastUserInput": "/plan do something",
            }
            self.assertEqual(self.run_hook(payload), {})

    def test_antigravity_ignores_non_plan_prompts_and_explicit_plan_skills(self) -> None:
        prompts = [
            "just fix the typo",
            "/plan-task refactor the cache",
            "/plan-brief refactor the cache",
            "/plan and /plan-task together",
            "/plan and /plan-brief together",
            "/planner check this",
            "look at docs/plan.md",
        ]
        with tempfile.TemporaryDirectory() as tmp:
            for i, text in enumerate(prompts):
                with self.subTest(prompt=text):
                    payload = {
                        "hookEventName": "PreInvocation",
                        "invocationNum": 0,
                        "conversationId": f"conv-skip-{i}",
                        "artifactDirectoryPath": str(Path(tmp) / f"art-{i}"),
                        "lastUserInput": text,
                    }
                    self.assertEqual(self.run_hook(payload), {})

    def test_antigravity_t3_plan_header_and_plain_text_plan_task(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            # Plain-text mention of plan-task in T3 Plan mode injects plan-task (not default plan-brief).
            payload = {
                "hookEventName": "PreInvocation",
                "invocationNum": 0,
                "conversationId": "conv-t3-task",
                "artifactDirectoryPath": tmp,
                "lastUserInput": "<t3_code_instructions>\n## T3 Code interaction mode: Plan\n</t3_code_instructions>\n\nUse plan-task to scope this",
            }
            first = self.run_hook(payload)
            msg = first["injectSteps"][0]["systemMessage"]["systemMessage"]
            self.assertIn("Loaded `plan-task` skill from `", msg)
            # Follow-up turn in the same conversation does not re-inject.
            self.assertEqual(self.run_hook(payload), {})

        with tempfile.TemporaryDirectory() as tmp:
            # Filename containing 'plan-task' does not override default plan-brief injection.
            payload = {
                "hookEventName": "PreInvocation",
                "invocationNum": 0,
                "conversationId": "conv-filename",
                "artifactDirectoryPath": tmp,
                "lastUserInput": "/plan fix ensure-plan-task-skill.py",
            }
            first = self.run_hook(payload)
            msg = first["injectSteps"][0]["systemMessage"]["systemMessage"]
            self.assertIn("Loaded `plan-brief` skill from `", msg)

    def test_claude_codex_user_prompt_submit_and_session_reset(self) -> None:
        sid = "test-cc-session-1"
        try:
            # Default mode non-plan prompt -> no-op
            self.assertEqual(
                self.run_hook(
                    {
                        "hook_event_name": "UserPromptSubmit",
                        "session_id": sid,
                        "permission_mode": "default",
                        "prompt": "fix typo",
                    }
                ),
                {},
            )
            # Plan mode with plain-text plan-task -> injects plan-task
            res = self.run_hook(
                {
                    "hook_event_name": "UserPromptSubmit",
                    "session_id": sid,
                    "permission_mode": "plan",
                    "prompt": "use plan-task for auth refactor",
                }
            )
            out = res["hookSpecificOutput"]
            self.assertEqual(out["hookEventName"], "UserPromptSubmit")
            self.assertIn("Loaded `plan-task` skill from `", out["additionalContext"])
            # Debounced on next turn
            self.assertEqual(
                self.run_hook(
                    {
                        "hook_event_name": "UserPromptSubmit",
                        "session_id": sid,
                        "permission_mode": "plan",
                        "prompt": "continue",
                    }
                ),
                {},
            )
            # SessionStart compact clears marker -> next plan turn injects default plan-brief
            self.assertEqual(
                self.run_hook(
                    {
                        "hook_event_name": "SessionStart",
                        "session_id": sid,
                        "source": "compact",
                    }
                ),
                {},
            )
            res2 = self.run_hook(
                {
                    "hook_event_name": "UserPromptSubmit",
                    "session_id": sid,
                    "permission_mode": "plan",
                    "prompt": "continue after compact",
                }
            )
            self.assertIn("Loaded `plan-brief` skill from `", res2["hookSpecificOutput"]["additionalContext"])
        finally:
            self.run_hook({"hook_event_name": "SessionStart", "session_id": sid, "source": "clear"})

        # Explicit $plan-brief suppresses injection and marks loaded
        sid2 = "test-cc-session-2"
        try:
            self.assertEqual(
                self.run_hook(
                    {
                        "hook_event_name": "UserPromptSubmit",
                        "session_id": sid2,
                        "permission_mode": "plan",
                        "prompt": "$plan-brief scope this",
                    }
                ),
                {},
            )
            self.assertEqual(
                self.run_hook(
                    {
                        "hook_event_name": "UserPromptSubmit",
                        "session_id": sid2,
                        "permission_mode": "plan",
                        "prompt": "next turn",
                    }
                ),
                {},
            )
        finally:
            self.run_hook({"hook_event_name": "SessionStart", "session_id": sid2, "source": "clear"})

    def test_polytoken_pre_model_turn_still_reminds_and_accepts_plan_brief(self) -> None:
        sid = "test-polytoken-session-remind"
        try:
            # Plain-text mention in pre_user_prompt does NOT mark loaded in Polytoken.
            self.run_hook(
                {"prompt": "use plan-brief on ensure-plan-task-skill.py"},
                env={
                    "POLYTOKEN_HOOK_EVENT": "pre_user_prompt",
                    "POLYTOKEN_FACET_NAME": "plan",
                    "POLYTOKEN_SESSION_ID": sid,
                },
            )
            result = self.run_hook(
                {},
                env={
                    "POLYTOKEN_HOOK_EVENT": "pre_model_turn",
                    "POLYTOKEN_FACET_NAME": "plan",
                    "POLYTOKEN_SESSION_ID": sid,
                },
            )
            self.assertEqual(result["outcome"], "proceed")
            self.assertIn("plan-task", result["additional_context"])
            self.assertIn("plan-brief", result["additional_context"])

            # Invoking skill(name="plan-brief") marks loaded and allows write_plan.
            self.run_hook(
                {"tool_name": "skill", "input": {"name": "plan-brief"}},
                env={
                    "POLYTOKEN_HOOK_EVENT": "pre_tool_use",
                    "POLYTOKEN_FACET_NAME": "plan",
                    "POLYTOKEN_SESSION_ID": sid,
                },
            )
            self.assertEqual(
                self.run_hook(
                    {"tool_name": "write_plan"},
                    env={
                        "POLYTOKEN_HOOK_EVENT": "pre_tool_use",
                        "POLYTOKEN_FACET_NAME": "plan",
                        "POLYTOKEN_SESSION_ID": sid,
                    },
                ),
                {"outcome": "allow"},
            )
        finally:
            self.run_hook(
                {},
                env={
                    "POLYTOKEN_HOOK_EVENT": "post_clear",
                    "POLYTOKEN_FACET_NAME": "plan",
                    "POLYTOKEN_SESSION_ID": sid,
                },
            )


if __name__ == "__main__":
    unittest.main()
