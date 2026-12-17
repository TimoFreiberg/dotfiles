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

    def test_antigravity_pre_invocation_injects_plan_task_once(self) -> None:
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
            self.assertIn("Loaded `plan-task` skill from `", msg)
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

    def test_antigravity_ignores_non_plan_prompts_and_explicit_plan_task(self) -> None:
        prompts = [
            "just fix the typo",
            "/plan-task refactor the cache",
            "/plan and /plan-task together",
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

    def test_polytoken_pre_model_turn_still_reminds(self) -> None:
        result = self.run_hook(
            {},
            env={
                "POLYTOKEN_HOOK_EVENT": "pre_model_turn",
                "POLYTOKEN_FACET_NAME": "plan",
                "POLYTOKEN_SESSION_ID": "test-polytoken-session-remind",
            },
        )
        self.assertEqual(result["outcome"], "proceed")
        self.assertIn("plan-task", result["additional_context"])


if __name__ == "__main__":
    unittest.main()
