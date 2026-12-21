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


SCRIPT = Path(__file__).parents[1] / "agents" / "hooks" / "load-local-agent-context.py"
LOADER = importlib.machinery.SourceFileLoader("local_agent_context_hook", str(SCRIPT))
SPEC = importlib.util.spec_from_loader(LOADER.name, LOADER)
assert SPEC
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[LOADER.name] = MODULE
LOADER.exec_module(MODULE)


class LocalAgentContextHookTests(unittest.TestCase):
    def test_polytoken_events_emit_the_event_specific_context_field(self) -> None:
        expected_fields = {
            "session_start": "additional_context",
            "post_clear": "additional_context",
            "post_compaction": "append_to_output",
        }
        context = "Private repository instructions"

        for event, field in expected_fields.items():
            with self.subTest(event=event):
                output = StringIO()
                with patch.dict(os.environ, {"POLYTOKEN_HOOK_EVENT": event}):
                    with redirect_stdout(output):
                        MODULE.emit(context)
                self.assertEqual(
                    json.loads(output.getvalue()),
                    {"outcome": "allow", field: context},
                )

    def test_post_compaction_without_context_emits_allow_only(self) -> None:
        output = StringIO()
        with patch.dict(os.environ, {"POLYTOKEN_HOOK_EVENT": "post_compaction"}):
            with redirect_stdout(output):
                MODULE.emit(None)
        self.assertEqual(json.loads(output.getvalue()), {"outcome": "allow"})

    def test_non_polytoken_hook_output_remains_compatible(self) -> None:
        context = "Private repository instructions"
        output = StringIO()
        with patch.dict(os.environ, {}, clear=True):
            with redirect_stdout(output):
                MODULE.emit(context)
        self.assertEqual(
            json.loads(output.getvalue()),
            {
                "hookSpecificOutput": {
                    "hookEventName": "SessionStart",
                    "additionalContext": context,
                }
            },
        )

    def test_antigravity_session_start_emits_inject_steps(self) -> None:
        context = "Private repository instructions"
        payload = {
            "conversationId": "conv-123",
            "hookEventName": "SessionStart",
            "workspacePaths": ["/tmp/repo"],
            "cwd": "/tmp/repo",
        }
        output = StringIO()
        with patch.dict(os.environ, {}, clear=True):
            with redirect_stdout(output):
                MODULE.emit(context, payload)
        self.assertEqual(
            json.loads(output.getvalue()),
            {
                "injectSteps": [
                    {
                        "systemMessage": {
                            "systemMessage": context,
                        }
                    }
                ]
            },
        )

    def test_antigravity_without_context_emits_empty_object(self) -> None:
        payload = {
            "conversationId": "conv-123",
            "hookEventName": "SessionStart",
            "workspacePaths": ["/tmp/repo"],
        }
        output = StringIO()
        with patch.dict(os.environ, {}, clear=True):
            with redirect_stdout(output):
                MODULE.emit(None, payload)
        self.assertEqual(json.loads(output.getvalue()), {})

    def test_antigravity_main_loads_from_workspace_paths(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo_a = root / "repo-a"
            repo_b = root / "repo-b"
            (repo_a / ".git").mkdir(parents=True)
            (repo_b / ".git").mkdir(parents=True)
            (repo_a / "AGENTS.local.md").write_text("Repo A local notes\n")
            (repo_b / "AGENTS.local.md").write_text("Repo B local notes\n")

            payload = {
                "conversationId": "conv-123",
                "hookEventName": "SessionStart",
                "workspacePaths": [str(repo_a), str(repo_b)],
            }
            output = StringIO()
            with patch.dict(os.environ, {}, clear=True):
                with patch.object(sys, "stdin", StringIO(json.dumps(payload))):
                    with redirect_stdout(output):
                        rc = MODULE.main()
            self.assertEqual(rc, 0)
            result = json.loads(output.getvalue())
            steps = result["injectSteps"]
            self.assertEqual(len(steps), 1)
            msg = steps[0]["systemMessage"]["systemMessage"]
            self.assertIn("Repo A local notes", msg)
            self.assertIn("Repo B local notes", msg)
            self.assertIn(str((repo_a / "AGENTS.local.md").resolve()), msg)
            self.assertIn(str((repo_b / "AGENTS.local.md").resolve()), msg)

    def test_secondary_jj_workspace_resolves_main_repo_root(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            main_repo = root / "main-repo"
            (main_repo / ".jj" / "repo").mkdir(parents=True)
            (main_repo / "AGENTS.local.md").write_text("Main repo local rules\n")

            ws = main_repo / ".workspaces" / "feature-a"
            nested = ws / "src" / "sub"
            nested.mkdir(parents=True)
            (ws / ".jj").mkdir(parents=True)
            (ws / ".jj" / "repo").write_text("../../../.jj/repo")

            self.assertEqual(MODULE.repo_root(nested), main_repo.resolve())
            loaded = MODULE.load_context(MODULE.repo_root(nested))
            self.assertIsNotNone(loaded)
            assert loaded is not None
            self.assertIn("Main repo local rules", loaded[0])


if __name__ == "__main__":
    unittest.main()
