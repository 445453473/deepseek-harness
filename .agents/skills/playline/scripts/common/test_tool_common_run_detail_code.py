"""顶层 blueprint + land-source 组合编排契约测试（组合逻辑的归属已从 blueprint 私有脚本迁出）。"""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPT = Path(__file__).with_name("tool-common-run-detail-code.py")
SPEC = importlib.util.spec_from_file_location("detail_code_runner", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)
import lane_window_lib as WINDOW  # 窗口基建在共享库，执行事件需在库模块上打桩


class DetailCodeFlowTest(unittest.TestCase):
    def test_combined_prompt_uses_single_lane_commands(self):
        with tempfile.TemporaryDirectory() as tmp:
            task = MODULE.build_tasks("m", ["client", "server"], Path(tmp), scope="full")
            self.assertEqual([x.kind for x in task], ["client", "server"])
            for item in task:
                self.assertIn("--lane " + item.kind, item.prompt)
                self.assertIn("skills/land-source/SKILL.md", item.prompt)
                self.assertIn("tool-common-check-lane.py", item.prompt)
                self.assertIn("skills/write-blueprint/SKILL.md", item.prompt)
                self.assertIn("flow-" + item.kind + ".yaml", item.prompt)
                self.assertIn("当前会话", item.prompt)
                self.assertIn("禁止再启动", item.prompt)
                self.assertIn("--set-phase", item.prompt)
                self.assertIn("lane-" + item.kind + ".failed", item.prompt)
                self.assertEqual(item.stage_range, "3-4")
                launcher = MODULE.write_cmd_launcher(item, Path(tmp) / ("lane-" + item.kind + ".prompt.md"), Path(tmp) / "status", "dsh.cmd", "model")
                self.assertIn("title lane-" + item.kind + " 3-4", launcher.read_text(encoding="utf-8-sig"))
                self.assertIn("$env:XC_LANE_TITLE = 'lane-" + item.kind + " 3-4'", launcher.with_suffix(".ps1").read_text(encoding="utf-8-sig"))

    def test_launcher_stamps_progress_identity_when_present(self):
        with tempfile.TemporaryDirectory() as tmp:
            task = MODULE.build_tasks("m", ["server"], Path(tmp))[0]
            prompt = Path(tmp) / "lane-server.prompt.md"
            env = {
                "XC_PROGRESS_RUN_ID": "run-1",
                "XC_PROGRESS_SESSION_ID": "ses-main",
            }
            with patch.dict(os.environ, env, clear=False):
                launcher = MODULE.write_cmd_launcher(task, prompt, Path(tmp) / "status", "dsh.cmd", "model")
            script = launcher.with_suffix(".ps1").read_text(encoding="utf-8-sig")
            self.assertIn("$env:XC_PROGRESS_RUN_ID = 'run-1'", script)
            self.assertIn("$env:XC_PROGRESS_SESSION_ID = 'ses-main'", script)
            stamp = json.loads((Path(tmp) / "lane-server.progress.json").read_text(encoding="utf-8"))
            self.assertEqual(stamp, {"runId": "run-1", "parentSession": "ses-main", "lane": "server"})

    def test_configured_flow_uses_dsh_agent_runner(self):
        flow = MODULE.read_yaml(MODULE.FLOW)
        self.assertEqual(flow["phases"][0]["runner"], "main")

    def test_test_design_runs_beside_code_without_specified_gate(self):
        flow = MODULE.read_yaml(MODULE.FLOW)
        flow["phases"][0]["runner"] = "cmd"
        flow["phases"][0]["model"] = "m"
        builds = []

        def capture_build(module, lanes, run_dir, scope="full"):
            builds.append((list(lanes), scope))
            return [MODULE.LeafTask("lane", "x", 1, 1, "p", ())]

        with patch.object(MODULE, "select_lanes", return_value=["server", "client", "test"]), \
             patch.object(MODULE, "build_tasks", side_effect=capture_build), \
             patch.object(MODULE, "run_wave") as run:
            MODULE.execute_flow("m", "agent", Path("."), False, flow, "three")
        self.assertEqual(builds, [
            (["server", "client"], "full"),
            (["test"], "design"),
        ])
        self.assertEqual(run.call_count, 1)

    def test_single_wave_without_test_lane(self):
        flow = MODULE.read_yaml(MODULE.FLOW)
        flow["phases"][0]["runner"] = "cmd"
        flow["phases"][0]["model"] = "m"
        with patch.object(MODULE, "select_lanes", return_value=["server", "client"]), \
             patch.object(MODULE, "build_tasks", return_value=["server", "client"]) as build, \
             patch.object(MODULE, "run_wave") as run:
            MODULE.execute_flow("m", "agent", Path("."), True, flow, "both")
        self.assertEqual(build.call_args.args[1], ["server", "client"])
        self.assertEqual(build.call_args.kwargs.get("scope", "full"), "full")
        run.assert_called_once()

    def test_design_scope_kinds_and_prompts(self):
        with tempfile.TemporaryDirectory() as tmp:
            tasks = MODULE.build_tasks("m", ["server", "test"], Path(tmp), scope="design")
            self.assertEqual([t.kind for t in tasks], ["server-design", "test"])
            self.assertIn("--lane server", tasks[0].prompt)
            self.assertIn("禁止进入 land-source", tasks[0].prompt)
            self.assertNotIn("skills/land-source/SKILL.md", tasks[0].prompt)
            self.assertEqual(tasks[0].stage_range, "3")
            code = MODULE.build_tasks("m", ["server"], Path(tmp), scope="code")
            self.assertEqual(code[0].kind, "server-code")
            self.assertIn("skills/land-source/SKILL.md", code[0].prompt)
            self.assertNotIn("skills/write-blueprint/SKILL.md", code[0].prompt)
            self.assertEqual(code[0].stage_range, "4")

    @unittest.skipUnless(os.name == "nt", "仅验证 Windows 独立编排器")
    def test_detached_runner_uses_breakaway_and_visual_worker(self):
        class FakeProcess:
            pid = 1234

        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(MODULE.subprocess, "Popen", return_value=FakeProcess()) as popen:
                self.assertEqual(MODULE.launch_detached(Path(tmp), "both", "agent"), 1234)
            args = popen.call_args.args[0]
            self.assertIn("--worker-run-dir", args)
            self.assertNotIn("--detach", args)
            flags = popen.call_args.kwargs["creationflags"]
            self.assertTrue(flags & MODULE.subprocess.CREATE_BREAKAWAY_FROM_JOB)
            self.assertTrue(flags & MODULE.subprocess.DETACHED_PROCESS)

    @unittest.skipUnless(os.name == "nt", "仅验证 Windows 进程生命周期")
    def test_detached_process_survives_launcher_exit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            worker = root / "worker.py"
            launch = root / "launcher.py"
            worker.write_text(
                "import pathlib, sys, time\n"
                "time.sleep(2)\n"
                "pathlib.Path(sys.argv[1]).write_text('done', encoding='utf-8')\n",
                encoding="utf-8",
            )
            launch.write_text(
                "import subprocess, sys\n"
                "subprocess.Popen([sys.executable, sys.argv[1], sys.argv[2]], "
                "stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, "
                "creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_BREAKAWAY_FROM_JOB)\n",
                encoding="utf-8",
            )
            marker = root / "done"
            subprocess.run([sys.executable, str(launch), str(worker), str(marker)], check=True, timeout=10)
            import time
            deadline = time.monotonic() + 10
            while not marker.exists() and time.monotonic() < deadline:
                time.sleep(0.1)
            self.assertTrue(marker.exists(), "启动工具结束后独立进程未完成")

    @unittest.skipUnless(os.name == "nt", "仅验证 Windows 独立编排器")
    def test_detached_launch_failure_does_not_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(MODULE.subprocess, "Popen", side_effect=OSError("拒绝脱离作业对象")) as popen:
                with self.assertRaisesRegex(OSError, "拒绝脱离作业对象"):
                    MODULE.launch_detached(Path(tmp), "both", "agent")
            self.assertEqual(popen.call_count, 1)

    def test_reported_lane_failure_unblocks_parent(self):
        task = MODULE.LeafTask("lane", "server", 1, 1, "p", ("server",))

        class FakeLauncher:
            pid = 12345
            returncode = None

            def poll(self):
                return None

        with tempfile.TemporaryDirectory(dir=str(MODULE.ROOT)) as tmp:
            run_dir = Path(tmp)
            (run_dir / "lane-server.failed").write_text("闸门失败", encoding="utf-8")
            with patch.object(WINDOW, "_agent_event"), \
                 patch.object(MODULE.subprocess, "Popen", return_value=FakeLauncher()):
                with self.assertRaisesRegex(RuntimeError, "闸门失败"):
                    MODULE.run_cmd_wave("agent", "m", run_dir, [task], False)

    @unittest.skipUnless(os.name == "nt", "仅验证 Windows 终端退出")
    def test_exited_terminal_without_status_fails(self):
        task = MODULE.LeafTask("lane", "server", 1, 1, "p", ("server",))

        class FakeLauncher:
            pid = 12345
            returncode = 0

            def poll(self):
                return 0

        with tempfile.TemporaryDirectory(dir=str(MODULE.ROOT)) as tmp:
            with patch.object(WINDOW, "_agent_event"), \
                 patch.object(MODULE.subprocess, "Popen", return_value=FakeLauncher()):
                with self.assertRaisesRegex(RuntimeError, "可视化终端已退出但未写状态文件"):
                    MODULE.run_cmd_wave("agent", "m", Path(tmp), [task], False)

    @unittest.skipUnless(os.name == "nt", "仅验证 Windows 终端退出")
    def test_closed_terminal_waits_for_other_lane(self):
        tasks = [MODULE.LeafTask("lane", lane, i, 2, "p", (lane,))
                 for i, lane in enumerate(("server", "client"), 1)]

        class FakeLauncher:
            def __init__(self, code):
                self.returncode = code
                self.pid = 12345

            def poll(self):
                return self.returncode

        with tempfile.TemporaryDirectory(dir=str(MODULE.ROOT)) as tmp:
            run_dir = Path(tmp)
            polls = {"n": 0}

            def finish_client(_seconds):
                polls["n"] += 1
                (run_dir / "lane-client.done").write_text("0\n", encoding="utf-8")

            with patch.object(WINDOW, "_agent_event"), \
                 patch.object(MODULE.subprocess, "Popen", side_effect=[FakeLauncher(1), FakeLauncher(None)]), \
                 patch.object(MODULE.time, "sleep", side_effect=finish_client):
                with self.assertRaisesRegex(RuntimeError, "lane-server.*无法确定关闭原因"):
                    MODULE.run_cmd_wave("agent", "m", run_dir, tasks, False)
            self.assertGreaterEqual(polls["n"], 1)
            self.assertTrue((run_dir / "lane-client.done").is_file())

    def test_cmd_launch_failure_never_falls_back(self):
        task = MODULE.LeafTask("lane", "server", 1, 1, "p", ("server",))

        class FakeLauncher:
            returncode = 1
            pid = 12345

            def poll(self):
                return -1

        with tempfile.TemporaryDirectory(dir=str(MODULE.ROOT)) as tmp:
            with patch.object(WINDOW, "_agent_event"), \
                 patch.object(MODULE.subprocess, "Popen", return_value=FakeLauncher()):
                with self.assertRaises(RuntimeError) as ctx:
                    MODULE.run_cmd_wave("agent", "m", Path(tmp), [task], False)
        self.assertIn("未写状态文件", str(ctx.exception))


class StopOrchestrationTest(unittest.TestCase):
    @unittest.skipUnless(os.name == "nt", "仅 Windows 进程树终止")
    def test_stop_kills_registered_tree_and_records(self):
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = Path(tmp)
            (run_dir / "run.json").write_text('{"module": "m", "pid": 111, "lane": "both"}', encoding="utf-8")
            (run_dir / "lane-server.pid").write_text("222\n", encoding="ascii")
            (run_dir / "lane-client.pid").write_text("333\n", encoding="ascii")
            alive = {111: [True, False], 222: [True, False], 333: [True, False]}
            with patch.object(MODULE, "scanned_pids", return_value=[]), \
                 patch.object(MODULE, "pid_alive", side_effect=lambda pid: alive[pid].pop(0)), \
                 patch.object(MODULE.subprocess, "run") as run:
                self.assertEqual(MODULE.stop_run(run_dir), 0)
            self.assertEqual(sorted(call.args[0][2] for call in run.call_args_list), ["111", "222", "333"])
            self.assertEqual(json.loads((run_dir / "result.json").read_text(encoding="utf-8"))["status"], "stopped")

    @unittest.skipUnless(os.name == "nt", "仅 Windows 进程树终止")
    def test_stop_reports_survivor_without_marking_stopped(self):
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = Path(tmp)
            (run_dir / "run.json").write_text('{"module": "m", "pid": 111, "lane": "both"}', encoding="utf-8")
            with patch.object(MODULE, "scanned_pids", return_value=[]), \
                 patch.object(MODULE, "pid_alive", return_value=True), \
                 patch.object(MODULE.subprocess, "run"):
                self.assertEqual(MODULE.stop_run(run_dir), 1)
            self.assertFalse((run_dir / "result.json").exists())

    @unittest.skipUnless(os.name == "nt", "仅 Windows 进程树终止")
    def test_stop_keeps_finished_result(self):
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = Path(tmp)
            (run_dir / "run.json").write_text('{"module": "m", "pid": 111, "lane": "both"}', encoding="utf-8")
            (run_dir / "result.json").write_text('{"status": "pass"}', encoding="utf-8")
            with patch.object(MODULE, "scanned_pids", return_value=[]), \
                 patch.object(MODULE, "pid_alive", return_value=False), \
                 patch.object(MODULE.subprocess, "run"):
                self.assertEqual(MODULE.stop_run(run_dir), 0)
            self.assertEqual((run_dir / "result.json").read_text(encoding="utf-8").strip(), '{"status": "pass"}')

    @unittest.skipUnless(os.name == "nt", "仅 Windows 进程树终止")
    def test_stop_without_registered_process_reports_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(MODULE, "scanned_pids", return_value=[]):
                self.assertEqual(MODULE.stop_run(Path(tmp)), 1)

    def test_stop_rejects_missing_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(MODULE.stop_run(Path(tmp) / "missing"), 1)


class WaitOrchestrationTest(unittest.TestCase):
    def test_wait_returns_when_result_already_written(self):
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = Path(tmp)
            (run_dir / "result.json").write_text('{"status": "pass"}', encoding="utf-8")
            with patch.object(MODULE.time, "sleep", side_effect=AssertionError("已有结果不应等待")):
                self.assertEqual(MODULE.wait_run(run_dir), 0)

    def test_wait_reports_failure_reason(self):
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = Path(tmp)
            (run_dir / "result.json").write_text('{"status": "failed", "reason": "lane-client 失败"}', encoding="utf-8")
            self.assertEqual(MODULE.wait_run(run_dir), 1)

    def test_wait_stops_when_orchestrator_exits_without_result(self):
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = Path(tmp)
            (run_dir / "run.json").write_text('{"pid": 111}', encoding="utf-8")
            with patch.object(MODULE, "pid_alive", return_value=False), \
                 patch.object(MODULE.time, "sleep"):
                self.assertEqual(MODULE.wait_run(run_dir), 1)

    def test_wait_rejects_missing_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(MODULE.wait_run(Path(tmp) / "missing"), 1)


if __name__ == "__main__":
    unittest.main()
