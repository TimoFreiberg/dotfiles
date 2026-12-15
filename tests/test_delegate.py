import json
import os
from pathlib import Path
import subprocess as sp
import tempfile
import time
import unittest

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO/"bin/delegate"

FAKE = '''#!/usr/bin/env python3
import json, os, sys, time
from pathlib import Path
cli = Path(sys.argv[0]).name
args = sys.argv[1:]
def emit(**e):
    print(json.dumps(e), flush=True)
if cli in ("notify-send", "osascript"):
    with open("notifications", "a") as f: print(args, file=f)
    sys.exit()
data = sys.stdin.read()
if cli == "agy":
    assert "--input-format" in args
    data = json.loads(data)["message"]["content"]
if cli == "codex":
    assert "--dangerously-bypass-approvals-and-sandbox" in args
else:
    assert "--dangerously-skip-permissions" in args
if data == "login":
    print("Not logged in. Please run login.", file=sys.stderr)
    sys.exit(1)
if data == "auth_stdout":
    print("Authentication required")
    sys.exit(1)
if data == "auth_event":
    emit(event="error", error="Login required")
    sys.exit(1)
if data == "quota":
    emit(event="result", result={"status":"ERROR", "response":"Quota exhausted"})
    sys.exit(1)
if data == "missing_item":
    emit(type="item.completed", item=None)
    sys.exit(1)
if data == "broken":
    print("not JSON")
    sys.exit()
if data == "again":
    assert "original" in args
    assert ("resume" if cli == "codex" else "--resume") in args
if cli == "codex":
    emit(type="thread.started", thread_id="original")
    if data == "hang": time.sleep(20)
    emit(type="item.completed", item={"type":"agent_message","text":data})
    if data not in ("partial", "not logged in"): emit(type="turn.completed")
elif cli == "claude":
    assert "--verbose" in args and "-p" in args
    emit(type="result", session_id="original", subtype="success",
         is_error=(data=="partial"), result=data)
else:
    emit(event="init", conversation_id="original")
    emit(event="result", result={"conversation_id":"original", "response":data,
         "status":"ERROR" if data=="partial" else "SUCCESS"})
if data == "badexit": sys.exit(1)
'''

class DelegateTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.env = dict(os.environ, XDG_STATE_HOME=str(self.root/"state"),
                        XDG_CONFIG_HOME=temp.name, PATH=temp.name+":"+os.environ["PATH"])
        self.env.pop("SSH_CONNECTION", None)
        self.env.pop("SSH_TTY", None)
        self.cfg = self.root/"delegate/config.json"
        self.cfg.parent.mkdir()
        self.cfg.write_bytes((REPO/"agents/delegate.example.json").read_bytes())
        for name in ["claude", "codex", "agy", "notify-send", "osascript"]:
            (self.root/name).write_text(FAKE)
            (self.root/name).chmod(0o700)

    def cli(self, *args, prompt="", rc=0):
        p = sp.run([SCRIPT, *args], cwd=self.root, env=self.env, input=prompt,
                   capture_output=True, text=True, timeout=8)
        self.assertEqual(p.returncode, rc, (p.stdout, p.stderr))
        return json.loads(p.stdout)

    def routes(self, host, *opts):
        return self.cli("resolve", "review_thorough", "--host", host, *opts)["routes"]

    def test_native_selection_does_not_change_models(self):
        for host in ("claude", "agy", "codex"):
            routes = self.routes(host, "--count", "2")
            self.assertEqual([r["alias"] for r in routes], ["astra", "opus"])
            for r in routes:
                self.assertEqual(r["action"], "native" if r["cli"] == host else "run")
                self.assertEqual("run_id" in r, r["action"] == "run")
                if "run_id" in r:
                    self.assertEqual(self.cli("status", r["run_id"])["status"], "ready")

    def test_neon_implementation_from_each_desktop(self):
        for host in ("codex", "agy", "claude"):
            route, = self.cli("resolve", "implementer", "--host", host)["routes"]
            self.assertEqual(route["model"], "gemini-4-neon-high")
            self.assertEqual(route["action"], "native" if host == "agy" else "run")

    def test_validate_before_launch(self):
        cfg = json.loads(self.cfg.read_text())
        cfg["groups"]["x"] = ["astra", "astra"]
        self.cfg.write_text(json.dumps(cfg))
        self.cli("resolve", "x", "--host", "agy", "--count", "2", rc=2)
        self.cli("resolve", "x", "--host", "agy", "--all", rc=2)
        self.assertFalse((self.root/"state").exists())
        self.cli("status", "../x", rc=2)

    def test_portable_and_pinned(self):
        routes = self.routes("codex", "--all", "--portable")
        self.assertEqual(len(routes), 3)
        self.cfg.unlink()
        for r in routes:
            uid = r["run_id"]
            self.cli("resume", uid, prompt="no", rc=2)
            result = self.cli("run", uid, prompt="one\n--two")
            self.assertEqual(result["response"], "one\n--two")
            self.assertEqual(result["session_id"], "original")
            self.cli("run", uid, prompt="no", rc=2)
            again = self.cli("resume", uid, prompt="again")
            self.assertEqual(again["response"], "again")
            self.assertEqual(again["turn"], 2)
            self.assertEqual(again["model"], r["model"])
            self.assertTrue((Path(result["artifacts"])/"response").exists())

    def test_turn_directory_collision(self):
        for turn in (1, 2):
            uid = self.routes("agy")[0]["run_id"]
            if turn == 2:
                r = self.cli("run", uid, prompt="start")
                (Path(r["artifacts"])/"stderr").write_text("Login required")
            (self.root/"state"/"delegate"/uid/str(turn)).mkdir()
            r = self.cli("run" if turn == 1 else "resume", uid, prompt="next", rc=1)
            self.assertEqual(r["status"], "failed")
            self.assertNotIn("artifacts", r)
            self.assertIn("error", r)

    def test_worker_diagnostics(self):
        for prompt in ("auth_stdout", "auth_event", "quota"):
            uid = self.cli("resolve", "docs", "--host", "codex")["routes"][0]["run_id"]
            r = self.cli("run", uid, prompt=prompt, rc=1)
            if prompt == "quota":
                self.assertEqual(r["error"], "Quota exhausted")
                self.assertEqual(r["status"], "failed")
            else:
                self.assertEqual(r["status"], "login_required")
        uid = self.routes("agy")[0]["run_id"]
        r = self.cli("run", uid, prompt="missing_item", rc=1)
        self.assertIn("invalid Codex item", r["error"])

    def test_incomplete(self):
        for mode in ("partial", "badexit", "broken"):
            for route in self.routes("agy", "--all", "--portable"):
                result = self.cli("run", route["run_id"], prompt=mode, rc=1)
                self.assertEqual(result["status"], "failed")
                self.assertNotIn("response", result)

    def test_quoted_login_text_is_not_auth_failure(self):
        uid = self.routes("agy")[0]["run_id"]
        r = self.cli("run", uid, prompt="not logged in", rc=1)
        self.assertEqual(r["status"], "failed")
        self.assertFalse((self.root/"notifications").exists())

    def test_ssh_parent_can_resume_from_another_directory(self):
        self.env["SSH_CONNECTION"] = "test"
        for var in ("DISPLAY", "WAYLAND_DISPLAY", "REX_SESSION", "REX_BLOCK"):
            self.env.pop(var, None)
        checkout = self.root/"remote project"
        checkout.mkdir()
        for route in self.routes("codex", "--all", "--portable"):
            uid = route["run_id"]
            self.cli("run", uid, "--cwd", checkout, prompt="start")
            status = self.cli("status", uid)
            self.assertGreater(status["event_bytes"], 0)
            r = self.cli("resume", uid, prompt="again")
            self.assertEqual(r["cwd"], str(checkout.resolve()))
            self.assertEqual(r["response"], "again")

    def test_ssh_login_without_desktop(self):
        self.env["SSH_CONNECTION"] = "test"
        for name in ("notify-send", "osascript"):
            (self.root/name).unlink()
        for route in self.routes("agy", "--all", "--portable"):
            uid = route["run_id"]
            p = sp.run([SCRIPT, "run", uid], cwd=self.root, env=self.env,
                       input="login", capture_output=True, text=True, timeout=5)
            self.assertEqual(p.returncode, 1)
            data = json.loads(p.stdout)
            self.assertEqual(data["status"], "login_required")
            self.assertIn(data["login"], p.stderr)
        self.assertFalse(list((self.root/"state/delegate").glob("*.login")))

    def test_notification_reset(self):
        for prompt in ("login", "login", "ok", "login"):
            uid = self.routes("agy")[0]["run_id"]
            r = self.cli("run", uid, prompt=prompt, rc=int(prompt=="login"))
            if prompt == "login":
                self.assertEqual(r["status"], "login_required")
        self.assertEqual(len((self.root/"notifications").read_text().splitlines()), 2)

    def test_interrupt_resume(self):
        uid = self.routes("agy")[0]["run_id"]
        prompt = self.root/"prompt"
        prompt.write_text("hang")
        p = sp.Popen([SCRIPT, "run", uid, "--prompt-file", prompt],
                     cwd=self.root, env=self.env, stdout=sp.PIPE, stderr=sp.PIPE)
        try:
            for _ in range(25):
                if self.cli("status", uid).get("session_id"):
                    break
                time.sleep(.05)
            self.cli("resume", uid, prompt="again", rc=2)
            self.cli("cancel", uid)
            self.assertEqual(json.loads(p.communicate(timeout=5)[0])["status"], "interrupted")
            self.assertEqual(self.cli("resume", uid, prompt="again")["response"], "again")
        finally:
            if p.poll() is None:
                p.terminate()
                p.communicate(timeout=5)

    def test_timeout(self):
        uid = self.routes("agy")[0]["run_id"]
        r = self.cli("run", uid, "--timeout", "1", prompt="hang", rc=1)
        self.assertEqual(r["status"], "timeout")
