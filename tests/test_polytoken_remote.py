import importlib.machinery
import contextlib
import io
import importlib.util
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from datetime import datetime, timezone
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bin"))
import polytoken_remote_archive as archive

loader = importlib.machinery.SourceFileLoader("polytoken_remote", str(ROOT / "bin/polytoken-remote"))
spec = importlib.util.spec_from_loader(loader.name, loader)
remote = importlib.util.module_from_spec(spec)
loader.exec_module(remote)


@unittest.skipUnless(shutil.which("rsync"), "rsync is required")
class ArchiveTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.data = root / "local"
        self.source = root / "remote sessions"
        self.source.mkdir()
        self.original_run = subprocess.run
        self.patch = mock.patch.object(archive.subprocess, "run", side_effect=self.local_rsync)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.valid = lambda sid: bool(re.fullmatch(r"[0-9a-z]{6}-[A-Za-z0-9_-]+", sid))
        self.host = "test"
        self.server = "test"
        self.archive = archive.archive_root(self.data, self.host)
        self.state = archive.state_root(self.data, self.host)

    def local_rsync(self, command, **kwargs):
        # Exercise real rsync locally while leaving SSH and user data untouched.
        args = command.copy()
        index = args.index("-e")
        del args[index:index + 2]
        args[-2] = shlex.split(args[-2].split(":", 1)[1])[0]
        return self.original_run(args, **kwargs)

    def session(self, sid="abcdef-test", log=b"first\n", date="2020-01-01T00:00:00Z"):
        path = self.source / sid
        path.mkdir(exist_ok=True)
        (path / "log.jsonl").write_bytes(log)
        (path / "session.json").write_text(json.dumps({"last_activity_at": date}))
        return path

    def sync(self, sid=None):
        return archive.sync(self.data, self.host, self.server,
                            lambda: ("fixture", [], str(self.source)), self.valid, sid)

    def test_additive_incremental_safe_and_failure_status(self):
        source = self.session()
        (source / "CrEdEnTiAl.json").write_text("secret")
        (source / "escape").symlink_to(self.source.parent)
        (source / "nested").mkdir()
        (source / "nested" / "token-CREDENTIAL.txt").write_text("secret")
        self.assertGreater(self.sync(), 0)
        dest = self.archive / source.name
        self.assertEqual((dest / "log.jsonl").read_bytes(), b"first\n")
        self.assertEqual(dest.stat().st_mode & 0o777, 0o700)
        self.assertEqual((dest / "log.jsonl").stat().st_mode & 0o777, 0o600)
        self.assertFalse((dest / "CrEdEnTiAl.json").exists())
        self.assertFalse((dest / "escape").exists())
        self.assertFalse((self.state / "stage" / source.name / "nested" / "token-CREDENTIAL.txt").exists())
        self.assertEqual(self.sync(), 0)
        (source / "log.jsonl").write_bytes(b"first\nsecond\n")
        self.sync()
        self.assertEqual((dest / "log.jsonl").read_bytes(), b"first\nsecond\n")
        (source / "log.jsonl").write_bytes(b"first\n")
        self.sync()
        self.assertEqual((dest / "log.jsonl").read_bytes(), b"first\nsecond\n")
        (source / "log.jsonl").write_bytes(b"other\nmore\n")
        with self.assertRaisesRegex(RuntimeError, "Divergent"):
            self.sync()
        self.assertEqual((dest / "log.jsonl").read_bytes(), b"first\nsecond\n")
        status = json.loads((self.state / "status.json").read_text())
        self.assertIn("Divergent", status["last_error"])
        self.assertTrue(status["last_success"])
        shutil.rmtree(source)
        self.sync()
        self.assertTrue(dest.is_dir())
        self.assertIsNone(json.loads((self.state / "status.json").read_text())["last_error"])

    def test_forget_prune_and_single_session(self):
        self.session()
        self.session("abcdef-next", date="2999-01-01T00:00:00Z")
        self.sync("abcdef-test")
        self.assertFalse((self.archive / "abcdef-next").exists())
        self.sync()
        self.assertEqual(archive.prune(self.data, self.host, self.server, 180, True, self.valid), ["abcdef-test"])
        self.assertTrue((self.archive / "abcdef-test").exists())
        self.assertEqual(archive.prune(self.data, self.host, self.server, 180, False, self.valid), ["abcdef-test"])
        self.sync()
        self.assertFalse((self.archive / "abcdef-test").exists())
        self.assertFalse((self.state / "stage" / "abcdef-test").exists())
        with self.assertRaisesRegex(RuntimeError, "forgotten"):
            self.sync("abcdef-test")
        archive.forget(self.data, self.host, self.server, "abcdef-next")
        self.sync()
        self.assertFalse((self.archive / "abcdef-next").exists())
        self.assertTrue((self.source / "abcdef-next").exists())

    def test_sync_finishes_interrupted_forget_before_network_access(self):
        self.session()
        self.sync()
        tombstones = self.state / "tombstones"
        (tombstones / "abcdef-test").write_text("forgotten")
        with self.assertRaisesRegex(RuntimeError, "offline"):
            archive.sync(self.data, self.host, self.server,
                         lambda: (_ for _ in ()).throw(RuntimeError("offline")), self.valid)
        self.assertFalse((self.archive / "abcdef-test").exists())
        self.assertFalse((self.state / "stage" / "abcdef-test").exists())

    def test_overlap_forget_waits_for_sync_and_prevents_reimport(self):
        self.session()
        entered = threading.Event()
        release = threading.Event()
        errors = []

        def slow_rsync(command, **kwargs):
            entered.set()
            if not release.wait(5):
                raise RuntimeError("fixture timed out")
            return self.local_rsync(command, **kwargs)

        def run(action):
            try:
                action()
            except Exception as exc:
                errors.append(exc)

        with mock.patch.object(archive.subprocess, "run", side_effect=slow_rsync):
            pull = threading.Thread(target=run, args=(self.sync,))
            pull.start()
            self.assertTrue(entered.wait(5))
            forget = threading.Thread(target=run, args=(lambda: archive.forget(
                self.data, self.host, self.server, "abcdef-test"),))
            forget.start()
            release.set()
            pull.join(5)
            forget.join(5)
            self.assertFalse(pull.is_alive())
            self.assertFalse(forget.is_alive())
        self.assertEqual(errors, [])
        self.sync()
        self.assertFalse((self.archive / "abcdef-test").exists())
        self.assertFalse((self.state / "stage" / "abcdef-test").exists())

    def test_single_session_does_not_follow_remote_directory_symlink(self):
        outside = Path(self.tmp.name) / "outside"
        outside.mkdir()
        (outside / "log.jsonl").write_text("must not copy")
        (self.source / "abcdef-link").symlink_to(outside, target_is_directory=True)
        with self.assertRaisesRegex(RuntimeError, "not found"):
            self.sync("abcdef-link")
        self.assertFalse((self.archive / "abcdef-link").exists())

    def test_failed_transfer_does_not_change_archive(self):
        source = self.session()
        self.sync()
        saved = (self.archive / source.name / "log.jsonl").read_bytes()
        (source / "log.jsonl").write_bytes(b"new remote contents")
        failure = subprocess.CompletedProcess([], 12, "", "connection lost")
        with mock.patch.object(archive.subprocess, "run", return_value=failure):
            with self.assertRaisesRegex(RuntimeError, "connection lost"):
                self.sync()
        self.assertEqual((self.archive / source.name / "log.jsonl").read_bytes(), saved)
        self.assertIn("connection lost", json.loads((self.state / "status.json").read_text())["last_error"])

    def test_checksum_detects_same_size_and_timestamp_divergence(self):
        source = self.session(log=b"first\n")
        self.sync()
        log = source / "log.jsonl"
        timestamp = log.stat().st_mtime_ns
        log.write_bytes(b"other\n")
        os.utime(log, ns=(timestamp, timestamp))
        with self.assertRaisesRegex(RuntimeError, "Divergent"):
            self.sync()
        self.assertEqual((self.archive / source.name / "log.jsonl").read_bytes(), b"first\n")

    def test_failure_identity_and_symlink_protection(self):
        self.session()
        self.sync()
        with self.assertRaisesRegex(ValueError, "already belongs"):
            archive.forget(self.data, self.host, "another", "abcdef-test")
        outside = Path(self.tmp.name) / "outside"
        outside.mkdir()
        victim = outside / "log.jsonl"
        victim.write_text("safe")
        dest = self.archive / "abcdef-test" / "log.jsonl"
        dest.unlink()
        dest.symlink_to(victim)
        with self.assertRaisesRegex(RuntimeError, "unsafe"):
            self.sync()
        self.assertEqual(victim.read_text(), "safe")
        with self.assertRaises(RuntimeError):
            archive.sync(self.data, self.host, self.server,
                         lambda: (_ for _ in ()).throw(RuntimeError("offline")), self.valid)
        self.assertIn("offline", json.loads((self.state / "status.json").read_text())["last_error"])


    def test_rollback_and_divergence_do_not_regress_prune_activity(self):
        source = self.session(log=b"newer transcript\n", date="2999-01-01T00:00:00Z")
        self.sync()
        (source / "log.jsonl").write_bytes(b"old\n")
        (source / "session.json").write_text(json.dumps({"last_activity_at": "2020-01-01T00:00:00Z"}))
        with self.assertRaisesRegex(RuntimeError, "Divergent"):
            self.sync()
        for dry_run in (True, False):
            self.assertEqual(archive.prune(self.data, self.host, self.server, 180, dry_run, self.valid), [])
        self.assertEqual((self.archive / source.name / "log.jsonl").read_bytes(), b"newer transcript\n")
        self.assertFalse((self.state / "tombstones" / source.name).exists())
        (source / "log.jsonl").write_bytes(b"newer")
        self.sync()
        self.assertEqual(archive.prune(self.data, self.host, self.server, 180, False, self.valid), [])

    def test_managed_ancestor_symlinks_never_touch_sentinels(self):
        self.session()
        self.sync()
        outside = Path(self.tmp.name) / "outside"
        outside.mkdir()
        victim = outside / self.host / "abcdef-test"
        victim.mkdir(parents=True)
        sentinel = victim / "sentinel"
        sentinel.write_text("safe")
        archive_parent = self.archive.parent
        shutil.rmtree(archive_parent)
        archive_parent.symlink_to(outside, target_is_directory=True)
        for action in (self.sync, lambda: archive.forget(self.data, self.host, self.server, "abcdef-test"),
                       lambda: archive.prune(self.data, self.host, self.server, 180, False, self.valid)):
            with self.assertRaisesRegex(ValueError, "symlink"):
                action()
            self.assertEqual(sentinel.read_text(), "safe")
        # Interrupted forget cleanup must not traverse the archive ancestor either.
        (self.state / "tombstones" / "abcdef-test").write_text("forgotten")
        with self.assertRaisesRegex(ValueError, "symlink"):
            self.sync()
        self.assertEqual(sentinel.read_text(), "safe")
        archive_parent.unlink()
        sync_parent = self.state.parent
        shutil.rmtree(sync_parent)
        sync_parent.symlink_to(outside, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "symlink"):
            self.sync()
        self.assertEqual(sentinel.read_text(), "safe")

    def test_stage_symlink_blocks_sync_and_interrupted_forget(self):
        self.session()
        self.sync()
        outside = Path(self.tmp.name) / "stage-outside"
        victim = outside / "abcdef-test"
        victim.mkdir(parents=True)
        sentinel = victim / "sentinel"
        sentinel.write_text("safe")
        stage = self.state / "stage"
        shutil.rmtree(stage)
        stage.symlink_to(outside, target_is_directory=True)
        (self.state / "tombstones" / "abcdef-test").write_text("forgotten")
        for action in (self.sync, lambda: archive.forget(self.data, self.host, self.server, "abcdef-test")):
            with self.assertRaisesRegex(ValueError, "symlink"):
                action()
            self.assertEqual(sentinel.read_text(), "safe")

    def test_single_success_preserves_full_failure_and_source_binding(self):
        self.session()
        self.sync()
        with self.assertRaisesRegex(RuntimeError, "offline"):
            archive.sync(self.data, self.host, self.server,
                         lambda: (_ for _ in ()).throw(RuntimeError("offline")), self.valid)
        self.sync("abcdef-test")
        self.assertIn("offline", json.loads((self.state / "status.json").read_text())["last_error"])
        self.assertEqual(json.loads((self.state / "single-status.json").read_text())["session_id"], "abcdef-test")
        with self.assertRaisesRegex(ValueError, "different SSH source"):
            archive.sync(self.data, self.host, self.server, lambda: ("other", [], str(self.source)), self.valid)

    def test_background_requests_coalesce_and_run_pending(self):
        self.session()
        entered, release = threading.Event(), threading.Event()
        calls, results = [], []
        def slow(command, **kwargs):
            calls.append(1)
            if len(calls) == 1:
                entered.set()
                self.assertTrue(release.wait(5))
            return self.local_rsync(command, **kwargs)
        def run():
            results.append(archive.sync(self.data, self.host, self.server,
                           lambda: ("fixture", [], str(self.source)), self.valid, background=True))
        with mock.patch.object(archive.subprocess, "run", side_effect=slow):
            first = threading.Thread(target=run)
            first.start()
            self.assertTrue(entered.wait(5))
            second = threading.Thread(target=run)
            second.start()
            # Wait until the second request has acquired the queue lock.
            with (self.state / "pending-lock").open("a+") as queue:
                import fcntl
                for _ in range(1000):
                    try:
                        fcntl.flock(queue, fcntl.LOCK_EX | fcntl.LOCK_NB)
                        fcntl.flock(queue, fcntl.LOCK_UN)
                    except BlockingIOError:
                        break
                    threading.Event().wait(0.001)
                else:
                    self.fail("pending request did not acquire queue lock")
            third = threading.Thread(target=run)
            third.start()
            third.join(5)
            self.assertFalse(third.is_alive())
            release.set()
            first.join(5)
            second.join(5)
        self.assertFalse(first.is_alive())
        self.assertFalse(second.is_alive())
        self.assertEqual(len(calls), 2)
        self.assertEqual(results.count(None), 1)

    def test_fast_automatic_sync_defers_same_timestamp_divergence_until_deep_check(self):
        source = self.session(log=b"first\n")
        self.sync()
        log = source / "log.jsonl"
        timestamp = log.stat().st_mtime_ns
        log.write_bytes(b"other\n")
        os.utime(log, ns=(timestamp, timestamp))
        self.assertEqual(archive.sync(self.data, self.host, self.server,
                         lambda: ("fixture", [], str(self.source)), self.valid, background=True), 0)
        with self.assertRaisesRegex(RuntimeError, "Divergent"):
            self.sync()
        self.assertEqual((self.archive / source.name / "log.jsonl").read_bytes(), b"first\n")

    def test_targeted_divergence_forces_deep_full_retry_before_prune(self):
        source = self.session()
        log = source / "log.jsonl"
        marker = self.state / "uncertain" / source.name
        with mock.patch.object(archive, "datetime", wraps=datetime) as clock:
            clock.now.return_value = datetime(2022, 1, 1, tzinfo=timezone.utc)
            self.sync()
            timestamp = log.stat().st_mtime_ns
            log.write_bytes(b"other\n")
            os.utime(log, ns=(timestamp, timestamp))
            with self.assertRaisesRegex(RuntimeError, "Divergent"):
                self.sync(source.name)
            (source / "session.json").write_text('{"last_activity_at":"2023-01-01T00:00:00Z"}')
            clock.now.return_value = datetime(2026, 1, 1, tzinfo=timezone.utc)
            with self.assertRaisesRegex(RuntimeError, "Divergent"):
                archive.sync(self.data, self.host, self.server,
                             lambda: ("fixture", [], str(self.source)), self.valid, background=True)
            self.assertTrue(marker.exists())
            self.assertEqual(archive.prune(self.data, self.host, self.server, 180, False, self.valid), [])
            log.write_bytes(b"first\n")
            os.utime(log, ns=(timestamp, timestamp))
            archive.sync(self.data, self.host, self.server,
                         lambda: ("fixture", [], str(self.source)), self.valid, background=True)
            self.assertFalse(marker.exists())

    def test_shorter_transcript_then_same_stat_divergence_forces_deep_retry(self):
        source = self.session(log=b"first\n")
        self.sync()
        log = source / "log.jsonl"
        timestamp = log.stat().st_mtime_ns
        log.write_bytes(b"fir")
        self.sync(source.name)
        marker = self.state / "uncertain" / source.name
        self.assertTrue(json.loads(marker.read_text())["verify_needed"])
        log.write_bytes(b"other\n")
        os.utime(log, ns=(timestamp, timestamp))
        with self.assertRaisesRegex(RuntimeError, "Divergent"):
            archive.sync(self.data, self.host, self.server,
                         lambda: ("fixture", [], str(self.source)), self.valid, background=True)
        self.assertTrue(marker.exists())

    def test_fast_pull_cannot_clear_existing_uncertainty(self):
        source = self.session()
        marker = self.state / "uncertain" / source.name
        with mock.patch.object(archive, "datetime", wraps=datetime) as clock:
            clock.now.return_value = datetime(2022, 1, 1, tzinfo=timezone.utc)
            self.sync()
            (source / "log.jsonl").write_bytes(b"first\nsecond\n")
            self.sync()
            self.assertFalse(json.loads(marker.read_text())["verify_needed"])
            (source / "session.json").write_text('{"last_activity_at":"2023-01-01T00:00:00Z"}')
            archive.sync(self.data, self.host, self.server,
                         lambda: ("fixture", [], str(self.source)), self.valid, background=True)
            self.assertTrue(marker.exists())
            self.sync()
            self.assertFalse(marker.exists())

    def test_fast_pull_retains_protection_when_remote_and_stage_differ(self):
        source = self.session()
        marker = self.state / "uncertain" / source.name
        log = source / "log.jsonl"
        with mock.patch.object(archive, "datetime", wraps=datetime) as clock:
            clock.now.return_value = datetime(2022, 1, 1, tzinfo=timezone.utc)
            self.sync()
            log.write_bytes(b"first\nsecond\n")
            self.sync()
            timestamp = log.stat().st_mtime_ns
            log.write_bytes(b"other\nsecond\n")
            os.utime(log, ns=(timestamp, timestamp))
            (source / "session.json").write_text('{"last_activity_at":"2023-01-01T00:00:00Z"}')
            clock.now.return_value = datetime(2026, 1, 1, tzinfo=timezone.utc)
            # Keep the daily check from masking the fast-path behavior.
            status = self.state / "status.json"
            data = json.loads(status.read_text())
            data["last_deep"] = clock.now.return_value.isoformat()
            status.write_text(json.dumps(data))
            archive.sync(self.data, self.host, self.server,
                         lambda: ("fixture", [], str(self.source)), self.valid, background=True)
            self.assertTrue(marker.exists())
            self.assertEqual(archive.prune(self.data, self.host, self.server, 180, False, self.valid), [])
            with self.assertRaisesRegex(RuntimeError, "Divergent"):
                self.sync()
            self.assertTrue(marker.exists())

    def test_missing_mismatch_does_not_force_deep_until_it_reappears(self):
        source = self.session()
        self.sync()
        log = source / "log.jsonl"
        log.write_bytes(b"other\n")
        with self.assertRaisesRegex(RuntimeError, "Divergent"):
            self.sync(source.name)
        shutil.rmtree(source)
        commands = []
        def record(command, **kwargs):
            commands.append(command.copy())
            return self.local_rsync(command, **kwargs)
        with mock.patch.object(archive.subprocess, "run", side_effect=record):
            for _ in range(2):
                archive.sync(self.data, self.host, self.server,
                             lambda: ("fixture", [], str(self.source)), self.valid, background=True)
            self.assertIn("-rt", commands[-1])
            self.session(log=b"other\n")
            with self.assertRaisesRegex(RuntimeError, "Divergent"):
                archive.sync(self.data, self.host, self.server,
                             lambda: ("fixture", [], str(self.source)), self.valid, background=True)
        self.assertIn("-rt", commands[-2])
        self.assertIn("-rtc", commands[-1])

    def test_fifo_metadata_does_not_block_archive_or_prune(self):
        source = self.session()
        self.sync()
        metadata = self.archive / source.name / "session.json"
        metadata.unlink()
        os.mkfifo(metadata)
        stage_metadata = self.state / "stage" / source.name / "session.json"
        stage_metadata.unlink()
        os.mkfifo(stage_metadata)
        results = []
        def run():
            try:
                results.append(archive.copy_archive(
                    self.state / "stage", self.archive, self.valid, self.state / "tombstones",
                    self.state / "uncertain", self.state / "observed"))
                results.append(archive.prune(self.data, self.host, self.server, 180, False, self.valid))
            except Exception as exc:
                results.append(exc)
        worker = threading.Thread(target=run, daemon=True)
        worker.start()
        worker.join(2)
        self.assertFalse(worker.is_alive(), "FIFO metadata blocked archive processing")
        self.assertEqual(results[-1], [])
        self.assertFalse(any(isinstance(value, Exception) for value in results))

    def test_prune_skips_malformed_metadata_and_uses_created_at(self):
        for sid in ("abcdef-bad", "abcdef-naive", "abcdef-link", "abcdef-created"):
            self.session(sid)
        self.sync()
        (self.archive / "abcdef-bad" / "session.json").write_text("{")
        (self.archive / "abcdef-naive" / "session.json").write_text('{"last_activity_at":"2020-01-01T00:00:00"}')
        link = self.archive / "abcdef-link" / "session.json"
        link.unlink()
        link.symlink_to(self.source / "abcdef-link" / "session.json")
        (self.archive / "abcdef-created" / "session.json").write_text('{"created_at":"2020-01-01T00:00:00Z"}')
        self.assertEqual(archive.prune(self.data, self.host, self.server, 180, True, self.valid), ["abcdef-created"])
        self.assertEqual(archive.prune(self.data, self.host, self.server, 180, False, self.valid), ["abcdef-created"])

    def test_uncertain_appends_and_rollbacks_are_not_pruned(self):
        source = self.session()
        self.sync()
        log = source / "log.jsonl"
        metadata = source / "session.json"
        log.write_bytes(b"first\nsecond\n")
        metadata.write_text('{"last_activity_at":"invalid"}')
        self.sync()
        marker = self.state / "uncertain" / source.name
        self.assertTrue(marker.exists())
        for dry_run in (True, False):
            self.assertEqual(archive.prune(self.data, self.host, self.server, 180, dry_run, self.valid), [])
        metadata.write_text('{"last_activity_at":"2020-01-01T00:00:00Z"}')
        self.sync()
        self.assertTrue(marker.exists())
        metadata.write_text('{"last_activity_at":"2021-01-01T00:00:00Z"}')
        self.sync()
        self.assertTrue(marker.exists())
        metadata.write_text('{"last_activity_at":"2999-01-01T00:00:00Z"}')
        self.sync()
        self.assertFalse(marker.exists())
        log.write_bytes(b"first\n")
        self.sync()
        self.assertTrue(marker.exists())
        self.assertEqual(archive.prune(self.data, self.host, self.server, 180, False, self.valid), [])

    def test_historical_increase_does_not_validate_appended_history(self):
        source = self.session()
        self.sync()
        (source / "log.jsonl").write_bytes(b"first\nsecond\n")
        (source / "session.json").write_text('{"last_activity_at":"2021-01-01T00:00:00Z"}')
        self.sync()
        self.assertTrue((self.state / "uncertain" / source.name).exists())
        self.assertEqual(archive.prune(self.data, self.host, self.server, 180, False, self.valid), [])

    def test_recent_activity_allows_a_valid_append(self):
        source = self.session()
        self.sync()
        (source / "log.jsonl").write_bytes(b"first\nsecond\n")
        (source / "session.json").write_text('{"last_activity_at":"2999-01-01T00:00:00Z"}')
        self.sync()
        self.assertFalse((self.state / "uncertain" / source.name).exists())
        self.assertEqual((self.archive / source.name / "log.jsonl").read_bytes(), b"first\nsecond\n")

    def test_invalid_local_metadata_can_be_repaired(self):
        source = self.session()
        self.sync()
        local_metadata = self.archive / source.name / "session.json"
        local_metadata.write_text('{"last_activity_at":"invalid"}')
        self.sync()
        self.assertEqual(archive.activity(local_metadata), archive.activity(source / "session.json"))
        self.assertFalse((self.state / "uncertain" / source.name).exists())

    def test_interrupted_copy_preserves_uncertainty(self):
        source = self.session()
        self.sync()
        (source / "log.jsonl").write_bytes(b"first\nsecond\n")
        original = archive.os.replace
        def interrupted(src, dst):
            if Path(dst) == self.archive / source.name / "log.jsonl":
                original(src, dst)
                raise OSError("interrupted")
            return original(src, dst)
        with mock.patch.object(archive.os, "replace", side_effect=interrupted):
            with self.assertRaisesRegex(OSError, "interrupted"):
                self.sync()
        self.sync()
        self.assertTrue((self.state / "uncertain" / source.name).exists())
        self.assertEqual(archive.prune(self.data, self.host, self.server, 180, False, self.valid), [])

    def exercise_later_unverified_append(self, interrupted, new_transcript=False):
        source = self.session(log=b"a", date="2020-01-01T00:00:00Z")
        log = source / "log.jsonl"
        metadata = source / "session.json"
        marker = self.state / "uncertain" / source.name
        with mock.patch.object(archive, "datetime", wraps=datetime) as clock:
            clock.now.return_value = datetime(2022, 1, 1, tzinfo=timezone.utc)
            self.sync()
            with mock.patch.object(archive, "atomic_write", wraps=archive.atomic_write) as writes:
                self.sync()
                self.assertNotIn(marker, [call.args[0] for call in writes.call_args_list])
            log.write_bytes(b"ab")
            self.sync()
            self.assertEqual(json.loads(marker.read_text())["since"], "2022-01-01T00:00:00+00:00")
            clock.now.return_value = datetime(2025, 1, 1, tzinfo=timezone.utc)
            with mock.patch.object(archive, "atomic_write", wraps=archive.atomic_write) as writes:
                self.sync()
                self.assertNotIn(marker, [call.args[0] for call in writes.call_args_list])
            clock.now.return_value = datetime(2026, 1, 1, tzinfo=timezone.utc)
            if new_transcript:
                log = source / "new.jsonl"
            log.write_bytes(b"abc")
            metadata.write_text('{"last_activity_at":"2023-01-01T00:00:00Z"}')
            if interrupted:
                original = archive.os.replace
                def interrupt_after_replace(src, dst):
                    original(src, dst)
                    if Path(dst) == self.archive / source.name / "log.jsonl":
                        raise OSError("interrupted")
                with mock.patch.object(archive.os, "replace", side_effect=interrupt_after_replace):
                    with self.assertRaisesRegex(OSError, "interrupted"):
                        self.sync()
            else:
                self.sync()
            self.assertEqual(json.loads(marker.read_text())["since"], "2026-01-01T00:00:00+00:00")
            self.sync()
            self.assertTrue(marker.exists())
            self.assertEqual((self.archive / source.name / log.name).read_bytes(), b"abc")
            self.assertEqual(archive.prune(self.data, self.host, self.server, 180, False, self.valid), [])

    def test_later_unverified_append_advances_protection(self):
        self.exercise_later_unverified_append(interrupted=False)

    def test_interrupted_later_unverified_append_advances_protection(self):
        self.exercise_later_unverified_append(interrupted=True)

    def test_new_unverified_transcript_advances_protection(self):
        self.exercise_later_unverified_append(interrupted=False, new_transcript=True)

    def test_uncertain_or_deleted_session_does_not_force_deep_sync(self):
        source = self.session()
        self.sync()
        (source / "log.jsonl").write_bytes(b"first\nsecond\n")
        self.sync()
        marker = self.state / "uncertain" / source.name
        self.assertTrue(marker.exists())
        commands = []
        def record(command, **kwargs):
            commands.append(command)
            return self.local_rsync(command, **kwargs)
        with mock.patch.object(archive.subprocess, "run", side_effect=record):
            for deleted in (False, True):
                if deleted:
                    shutil.rmtree(source)
                archive.sync(self.data, self.host, self.server,
                             lambda: ("fixture", [], str(self.source)), self.valid, background=True)
                self.assertIn("-rt", commands[-1])
                self.assertNotIn("-rtc", commands[-1])
                self.assertTrue(marker.exists())
                self.assertEqual(archive.prune(self.data, self.host, self.server, 180, False, self.valid), [])

    def test_background_retry_after_divergence_uses_checksums(self):
        source = self.session()
        self.sync()
        log = source / "log.jsonl"
        timestamp = log.stat().st_mtime_ns
        log.write_bytes(b"other\n")
        os.utime(log, ns=(timestamp, timestamp))
        with self.assertRaisesRegex(RuntimeError, "Divergent"):
            self.sync()
        with self.assertRaisesRegex(RuntimeError, "Divergent"):
            archive.sync(self.data, self.host, self.server,
                         lambda: ("fixture", [], str(self.source)), self.valid, background=True)
        self.assertIn("Divergent", json.loads((self.state / "status.json").read_text())["last_error"])
        failure = subprocess.CompletedProcess([], 12, "", "connection lost")
        with mock.patch.object(archive.subprocess, "run", return_value=failure):
            with self.assertRaisesRegex(RuntimeError, "connection lost"):
                archive.sync(self.data, self.host, self.server,
                             lambda: ("fixture", [], str(self.source)), self.valid, background=True)
        status = json.loads((self.state / "status.json").read_text())
        self.assertIn("connection lost", status["last_error"])
        self.assertIn("Divergent", status["last_error"])
        log.write_bytes(b"first\n")
        commands = []
        def record(command, **kwargs):
            commands.append(command)
            return self.local_rsync(command, **kwargs)
        with mock.patch.object(archive.subprocess, "run", side_effect=record):
            archive.sync(self.data, self.host, self.server,
                         lambda: ("fixture", [], str(self.source)), self.valid, background=True)
        self.assertIn("-rtc", commands[-1])
        status = json.loads((self.state / "status.json").read_text())
        self.assertIsNone(status["last_error"])
        self.assertNotIn("integrity_error", status)

    def test_integrity_errors_are_not_repeated_when_error_set_changes(self):
        source = self.session()
        extra = source / "extra.jsonl"
        extra.write_bytes(b"hello\n")
        self.sync()
        (source / "log.jsonl").write_bytes(b"other\n")
        with self.assertRaisesRegex(RuntimeError, "Divergent"):
            self.sync()
        extra.write_bytes(b"world\n")
        with self.assertRaisesRegex(RuntimeError, "Divergent"):
            self.sync()
        status = json.loads((self.state / "status.json").read_text())
        for name in ("log.jsonl", "extra.jsonl"):
            self.assertEqual(status["integrity_error"].count(name), 1)
            self.assertEqual(status["last_error"].count(name), 1)

    def test_status_recovers_malformed_and_does_not_attribute_other_session(self):
        self.session()
        self.sync()
        (self.state / "status.json").write_text("{")
        self.sync()
        self.assertIsNone(json.loads((self.state / "status.json").read_text())["last_error"])
        self.sync("abcdef-test")
        with self.assertRaisesRegex(RuntimeError, "not found"):
            self.sync("abcdef-other")
        status = json.loads((self.state / "single-status.json").read_text())
        self.assertEqual(status["session_id"], "abcdef-other")
        self.assertIsNone(status["last_success"])
        self.assertIsNone(status["last_deep"])

    def test_real_rsync_remote_shell_handles_spaces(self):
        self.session()
        bindir = Path(self.tmp.name) / "bin"
        bindir.mkdir()
        ssh = bindir / "ssh"
        ssh.write_text('#!/bin/sh\nwhile [ "$1" = "-o" ] || [ "$1" = "-p" ]; do shift 2; done\nshift\nexec /bin/sh -c "$*"\n')
        ssh.chmod(0o755)
        binary = os.environ.get("RSYNC_TEST_BINARY", shutil.which("rsync"))
        (bindir / "rsync").symlink_to(binary)
        with mock.patch.dict(os.environ, {"PATH": str(bindir) + os.pathsep + os.environ["PATH"]}), \
             mock.patch.object(archive.subprocess, "run", side_effect=self.original_run):
            self.assertGreater(self.sync(), 0)
        self.assertEqual((self.archive / "abcdef-test" / "log.jsonl").read_bytes(), b"first\n")


class RemoteTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        environment = mock.patch.dict(os.environ, {"XDG_DATA_HOME": self.tmp.name})
        environment.start()
        self.addCleanup(environment.stop)

    def test_legacy_ssh_archive_is_reused_or_ambiguity_is_rejected(self):
        server = "ssh://user@legacy-host"
        legacy = "legacy-host-" + remote.hashlib.sha256(server.encode()).hexdigest()[:12]
        current = "legacy-host-" + remote.hashlib.sha256(server.removeprefix("ssh://").encode()).hexdigest()[:12]
        with mock.patch.object(remote, "configured_hosts", return_value=[]):
            archive.state_root(Path(self.tmp.name), legacy).mkdir(parents=True)
            self.assertEqual(remote.host_slug_from_server(server), legacy)
            self.assertEqual(remote.host_slug_from_server("user@legacy-host"), legacy)
            archive.archive_root(Path(self.tmp.name), current).mkdir(parents=True)
            with self.assertRaisesRegex(ValueError, "Both legacy and current"):
                remote.host_slug_from_server(server)

    def test_rex_commands_ignore_archive_name_conflict(self):
        server = "ssh://user@legacy-host"
        legacy = "legacy-host-" + remote.hashlib.sha256(server.encode()).hexdigest()[:12]
        current = "legacy-host-" + remote.hashlib.sha256(server.removeprefix("ssh://").encode()).hexdigest()[:12]
        archive.state_root(Path(self.tmp.name), legacy).mkdir(parents=True)
        archive.archive_root(Path(self.tmp.name), current).mkdir(parents=True)
        with mock.patch.object(remote, "configured_hosts", return_value=[]), \
             mock.patch.object(remote, "match_route", return_value=None):
            for command in ("new", "continue", "list"):
                with self.subTest(command=command), \
                     mock.patch.object(sys, "argv", ["ptr", "-S", server, command]), \
                     mock.patch.object(remote, "cmd_" + command, return_value=0) as handler:
                    self.assertEqual(remote.main(), 0)
                    handler.assert_called_once()
            with mock.patch.object(sys, "argv", ["ptr", "-S", server, "sync"]):
                with self.assertRaisesRegex(ValueError, "Both legacy and current"):
                    remote.main()

    def test_symlinked_command_can_import_archive_module(self):
        with tempfile.TemporaryDirectory() as directory:
            command = Path(directory) / "polytoken-remote"
            command.symlink_to(ROOT / "bin/polytoken-remote")
            result = subprocess.run([sys.executable, str(command), "--help"], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("sync-status", result.stdout)

    def test_host_identity_and_mapping(self):
        with mock.patch.object(remote, "configured_hosts", return_value=[]):
            self.assertEqual(remote.host_slug_from_server("ssh://host"), "host")
            self.assertNotEqual(remote.host_slug_from_server("ssh://a@host"), remote.host_slug_from_server("ssh://b@host"))
            self.assertEqual(remote.ssh_destination("ssh://user@host:2222"), ("user@host", ["-p", "2222"]))
        with mock.patch.object(remote, "configured_hosts", return_value=[{"server": "rex-host", "ssh": "user@host", "id": "old-host"}]):
            self.assertEqual(remote.host_slug_from_server("rex-host"), "old-host")
            self.assertEqual(remote.ssh_destination("rex-host"), ("user@host", []))

    def test_alias_configuration_normalization_and_duplicate_rejection(self):
        hosts = [{"server": "ssh://WorkBox", "ssh": "Alice@MixedAlias:2222", "id": "saved",
                  "remote_data_home": "/custom data"}]
        with mock.patch.object(remote, "configured_hosts", return_value=hosts):
            for spelling in ("WorkBox", "ssh://WorkBox"):
                self.assertEqual(remote.host_slug_from_server(spelling), "saved")
                self.assertEqual(remote.ssh_destination(spelling), ("Alice@MixedAlias", ["-p", "2222"]))
                self.assertEqual(remote.remote_data_home(spelling), "/custom data")
            self.assertEqual(remote.rex_data_home_assignment("WorkBox"), "export XDG_DATA_HOME='/custom data'; ")
        remote._remote_data_homes.clear()
        with mock.patch.object(remote, "configured_hosts", return_value=[]):
            self.assertEqual(remote.host_slug_from_server("ssh://user@WorkBox"),
                             remote.host_slug_from_server("user@WorkBox"))
        with mock.patch.object(remote, "load_config", return_value={"hosts": [{"server": "x"}, {"server": "ssh://x"}]}):
            with self.assertRaisesRegex(ValueError, "Duplicate"):
                remote.configured_hosts()

    def test_ssh_probe_uses_sh_and_reports_stderr_without_gating_rex(self):
        remote._remote_data_homes.clear()
        failure = subprocess.CompletedProcess([], 255, "", "permission denied")
        with mock.patch.object(remote, "configured_hosts", return_value=[]), \
             mock.patch.object(remote.subprocess, "run", return_value=failure) as run:
            self.assertIn('${XDG_DATA_HOME:-$HOME/.local/share}', remote.rex_data_home_assignment("host"))
            self.assertEqual(run.call_count, 0)
            with self.assertRaisesRegex(RuntimeError, "permission denied"):
                remote.remote_data_home("host")
            self.assertTrue(run.call_args.args[0][-1].startswith("sh -c "))

    @unittest.skipUnless(shutil.which("fish"), "fish is required")
    def test_probe_command_runs_under_fish_login_shell(self):
        result = subprocess.run(["fish", "-c", "sh -c 'printf %s \"${XDG_DATA_HOME:-$HOME/.local/share}\"'"],
                                env={**os.environ, "XDG_DATA_HOME": "/data with spaces"},
                                capture_output=True, text=True, check=True)
        self.assertEqual(result.stdout, "/data with spaces")

    def test_cli_prune_validation_status_identity_and_dispatch(self):
        with tempfile.TemporaryDirectory() as tmp, \
             mock.patch.dict(os.environ, {"XDG_DATA_HOME": tmp}), \
             mock.patch.object(remote, "match_route", return_value=None), \
             mock.patch.object(remote, "configured_hosts", return_value=[]):
            for age in ("0d", "180", "-1d"):
                with mock.patch.object(sys, "argv", ["ptr", "-S", "host", "prune", f"--older-than={age}"]):
                    with self.assertRaisesRegex(ValueError, "positive"):
                        remote.main()
            with mock.patch.object(sys, "argv", ["ptr", "-S", "host", "prune", "--older-than", "180d", "--dry-run"]), \
                 mock.patch.object(archive, "prune", return_value=["abcdef-test"]) as prune, \
                 contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(remote.main(), 0)
                self.assertIn("Would forget host/abcdef-test", output.getvalue())
                self.assertEqual(prune.call_args.args[3:5], (180, True))
            with archive.host_lock(Path(tmp), "host", "other"):
                pass
            with mock.patch.object(sys, "argv", ["ptr", "-S", "host", "sync-status"]):
                with self.assertRaisesRegex(ValueError, "already belongs"):
                    remote.main()
            state = archive.state_root(Path(tmp), "host")
            (state / "server").write_text("host")
            (state / "status.json").symlink_to(Path(tmp) / "elsewhere")
            with mock.patch.object(sys, "argv", ["ptr", "-S", "host", "sync-status"]):
                with self.assertRaisesRegex(ValueError, "symlink"):
                    remote.main()

    def test_status_is_read_only_and_does_not_wait_for_sync(self):
        data = Path(self.tmp.name)
        state = archive.state_root(data, "host")
        with mock.patch.object(remote, "match_route", return_value=None), \
             mock.patch.object(remote, "configured_hosts", return_value=[]), \
             mock.patch.object(sys, "argv", ["ptr", "-S", "host", "sync-status"]), \
             contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(remote.main(), 0)
            self.assertFalse(state.exists())
            finished = threading.Event()
            errors = []
            def read_status():
                try:
                    remote.main()
                except Exception as exc:
                    errors.append(exc)
                finally:
                    finished.set()
            with archive.host_lock(data, "host", "host"):
                reader = threading.Thread(target=read_status)
                reader.start()
                was_nonblocking = finished.wait(2)
            reader.join(5)
            self.assertTrue(was_nonblocking)
            self.assertEqual(errors, [])

    def test_background_launch_failures_do_not_escape(self):
        with mock.patch.object(remote.subprocess, "Popen", side_effect=OSError("unavailable")):
            remote.launch_background_sync("host")

    def test_configured_job_continues_after_host_failure(self):
        hosts = [{"server": "one"}, {"server": "two"}]
        with mock.patch.object(remote, "configured_hosts", return_value=hosts), \
             mock.patch.object(remote, "host_slug_from_server", side_effect=lambda server: server), \
             mock.patch.object(remote, "sync_archive", side_effect=[RuntimeError("offline"), 1]) as sync, \
             contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(remote.cmd_sync_configured(), 1)
        self.assertEqual(sync.call_count, 2)
        self.assertEqual(sync.call_args_list[1].args, ("two", "two"))

    def test_ssh_data_directory_is_cached(self):
        result = subprocess.CompletedProcess([], 0, "/custom/data", "")
        remote._remote_data_homes.clear()
        with mock.patch.object(remote, "configured_hosts", return_value=[]), \
             mock.patch.object(remote.subprocess, "run", return_value=result) as run:
            self.assertEqual(remote.remote_data_home("host"), "/custom/data")
            self.assertEqual(remote.remote_data_home("host"), "/custom/data")
        self.assertEqual(run.call_count, 1)
        remote._remote_data_homes.clear()

    def test_bridge_starts_pulls_on_attach_and_detach(self):
        launched = threading.Event()
        calls = []

        def launch(server):
            calls.append(server)
            launched.set()

        def attach(*args, **kwargs):
            self.assertTrue(launched.wait(5))
            return subprocess.CompletedProcess([], 0)

        forward = mock.Mock(pid=1234)
        forward.poll.return_value = None
        response = mock.MagicMock()
        response.__enter__.return_value.status = 200
        with mock.patch.object(remote, "ensure_daemons_rex_session"), \
             mock.patch.object(remote, "get_free_port", return_value=12345), \
             mock.patch.object(remote, "get_process_start_token", return_value=None), \
             mock.patch.object(remote, "launch_background_sync", side_effect=launch), \
             mock.patch.object(remote.subprocess, "Popen", return_value=forward), \
             mock.patch.object(remote.subprocess, "run", side_effect=attach), \
             mock.patch.object(remote.urllib.request, "urlopen", return_value=response):
            result = remote.attach_via_bridge("host", "host", "abcdef-test", {"port": 123},
                                              None, None, {"token": "fixture"})
        self.assertEqual(result, 0)
        self.assertEqual(calls, ["host", "host"])
        forward.terminate.assert_called_once()

    def test_attached_loop_is_immediate_and_periodic(self):
        stopped = mock.Mock()
        stopped.wait.side_effect = [False, True]
        with mock.patch.object(remote, "launch_background_sync") as launch:
            remote.sync_while_attached("host", stopped)
        self.assertEqual(launch.call_count, 2)
        stopped.wait.assert_called_with(300)


if __name__ == "__main__":
    unittest.main()
