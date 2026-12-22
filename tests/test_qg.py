"""Tests for agents/skills/quality-gate/qg."""

from __future__ import annotations

from pathlib import Path
import subprocess
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
QG_BIN = REPO_ROOT / "agents" / "skills" / "quality-gate" / "qg"


class QGHelperTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self._tmp.name) / "repo"
        self.repo.mkdir()
        self._jj(["git", "init"])
        self._jj(["config", "set", "--repo", "user.name", "Test User"])
        self._jj(["config", "set", "--repo", "user.email", "test@example.com"])
        (self.repo / "base.txt").write_text("base\n", encoding="utf-8")
        self._jj(["commit", "-m", "Base commit"])
        self.base_id = self._commit_id("@-")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _jj(self, args: list[str]) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["jj", "--no-pager", *args],
            cwd=self.repo,
            capture_output=True,
            text=True,
            check=True,
        )

    def _commit_id(self, rev: str) -> str:
        return self._jj(["log", "--no-graph", "-r", rev, "-T", "commit_id"]).stdout.strip()

    def _qg(self, args: list[str]) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [str(QG_BIN), *args],
            cwd=self.repo,
            capture_output=True,
            text=True,
        )

    def test_check_happy_path_and_dirty_wc(self) -> None:
        (self.repo / "a.txt").write_text("hello\n", encoding="utf-8")
        self._jj(["commit", "-m", "Add a"])
        tip_id = self._commit_id("@-")

        res = self._qg(["check", self.base_id])
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn(f"base: {self.base_id}", res.stdout)
        self.assertIn(f"tip: {tip_id}", res.stdout)
        self.assertIn("commits: 1", res.stdout)
        self.assertIn("Add a", res.stdout)

        # Dirty working copy must fail.
        (self.repo / "dirty.txt").write_text("uncommitted\n", encoding="utf-8")
        bad = self._qg(["check", self.base_id])
        self.assertNotEqual(bad.returncode, 0)
        self.assertIn("not empty", bad.stderr)

    def test_verify_reorg_happy_path_and_catches_dangling_sidestack(self) -> None:
        (self.repo / "a.txt").write_text("one\n", encoding="utf-8")
        self._jj(["commit", "-m", "Add a"])
        (self.repo / "b.txt").write_text("two\n", encoding="utf-8")
        self._jj(["commit", "-m", "Add b"])
        old_tip = self._commit_id("@-")

        # Rebuild as a single clean commit on base without abandoning old_tip yet.
        self._jj(["new", self.base_id])
        self._jj(["restore", "--from", old_tip])
        self._jj(["commit", "-m", "Combined a and b"])
        new_tip = self._commit_id("@-")

        # Dangling side-stack must be rejected.
        dangling = self._qg(["verify-reorg", self.base_id, old_tip])
        self.assertNotEqual(dangling.returncode, 0)
        self.assertIn("single linear head", dangling.stderr)

        # Abandon the pre-reorg side-stack, then verify with a per-commit check
        # that writes a temp file (proving disposable `jj new` doesn't mutate new_tip).
        self._jj(["abandon", f"{self.base_id}..{old_tip} ~ ::{new_tip}"])
        ok = self._qg(
            [
                "verify-reorg",
                self.base_id,
                old_tip,
                "--cmd",
                "test -f a.txt && test -f b.txt && touch .ephemeral-check-artifact",
            ]
        )
        self.assertEqual(ok.returncode, 0, ok.stderr)
        self.assertIn("tree_equivalent:", ok.stdout)
        self.assertIn("per_commit_check: ok (1 commits)", ok.stdout)
        # Confirm new_tip was not mutated and @ is still clean on new_tip.
        self.assertEqual(self._commit_id("@-"), new_tip)
        self.assertEqual(self._qg(["check", self.base_id]).returncode, 0)
        self.assertFalse((self.repo / ".ephemeral-check-artifact").exists())

    def test_verify_reorg_rejects_tree_mismatch(self) -> None:
        (self.repo / "a.txt").write_text("one\n", encoding="utf-8")
        self._jj(["commit", "-m", "Add a"])
        old_tip = self._commit_id("@-")

        (self.repo / "a.txt").write_text("changed\n", encoding="utf-8")
        self._jj(["commit", "-m", "Mutate a"])

        mismatch = self._qg(["verify-reorg", self.base_id, old_tip])
        self.assertNotEqual(mismatch.returncode, 0)
        self.assertIn("tree mismatch", mismatch.stderr)

    def test_dump_range_writes_file_without_diff_on_stdout(self) -> None:
        (self.repo / "a.txt").write_text("secret-diff-payload\n", encoding="utf-8")
        self._jj(["commit", "-m", "Add payload"])
        out_file = Path(self._tmp.name) / "scratch" / "range.txt"

        res = self._qg(["dump-range", self.base_id, "--out", str(out_file)])
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertNotIn("secret-diff-payload", res.stdout)
        self.assertTrue(out_file.is_file())
        content = out_file.read_text(encoding="utf-8")
        self.assertIn("Add payload", content)
        self.assertIn("secret-diff-payload", content)

    def test_concurrent_workspace_with_repo_flag_does_not_fail_or_touch_default(self) -> None:
        # Leave an uncommitted edit in default@ and a sibling workspace on the same base.
        (self.repo / ".git" / "info" / "exclude").write_text(".workspaces/\n", encoding="utf-8")
        (self.repo / ".workspaces").mkdir()
        (self.repo / "operator-wip.txt").write_text("wip\n", encoding="utf-8")
        ws_other = self.repo / ".workspaces" / "other-task"
        ws_mine = self.repo / ".workspaces" / "my-task"
        self._jj(["workspace", "add", "--name", "other-task", "-r", self.base_id, str(ws_other)])
        (ws_other / "other.txt").write_text("other\n", encoding="utf-8")
        subprocess.run(
            ["jj", "--no-pager", "-R", str(ws_other), "commit", "-m", "Other session work"],
            check=True,
            capture_output=True,
            text=True,
        )

        self._jj(["workspace", "add", "--name", "my-task", "-r", self.base_id, str(ws_mine)])
        (ws_mine / "mine.txt").write_text("mine\n", encoding="utf-8")
        subprocess.run(
            ["jj", "--no-pager", "-R", str(ws_mine), "commit", "-m", "My task work"],
            check=True,
            capture_output=True,
            text=True,
        )

        # Running qg from default@ with -R <ws_mine> must succeed despite dirty default@ and ws_other.
        res = self._qg(["check", "-R", str(ws_mine), self.base_id])
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("My task work", res.stdout)
        self.assertEqual((self.repo / "operator-wip.txt").read_text(encoding="utf-8"), "wip\n")


if __name__ == "__main__":
    unittest.main()
