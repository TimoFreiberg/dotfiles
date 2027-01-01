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
if data == "effort_high":
    assert "--effort" in args and args[args.index("--effort") + 1] == "high"
if cli == "codex":
    emit(type="thread.started", thread_id="original")
    if data == "progress":
        emit(type="item.started", item={"type":"command_execution","command":"ls -la"})
        time.sleep(.35)
        emit(type="item.completed", item={"type":"command_execution","command":"ls -la","exit_code":0})
        emit(type="item.completed", item={"type":"reasoning","text":"checking"})
    if data == "hang": time.sleep(20)
    emit(type="item.completed", item={"type":"agent_message","text":data})
    if data not in ("partial", "not logged in"): emit(type="turn.completed")
elif cli == "claude":
    assert "--verbose" in args and "-p" in args
    if data == "progress":
        emit(type="system", subtype="init", session_id="original")
        emit(type="assistant", session_id="original", message={"content":[
            {"type":"tool_use","name":"Bash","input":{"command":"git status"}}]})
        time.sleep(.35)
        emit(type="user", session_id="original", message={"content":[{"type":"tool_result"}]})
        emit(type="assistant", session_id="original", message={"content":[{"type":"text","text":"all clean"}]})
    emit(type="result", session_id="original", subtype="success",
         is_error=(data=="partial"), result=data)
else:
    emit(event="init", conversation_id="original")
    if data == "progress":
        emit(event="step_update", step_update={"step_type":"tool","state":"ACTIVE",
             "tool_name":"read_file","tool_info":{"name":"read_file","parameters":{"Path":"/tmp/a.py"}}})
        time.sleep(.35)
        emit(event="step_update", step_update={"step_type":"tool","state":"DONE","tool_name":"read_file"})
        emit(event="step_update", step_update={"step_type":"agent_response","state":"ACTIVE","text_delta":"hello "})
        emit(event="step_update", step_update={"step_type":"agent_response","state":"DONE","text_delta":"world"})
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
        return self.cli("resolve", "review_standard", "--host", host, *opts)["routes"]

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

    def test_direct_target_and_council_resolution(self):
        res = self.cli("resolve", "astra", "--host", "claude")
        self.assertEqual(res["target"], "astra")
        self.assertEqual(len(res["routes"]), 1)
        self.assertEqual(res["routes"][0]["action"], "run")
        self.assertEqual(res["routes"][0]["cli"], "codex")

        native = self.cli("resolve", "astra", "--host", "codex")
        self.assertEqual(native["target"], "astra")
        self.assertEqual(native["routes"][0]["action"], "native")

        err = self.cli("resolve", "astra", "--host", "agy", "--count", "2", rc=2)
        self.assertIn("distinct families", err["error"])

        missing = self.cli("resolve", "no_such_name", "--host", "agy", rc=2)
        self.assertIn("unknown group or target", missing["error"])

        council = self.cli("resolve", "council", "--host", "agy", "--all")
        self.assertEqual(council["group"], "council")
        self.assertEqual([r["alias"] for r in council["routes"]], ["astra", "opus", "neon"])
        self.assertEqual([r["action"] for r in council["routes"]], ["run", "run", "native"])

    def test_roster_only_and_effort_and_workflow_groups(self):
        required = ("docs", "prose_editor", "implementer", "review_standard",
                    "review_maintainer", "review_critical", "council")
        for group in required:
            res = self.cli("resolve", group, "--roster-only")
            self.assertEqual(res["group"], group)
            self.assertTrue(res["routes"])
            for r in res["routes"]:
                self.assertNotIn("run_id", r)
                self.assertNotIn("action", r)
        self.assertFalse((self.root/"state").exists())

        self.cli("resolve", "review_standard", rc=2)

        med = self.cli("resolve", "review_standard", "--roster-only", "--all", "--effort", "medium")
        by_alias = {r["alias"]: r for r in med["routes"]}
        self.assertEqual(by_alias["astra"]["effort"], "medium")
        self.assertEqual(by_alias["neon"]["model"], "gemini-4-neon-medium")
        self.assertEqual(by_alias["neon"]["effort"], "medium")

        run_route, = self.cli("resolve", "astra", "--host", "agy", "--effort", "high")["routes"]
        self.assertEqual(run_route["effort"], "high")
        out = self.cli("run", run_route["run_id"], "--cwd", str(self.root), prompt="effort_high")
        self.assertEqual(out["status"], "completed")
        resumed = self.cli("resume", run_route["run_id"], prompt="effort_high")
        self.assertEqual(resumed["status"], "completed")

    def test_reject_group_target_name_collision(self):
        cfg = json.loads(self.cfg.read_text())
        cfg["groups"]["astra"] = ["opus"]
        self.cfg.write_text(json.dumps(cfg))
        # Fails even when resolving an unrelated group.
        err = self.cli("resolve", "docs", "--host", "agy", rc=2)
        self.assertIn("both groups and targets", err["error"])
        self.assertIn("astra", err["error"])
        self.assertFalse((self.root/"state").exists())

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

    def test_heartbeat_and_transcript_views(self):
        env = dict(self.env, DELEGATE_HEARTBEAT_SECONDS="0.2")
        expected = {
            "codex": ("command_execution", "ls -la", "progress"),
            "claude": ("Bash", "git status", "all clean"),
            "agy": ("read_file", "/tmp/a.py", "hello world"),
        }
        for route in self.routes("agy", "--all", "--portable"):
            uid, cli = route["run_id"], route["cli"]
            tool_name, brief, text = expected[cli]
            p = sp.run([SCRIPT, "run", uid], cwd=self.root, env=env,
                       input="progress", capture_output=True, text=True, timeout=8)
            self.assertEqual(p.returncode, 0, (p.stdout, p.stderr))
            self.assertEqual(json.loads(p.stdout)["status"], "completed")
            self.assertIn(f"running: {tool_name} ({brief})", p.stderr)
            self.assertIn("· completed · 1 tools", p.stderr)

            st = self.cli("status", uid)
            self.assertEqual(st["tool_calls"], 1)
            self.assertEqual(st["last_tool"], {"name": tool_name, "brief": brief})
            self.assertEqual(st["activity"], "done")
            self.assertGreaterEqual(st["elapsed_seconds"], 0.0)
            self.assertNotIn("idle_seconds", st)
            self.assertNotIn("active_tool", st)

            tr = sp.run([SCRIPT, "status", uid, "--transcript"], cwd=self.root,
                        env=env, capture_output=True, text=True, timeout=5)
            self.assertEqual(tr.returncode, 0)
            self.assertRegex(tr.stdout, r"\[completed, \d+:\d{2}, 1 tools\]")
            self.assertIn(f"[tool] {tool_name}: {brief}", tr.stdout)
            self.assertIn(f"[assistant] {text}", tr.stdout)

            tailed = sp.run([SCRIPT, "status", uid, "--transcript", "--tail", "1"], cwd=self.root,
                            env=env, capture_output=True, text=True, timeout=5)
            self.assertEqual(tailed.returncode, 0)
            self.assertIn("showing last 1 of 2", tailed.stdout)
            self.assertIn(f"[assistant] {text}", tailed.stdout)
            self.assertNotIn(f"[tool] {tool_name}", tailed.stdout)

    def test_status_edge_cases(self):
        # Result-only stream still yields assistant text in --transcript
        uid = self.routes("codex", "--count", "2", "--portable")[1]["run_id"]
        self.cli("run", uid, prompt="result-only")
        tr = sp.run([SCRIPT, "status", uid, "--transcript"], cwd=self.root,
                    env=self.env, capture_output=True, text=True, timeout=5)
        self.assertEqual(tr.returncode, 0)
        self.assertIn("[assistant] result-only", tr.stdout)

        # Partial UTF-8, parallel tools, and non-running active_tool suppression
        events = Path(self.cli("status", uid)["artifacts"])/"events.jsonl"
        events.write_bytes(
            json.dumps({"type": "assistant", "message": {"content": [
                {"type": "tool_use", "id": "t1", "name": "Read", "input": {"path": "a"}},
                {"type": "tool_use", "id": "t2", "name": "Bash", "input": {"command": "pwd"}},
            ]}}).encode() + b"\n"
            + json.dumps({"type": "user", "message": {"content": [
                {"type": "tool_result", "tool_use_id": "t1"},
            ]}}).encode() + b"\n"
            + b'{"broken":"\xe2\x80'
        )
        st = self.cli("status", uid)
        self.assertEqual(st["tool_calls"], 2)
        self.assertNotIn("active_tool", st)  # status is completed, not running

        # Invalid --tail and invalid DELEGATE_HEARTBEAT_SECONDS
        self.cli("status", uid, "--tail", "5", rc=2)
        self.cli("status", uid, "--transcript", "--tail", "-1", rc=2)
        for bad in ("not-a-number", "1e-300", "nan"):
            p = sp.run([SCRIPT, "status", uid], cwd=self.root,
                       env=dict(self.env, DELEGATE_HEARTBEAT_SECONDS=bad),
                       capture_output=True, text=True, timeout=5)
            self.assertEqual(p.returncode, 0, p.stderr)

    def test_list_runs_and_live_timing(self):
        # Empty state directory
        self.assertEqual(self.cli("list", "--json")["runs"], [])
        self.cli("list", "--limit", "-1", rc=2)

        r1, r2 = self.routes("agy", "--count", "2", "--portable")
        self.cli("run", r2["run_id"], prompt="done")
        prompt = self.root/"hang_prompt"
        prompt.write_text("hang")
        p = sp.Popen([SCRIPT, "run", r1["run_id"], "--prompt-file", prompt],
                     cwd=self.root, env=self.env, stdout=sp.PIPE, stderr=sp.PIPE, text=True)
        try:
            for _ in range(25):
                st = self.cli("status", r1["run_id"])
                if st["status"] == "running" and st.get("session_id"):
                    break
                time.sleep(.05)
            self.assertGreaterEqual(st["elapsed_seconds"], 0.0)
            self.assertGreaterEqual(st["idle_seconds"], 0.0)

            running = self.cli("list", "--running", "--json")["runs"]
            self.assertEqual([r["run_id"] for r in running], [r1["run_id"]])
            all_runs = self.cli("list", "--json")["runs"]
            self.assertEqual(len(all_runs), 2)
            table = sp.run([SCRIPT, "list"], cwd=self.root, env=self.env,
                           capture_output=True, text=True, timeout=5)
            self.assertEqual(table.returncode, 0)
            self.assertIn(r1["run_id"], table.stdout)
            self.assertIn(r2["run_id"], table.stdout)

            self.cli("cancel", r1["run_id"])
            _, err = p.communicate(timeout=5)
            self.assertIn("· interrupted ·", err)

            # Corrupt state and lost worker are handled cleanly by list
            corrupt = self.root/"state"/"delegate"/("a" * 32)
            corrupt.mkdir()
            (corrupt/"state.json").write_text("[]")
            lost = self.root/"state"/"delegate"/("b" * 32)
            lost.mkdir()
            (lost/"state.json").write_text(json.dumps({
                "run_id": "b" * 32, "cli": "codex", "alias": "astra",
                "status": "running", "started_at": time.time() - 60,
            }))
            self.assertEqual(self.cli("list", "--running", "--json")["runs"], [])
            lost_st = self.cli("status", "b" * 32)
            self.assertEqual(lost_st["status"], "lost")
            self.assertNotIn("elapsed_seconds", lost_st)
            self.assertEqual(len(self.cli("list", "--limit", "1", "--json")["runs"]), 1)
            self.assertEqual(len(self.cli("list", "--limit", "0", "--json")["runs"]), 3)
        finally:
            if p.poll() is None:
                p.terminate()
                p.communicate(timeout=5)
