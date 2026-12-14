import importlib.machinery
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


class RemoteTests(unittest.TestCase):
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

    def test_configured_job_continues_after_host_failure(self):
        hosts = [{"server": "one"}, {"server": "two"}]
        with mock.patch.object(remote, "configured_hosts", return_value=hosts), \
             mock.patch.object(remote, "host_slug_from_server", side_effect=lambda server: server), \
             mock.patch.object(remote, "sync_archive", side_effect=[RuntimeError("offline"), 1]) as sync:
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
