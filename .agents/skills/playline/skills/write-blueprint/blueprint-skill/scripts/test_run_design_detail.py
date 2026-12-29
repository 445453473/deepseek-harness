"""三端详设编排契约测试。"""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPT = Path(__file__).with_name("run_design_detail.py")
SPEC = importlib.util.spec_from_file_location("design_detail_runner", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)
import lane_window_lib as WINDOW  # 窗口基建已抽到共享库，执行事件需在库模块上打桩


class DesignDetailFlowTest(unittest.TestCase):
    def test_lane_flow_includes_test(self):
        self.assertEqual(MODULE.LANES, ("server", "client", "test"))
        self.assertTrue(MODULE.LANE_FLOW["test"].is_file())
        skills = MODULE.lane_phase_skills("test")
        self.assertEqual(
            skills,
            [
                "1-test-source-skill",
                "2-test-common-skill",
                "3-test-base-skill",
                "4-test-case-skill",
                "5-test-plan-skill",
                "6-test-stage-skill",
                "7-test-check-skill",
            ],
        )
        flow = MODULE.read_yaml(MODULE.FLOW)
        self.assertEqual(flow["phases"][0]["skills"], ["server", "client", "test"])
    def test_validate_client_glob_and_bom(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            stages = root / "stages"
            stages.mkdir()
            (stages / "stage_1.md").write_text("正常内容\n无 TBD / ?? / 待确认。", encoding="utf-8-sig")
            (stages / "stage_2.md").write_text("正常内容", encoding="utf-8")
            pattern = stages / "stage_*.md"
            task = MODULE.LeafTask("lane", "client", 1, 1, "", ("stage",))
            with patch.object(MODULE, "ROOT", root), \
                 patch.object(MODULE, "_client_skill_outputs", return_value={"stage": [pattern]}):
                MODULE.validate_wave("m", [task])
                (stages / "stage_2.md").write_text("内容待完成：TBD", encoding="utf-8-sig")
                with self.assertRaisesRegex(RuntimeError, "模板占位"):
                    MODULE.validate_wave("m", [task])

    def test_validate_missing_glob_and_empty_bom_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            stages = root / "stages"
            stages.mkdir()
            pattern = stages / "stage_*.md"
            task = MODULE.LeafTask("lane", "client", 1, 1, "", ("stage",))
            with patch.object(MODULE, "ROOT", root), \
                 patch.object(MODULE, "_client_skill_outputs", return_value={"stage": [pattern]}):
                with self.assertRaisesRegex(RuntimeError, "缺少或为空"):
                    MODULE.validate_wave("m", [task])
                (stages / "stage_1.md").write_text("", encoding="utf-8-sig")
                with self.assertRaisesRegex(RuntimeError, "缺少或为空"):
                    MODULE.validate_wave("m", [task])

    def test_validate_client_real_template_placeholder(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            output = root / "client.md"
            output.write_text("字段：{{name}}", encoding="utf-8")
            task = MODULE.LeafTask("lane", "client", 1, 1, "", ("stage",))
            with patch.object(MODULE, "ROOT", root), \
                 patch.object(MODULE, "_client_skill_outputs", return_value={"stage": [output]}):
                with self.assertRaisesRegex(RuntimeError, "模板占位"):
                    MODULE.validate_wave("m", [task])

    @unittest.skipUnless(os.name == "nt", "仅验证 Windows 批处理参数传递")
    def test_windows_launcher_passes_single_line_instruction_to_read_full_prompt(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            task = MODULE.LeafTask("lane", "client", 1, 1, "第一行\n第二行", ())
            prompt = root / "lane-client.prompt.md"
            prompt.write_text(task.prompt, encoding="utf-8")
            capture = root / "args.json"
            helper = root / "capture.py"
            helper.write_text("import json, sys\nfrom pathlib import Path\nPath(sys.argv[1]).write_text(json.dumps(sys.argv[2:]), encoding='utf-8')\n", encoding="utf-8")
            wrapper = root / "dsh.cmd"
            wrapper.write_text(f'@echo off\n"{sys.executable}" "{helper}" "{capture}" %*\n', encoding="utf-8")
            launcher = MODULE.write_cmd_launcher(task, prompt, root / "status", str(wrapper), "model")
            subprocess.run(["powershell.exe", "-NoProfile", "-File", str(launcher.with_suffix(".ps1"))], check=True)
            args = json.loads(capture.read_text(encoding="utf-8"))
            self.assertEqual(args[0], "run")
            passed = next(arg for arg in args if "Read the complete instructions in" in arg)
            self.assertNotIn("\n", passed)
            self.assertIn(str(prompt), passed)
            self.assertIn("Read", passed)

    def test_design_only_launcher_title(self):
        with tempfile.TemporaryDirectory() as tmp:
            task = MODULE.build_tasks("m", ["server"], None, Path(tmp))[0]
            launcher = MODULE.write_terminal_launcher(task, Path(tmp) / "prompt.md", Path(tmp) / "status", "agent", "model")
            self.assertIn("lane-server 3-3", launcher.read_text(encoding="utf-8"))

    def test_combined_mode_flags_removed(self):
        for flag in ("--independent-code", "--detach", "--worker-run-dir"):
            with self.subTest(flag=flag), patch.object(sys, "argv", ["run_design_detail.py", flag, "x"]):
                with self.assertRaises(SystemExit):
                    MODULE.main()

    def test_build_tasks_stays_design_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            tasks = MODULE.build_tasks("m", ["server", "client", "test"], None, Path(tmp))
        self.assertEqual([t.kind for t in tasks], ["server", "client", "test"])
        for task in tasks:
            self.assertEqual(task.stage_range, "3-3")
            self.assertNotIn("skills/land-source/SKILL.md", task.prompt)
            self.assertNotIn("tool-common-check-lane.py --stage land-source", task.prompt)
            self.assertIn(f"flow-{task.kind}.yaml", task.prompt)

    def test_all_orchestrator_docs_use_local_flow(self):
        sdd = MODULE.ROOT / "skills"
        docs = [sdd / "lock-brief/brief-skill/SKILL.md",
                sdd / "freeze-contract/contract-skill/SKILL.md",
                sdd / "write-blueprint/blueprint-skill/SKILL.md",
                sdd / "land-source/code-skill/SKILL.md"]
        for path in docs:
            text = path.read_text(encoding="utf-8-sig")
            self.assertNotIn("flows.spec", text)
            self.assertNotIn("flows.design_arch", text)
            self.assertNotIn("flows.design_detail_", text)
            self.assertNotIn("flows.code_", text)
            self.assertIn("references/yaml/flow", text)

    def test_auto_lane_uses_profile(self):
        with patch.object(WINDOW, "profile_lanes", return_value={"server": True, "client": False}):
            self.assertEqual(MODULE.resolve_lane("auto"), "server")
            with self.assertRaises(SystemExit):
                MODULE.resolve_lane("both")
        with patch.object(WINDOW, "profile_lanes", return_value={"server": True, "client": True}):
            self.assertEqual(MODULE.resolve_lane("auto"), "three")
        with patch.object(WINDOW, "profile_lanes", return_value={"server": False, "client": True}):
            self.assertEqual(MODULE.resolve_lane("auto"), "client")
            self.assertEqual(MODULE.resolve_lane("client"), "client")
            with self.assertRaises(SystemExit):
                MODULE.resolve_lane("server")
        with patch.object(WINDOW, "profile_lanes", return_value={"server": False, "client": False}):
            with self.assertRaises(SystemExit):
                MODULE.resolve_lane("auto")
        with patch.object(WINDOW, "profile_lanes", return_value={"server": True, "client": True, "test": False}):
            self.assertEqual(MODULE.resolve_lane("auto"), "both")
            with self.assertRaises(SystemExit):
                MODULE.resolve_lane("test")

    def test_select_lanes_both_is_server_and_client(self):
        with patch.object(WINDOW, "profile_lanes", return_value={"server": True, "client": True, "test": True}):
            self.assertEqual(MODULE.select_lanes("both", None), ["server", "client"])
            self.assertEqual(MODULE.select_lanes("three", None), ["server", "client", "test"])
            self.assertEqual(MODULE.select_lanes("server,test", None), ["server", "test"])
        with patch.object(WINDOW, "profile_lanes", return_value={"server": True, "client": True, "test": False}):
            self.assertEqual(MODULE.select_lanes("both", None), ["server", "client"])
            with self.assertRaises(SystemExit):
                MODULE.select_lanes("three", None)
        with patch.object(WINDOW, "profile_lanes", return_value={"server": True, "client": False, "test": False}):
            self.assertEqual(MODULE.select_lanes("server", None), ["server"])
            with self.assertRaises(SystemExit):
                MODULE.select_lanes("test", None)

    def test_sequential_mode_runs_lanes_one_by_one(self):
        flow = {"phases": [{"skills": ["server", "client", "test"], "mode": "sequential", "runner": "cmd", "model": "m"}]}
        with patch.object(WINDOW, "profile_lanes", return_value={"server": True, "client": True, "test": True}), \
             patch.object(MODULE, "build_tasks", return_value=["server-task", "client-task", "test-task"]), \
             patch.object(MODULE, "run_wave") as run, \
             patch.object(MODULE, "finish_lane"):
            MODULE.execute_flow("m", "agent", Path("."), True, flow, "both", None)
        self.assertEqual(
            [call.args[3] for call in run.call_args_list],
            [["server-task"], ["client-task"], ["test-task"]],
        )

    def test_configured_flow_uses_dsh_agent_runner(self):
        flow = MODULE.read_yaml(MODULE.FLOW)
        self.assertEqual(flow["phases"][0]["runner"], "main")
        with patch.object(WINDOW, "profile_lanes", return_value={"server": True, "client": True, "test": True}):
            with self.assertRaises(ValueError):
                MODULE.execute_flow("m", "agent", Path("."), True, flow, "both", None)

    def test_auto_both_dispatches_three_lanes_together(self):
        flow = {"phases": [{"skills": ["server", "client", "test"], "mode": "parallel", "runner": "cmd", "model": "m"}]}
        with patch.object(WINDOW, "profile_lanes", return_value={"server": True, "client": True, "test": True}), \
             patch.object(MODULE, "build_tasks", return_value=["server-task", "client-task", "test-task"]) as build, \
             patch.object(MODULE, "run_wave") as run, patch.object(MODULE, "finish_lane"):
            MODULE.execute_flow("m", "agent", Path("."), True, flow, MODULE.resolve_lane("auto"), None)
        self.assertEqual(build.call_args.args[1], ["server", "client", "test"])
        run.assert_called_once()
        self.assertEqual(run.call_args.args[3], ["server-task", "client-task", "test-task"])

    def test_configured_flow_dispatches_both_lanes(self):
        flow = {"phases": [{"skills": ["server", "client", "test"], "mode": "parallel", "runner": "cmd", "model": "m"}]}
        with patch.object(WINDOW, "profile_lanes", return_value={"server": True, "client": True, "test": True}), \
             patch.object(MODULE, "build_tasks", return_value=["task"]) as build, \
             patch.object(MODULE, "run_wave") as run, \
             patch.object(MODULE, "finish_lane") as finish:
            MODULE.execute_flow("m", "agent", Path("."), True, flow, "both", None)
        self.assertEqual(build.call_args.args[1], ["server", "client"])
        self.assertEqual(run.call_args.args[-1], "cmd")
        finish.assert_called_once()

    def test_selected_unexecutable_runner_fails(self):
        flow = {"phases": [{"skills": ["server", "client", "test"], "runner": "main"}]}
        with patch.object(WINDOW, "profile_lanes", return_value={"server": True, "client": True, "test": True}):
            with self.assertRaises((RuntimeError, SystemExit, ValueError)):
                MODULE.execute_flow("m", "agent", Path("."), True, flow, "both", None)

    def test_lane_failure_propagates_without_finish(self):
        flow = {"phases": [{"skills": ["server", "client", "test"], "mode": "parallel", "runner": "cmd", "model": "m"}]}
        with patch.object(MODULE, "build_tasks", return_value=["task"]), \
             patch.object(MODULE, "run_wave", side_effect=RuntimeError("失败")), \
             patch.object(MODULE, "finish_lane") as finish:
            with self.assertRaises(RuntimeError):
                MODULE.execute_flow("test", "agent", Path("."), False, flow, "server", None)
        finish.assert_not_called()

    def test_cmd_launch_failure_never_falls_back(self):
        import tempfile

        task = MODULE.LeafTask(phase="lane", kind="server", index=1, total=1,
                               prompt="p", skills=("server",))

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

    def test_launch_failure_finishes_log_and_preserves_error(self):
        task = MODULE.LeafTask("lane", "server", 1, 1, "p", ("server",))
        with tempfile.TemporaryDirectory(dir=str(MODULE.ROOT)) as tmp:
            context = {"id": "known"}
            with patch.object(MODULE.flow_log, "safe_launch_context", return_value=context), \
                 patch.object(MODULE.flow_log, "safe_finish_launch") as finish, \
                 patch.object(MODULE.subprocess, "Popen", side_effect=OSError("启动失败")):
                with self.assertRaisesRegex(OSError, "启动失败"):
                    MODULE.run_wave("agent", "m", Path(tmp), [task], False, "agent")
            self.assertEqual(finish.call_args.args[0], context)
            self.assertEqual(finish.call_args.args[1], "failed")
            self.assertIn("启动失败", finish.call_args.args[3])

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
    def test_closed_terminal_fails_without_waiting_for_other_lane(self):
        tasks = [MODULE.LeafTask("lane", lane, i, 2, "p", (lane,))
                 for i, lane in enumerate(("server", "client"), 1)]

        class FakeLauncher:
            def __init__(self, code):
                self.returncode = code
                self.pid = 12345

            def poll(self):
                return self.returncode

        with tempfile.TemporaryDirectory(dir=str(MODULE.ROOT)) as tmp:
            with patch.object(WINDOW, "_agent_event"), \
                 patch.object(MODULE.subprocess, "Popen", side_effect=[FakeLauncher(1), FakeLauncher(None)]), \
                 patch.object(MODULE.time, "sleep", side_effect=AssertionError("不应继续等待")):
                with self.assertRaisesRegex(RuntimeError, "lane-server.*无法确定关闭原因"):
                    MODULE.run_cmd_wave("agent", "m", Path(tmp), tasks, False)


if __name__ == "__main__":
    unittest.main()
