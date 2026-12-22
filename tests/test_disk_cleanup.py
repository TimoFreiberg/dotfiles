from __future__ import annotations

import importlib.machinery
import importlib.util
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


SCRIPT = Path(__file__).parents[1] / "bin" / "disk-cleanup"
LOADER = importlib.machinery.SourceFileLoader("disk_cleanup_bin", str(SCRIPT))
SPEC = importlib.util.spec_from_loader(LOADER.name, LOADER)
assert SPEC
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[LOADER.name] = MODULE
LOADER.exec_module(MODULE)


class DiskCleanupWorkspaceTests(unittest.TestCase):
    def test_harness_in_repo_root_does_not_protect_workspace(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "Varnish"
            ws = repo / ".workspaces" / "old-task"
            ws.mkdir(parents=True)

            cwds = {repo.resolve()}
            self.assertFalse(MODULE.is_harness_near(ws, repo, cwds, []))

    def test_harness_inside_workspace_or_subdir_protects_workspace(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "Varnish"
            ws = repo / ".workspaces" / "active-task"
            sub = ws / "src"
            sub.mkdir(parents=True)

            self.assertTrue(MODULE.is_harness_near(ws, repo, {ws.resolve()}, []))
            self.assertTrue(MODULE.is_harness_near(ws, repo, {sub.resolve()}, []))

    def test_already_forgotten_jj_workspace_is_removed_without_forget(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp)
            repo = src / "Varnish"
            ws = repo / ".workspaces" / "tls-probe"
            (ws / ".jj").mkdir(parents=True)
            plans = repo / ".workspaces" / "plans"
            plans.mkdir(parents=True)

            old_mtime = MODULE.NOW - 4 * MODULE.DAY_SECS
            os.utime(ws, (old_mtime, old_mtime))

            with (
                patch.object(MODULE, "SRC_DIR", src),
                patch.object(MODULE, "get_running_harness_contexts", return_value=({repo.resolve()}, [])),
                patch.object(MODULE.shutil, "which", return_value="/usr/bin/jj"),
                patch.object(MODULE, "is_jj_workspace_forgotten", return_value=True),
                patch.object(MODULE, "run_cmd") as run_cmd_mock,
            ):
                MODULE.clean_workspaces(dry_run=False)

            run_cmd_mock.assert_not_called()
            self.assertFalse(ws.exists())
            self.assertTrue(plans.exists())

    def test_dirty_jj_workspace_is_preserved(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp)
            repo = src / "Varnish"
            ws = repo / ".workspaces" / "wip-task"
            (ws / ".jj").mkdir(parents=True)

            old_mtime = MODULE.NOW - 5 * MODULE.DAY_SECS
            os.utime(ws, (old_mtime, old_mtime))

            with (
                patch.object(MODULE, "SRC_DIR", src),
                patch.object(MODULE, "get_running_harness_contexts", return_value=(set(), [])),
                patch.object(MODULE.shutil, "which", return_value="/usr/bin/jj"),
                patch.object(MODULE, "is_jj_workspace_forgotten", return_value=False),
                patch.object(MODULE, "is_jj_workspace_empty", return_value=False),
                patch.object(MODULE, "run_cmd") as run_cmd_mock,
            ):
                MODULE.clean_workspaces(dry_run=False)

            run_cmd_mock.assert_not_called()
            self.assertTrue(ws.exists())


if __name__ == "__main__":
    unittest.main()
