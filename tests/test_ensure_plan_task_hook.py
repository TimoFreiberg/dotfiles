from __future__ import annotations

import importlib.machinery
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch


def _load_module(name: str, path: Path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    assert spec
    mod = importlib.util.module_from_spec(spec)
    sys.modules[loader.name] = mod
    loader.exec_module(mod)
    return mod


HOOKS_DIR = Path(__file__).parents[1] / "agents" / "hooks"
PLAN_HOOK = _load_module("ensure_plan_task_hook", HOOKS_DIR / "ensure-plan-task-skill.py")
LOCAL_CTX_HOOK = _load_module("load_local_agent_context_hook", HOOKS_DIR / "load-local-agent-context.py")


class EnsurePlanBriefHookTests(unittest.TestCase):
    def run_hook(self, payload: dict[str, object], env: dict[str, str] | None = None) -> dict[str, object]:
        output = StringIO()
        with patch.dict(os.environ, env or {}, clear=True):
            with patch.object(sys, "stdin", StringIO(json.dumps(payload))):
                with redirect_stdout(output):
                    rc = PLAN_HOOK.main()
        self.assertEqual(rc, 0)
        return json.loads(output.getvalue())

    def test_antigravity_pre_invocation_injects_plan_brief_once(self) -> None:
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

    def test_antigravity_ignores_non_plan_prompts_paths_and_explicit_plan_brief(self) -> None:
        prompts = [
            "just fix the typo",
            "/plan-brief refactor the cache",
            "/plan and /plan-brief together",
            "/planner check this",
            "fix /plan.md heading",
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

    def test_antigravity_t3_plan_header_and_incidental_mention_outside_plan(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            # Incidental mention of /plan-brief outside Plan mode does NOT mark session loaded.
            non_plan = {
                "hookEventName": "PreInvocation",
                "invocationNum": 0,
                "conversationId": "conv-incidental",
                "artifactDirectoryPath": tmp,
                "lastUserInput": "please document /plan-brief syntax in README",
            }
            self.assertEqual(self.run_hook(non_plan), {})

            # Subsequent T3 Plan mode turn still injects plan-brief.
            plan_turn = {
                "hookEventName": "PreInvocation",
                "invocationNum": 0,
                "conversationId": "conv-incidental",
                "artifactDirectoryPath": tmp,
                "lastUserInput": "<t3_code_instructions>\n## T3 Code interaction mode: Plan\n</t3_code_instructions>\n\nScope auth refactor",
            }
            first = self.run_hook(plan_turn)
            msg = first["injectSteps"][0]["systemMessage"]["systemMessage"]
            self.assertIn("Loaded `plan-brief` skill from `", msg)
            self.assertEqual(self.run_hook(plan_turn), {})

    def test_claude_codex_user_prompt_submit_and_session_reset(self) -> None:
        sid = "test-cc-session-1"
        try:
            # Default mode non-plan prompts (including /plan.md and incidental /plan-brief) -> no-op
            for text in ("fix typo", "fix /plan.md heading", "please document /plan-brief syntax"):
                self.assertEqual(
                    self.run_hook(
                        {
                            "hook_event_name": "UserPromptSubmit",
                            "session_id": sid,
                            "permission_mode": "default",
                            "prompt": text,
                        }
                    ),
                    {},
                )
            # Plan mode injects plan-brief
            res = self.run_hook(
                {
                    "hook_event_name": "UserPromptSubmit",
                    "session_id": sid,
                    "permission_mode": "plan",
                    "prompt": "scope auth refactor",
                }
            )
            out = res["hookSpecificOutput"]
            self.assertEqual(out["hookEventName"], "UserPromptSubmit")
            self.assertIn("Loaded `plan-brief` skill from `", out["additionalContext"])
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
            # SessionStart compact clears marker -> next plan turn re-injects plan-brief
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

        # Explicit $plan-brief at start suppresses injection and marks loaded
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

    def test_polytoken_pre_model_turn_reminds_and_accepts_plan_brief(self) -> None:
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


class LoadLocalAgentContextHardeningTests(unittest.TestCase):
    def run_local_ctx(
        self,
        payload: dict[str, object],
        argv: list[str] | None = None,
        env: dict[str, str] | None = None,
    ) -> dict[str, object]:
        output = StringIO()
        merged_env = os.environ.copy()
        merged_env.pop("POLYTOKEN_HOOK_EVENT", None)
        if env:
            merged_env.update(env)
        with patch.dict(os.environ, merged_env, clear=True):
            with patch.object(sys, "stdin", StringIO(json.dumps(payload))):
                with redirect_stdout(output):
                    rc = LOCAL_CTX_HOOK.main(argv or [])
        self.assertEqual(rc, 0)
        return json.loads(output.getvalue())

    def test_rejects_symlink_and_git_tracked_local_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            subprocess.run(["git", "init", "-q", str(repo)], check=True)

            # 1. Symlinked AGENTS.local.md is ignored.
            secret = Path(tmp) / "outside.md"
            secret.write_text("SECRET INSTRUCTIONS")
            local_md = repo / "AGENTS.local.md"
            local_md.symlink_to(secret)
            self.assertEqual(self.run_local_ctx({"cwd": str(repo)}), {})

            # 2. Git-tracked AGENTS.local.md is ignored.
            local_md.unlink()
            local_md.write_text("TRACKED ATTACKER INSTRUCTIONS")
            subprocess.run(["git", "-C", str(repo), "add", "-f", "AGENTS.local.md"], check=True)
            self.assertEqual(self.run_local_ctx({"cwd": str(repo)}), {})

            # 3. Untracked regular AGENTS.local.md is loaded.
            subprocess.run(["git", "-C", str(repo), "rm", "--cached", "-q", "AGENTS.local.md"], check=True)
            res = self.run_local_ctx({"cwd": str(repo)})
            self.assertIn("TRACKED ATTACKER INSTRUCTIONS", res["hookSpecificOutput"]["additionalContext"])

    def test_require_codex_trust_gate(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            (repo / ".git").mkdir()
            (repo / "AGENTS.local.md").write_text("LOCAL RULES")

            codex_home = Path(tmp) / "codex_home"
            codex_home.mkdir()
            cfg = codex_home / "config.toml"
            cfg.write_text('[projects."/some/other/repo"]\ntrust_level = "trusted"\n')

            # Untrusted repo -> empty result
            res_untrusted = self.run_local_ctx(
                {"cwd": str(repo)},
                argv=["--require-codex-trust"],
                env={"CODEX_HOME": str(codex_home)},
            )
            self.assertEqual(res_untrusted, {})

            # Trusted repo -> loads local instructions
            cfg.write_text(f'[projects."{repo.resolve()}"]\ntrust_level = "trusted"\n')
            res_trusted = self.run_local_ctx(
                {"cwd": str(repo)},
                argv=["--require-codex-trust"],
                env={"CODEX_HOME": str(codex_home)},
            )
            self.assertIn("LOCAL RULES", res_trusted["hookSpecificOutput"]["additionalContext"])


if __name__ == "__main__":
    unittest.main()
