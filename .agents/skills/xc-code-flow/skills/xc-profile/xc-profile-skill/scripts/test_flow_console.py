# -*- coding: utf-8 -*-
"""控制台解析、进度和一次假 driver 启动。"""

import sys as _xc_sys
from pathlib import Path as _xc_Path
_xc_common = _xc_Path(__file__).resolve()
for _xc_parent in [_xc_common.parent, *_xc_common.parents]:
    _xc_boot = _xc_parent / "common" / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
    _xc_boot = _xc_parent / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
from bootstrap import workspace_root  # noqa: E402

import json
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from flow_console import Console, ConsoleError, build_progress, live_agents, live_session_messages, message_from_event, opencode_db_candidates, opencode_db_path, parse_log, parse_plan, pids_to_stop, split_log_name
from run_commands import _can_adopt, _maybe_publish, _prompt, _run_opencode, code_branch, command_plan, fixes_path, publish_code, run_job
from run_workspace import allocate_ports, remove_run_workspace, retarget_stacks
from serve_flow import make_handler
from http.server import ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import subprocess


FAKE_DRIVER = r'''
import json, sys, time
from pathlib import Path
args = sys.argv[1:]
cmd = args[0]
def job_path():
    if "--job" in args:
        return Path(args[args.index("--job") + 1])
    return Path(args[1])
if cmd == "init":
    job = job_path()
    repo = args[args.index("--repo") + 1]
    module = args[args.index("--module") + 1]
    job.mkdir(parents=True, exist_ok=True)
    (job / "seen-repo.txt").write_text(repo, encoding="utf-8")
    (job / "job.yaml").write_text('module: "%s"\n' % module, encoding="utf-8")
    (job / "state.json").write_text(json.dumps({"status": "running", "history": [], "parked": None}), encoding="utf-8")
    (job / "inbox.md").write_text("# 收件箱\n", encoding="utf-8")
    print(job / "job.yaml")
elif cmd == "plan":
    print(" 1  1-spec  shared  demo-skill  [步骤]")
    print(" 2  2-arch  shared  arch-skill  [闸门]")
elif cmd in ("run", "resume"):
    job = job_path()
    logs = job / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    (logs / "1-spec-shared-demo-skill.prompt.md").write_text("只做这一份 skill", encoding="utf-8")
    (logs / "1-spec-shared-demo-skill.log").write_text(
        "$ opencode\n\n"
        + json.dumps({"type": "text", "properties": {"delta": "你", "part": {"id": "p1"}}}) + "\n"
        + json.dumps({"type": "text", "properties": {"delta": "好", "part": {"id": "p1"}}}) + "\n"
        + json.dumps({"type": "tool", "part": {"type": "tool", "tool": "read", "state": {"title": "SKILL.md", "status": "completed"}}}) + "\n",
        encoding="utf-8")
    state = {"status": "running", "history": [{"at": "t", "step": "1-spec/shared/demo-skill", "action": "run", "reason": "启动本步"}], "parked": None}
    (job / "state.json").write_text(json.dumps(state), encoding="utf-8")
    time.sleep(30)
else:
    sys.stderr.write("未知命令\n")
    sys.exit(2)
'''


class ParseTests(unittest.TestCase):
    def test_plan_and_log_name(self):
        steps = parse_plan(" 1  1-spec  shared  demo-skill  [步骤]\n 2  4-code  client  code-skill  [闸门]\n")
        self.assertEqual(steps[0]["key"], "1-spec/shared/demo-skill")
        self.assertEqual(steps[1]["mark"], "闸门")
        info = split_log_name("3-design-server-design-detail-logic-skill.log")
        self.assertEqual(info["key"], "3-design/server/design-detail-logic-skill")

    def test_conversation_coalesces_deltas(self):
        text = "\n".join([
            "$ opencode run",
            json.dumps({"type": "text", "properties": {"delta": "你", "part": {"id": "p1"}}}),
            json.dumps({"type": "text", "properties": {"delta": "好", "part": {"id": "p1"}}}),
            json.dumps({"type": "tool", "part": {"type": "tool", "tool": "read", "state": {"title": "SKILL.md"}}}),
            "不是 JSON",
        ])
        messages = parse_log(text, "提示")
        self.assertEqual([item["role"] for item in messages], ["user", "system", "assistant", "tool", "system"])
        self.assertEqual(messages[2]["text"], "你好")
        self.assertIn("read", messages[3]["text"])
        self.assertIsNone(message_from_event({"type": "step_start"}))

    def test_live_session_shows_reasoning(self):
        import sqlite3
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        db = Path(root.name) / "opencode.db"
        conn = sqlite3.connect(db)
        conn.executescript(
            """
            CREATE TABLE session (id TEXT, directory TEXT, title TEXT, time_updated INTEGER, parent_id TEXT);
            CREATE TABLE message (id TEXT, session_id TEXT, data TEXT);
            CREATE TABLE part (id TEXT, message_id TEXT, session_id TEXT, time_created INTEGER, data TEXT);
            """
        )
        conn.execute(
            "INSERT INTO session VALUES ('ses', '/repo', '1-spec/shared/demo-skill', 2, NULL)"
        )
        conn.execute("INSERT INTO message VALUES ('u', 'ses', '{\"role\":\"user\"}')")
        conn.execute("INSERT INTO message VALUES ('a', 'ses', '{\"role\":\"assistant\"}')")
        conn.execute("INSERT INTO part VALUES ('p1', 'u', 'ses', 1, ?)", (json.dumps({"type": "text", "text": "提示"}),))
        conn.execute("INSERT INTO part VALUES ('p2', 'a', 'ses', 2, ?)", (json.dumps({"type": "reasoning", "text": "先看 skill"}),))
        conn.execute("INSERT INTO part VALUES ('p3', 'a', 'ses', 3, ?)", (json.dumps({"type": "text", "text": "开始读"}),))
        conn.execute(
            "INSERT INTO part VALUES ('p4', 'a', 'ses', 4, ?)",
            (json.dumps({"type": "tool", "tool": "read", "state": {"title": "SKILL.md", "status": "completed"}}),),
        )
        conn.commit()
        conn.close()
        old = os.environ.get("OPENCODE_DB")
        os.environ["OPENCODE_DB"] = str(db)
        try:
            messages = live_session_messages("/repo", "1-spec/shared/demo-skill")
        finally:
            if old is None:
                os.environ.pop("OPENCODE_DB", None)
            else:
                os.environ["OPENCODE_DB"] = old
        self.assertEqual([item["role"] for item in messages], ["user", "thinking", "assistant", "tool"])
        self.assertEqual(messages[1]["text"], "先看 skill")

    def test_parallel_agents_are_listed(self):
        import sqlite3
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        db = Path(root.name) / "opencode.db"
        conn = sqlite3.connect(db)
        conn.executescript(
            """
            CREATE TABLE session (id TEXT, directory TEXT, title TEXT, time_updated INTEGER, parent_id TEXT);
            CREATE TABLE message (id TEXT, session_id TEXT, data TEXT);
            CREATE TABLE part (id TEXT, message_id TEXT, session_id TEXT, time_created INTEGER, time_updated INTEGER, data TEXT);
            """
        )
        conn.execute("INSERT INTO session VALUES ('parent', '/repo', '2-design-arch/both/2-design-arch', 9, NULL)")
        conn.execute("INSERT INTO message VALUES ('m', 'parent', '{\"role\":\"assistant\"}')")
        for index, name in enumerate(("config-architect", "fan-architect"), start=1):
            child = "child-%s" % index
            conn.execute(
                "INSERT INTO session VALUES (?, '/repo', ?, 9, 'parent')",
                (child, "%s (@general subagent)" % name),
            )
            conn.execute(
                "INSERT INTO message VALUES (?, ?, '{\"role\":\"assistant\"}')",
                ("mc-%s" % index, child),
            )
            conn.execute(
                "INSERT INTO part VALUES (?, 'm', 'parent', ?, ?, ?)",
                (
                    "task-%s" % index,
                    1000 + index,
                    0,
                    json.dumps({
                        "type": "tool",
                        "tool": "task",
                        "state": {
                            "status": "running",
                            "title": name,
                            "metadata": {"sessionId": child},
                        },
                    }),
                ),
            )
            conn.execute(
                "INSERT INTO part VALUES (?, ?, ?, ?, 0, ?)",
                (
                    "read-%s" % index,
                    "mc-%s" % index,
                    child,
                    2000 + index,
                    json.dumps({"type": "tool", "tool": "read", "state": {"title": "hld_%s.md" % name, "status": "running"}}),
                ),
            )
        conn.commit()
        conn.close()
        old = os.environ.get("OPENCODE_DB")
        os.environ["OPENCODE_DB"] = str(db)
        try:
            agents = live_agents("/repo", "2-design-arch/both/2-design-arch")
            messages = live_session_messages("/repo", "2-design-arch/both/2-design-arch")
            only = live_session_messages("/repo", "2-design-arch/both/2-design-arch", "fan-architect")
            main_only = live_session_messages("/repo", "2-design-arch/both/2-design-arch", "main")
        finally:
            if old is None:
                os.environ.pop("OPENCODE_DB", None)
            else:
                os.environ["OPENCODE_DB"] = old
        running = [agent["name"] for agent in agents if agent["status"] == "running"]
        self.assertEqual(sorted(running), ["config-architect", "fan-architect"])
        self.assertTrue(all(agent["action"].startswith("read") for agent in agents if agent["status"] == "running"))
        labeled = [item for item in messages if item.get("agent")]
        self.assertEqual(sorted(item["agent"] for item in labeled), ["config-architect", "fan-architect"])
        self.assertTrue(only)
        self.assertTrue(all(item.get("agent") == "fan-architect" for item in only))
        self.assertTrue(main_only)
        self.assertTrue(all(not item.get("agent") for item in main_only))

    def test_v2_subagents_are_listed(self):
        import sqlite3
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        db = Path(root.name) / "opencode.db"
        conn = sqlite3.connect(db)
        conn.executescript(
            """
            CREATE TABLE session_v2 (
                id TEXT, directory TEXT, title TEXT, time_updated INTEGER, parent_id TEXT,
                time_busy INTEGER, time_idle INTEGER
            );
            CREATE TABLE session_message (id TEXT, session_id TEXT, type TEXT);
            CREATE TABLE session_part (message_id TEXT, session_id TEXT, time_created INTEGER, time_updated INTEGER, data TEXT);
            """
        )
        conn.execute("INSERT INTO session_v2 VALUES ('parent', '/repo', '1-spec-clarify/both/1-spec-clarify', 9, NULL, NULL, NULL)")
        conn.execute("INSERT INTO session_message VALUES ('m', 'parent', 'assistant')")
        conn.execute("INSERT INTO session_v2 VALUES ('child', '/repo', '端侧分责 ST-006', 9999999999999, 'parent', 3000, NULL)")
        conn.execute("INSERT INTO session_message VALUES ('mc', 'child', 'assistant')")
        conn.execute(
            "INSERT INTO session_part VALUES ('m', 'parent', 1000, 0, ?)",
            (json.dumps({
                "type": "tool",
                "name": "subagent",
                "state": {
                    "status": "completed",
                    "input": {"description": "端侧分责 ST-006"},
                    "metadata": {"sessionID": "child"},
                },
            }),),
        )
        conn.execute(
            "INSERT INTO session_part VALUES ('mc', 'child', 2000, 0, ?)",
            (json.dumps({"type": "tool", "name": "read", "state": {"input": {"path": "ST-006.md"}, "status": "completed"}}),),
        )
        conn.commit()
        conn.close()
        old = os.environ.get("OPENCODE_DB")
        os.environ["OPENCODE_DB"] = str(db)
        try:
            agents = live_agents("/repo", "1-spec-clarify/both/1-spec-clarify")
            only = live_session_messages("/repo", "1-spec-clarify/both/1-spec-clarify", "端侧分责 ST-006")
        finally:
            if old is None:
                os.environ.pop("OPENCODE_DB", None)
            else:
                os.environ["OPENCODE_DB"] = old
        self.assertEqual(agents[0]["name"], "端侧分责 ST-006")
        self.assertEqual(agents[0]["status"], "running")
        self.assertTrue(only)
        self.assertTrue(all(item.get("agent") == "端侧分责 ST-006" for item in only))

    def test_reused_child_session_uses_latest_dispatch_name(self):
        import sqlite3
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        db = Path(root.name) / "opencode.db"
        conn = sqlite3.connect(db)
        conn.executescript(
            """
            CREATE TABLE session_v2 (
                id TEXT, directory TEXT, title TEXT, time_updated INTEGER, parent_id TEXT,
                time_busy INTEGER, time_idle INTEGER
            );
            CREATE TABLE session_message (id TEXT, session_id TEXT, type TEXT);
            CREATE TABLE session_part (message_id TEXT, session_id TEXT, time_created INTEGER, time_updated INTEGER, data TEXT);
            """
        )
        conn.execute("INSERT INTO session_v2 VALUES ('parent', '/repo', '2-design-arch/both/2-design-arch', 9, NULL, NULL, NULL)")
        conn.execute("INSERT INTO session_v2 VALUES ('child', '/repo', 'fan 概要生成', 9, 'parent', NULL, 9)")
        conn.execute("INSERT INTO session_message VALUES ('mc', 'child', 'assistant')")
        conn.execute(
            "INSERT INTO session_part VALUES ('mc', 'child', 1500, 0, ?)",
            (json.dumps({"type": "text", "text": "已改倍率列"}),),
        )
        for index, name in enumerate(("fan 概要生成", "fan 自愈修复"), start=1):
            conn.execute(
                "INSERT INTO session_part VALUES (?, 'parent', ?, 0, ?)",
                (
                    "task-%s" % index,
                    1000 + index,
                    json.dumps({
                        "type": "tool",
                        "name": "subagent",
                        "state": {
                            "status": "completed",
                            "input": {"description": name},
                            "metadata": {"sessionID": "child"},
                        },
                    }),
                ),
            )
        conn.commit()
        conn.close()
        old = os.environ.get("OPENCODE_DB")
        os.environ["OPENCODE_DB"] = str(db)
        try:
            agents = live_agents("/repo", "2-design-arch/both/2-design-arch")
            only = live_session_messages("/repo", "2-design-arch/both/2-design-arch", "fan 自愈修复")
            titled = live_session_messages("/repo", "2-design-arch/both/2-design-arch", "fan 概要生成")
        finally:
            if old is None:
                os.environ.pop("OPENCODE_DB", None)
            else:
                os.environ["OPENCODE_DB"] = old
        self.assertEqual([agent["name"] for agent in agents], ["fan 自愈修复"])
        self.assertTrue(only)
        self.assertEqual(only[0]["text"], "已改倍率列")
        self.assertTrue(all(item.get("agent") == "fan 自愈修复" for item in only))
        self.assertEqual(titled, [])

    def test_ports_shift_per_run(self):
        first, logic = allocate_ports([])
        second, _logic2 = allocate_ports([first])
        self.assertEqual(first, 5100)
        self.assertEqual(logic, 10800)
        self.assertEqual(second, 5110)
        stacks = retarget_stacks({"xzmj": {"project": "xzmj", "mock_port": 4105, "logic_port": 9700}}, "42355-1", first, logic)
        self.assertEqual(stacks["xzmj"]["project"], "xzmj-42355-1")
        self.assertEqual(stacks["xzmj"]["mock_port"], 5100)
        self.assertNotEqual(stacks["xzmj"]["logic_port"], 9700)

    def test_command_plan_runs_zero_through_six(self):
        names = [step["skill"] for step in command_plan(0, 6, "server")]
        self.assertEqual(
            names,
            ["0-init-env", "1-spec-clarify", "2-design-arch", "3-design-detail", "4-code", "5-test-rule", "6-test-verify"],
        )
        partial = command_plan(1, 2, "client")
        self.assertEqual([step["skill"] for step in partial], ["1-spec-clarify", "2-design-arch"])
        self.assertEqual(partial[0]["lane"], "client")

    def test_unanswered_is_adopted_and_recorded(self):
        self.assertTrue(_can_adopt({"status": "stop", "blocker": "spec_unanswered", "questions": ["R-TIME-01"]}))
        self.assertTrue(_can_adopt({"status": "stop", "blocker": "gate_fail", "questions": []}))
        self.assertFalse(_can_adopt({"status": "stop", "blocker": "agent_error", "questions": []}))
        self.assertFalse(_can_adopt({"status": "stop", "blocker": "upstream_blocked", "questions": ["config.bag"]}))
        repo = Path("/tmp/xc-flow-run")
        text = _prompt(repo, "42355", "both", repo / "commands/1-spec-clarify.md", repo / "receipt.json")
        self.assertIn("标为推荐", text)
        self.assertIn(str(fixes_path(repo, "42355")), text)
        self.assertIn("原文未写，本轮不新增规则", text)
        self.assertIn("upstream_blocked", text)
        self.assertNotIn("回执仍写 pass", text)

    def test_upstream_failure_reruns_named_stage(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        job = Path(root.name) / "job"
        job.mkdir()
        repo = Path(root.name) / "repo"
        (repo / ".opencode/commands").mkdir(parents=True)
        for name in ("2-design-arch.md", "3-design-detail.md"):
            (repo / ".opencode/commands" / name).write_text("# %s\n" % name, encoding="utf-8")
        plan = command_plan(2, 3, "three")
        (job / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
        (job / "console.json").write_text(json.dumps({
            "repo": str(repo), "module": "42355", "lane": "three",
            "model": "m", "opencode_bin": "opencode",
        }), encoding="utf-8")
        (job / "state.json").write_text("{}", encoding="utf-8")
        calls = []

        def fake_run(_binary, _repo, _model, title, _prompt, log_path):
            calls.append(title)
            step = next(item for item in plan if item["key"] == title)
            path = job / "receipts" / step["stage"] / step["lane"] / ("%s.json" % step["skill"])
            path.parent.mkdir(parents=True, exist_ok=True)
            if title == "3-design-detail/three/3-design-detail" and calls.count(title) == 1:
                body = {"status": "stop", "blocker": "upstream_blocked", "upstream": "2-design-arch",
                        "reason": "config.bag", "questions": [], "evidence": []}
            else:
                body = {"status": "pass", "blocker": "none", "reason": "通过", "questions": [], "evidence": []}
            path.write_text(json.dumps(body), encoding="utf-8")
            log_path.parent.mkdir(parents=True, exist_ok=True)
            log_path.write_text("", encoding="utf-8")
            return 0

        with mock.patch("run_commands._run_opencode", fake_run), \
             mock.patch("run_commands._maybe_publish", return_value=True), \
             mock.patch("run_commands._publish_final"):
            self.assertEqual(run_job(job), 0)
        self.assertEqual(calls, [
            "2-design-arch/three/2-design-arch",
            "3-design-detail/three/3-design-detail",
            "2-design-arch/three/2-design-arch",
            "3-design-detail/three/3-design-detail",
        ])
        state = json.loads((job / "state.json").read_text(encoding="utf-8"))
        self.assertEqual(state["status"], "passed")
        self.assertTrue(any(item.get("action") == "rewind" for item in state["history"]))

    def test_progress_marks_running_step(self):
        plan = parse_plan(" 1  1-spec  shared  demo-skill  [步骤]\n")
        state = {"status": "running", "history": [{"step": plan[0]["key"], "action": "run", "reason": "启动本步"}]}
        rows = build_progress(plan, state, {}, alive=True)
        self.assertEqual(rows[0]["status"], "running")
        rows = build_progress(plan, state, {plan[0]["key"]: {"status": "pass", "reason": "过了"}}, alive=False)
        self.assertEqual(rows[0]["status"], "pass")

    def test_progress_records_step_span(self):
        plan = [{
            "number": 1,
            "stage": "1-spec-clarify",
            "lane": "server",
            "skill": "1-spec-clarify",
            "mark": "命令",
            "key": "1-spec-clarify/server/1-spec-clarify",
        }]
        state = {"status": "passed", "history": [
            {"at": "2026-12-14T16:00:00+08:00", "step": plan[0]["key"], "action": "run"},
            {"at": "2026-12-14T16:02:10+08:00", "step": plan[0]["key"], "action": "pass"},
        ]}
        rows = build_progress(plan, state, {plan[0]["key"]: {"status": "pass"}}, alive=False)
        self.assertEqual(rows[0]["started"], "2026-12-14T16:00:00+08:00")
        self.assertEqual(rows[0]["ended"], "2026-12-14T16:02:10+08:00")

    def test_opencode_db_follows_platform(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        base = Path(root.name)
        xdg_db = base / "xdg" / "opencode" / "opencode.db"
        win_db = base / "local" / "opencode" / "opencode.db"
        xdg_db.parent.mkdir(parents=True)
        win_db.parent.mkdir(parents=True)
        xdg_db.write_bytes(b"")
        win_db.write_bytes(b"")
        saved = {key: os.environ.get(key) for key in ("OPENCODE_DB", "XDG_DATA_HOME", "LOCALAPPDATA")}

        def restore() -> None:
            for key, value in saved.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value

        self.addCleanup(restore)
        os.environ.pop("OPENCODE_DB", None)
        os.environ["XDG_DATA_HOME"] = str(base / "xdg")
        os.environ["LOCALAPPDATA"] = str(base / "local")
        self.assertEqual(opencode_db_path(), xdg_db)
        os.environ.pop("XDG_DATA_HOME", None)
        self.assertEqual(opencode_db_candidates("win32")[0], win_db)
        if sys.platform == "win32":
            self.assertEqual(opencode_db_path(), win_db)
        os.environ["OPENCODE_DB"] = str(base / "forced.db")
        self.assertEqual(opencode_db_path(), base / "forced.db")
        linux = opencode_db_candidates("linux")
        darwin = opencode_db_candidates("darwin")
        self.assertEqual(linux[0], Path.home() / ".local" / "share" / "opencode" / "opencode.db")
        self.assertEqual(
            darwin[0],
            Path.home() / "Library" / "Application Support" / "opencode" / "opencode.db",
        )
        self.assertIn(Path.home() / ".local" / "share" / "opencode" / "opencode.db", darwin)


class ServeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        repo = root / "repo"
        (repo / workspace_root() / "doc").mkdir(parents=True)
        (repo / workspace_root() / "doc" / "xc_spce_info.json").write_text(
            json.dumps({"game_id": "42355", "project_profile": "game-mahjong"}), encoding="utf-8"
        )
        commands = repo / ".opencode" / "commands"
        commands.mkdir(parents=True)
        for name in ("0-init-env", "1-spec-clarify", "2-design-arch", "3-design-detail", "4-code", "5-test-rule", "6-test-verify"):
            (commands / ("%s.md" % name)).write_text("# %s\n" % name, encoding="utf-8")
        git = ["git", "-C", str(repo), "-c", "user.email=t@example.com", "-c", "user.name=t"]
        subprocess.run(["git", "-C", str(repo), "init"], check=True, capture_output=True)
        subprocess.run(git + ["add", ".xflow", ".opencode"], check=True, capture_output=True)
        subprocess.run(git + ["commit", "-m", "init"], check=True, capture_output=True)
        fake = root / "opencode"
        fake.write_text(
            "#!/usr/bin/env python3\n"
            "import json, sys, time\n"
            "if '--help' in sys.argv:\n"
            "    raise SystemExit(0)\n"
            "print(json.dumps({'type': 'text', 'properties': {'delta': '你', 'part': {'id': 'p1'}}}))\n"
            "print(json.dumps({'type': 'text', 'properties': {'delta': '好', 'part': {'id': 'p1'}}}))\n"
            "sys.stdout.flush()\n"
            "time.sleep(30)\n",
            encoding="utf-8",
        )
        fake.chmod(0o755)
        driver = root / "driver"
        driver.mkdir()
        self.console = Console(repo, root / "jobs", driver, root / "runs", opencode_bin=str(fake))
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.console))
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = "http://127.0.0.1:%s" % self.server.server_address[1]

    def tearDown(self):
        running = self.console.active_job()
        if running:
            self.console.stop(running)
            time.sleep(0.2)
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def test_start_shows_progress_and_talk(self):
        request = Request(self.base + "/api/start", data=json.dumps({"from": 1, "to": 2, "lane": "server"}).encode("utf-8"), headers={"Content-Type": "application/json"})
        with urlopen(request) as response:
            job_id = json.load(response)["id"]
        self.assertTrue(job_id.startswith("42355-"))
        console = json.loads((self.console.jobs / job_id / "console.json").read_text(encoding="utf-8"))
        self.assertEqual(console["repo"], str(self.console.runs / job_id))
        again = Request(self.base + "/api/start", data=json.dumps({"from": 1, "to": 2, "lane": "server", "module": "42355"}).encode("utf-8"), headers={"Content-Type": "application/json"})
        with self.assertRaises(HTTPError) as raised:
            urlopen(again)
        self.assertEqual(raised.exception.code, 400)
        self.assertIn("已有一轮", raised.exception.read().decode("utf-8"))
        deadline = time.time() + 3
        status = {}
        while time.time() < deadline:
            with urlopen(self.base + "/api/jobs/" + job_id) as response:
                status = json.load(response)
            if status.get("alive") and status["steps"] and status["steps"][0]["status"] == "running":
                break
            time.sleep(0.05)
        self.assertTrue(status["alive"])
        self.assertEqual(status["steps"][0]["skill"], "1-spec-clarify")
        self.assertEqual([step["skill"] for step in status["steps"]], ["1-spec-clarify", "2-design-arch"])
        talk = {}
        deadline = time.time() + 3
        while time.time() < deadline:
            with urlopen(self.base + "/api/jobs/" + job_id + "/conversation") as response:
                talk = json.load(response)
            texts = [item.get("text") for item in talk.get("messages") or []]
            if "你好" in texts:
                break
            time.sleep(0.05)
        self.assertIn("1-spec-clarify.md", talk["messages"][0]["text"])
        self.assertEqual(talk["messages"][1]["text"], "启动 OpenCode")
        self.assertEqual(talk["messages"][2]["text"], "你好")
        page = urlopen(self.base + "/").read().decode("utf-8")
        self.assertIn("启动", page)
        self.assertIn("需求澄清", page)
        self.assertIn("验收验证", page)
        self.assertIn("实时更新 · 每 2 秒", page)
        with urlopen(self.base + "/api/meta") as response:
            meta = json.load(response)
        self.assertEqual(meta["from"], 0)
        self.assertEqual(meta["to"], 6)


class OpenCodeLaunchTests(unittest.TestCase):
    def _binary(self, root: Path, body: str) -> Path:
        path = root / "opencode"
        path.write_text("#!/usr/bin/env python3\n" + body, encoding="utf-8")
        path.chmod(0o755)
        return path

    def test_v1_keeps_dir_flag(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        base = Path(root.name)
        repo = base / "repo"
        repo.mkdir()
        binary = self._binary(
            base,
            "import sys\n"
            "if '--help' in sys.argv:\n"
            "    print('--dir string Working directory')\n"
            "    raise SystemExit(0)\n"
            "print(' '.join(sys.argv))\n",
        )
        log = base / "run.log"
        code = _run_opencode(str(binary), repo, "", "标题", "你好", log)
        self.assertEqual(code, 0)
        text = log.read_text(encoding="utf-8")
        self.assertIn("--dir", text)
        self.assertNotIn("--standalone", text)
        self.assertIn("你好", text)

    def test_v2_omits_dir_when_help_has_none(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        base = Path(root.name)
        repo = base / "repo"
        repo.mkdir()
        binary = self._binary(
            base,
            "import sys\n"
            "if '--help' in sys.argv:\n"
            "    print('FLAGS\\n  --worktree, -w')\n"
            "    raise SystemExit(0)\n"
            "print(' '.join(sys.argv))\n",
        )
        log = base / "run.log"
        code = _run_opencode(str(binary), repo, "provider/model", "标题", "你好", log)
        self.assertEqual(code, 0)
        text = log.read_text(encoding="utf-8")
        self.assertNotIn("--dir", text)
        self.assertNotIn("--standalone", text)
        self.assertIn("--model", text)
        self.assertIn("provider/model", text)


class PublishTests(unittest.TestCase):
    def test_branch_name(self):
        self.assertEqual(code_branch("42355-20261215-100252"), "dev_xcflow_42355-20261215-100252")

    def test_design_step_does_not_publish(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        job = Path(root.name) / "42355-20261215-100252"
        job.mkdir()
        state = {"history": []}
        step = {"stage": "2-design-arch", "key": "2-design-arch/both/2-design-arch"}
        self.assertTrue(_maybe_publish(job, state, step, Path(root.name)))
        self.assertNotIn("code_pushed", state)
        self.assertNotIn("code_pushed_stages", state)

    def test_rule_and_verify_each_commit_once(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        base = Path(root.name)
        repo = base / "run"
        job = base / "42355-20261215-100252"
        job.mkdir()
        env = os.environ.copy()
        env.update({
            "GIT_AUTHOR_NAME": "t",
            "GIT_AUTHOR_EMAIL": "t@example.com",
            "GIT_COMMITTER_NAME": "t",
            "GIT_COMMITTER_EMAIL": "t@example.com",
        })
        for rel in (
            "xcodeDev/game/client",
            "xcodeDev/game/server/Logic/mahjong_server",
        ):
            bare = base / (rel.replace("/", "_") + ".git")
            subprocess.run(["git", "init", "--bare", str(bare)], check=True, capture_output=True)
            work = repo / rel
            work.mkdir(parents=True)
            subprocess.run(["git", "-C", str(work), "init"], check=True, capture_output=True)
            subprocess.run(["git", "-C", str(work), "remote", "add", "origin", str(bare)], check=True, capture_output=True)
            (work / "kept.txt").write_text("base", encoding="utf-8")
            subprocess.run(["git", "-C", str(work), "add", "kept.txt"], check=True, capture_output=True, env=env)
            subprocess.run(["git", "-C", str(work), "commit", "-m", "base"], check=True, capture_output=True, env=env)
            subprocess.run(["git", "-C", str(work), "push", "-u", "origin", "HEAD:refs/heads/main"], check=True, capture_output=True)
        state = {"history": []}
        client = repo / "xcodeDev/game/client"
        (client / "code.ts").write_text("code", encoding="utf-8")
        step_code = {"stage": "4-code", "key": "4-code/both/4-code"}
        self.assertTrue(_maybe_publish(job, state, step_code, repo))
        (client / "rule.ts").write_text("rule", encoding="utf-8")
        step_rule = {"stage": "5-test-rule", "key": "5-test-rule/both/5-test-rule"}
        self.assertTrue(_maybe_publish(job, state, step_rule, repo))
        (client / "verify.ts").write_text("verify", encoding="utf-8")
        step_verify = {"stage": "6-test-verify", "key": "6-test-verify/both/6-test-verify"}
        self.assertTrue(_maybe_publish(job, state, step_verify, repo))
        self.assertTrue(_maybe_publish(job, state, step_rule, repo))
        bare = base / ".xflow_xc_xcodeDev_game_client.git"
        branch = "dev_xcflow_42355-20261215-100252"
        log = subprocess.run(
            ["git", "--git-dir", str(bare), "log", "--format=%s", branch],
            check=True,
            capture_output=True,
            text=True,
        )
        self.assertEqual(
            log.stdout.splitlines(),
            [
                "写入本轮 xc-flow 验收验证结果。",
                "写入本轮 xc-flow 规则测试结果。",
                "写入本轮 xc-flow 写码结果。",
                "base",
            ],
        )
        self.assertEqual(state["code_pushed_stages"], ["4-code", "5-test-rule", "6-test-verify"])

    def test_missing_repo_parks(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        job = Path(root.name) / "42355-20261215-100252"
        job.mkdir()
        state = {"history": []}
        step = {"stage": "4-code", "key": "4-code/both/4-code"}
        self.assertFalse(_maybe_publish(job, state, step, Path(root.name) / "repo"))
        self.assertEqual(state["status"], "parked")
        self.assertIn("找不到要上传的仓库", state["parked"]["reason"])

    def test_publish_commits_and_pushes_both_repos(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        base = Path(root.name)
        repo = base / "run"
        for rel in (
            "xcodeDev/game/client",
            "xcodeDev/game/server/Logic/mahjong_server",
        ):
            bare = base / (rel.replace("/", "_") + ".git")
            subprocess.run(["git", "init", "--bare", str(bare)], check=True, capture_output=True)
            work = repo / rel
            work.mkdir(parents=True)
            subprocess.run(["git", "-C", str(work), "init"], check=True, capture_output=True)
            subprocess.run(["git", "-C", str(work), "remote", "add", "origin", str(bare)], check=True, capture_output=True)
            env = os.environ.copy()
            env.update({
                "GIT_AUTHOR_NAME": "t",
                "GIT_AUTHOR_EMAIL": "t@example.com",
                "GIT_COMMITTER_NAME": "t",
                "GIT_COMMITTER_EMAIL": "t@example.com",
            })
            (work / "kept.txt").write_text("base", encoding="utf-8")
            subprocess.run(["git", "-C", str(work), "add", "kept.txt"], check=True, capture_output=True, env=env)
            subprocess.run(["git", "-C", str(work), "commit", "-m", "base"], check=True, capture_output=True, env=env)
            subprocess.run(["git", "-C", str(work), "push", "-u", "origin", "HEAD:refs/heads/main"], check=True, capture_output=True)
            (work / "wrote.ts").write_text("code", encoding="utf-8")
        branch = publish_code(repo, "42355-20261215-100252")
        self.assertEqual(branch, "dev_xcflow_42355-20261215-100252")
        for rel in (
            "xcodeDev/game/client",
            "xcodeDev/game/server/Logic/mahjong_server",
        ):
            bare = base / (rel.replace("/", "_") + ".git")
            shown = subprocess.run(
                ["git", "--git-dir", str(bare), "show", "%s:wrote.ts" % branch],
                check=True,
                capture_output=True,
                text=True,
            )
            self.assertEqual(shown.stdout, "code")

    def test_submodule_untracked_content_still_pushes(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        base = Path(root.name)
        repo = base / "run"
        env = os.environ.copy()
        env.update({
            "GIT_AUTHOR_NAME": "t",
            "GIT_AUTHOR_EMAIL": "t@example.com",
            "GIT_COMMITTER_NAME": "t",
            "GIT_COMMITTER_EMAIL": "t@example.com",
        })
        sub_bare = base / "dts.git"
        subprocess.run(["git", "init", "--bare", str(sub_bare)], check=True, capture_output=True)
        sub_src = base / "dts-src"
        sub_src.mkdir()
        subprocess.run(["git", "-C", str(sub_src), "init"], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(sub_src), "remote", "add", "origin", str(sub_bare)], check=True, capture_output=True)
        (sub_src / "fairygui.d.ts").write_text("declare const fgui: any;\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(sub_src), "add", "fairygui.d.ts"], check=True, capture_output=True, env=env)
        subprocess.run(["git", "-C", str(sub_src), "commit", "-m", "dts"], check=True, capture_output=True, env=env)
        subprocess.run(["git", "-C", str(sub_src), "push", "-u", "origin", "HEAD:refs/heads/main"], check=True, capture_output=True)
        for rel in (
            "xcodeDev/game/client",
            "xcodeDev/game/server/Logic/mahjong_server",
        ):
            bare = base / (rel.replace("/", "_") + ".git")
            subprocess.run(["git", "init", "--bare", str(bare)], check=True, capture_output=True)
            work = repo / rel
            work.mkdir(parents=True)
            subprocess.run(["git", "-C", str(work), "init"], check=True, capture_output=True)
            subprocess.run(["git", "-C", str(work), "remote", "add", "origin", str(bare)], check=True, capture_output=True)
            (work / "kept.txt").write_text("base", encoding="utf-8")
            subprocess.run(["git", "-C", str(work), "add", "kept.txt"], check=True, capture_output=True, env=env)
            subprocess.run(["git", "-C", str(work), "commit", "-m", "base"], check=True, capture_output=True, env=env)
            subprocess.run(["git", "-C", str(work), "push", "-u", "origin", "HEAD:refs/heads/main"], check=True, capture_output=True)
        client = repo / "xcodeDev/game/client"
        subprocess.run(
            ["git", "-C", str(client), "-c", "protocol.file.allow=always", "submodule", "add", str(sub_bare), "dts"],
            check=True,
            capture_output=True,
            env=env,
        )
        subprocess.run(["git", "-C", str(client), "commit", "-m", "add dts"], check=True, capture_output=True, env=env)
        subprocess.run(
            ["git", "-C", str(client), "push", "origin", "HEAD:refs/heads/main"],
            check=True,
            capture_output=True,
        )
        (client / "dts" / "protobuf-global.d.ts").write_text("declare global { const protobuf: any; }\n", encoding="utf-8")
        porcelain = subprocess.run(
            ["git", "-C", str(client), "status", "--porcelain"],
            check=True,
            capture_output=True,
            text=True,
        )
        self.assertIn("dts", porcelain.stdout)
        branch = publish_code(repo, "42355-20261218-113605", "写入本轮 xc-flow 规则测试结果。")
        bare = base / ".xflow_xc_xcodeDev_game_client.git"
        log = subprocess.run(
            ["git", "--git-dir", str(bare), "log", "--format=%s", branch],
            check=True,
            capture_output=True,
            text=True,
        )
        self.assertEqual(log.stdout.splitlines()[0], "add dts")
        self.assertTrue((client / "dts" / "protobuf-global.d.ts").is_file())


class StopTreeTests(unittest.TestCase):
    def test_detached_opencode_is_included(self):
        repo = "/xc-flow-runs/42355-20261215-110435"
        processes = [
            {"pid": 1, "ppid": 0, "sid": 1, "cwd": "/workspace", "cmd": "python3 serve_flow.py", "session_id": ""},
            {"pid": 855, "ppid": 1, "sid": 855, "cwd": "/root", "cmd": "opencode.exe serve --service", "session_id": "ses_parent"},
            {"pid": 892, "ppid": 855, "sid": 892, "cwd": repo, "cmd": "npm exec mcp", "session_id": ""},
            {"pid": 950, "ppid": 855, "sid": 950, "cwd": "/root", "cmd": "opencode-pty daemon", "session_id": ""},
            {"pid": 400, "ppid": 1, "sid": 400, "cwd": "/other", "cmd": "opencode.exe serve --service", "session_id": "ses_other"},
            {"pid": 401, "ppid": 400, "sid": 401, "cwd": "/other", "cmd": "sleep 2", "session_id": ""},
        ]
        chosen = pids_to_stop(processes, repo, {"ses_parent"}, 0, {1})
        self.assertEqual(chosen, {855, 892, 950})

    def test_runner_group_does_not_include_the_console(self):
        repo = "/xc-flow-runs/42355-20261215-110435"
        processes = [
            {"pid": 50, "ppid": 1, "sid": 50, "cwd": "/workspace", "cmd": "python3 serve_flow.py", "session_id": ""},
            {"pid": 100, "ppid": 50, "sid": 100, "cwd": repo, "cmd": "python3 run_commands.py", "session_id": ""},
            {"pid": 101, "ppid": 100, "sid": 100, "cwd": repo, "cmd": "opencode run", "session_id": ""},
        ]
        chosen = pids_to_stop(processes, repo, set(), 100, {50})
        self.assertEqual(chosen, {100, 101})

    def test_longer_job_path_is_not_the_same_run(self):
        repo = "/xc-flow-runs/42355-20261215-110435"
        processes = [
            {"pid": 7, "ppid": 1, "sid": 7, "cwd": repo + "-2", "cmd": "opencode run", "session_id": ""},
        ]
        self.assertEqual(pids_to_stop(processes, repo, set(), 0, set()), set())


class WebRoleTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        repo = root / "repo"
        (repo / workspace_root() / "doc").mkdir(parents=True)
        (repo / workspace_root() / "doc" / "xc_spce_info.json").write_text(
            json.dumps({"game_id": "42355", "project_profile": "game-mahjong"}), encoding="utf-8"
        )
        commands = repo / ".opencode" / "commands"
        commands.mkdir(parents=True)
        for name in ("1-spec-clarify", "2-design-arch"):
            (commands / ("%s.md" % name)).write_text("# %s\n" % name, encoding="utf-8")
        git = ["git", "-C", str(repo), "-c", "user.email=t@example.com", "-c", "user.name=t"]
        subprocess.run(["git", "-C", str(repo), "init"], check=True, capture_output=True)
        subprocess.run(git + ["add", ".xflow", ".opencode"], check=True, capture_output=True)
        subprocess.run(git + ["commit", "-m", "init"], check=True, capture_output=True)
        fake = root / "opencode"
        fake.write_text("#!/usr/bin/env python3\nimport time\ntime.sleep(30)\n", encoding="utf-8")
        fake.chmod(0o755)
        self.repo = repo
        self.runs = root / "runs"
        self.jobs = root / "jobs"
        self.web = Console(repo, self.jobs, root / "driver", self.runs, role="web")
        self.host = Console(repo, self.jobs, root / "driver", self.runs, opencode_bin=str(fake), role="local")

    def tearDown(self):
        alive = [item for item in self.host.list_jobs() if item.get("alive")]
        for item in alive:
            try:
                self.host.stop(item["id"])
            except ConsoleError:
                pass
        for item in self.host.list_jobs():
            work = self.runs / item["id"]
            if work.exists():
                remove_run_workspace([(self.repo, work)])
        self.tmp.cleanup()

    def test_web_enqueues_and_host_runs_opencode(self):
        job_id = self.web.start(1, 1, "server", "")
        job_dir = self.jobs / job_id
        self.assertFalse((self.runs / job_id).exists())
        control = json.loads((job_dir / "control.json").read_text(encoding="utf-8"))
        self.assertEqual(control["action"], "start")
        queued = json.loads((job_dir / "console.json").read_text(encoding="utf-8"))
        self.assertEqual(queued.get("opencode_bin") or "", "")
        self.assertTrue(self.web.status(job_id)["alive"])
        with self.assertRaises(ConsoleError) as raised:
            self.web.start(1, 1, "server", "", "42355")
        self.assertIn("已有一轮", str(raised.exception))
        self.host.drain()
        console = json.loads((job_dir / "console.json").read_text(encoding="utf-8"))
        self.assertEqual(console["repo"], str(self.runs / job_id))
        self.assertTrue(console.get("workspace"))
        self.assertTrue((job_dir / "heartbeat").is_file())
        self.assertTrue(self.web.status(job_id)["alive"])
        self.assertFalse((job_dir / "control.json").exists())

        def pump():
            deadline = time.time() + 8
            while time.time() < deadline:
                self.host.drain()
                time.sleep(0.05)

        threading.Thread(target=pump, daemon=True).start()
        self.web.stop(job_id)
        self.assertFalse(self.web.status(job_id)["alive"])
        self.assertFalse(self.host.status(job_id)["alive"])


if __name__ == "__main__":
    unittest.main()
