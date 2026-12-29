"""双端写码编排契约测试。"""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPT = Path(__file__).with_name("run_code.py")
SPEC = importlib.util.spec_from_file_location("code_runner", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


class CodeFlowTest(unittest.TestCase):
    def test_code_launcher_title(self):
        with tempfile.TemporaryDirectory() as tmp:
            task = MODULE.LeafTask("lane", "client", 1, 1, "p", ())
            launcher = MODULE.write_cmd_launcher(task, Path(tmp) / "prompt.md", Path(tmp) / "status", "dsh.cmd", "model")
            self.assertIn("title lane-client 4-4", launcher.read_text(encoding="utf-8-sig"))
            self.assertIn("$env:XC_LANE_TITLE = 'lane-client 4-4'", launcher.with_suffix(".ps1").read_text(encoding="utf-8-sig"))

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

    def test_auto_lane_uses_profile(self):
        with patch.object(MODULE, "profile_lanes", return_value={"server": True, "client": False}):
            self.assertEqual(MODULE.resolve_lane("auto"), "server")
            with self.assertRaises(SystemExit):
                MODULE.resolve_lane("both")
        with patch.object(MODULE, "profile_lanes", return_value={"server": True, "client": True}):
            self.assertEqual(MODULE.resolve_lane("auto"), "both")
        with patch.object(MODULE, "profile_lanes", return_value={"server": False, "client": True}):
            self.assertEqual(MODULE.resolve_lane("auto"), "client")
        with patch.object(MODULE, "profile_lanes", return_value={"server": False, "client": False}):
            with self.assertRaises(SystemExit):
                MODULE.resolve_lane("auto")

    def test_sequential_mode_runs_lanes_one_by_one(self):
        flow = {"phases": [{"skills": ["server", "client"], "mode": "sequential", "runner": "cmd", "model": "m"}]}
        with patch.object(MODULE, "build_tasks", return_value=["server-task", "client-task"]), \
             patch.object(MODULE, "run_wave") as run:
            MODULE.execute_flow("test", "agent", Path("."), True, flow, "both", None)
        self.assertEqual([call.args[3] for call in run.call_args_list], [["server-task"], ["client-task"]])

    def test_missing_mode_fails(self):
        flow = {"phases": [{"skills": ["server", "client"], "runner": "cmd", "model": "m"}]}
        with patch.object(MODULE, "build_tasks", return_value=["task"]), \
             patch.object(MODULE, "run_wave"):
            with self.assertRaises(ValueError):
                MODULE.execute_flow("test", "agent", Path("."), True, flow, "both", None)

    def test_configured_flow_uses_dsh_agent_runner(self):
        flow = MODULE.read_yaml(MODULE.FLOW)
        self.assertEqual(flow["phases"][0]["runner"], "main")
        with self.assertRaises(ValueError):
            MODULE.execute_flow("test", "agent", Path("."), True, flow, "both", None)

    def test_configured_flow_dispatches_both_lanes(self):
        flow = {"phases": [{"skills": ["server", "client"], "mode": "parallel", "runner": "cmd", "model": "m"}]}
        with patch.object(MODULE, "build_tasks", return_value=["task"]) as build, \
             patch.object(MODULE, "run_wave") as run:
            MODULE.execute_flow("test", "agent", Path("."), True, flow, "both", None)
        self.assertEqual(build.call_args.args[1], ["server", "client"])
        self.assertEqual(run.call_args.args[-1], "cmd")

    def test_selected_unexecutable_runner_fails(self):
        flow = {"phases": [{"skills": ["server", "client"], "runner": "main"}]}
        with self.assertRaises((RuntimeError, SystemExit, ValueError)):
            MODULE.execute_flow("test", "agent", Path("."), True, flow, "both", None)

    def test_single_lane_failure_propagates(self):
        flow = {"phases": [{"skills": ["server", "client"], "mode": "parallel", "runner": "cmd", "model": "m"}]}
        with patch.object(MODULE, "build_tasks", return_value=["task"]) as build, \
             patch.object(MODULE, "run_wave", side_effect=RuntimeError("失败")):
            with self.assertRaises(RuntimeError):
                MODULE.execute_flow("test", "agent", Path("."), False, flow, "client", None)
        self.assertEqual(build.call_args.args[1], ["client"])

    def test_random_regression_precedes_final_phase_gate(self):
        command = (MODULE.ROOT / "skills" / "land-source" / "SKILL.md").read_text(encoding="utf-8-sig")
        regression = command.index("run_random_loop.py --game")
        final_gate = command.index("--set-phase --clear-stale")
        self.assertLess(regression, final_gate)
        self.assertIn("不要 `stage-run mark --lane both`", command[regression:final_gate])

    def test_precheck_does_not_run_close_gate(self):
        command = (MODULE.ROOT / "skills" / "land-source" / "SKILL.md").read_text(encoding="utf-8-sig")
        precheck = command.index("4. 预检")
        regression = command.index("run_random_loop.py --game")
        precheck_body = command[precheck:regression]
        gate_cmd = "py -3 <技能包根>/scripts/common/tool-common-phase-gate.py"
        self.assertNotIn(gate_cmd, precheck_body)
        self.assertNotIn("tool-common-stage-run.py mark", precheck_body)
        self.assertEqual(command.count(gate_cmd), 1)
        self.assertLess(regression, command.index(gate_cmd))


if __name__ == "__main__":
    unittest.main()
