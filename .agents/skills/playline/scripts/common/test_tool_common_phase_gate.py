# -*- coding: utf-8 -*-
"""契约测试：阶段聚合闸门的清单、别名与占位展开。"""
from __future__ import annotations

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
    _xc_boot = _xc_parent / "scripts" / "common" / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
from bootstrap import workspace_root  # noqa: E402

import importlib.util
import contextlib
import glob
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import yaml

COMMON = Path(__file__).resolve().parent
SCRIPT = COMMON / "tool-common-phase-gate.py"
SPEC = importlib.util.spec_from_file_location("tool_common_phase_gate", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)
ANALYSIS_SPEC = importlib.util.spec_from_file_location("phase_test_analysis", COMMON / "tool-common-analysis.py")
ANALYSIS = importlib.util.module_from_spec(ANALYSIS_SPEC)
ANALYSIS_SPEC.loader.exec_module(ANALYSIS)


class PhaseGateEvidenceTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.mod = self.root / "run/m"
        self.mod.mkdir(parents=True)
        (self.mod.parent / "change.yaml").write_text(
            "project_profile: demo\ngame_info:\n  game_id: m\n", encoding="utf-8")
        self.input = self.root / "input.md"
        self.input.write_text("input", encoding="utf-8")
        self.checker = self.root / "checker.py"
        self.checker.write_text("checker", encoding="utf-8")
        self.report = self.root / "check.md"
        self.report.write_text("失败的旧报告", encoding="utf-8")
        self.manifest = self.root / "gate.yaml"
        self.item = {"id": "a", "cmd": ["python", str(self.checker)],
                     "report": str(self.report), "inputs": [str(self.input)]}
        self.save_manifest()
        self.previous = self.mod / "runtime/phase_gate/contract.json"
        self.previous.parent.mkdir(parents=True)
        self.calls = 0
        self.mutate = None
        self.check_rc = 1

    def save_manifest(self):
        self.manifest.write_text(yaml.safe_dump({"stage": "contract", "phase": "contract_frozen",
                                                "preflight": False, "checks": [self.item]}), encoding="utf-8")

    def run_gate(self, *args, lane="server"):
        def run(cmd, _root, _timeout):
            if str(self.checker) in cmd:
                self.calls += 1
                if self.mutate:
                    self.mutate()
                if self.check_rc == 0:
                    self.report.write_text("通过", encoding="utf-8")
                return self.check_rc, "checker", ""
            return 0, "ok", ""
        with patch.object(MODULE, "repo_root", return_value=self.root), \
             patch.object(MODULE, "profile_data", return_value={"lanes": {"server": True, "client": True}}), \
             patch.object(MODULE, "run_cmd", side_effect=run), \
             patch.object(MODULE.flow_log, "record_gate"), \
             patch.object(MODULE, "_record_stage_failure"):
            rc = MODULE.main(["--module", "m", "--stage", "contract", "--lane", lane,
                              "--manifest", str(self.manifest), *args])
        payload = json.loads(self.previous.read_text(encoding="utf-8"))
        return rc, next(row for row in payload["checks"] if row["id"] == "a")

    def test_report_output_is_not_its_own_changing_input(self):
        self.item["inputs"] = [str(self.input), str(self.report)]
        self.save_manifest()
        self.check_rc = 0
        self.assertEqual(self.run_gate()[0], 0)

    def test_other_check_reuse_skip_and_rerun_remain_unchanged(self):
        self.item["id"] = "a"
        self.item["lanes"] = ["server"]
        self.save_manifest()
        self.check_rc = 0
        self.assertEqual(self.run_gate()[0], 0)
        self.check_rc = 1
        self.assertEqual(self.run_gate("--only-failed")[0], 0)
        self.assertEqual(self.calls, 1)
        self.assertEqual(self.run_gate("--skip-check-ids", "a")[0], 0)
        self.assertEqual(self.calls, 1)
        self.assertNotEqual(self.run_gate("--rerun-passed")[0], 0)
        self.assertEqual(self.calls, 2)
        self.report.unlink()
        rc, row = self.run_gate("--skip-check-ids", "a")
        self.assertNotEqual(rc, 0)
        self.assertEqual(row["status"], "fail")
        self.assertEqual(self.calls, 3)

    def test_client_check_reuse_and_lane_filter_are_unchanged(self):
        self.item["lanes"] = ["client"]
        self.save_manifest()
        self.check_rc = 0
        self.assertEqual(self.run_gate(lane="client")[0], 0)
        self.check_rc = 1
        self.assertEqual(self.run_gate("--only-failed", lane="client")[0], 0)
        self.assertEqual(self.calls, 1)
        self.assertNotEqual(self.run_gate("--rerun-passed", lane="client")[0], 0)
        self.assertEqual(self.calls, 2)

    def test_equivalent_analysis_path_runs_real_subprocess_on_skip_and_reuse(self):
        script = self.root / "scripts/common/tool-common-analysis.py"
        script.parent.mkdir(parents=True)
        script.write_text(
            "import pathlib, sys\n"
            "counter = pathlib.Path(sys.argv[3])\n"
            "counter.write_text(str(int(counter.read_text()) + 1 if counter.exists() else 1))\n"
            "pathlib.Path(sys.argv[2]).write_text('ok')\n", encoding="utf-8")
        counter = self.root / "count.txt"
        self.item["cmd"] = ["py", "-3", "{repo}/scripts/common/../common/tool-common-analysis.py",
                            "check", str(self.report), str(counter)]
        self.save_manifest()
        real_run = MODULE.run_cmd
        def run(cmd, cwd, timeout):
            if "check" in cmd:
                return real_run(cmd, cwd, timeout)
            return 0, "ok", ""
        with patch.object(MODULE, "repo_root", return_value=self.root), \
             patch.object(MODULE, "profile_data", return_value={"lanes": {"server": True, "client": False}}), \
             patch.object(MODULE, "run_cmd", side_effect=run), \
             patch.object(MODULE.flow_log, "record_gate"), \
             patch.dict(os.environ, {"XC_FLOW_MODULE_DIR": ""}):
            base = ["--module", "m", "--stage", "contract", "--lane", "server", "--manifest", str(self.manifest)]
            self.assertEqual(MODULE.main(base + ["--skip-check-ids", "a"]), 0)
            self.assertEqual(MODULE.main(base + ["--only-failed"]), 0)
        self.assertEqual(counter.read_text(), "2")

    def test_early_exit_analysis_invocations_rejected_before_skip(self):
        script = self.root / "scripts/common/tool-common-analysis.py"
        script.parent.mkdir(parents=True)
        marker = self.root / "executed.txt"
        script.write_text("from pathlib import Path\nPath(%r).write_text('executed')\n" % str(marker), encoding="utf-8")
        flags = [("-h",), ("-?",), ("-V",), ("-VV",), ("--help",), ("--version",),
                 ("-uV",), ("-uh",), ("-X", "utf8", "-V"), ("--help-env",),
                 ("--help-xoptions",), ("--help-all",)]
        real_run = MODULE.run_cmd
        calls = []
        def run(cmd, cwd, timeout):
            calls.append(cmd)
            if "check" in cmd:
                return real_run(cmd, cwd, timeout)
            return 0, "ok", ""
        with patch.object(MODULE, "repo_root", return_value=self.root), \
             patch.object(MODULE, "profile_data", return_value={"lanes": {"server": True, "client": False}}), \
             patch.object(MODULE, "run_cmd", side_effect=run), \
             patch.object(MODULE.flow_log, "record_gate"), \
             patch.dict(os.environ, {"XC_FLOW_MODULE_DIR": ""}):
            base = ["--module", "m", "--stage", "contract", "--lane", "server", "--manifest", str(self.manifest)]
            for options in flags:
                with self.subTest(options=options):
                    proc = subprocess.run([sys.executable, *options, str(script), "check"],
                                          cwd=self.root, capture_output=True, timeout=30)
                    self.assertEqual(proc.returncode, 0)
                    self.assertFalse(marker.exists())
                    self.item["cmd"] = [sys.executable, *options, "{repo}/scripts/common/tool-common-analysis.py", "check"]
                    self.save_manifest()
                    for extra in ([], ["--skip-check-ids", "a"], ["--only-failed"], ["--set-phase"]):
                        calls.clear()
                        output = io.StringIO()
                        with contextlib.redirect_stdout(output):
                            self.assertEqual(MODULE.main(base + extra), 2, (options, extra))
                        self.assertIn("分析检查 a 的 Python 选项会提前退出", output.getvalue())
                        self.assertEqual(calls, [])
                        self.assertFalse(marker.exists())

    def test_early_exit_option_values_are_not_rejected(self):
        script = self.root / "scripts/common/tool-common-analysis.py"
        script.parent.mkdir(parents=True)
        marker = self.root / "executed.txt"
        script.write_text("from pathlib import Path\nPath(%r).write_text('ok')\n" % str(marker), encoding="utf-8")
        real_run = MODULE.run_cmd
        calls = []
        def run(cmd, cwd, timeout):
            calls.append(cmd)
            if "check" in cmd:
                return real_run(cmd, cwd, timeout)
            return 0, "ok", ""
        with patch.object(MODULE, "repo_root", return_value=self.root), \
             patch.object(MODULE, "profile_data", return_value={"lanes": {"server": True, "client": False}}), \
             patch.object(MODULE, "run_cmd", side_effect=run), \
             patch.object(MODULE.flow_log, "record_gate"), \
             patch.dict(os.environ, {"XC_FLOW_MODULE_DIR": ""}):
            base = ["--module", "m", "--stage", "contract", "--lane", "server", "--manifest", str(self.manifest)]
            for options in ([], ["-u"], ["-W", "-h"], ["-X", "-V"], ["-uW", "-h"], ["--"]):
                with self.subTest(options=options):
                    marker.unlink(missing_ok=True)
                    self.item["cmd"] = [sys.executable, *options, str(script), "check"]
                    self.save_manifest()
                    self.assertEqual(MODULE.main(base + ["--skip-check-ids", "a"]), 0)
                    self.assertTrue(marker.exists())
            self.item["cmd"] = [sys.executable, "-h", "wrapper.py", str(script), "check"]
            self.save_manifest()
            calls.clear()
            self.assertEqual(MODULE.main(base + ["--skip-check-ids", "a"]), 2)
            self.assertFalse(any("wrapper.py" in cmd for cmd in calls))

    def test_unknown_flags_never_restore_analysis_reuse(self):
        script = self.root / "scripts/common/tool-common-analysis.py"
        script.parent.mkdir(parents=True)
        marker = self.root / "executed.txt"
        script.write_text("from pathlib import Path\nPath(%r).write_text('executed')\n" % str(marker), encoding="utf-8")
        examples = [
            (("-h", "-z"), 0), (("-V", "--unknown"), 2), (("-u", "-h", "-z"), 0),
            (("-hz",), 0), (("-z", "-h"), 2), (("-zh",), 2),
            (("-W", "-h", "-z"), 2), (("-X", "-V", "--unknown"), 2),
            (("-z",), 2), (("--unknown",), 2), (("--unknown", "value"), 2),
        ]
        self.previous.write_text(json.dumps({"checks": [{"id": "a", "status": "pass", "report": str(self.report)}]}), encoding="utf-8")
        real_run = MODULE.run_cmd
        calls = []
        def run(cmd, cwd, timeout):
            calls.append(cmd)
            if "check" in cmd:
                return real_run(cmd, cwd, timeout)
            return 0, "ok", ""
        with patch.object(MODULE, "repo_root", return_value=self.root), \
             patch.object(MODULE, "profile_data", return_value={"lanes": {"server": True, "client": False}}), \
             patch.object(MODULE, "run_cmd", side_effect=run), \
             patch.object(MODULE.flow_log, "record_gate"), \
             patch.dict(os.environ, {"XC_FLOW_MODULE_DIR": ""}):
            base = ["--module", "m", "--stage", "contract", "--lane", "server", "--manifest", str(self.manifest)]
            for options, exit_code in examples:
                with self.subTest(options=options):
                    proc = subprocess.run([sys.executable, *options, str(script), "check"],
                                          cwd=self.root, capture_output=True, timeout=30)
                    self.assertEqual(proc.returncode, exit_code)
                    self.assertFalse(marker.exists())
                    self.item["cmd"] = ["py", "-3", *options, "{repo}/scripts/common/../common/tool-common-analysis.py", "check"]
                    self.save_manifest()
                    for extra in ([], ["--skip-check-ids", "a"], ["--only-failed"], ["--rerun-passed"], ["--set-phase"]):
                        self.previous.write_text(json.dumps({"checks": [{"id": "a", "status": "pass", "report": str(self.report)}]}), encoding="utf-8")
                        calls.clear()
                        output = io.StringIO()
                        with contextlib.redirect_stdout(output):
                            self.assertEqual(MODULE.main(base + extra), 2, (options, extra))
                        if options in (("-W", "-h", "-z"), ("-X", "-V", "--unknown"),
                                       ("-z",), ("--unknown",), ("--unknown", "value")):
                            self.assertIn("无法识别", output.getvalue())
                        self.assertEqual(calls, [])
                        self.assertFalse(marker.exists())
            for options in (("-W", "-h"), ("-X", "-V"), ("-uW", "-h")):
                with self.subTest(valid=options):
                    self.item["cmd"] = ["py", "-3", *options, str(script), "check"]
                    self.save_manifest()
                    marker.unlink(missing_ok=True)
                    self.assertEqual(MODULE.main(base + ["--skip-check-ids", "a"]), 0)
                    self.assertTrue(marker.exists())
            for wrapper in (["py", "-3", "-z", "wrapper.py", str(script), "check"],
                            ["py", "-3", "-z", "-c", "pass", str(script), "check"],
                            ["py", "-3", "-z", "-m", "wrapper", str(script), "check"]):
                with self.subTest(wrapper=wrapper):
                    self.item["cmd"] = wrapper
                    self.save_manifest()
                    calls.clear()
                    self.assertEqual(MODULE.main(base + ["--skip-check-ids", "a"]), 2)
                    self.assertFalse(any("check" in cmd for cmd in calls))

    def test_disabled_or_other_lane_early_exit_analysis_is_not_rejected(self):
        self.item["cmd"] = ["py", "-3", "-V", "scripts/common/tool-common-analysis.py", "check"]
        for attrs in ({"enabled": False}, {"lanes": ["client"]}):
            with self.subTest(attrs=attrs):
                self.item.update(attrs)
                self.save_manifest()
                with patch.object(MODULE, "repo_root", return_value=self.root), \
                     patch.object(MODULE, "profile_data", return_value={"lanes": {"server": True, "client": True}}), \
                     patch.object(MODULE, "run_cmd", return_value=(0, "ok", "")), \
                     patch.object(MODULE.flow_log, "record_gate"):
                    self.assertEqual(MODULE.main(["--module", "m", "--stage", "contract", "--lane", "server",
                                                  "--manifest", str(self.manifest)]), 0)
                self.item.pop("enabled", None)
                self.item.pop("lanes", None)

    def test_analysis_target_unsupported_structures_fail_closed(self):
        script = self.root / "scripts/common/tool-common-analysis.py"
        script.parent.mkdir(parents=True)
        marker = self.root / "marker.txt"
        script.write_text("from pathlib import Path\nPath(%r).write_text('bad')\n" % str(marker), encoding="utf-8")
        canonical = "{repo}/scripts/common/../common/tool-common-analysis.py"
        examples = [
            ["py", "-3", "-h", "--unknown", "other.py", canonical, "check"],
            ["py", "-3", "--unknown", "other.py", canonical, "check"],
            ["python", "-z", canonical, "check"],
            ["python", canonical, "--arg", "check"],
        ]
        probe = subprocess.run([sys.executable, "-h", "--unknown", "other.py", str(script), "check"],
                               cwd=self.root, capture_output=True, timeout=30)
        self.assertEqual(probe.returncode, 0)
        self.assertFalse(marker.exists())
        with patch.object(MODULE, "repo_root", return_value=self.root), \
             patch.object(MODULE, "profile_data", return_value={"lanes": {"server": True, "client": False}}), \
             patch.object(MODULE, "run_cmd", return_value=(0, "ok", "")) as run, \
             patch.object(MODULE.flow_log, "record_gate"):
            base = ["--module", "m", "--stage", "contract", "--lane", "server", "--manifest", str(self.manifest)]
            for cmd in examples:
                with self.subTest(cmd=cmd):
                    self.item["cmd"] = cmd
                    self.save_manifest()
                    for flags in ([], ["--skip-check-ids", "a"], ["--only-failed"], ["--rerun-passed"],
                                  ["--skip-check-ids", "a", "--only-failed"], ["--set-phase"]):
                        self.previous.write_text(json.dumps({"checks": [{"id": "a", "status": "pass"}]}), encoding="utf-8")
                        run.reset_mock()
                        output = io.StringIO()
                        with contextlib.redirect_stdout(output):
                            self.assertEqual(MODULE.main(base + flags), 2, (cmd, flags))
                        self.assertIn("FAIL phase-gate", output.getvalue())
                        run.assert_not_called()
        self.assertFalse(marker.exists())

    def test_ordinary_wrapper_really_runs_and_reuses_its_report(self):
        wrapper = self.root / "wrapper.py"
        counter = self.root / "wrapper-count.txt"
        wrapper.write_text("from pathlib import Path\np=Path(%r)\np.write_text(str(int(p.read_text())+1 if p.exists() else 1))\n" % str(counter), encoding="utf-8")
        self.item["cmd"] = [sys.executable, str(wrapper), "ordinary.py", "check"]
        self.save_manifest()
        actual_run = MODULE.run_cmd
        def run(cmd, cwd, timeout):
            return actual_run(cmd, cwd, timeout) if str(wrapper) in cmd else (0, "ok", "")
        with patch.object(MODULE, "repo_root", return_value=self.root), \
             patch.object(MODULE, "profile_data", return_value={"lanes": {"server": True, "client": False}}), \
             patch.object(MODULE, "run_cmd", side_effect=run), \
             patch.object(MODULE.flow_log, "record_gate"), \
             patch.dict(os.environ, {"XC_FLOW_MODULE_DIR": ""}):
            base = ["--module", "m", "--stage", "contract", "--lane", "server", "--manifest", str(self.manifest)]
            self.assertEqual(MODULE.main(base), 0)
            self.assertEqual(MODULE.main(base + ["--only-failed"]), 0)
        self.assertEqual(counter.read_text(), "1")

    def test_real_interpreter_entry_and_options_respect_data_arguments(self):
        script = self.root / "scripts/common/tool-common-analysis.py"
        script.parent.mkdir(parents=True)
        script.write_text("raise SystemExit(9)\n", encoding="utf-8")
        wrapper = self.root / "wrapper.py"
        counter = self.root / "wrapper-count-real.txt"
        wrapper.write_text("from pathlib import Path\np=Path(%r)\np.write_text(str(int(p.read_text())+1 if p.exists() else 1))\n" % str(counter), encoding="utf-8")
        module = self.root / "wrapper_module.py"
        module.write_text(wrapper.read_text(encoding="utf-8"), encoding="utf-8")
        code = "from pathlib import Path; p=Path(%r); p.write_text(str(int(p.read_text())+1 if p.exists() else 1))" % str(counter)
        commands = [
            ["python", str(wrapper), str(script), "check"],
            ["py", "-3", str(wrapper), str(script), "check"],
            ["python", "-c", code, str(script), "check"],
            ["python", "-m", "wrapper_module", str(script), "check"],
            ["python", "-W", str(script), str(wrapper), "check"],
            ["python", "-X", str(script), str(wrapper), "check"],
            ["python", "--", str(wrapper), str(script), "check"],
            ["python", str(wrapper), "-z", str(script), "check"],
        ]
        actual = MODULE.run_cmd
        def run(cmd, cwd, timeout):
            return actual(cmd, cwd, timeout) if "check" in cmd else (0, "ok", "")
        with patch.object(MODULE, "repo_root", return_value=self.root), \
             patch.object(MODULE, "profile_data", return_value={"lanes": {"server": True, "client": False}}), \
             patch.object(MODULE, "run_cmd", side_effect=run), \
             patch.object(MODULE.flow_log, "record_gate"), \
             patch.dict(os.environ, {"XC_FLOW_MODULE_DIR": ""}):
            base = ["--module", "m", "--stage", "contract", "--lane", "server", "--manifest", str(self.manifest)]
            for command in commands:
                with self.subTest(command=command):
                    self.item["cmd"] = command
                    self.save_manifest()
                    self.previous.unlink(missing_ok=True)
                    before = int(counter.read_text()) if counter.exists() else 0
                    self.assertEqual(MODULE.main(base), 0)
                    self.assertEqual(int(counter.read_text()), before + 1)
                    self.assertEqual(MODULE.main(base + ["--only-failed"]), 0)
                    self.assertEqual(MODULE.main(base + ["--skip-check-ids", "a"]), 0)
                    self.assertEqual(int(counter.read_text()), before + 1)

    def test_four_real_manifest_analysis_commands_execute_with_skip_flags(self):
        script = self.root / "scripts/common/tool-common-analysis.py"
        script.parent.mkdir(parents=True)
        counter = self.root / "stage-counts.json"
        script.write_text("import json, pathlib, sys\n"
            "p=pathlib.Path(%r)\n" % str(counter) +
            "stage=sys.argv[sys.argv.index('--stage')+1]\n"
            "counts=json.loads(p.read_text()) if p.exists() else {}\n"
            "counts[stage]=counts.get(stage,0)+1\np.write_text(json.dumps(counts))\n"
            "root=pathlib.Path(sys.argv[sys.argv.index('--module-dir')+1])\n"
            "report=root/stage/'runtime/analysis/check.md'\n"
            "report.parent.mkdir(parents=True,exist_ok=True)\nreport.write_text('ok')\n", encoding="utf-8")
        actual = MODULE.run_cmd
        def run(cmd, cwd, timeout):
            return actual(cmd, cwd, timeout) if "check" in cmd else (0, "ok", "")
        with patch.object(MODULE, "repo_root", return_value=self.root), \
             patch.object(MODULE, "profile_data", return_value={"lanes": {"server": True, "client": False}}), \
             patch.object(MODULE, "run_cmd", side_effect=run), \
             patch.object(MODULE.flow_log, "record_gate"), \
             patch.dict(os.environ, {"XC_FLOW_MODULE_DIR": ""}):
            for stage, cid in (("brief", "analysis"), ("contract", "arch-analysis")):
                with self.subTest(stage=stage):
                    original = yaml.safe_load((COMMON / "phase_gates" / (stage + ".yaml")).read_text(encoding="utf-8"))
                    item = dict(next(row for row in original["checks"] if row["id"] == cid), inputs=[])
                    self.manifest.write_text(yaml.safe_dump({"stage": stage, "preflight": False, "checks": [item]}), encoding="utf-8")
                    base = ["--module", "m", "--stage", stage, "--lane", "server", "--manifest", str(self.manifest)]
                    self.assertEqual(MODULE.main(base + ["--skip-check-ids", cid]), 0)
                    self.assertEqual(MODULE.main(base + ["--only-failed"]), 0)
        self.assertEqual(json.loads(counter.read_text()), {stage: 2 for stage in ("brief", "contract")})

    def test_unknown_interpreter_option_is_never_skipped(self):
        examples = [["python", "-z", "wrapper.py", "check"],
                    ["py", "-3", "--unknown", "wrapper.py", "check"],
                    ["python", "-z", "-c", "pass", "check"]]
        with patch.object(MODULE, "repo_root", return_value=self.root), \
             patch.object(MODULE, "profile_data", return_value={"lanes": {"server": True, "client": False}}), \
             patch.object(MODULE, "run_cmd", return_value=(0, "ok", "")) as run, \
             patch.object(MODULE.flow_log, "record_gate"):
            base = ["--module", "m", "--stage", "contract", "--lane", "server", "--manifest", str(self.manifest)]
            for cmd in examples:
                with self.subTest(cmd=cmd):
                    self.item["cmd"] = cmd
                    self.save_manifest()
                    for flags in ([], ["--skip-check-ids", "a"], ["--only-failed"], ["--rerun-passed"]):
                        self.previous.write_text(json.dumps({"checks": [{"id": "a", "status": "pass"}]}), encoding="utf-8")
                        run.reset_mock()
                        with contextlib.redirect_stdout(io.StringIO()):
                            self.assertEqual(MODULE.main(base + flags), 2)
                        run.assert_not_called()

    def test_analysis_reports_point_to_check_output(self):
        for stage, check in (("contract", "arch-analysis"),):
            doc = yaml.safe_load((COMMON / "phase_gates" / (stage + ".yaml")).read_text(encoding="utf-8"))
            item = next(item for item in doc["checks"] if item["id"] == check)
            self.assertTrue(item["report"].endswith("/analysis/check.md"))

    def test_spec_analysis_report_matches_actual_check_output(self):
        doc = yaml.safe_load((COMMON / "phase_gates/brief.yaml").read_text(encoding="utf-8"))
        item = next(item for item in doc["checks"] if item["id"] == "analysis")
        ctx = {"module_dir": str(self.mod)}
        report = Path(MODULE.expand(item["report"], ctx))
        old_report = self.mod / "brief/runtime/analysis/report.md"
        old_report.parent.mkdir(parents=True)
        old_report.write_text("旧分析报告", encoding="utf-8")
        previous = [{"id": "analysis", "status": "pass", "report": str(old_report)}]
        self.assertNotIn("analysis", MODULE.passed_ids_still_fresh(previous, [item], ctx, self.root))

        cmd = [MODULE.expand(str(arg), ctx) for arg in item["cmd"]]
        self.assertEqual(cmd[:2], ["py", "-3"])
        with patch.object(ANALYSIS, "ROOT", self.root), \
             patch.object(ANALYSIS, "CHANGE", self.root / "absent.yaml"), \
             patch.object(ANALYSIS, "SPCE", self.root / "absent.json"):
            result = ANALYSIS.main(cmd[3:])
        self.assertNotEqual(result, 0)
        self.assertTrue(report.is_file())
        self.assertIn("结果：失败", report.read_text(encoding="utf-8"))
        self.assertEqual(old_report.read_text(encoding="utf-8"), "旧分析报告")


class AnalysisGateReuseTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.mod = self.root / "run/m"
        source = self.mod / "contract/hld_a.md"
        source.parent.mkdir(parents=True)
        source.write_text("输入", encoding="utf-8")
        (self.mod.parent / "change.yaml").write_text("game_info:\n  game_id: m\n", encoding="utf-8")
        self.config = self.root / "analysis.yaml"
        self.config.write_text(yaml.safe_dump({"stages": {"contract": {
            "stage_dir": "contract", "shards": {"kind": "files", "source": "contract", "glob": "hld_*.md"},
            "checklist": ["检查"]}}}, allow_unicode=True), encoding="utf-8")
        self.args = SimpleNamespace(stage="contract", module_dir=str(self.mod), config=str(self.config),
                                    layer_config="", code_root="", scope="full", gate=True, allow_p0=False)
        self.patches = [patch.object(ANALYSIS, "ROOT", self.root),
                        patch.object(ANALYSIS, "CHANGE", self.root / "absent.yaml"),
                        patch.object(ANALYSIS, "SPCE", self.root / "absent.json")]
        for p in self.patches:
            p.start()
            self.addCleanup(p.stop)
        self.assertEqual(ANALYSIS.prepare(self.args), 0)
        self.folder = self.mod / "contract/runtime/analysis"
        units = yaml.safe_load((self.folder / "units.yaml").read_text(encoding="utf-8"))
        unit = units["shards"][0]
        Path(unit["output"]).write_text(json.dumps({"shard": unit["id"], "stage": "contract",
            "inputs_hash": unit["inputs_hash"], "checked": ["检查"], "unknowns": [], "findings": []}), encoding="utf-8")
        self.assertEqual(ANALYSIS.merge(self.args), 0)
        self.item = next(row for row in yaml.safe_load((COMMON / "phase_gates/contract.yaml").read_text(encoding="utf-8"))["checks"] if row["id"] == "arch-analysis")
        self.manifest = self.root / "gate.yaml"
        self.manifest.write_text(yaml.safe_dump({"stage": "contract", "phase": "contract_frozen", "preflight": False,
                                                "checks": [self.item]}), encoding="utf-8")
        self.calls = []

    def run_gate(self, *flags):
        def run(cmd, root, timeout):
            self.calls.append(cmd)
            if any(str(arg).replace("\\", "/").endswith("/tool-common-analysis.py") for arg in cmd):
                return ANALYSIS.check(self.args), "analysis", ""
            return 0, "ok", ""
        with patch.object(MODULE, "repo_root", return_value=self.root), \
             patch.object(MODULE, "profile_data", return_value={"lanes": {"server": True, "client": False}}), \
             patch.object(MODULE, "run_cmd", side_effect=run), \
             patch.object(MODULE.flow_log, "record_gate"), \
             patch.object(MODULE, "_record_stage_failure"):
            return MODULE.main(["--module", "m", "--stage", "contract", "--lane", "server",
                                "--manifest", str(self.manifest), *flags])

    def test_valid_recheck_writes_only_check_report(self):
        self.assertEqual(self.run_gate(), 0)
        stage_dir = self.mod / "contract"
        before = {p.relative_to(stage_dir): p.read_bytes() for p in stage_dir.rglob("*")
                  if p.is_file() and p != self.folder / "check.md"}
        self.calls.clear()
        self.assertEqual(self.run_gate("--only-failed"), 0)
        self.assertTrue(any("tool-common-analysis.py" in " ".join(cmd) for cmd in self.calls))
        after = {p.relative_to(stage_dir): p.read_bytes() for p in stage_dir.rglob("*")
                 if p.is_file() and p != self.folder / "check.md"}
        self.assertEqual(before, after)
        self.assertIn("结果：通过", (self.folder / "check.md").read_text(encoding="utf-8"))

    def test_failed_check_report_is_replaced_by_actual_valid_check(self):
        self.assertEqual(self.run_gate(), 0)
        (self.folder / "check.md").write_text("结果：失败", encoding="utf-8")
        self.calls.clear()
        self.assertEqual(self.run_gate("--skip-check-ids", "arch-analysis"), 0)
        self.assertTrue(any("tool-common-analysis.py" in " ".join(cmd) for cmd in self.calls))
        self.assertIn("结果：通过", (self.folder / "check.md").read_text(encoding="utf-8"))

    def test_corrupt_findings_and_failed_report_cannot_be_reused(self):
        self.assertEqual(self.run_gate(), 0)
        findings = self.folder / "findings.json"
        valid = findings.read_bytes()
        for flags in ((), ("--only-failed",), ("--skip-check-ids", "arch-analysis")):
            with self.subTest(flags=flags):
                findings.write_bytes(valid)
                self.assertEqual(self.run_gate("--rerun-passed"), 0)
                findings.write_text("{坏", encoding="utf-8")
                os.utime(findings, (1, 1))
                (self.folder / "check.md").write_text("结果：失败", encoding="utf-8")
                self.calls.clear()
                self.assertNotEqual(self.run_gate(*flags, "--set-phase"), 0)
                self.assertTrue(any("tool-common-analysis.py" in " ".join(cmd) for cmd in self.calls))
                self.assertFalse(any("tool-common-change-phase.py" in " ".join(cmd) for cmd in self.calls))
                self.assertIn("结果：失败", (self.folder / "check.md").read_text(encoding="utf-8"))
        findings.write_bytes(valid)
        self.assertEqual(self.run_gate("--only-failed"), 0)

    def test_existing_manifests_identify_real_analysis_checks(self):
        for stage, cid in (("brief", "analysis"), ("contract", "arch-analysis")):
            with self.subTest(stage=stage):
                doc = yaml.safe_load((COMMON / "phase_gates" / (stage + ".yaml")).read_text(encoding="utf-8"))
                item = next(row for row in doc["checks"] if row["id"] == cid)
                report = self.root / (stage + ".md")
                report.write_text("失败", encoding="utf-8")
                item = dict(item, report=str(report), inputs=[])
                fresh = MODULE.passed_ids_still_fresh([{"id": cid, "status": "pass"}], [item], {}, self.root)
                self.assertNotIn(cid, fresh)

    def test_analysis_identification_is_command_specific_and_cross_separator(self):
        path = r"scripts\common\tool-common-analysis.py"
        self.assertTrue(MODULE.is_analysis_check({"cmd": ["py", "-3", path, "check", "--gate"]}, {}, self.root))
        self.assertFalse(MODULE.is_analysis_check({"id": "analysis-p0", "cmd": ["py", "-3", path, "merge"]}, {}, self.root))
        self.assertFalse(MODULE.is_analysis_check({"id": "analysis-p0", "cmd": ["py", "-3", "other.py", "check"]}, {}, self.root))

    def test_target_path_case_follows_platform_filesystem(self):
        path = self.root / "scripts/common/tool-common-analysis.py"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("", encoding="utf-8")
        altered = str(path).swapcase()
        equivalent = Path(altered).resolve() == path.resolve()
        result = MODULE.analysis_check_invocation({"cmd": ["python", altered, "check"]}, {}, self.root)
        self.assertEqual(result, "check" if equivalent else "")

    def test_executed_script_path_controls_report_reuse(self):
        root = self.root
        script = "scripts/common/tool-common-analysis.py"
        report = root / "old.md"
        report.write_text("通过", encoding="utf-8")
        examples = [
            (["py", "-3", "scripts/common/../common/tool-common-analysis.py", "check"], False),
            (["python", "-u", "{repo}/scripts/common/./tool-common-analysis.py", "check"], False),
            (["python3", "-X", "utf8", script.replace("/", "\\"), "check"], False),
            (["python", "-W", "ignore", "-Xutf8", script, "check"], False),
            (["python", "--", script, "check"], False),
            (["python", str(root / script), "check"], False),
            ([script, "check"], False),
            (["python", "wrapper.py", script, "check"], True),
            (["python", "-c", "pass", script, "check"], True),
            (["python", "-m", "wrapper", script, "check"], True),
            (["python", "-cpass", script, "check"], True),
            (["other-wrapper", script, "check"], True),
            (["python", str(root / "other" / script), "check"], True),
            (["python", script, "merge", "check"], False),
            (["python", script, "merge"], True),
            (["python", "wrapper.py", "ordinary.py", "check"], True),
        ]
        for cmd, reusable in examples:
            with self.subTest(cmd=cmd):
                item = {"id": "probe", "cmd": cmd, "report": str(report)}
                evidence = MODULE.check_evidence(item, {"repo": str(root)}, root, "R")
                previous = [{"id": "probe", "status": "pass", "evidence": evidence, "run_id": "R"}]
                fresh = MODULE.passed_ids_still_fresh(previous, [item], {"repo": str(root)}, root, "R")
                self.assertEqual("probe" in fresh, reusable)

    def test_explicit_skip_observes_actual_script_not_wrapper_argument(self):
        self.assertEqual(self.run_gate(), 0)
        findings = self.folder / "findings.json"
        findings.write_text("{坏", encoding="utf-8")
        self.item["cmd"][2] = "scripts/common/../common/tool-common-analysis.py"
        self.manifest.write_text(yaml.safe_dump({"stage": "contract", "phase": "contract_frozen", "preflight": False,
                                                "checks": [self.item]}), encoding="utf-8")
        def run(cmd, root, timeout):
            self.calls.append(cmd)
            if "check" in cmd:
                return ANALYSIS.check(self.args), "analysis", ""
            return 0, "ok", ""
        with patch.object(MODULE, "repo_root", return_value=self.root), \
             patch.object(MODULE, "profile_data", return_value={"lanes": {"server": True, "client": False}}), \
             patch.object(MODULE, "run_cmd", side_effect=run), \
             patch.object(MODULE.flow_log, "record_gate"), \
             patch.object(MODULE, "_record_stage_failure"):
            self.assertNotEqual(MODULE.main(["--module", "m", "--stage", "contract", "--lane", "server",
                                            "--manifest", str(self.manifest), "--skip-check-ids", "arch-analysis"]), 0)
            self.assertTrue(any("check" in cmd for cmd in self.calls))
            self.item["cmd"] = ["python", "wrapper.py", "scripts/common/tool-common-analysis.py", "check"]
            self.manifest.write_text(yaml.safe_dump({"stage": "contract", "phase": "contract_frozen", "preflight": False,
                                                    "checks": [self.item]}), encoding="utf-8")
            self.calls.clear()
            # 命令变化后不再有本轮证据，skip 不得静默复用：必须重跑（wrapper 被执行）
            self.assertNotEqual(MODULE.main(["--module", "m", "--stage", "contract", "--lane", "server",
                                            "--manifest", str(self.manifest), "--skip-check-ids", "arch-analysis"]), 0)
            self.assertTrue(any("wrapper.py" in cmd for cmd in self.calls))


class ClientGateSubstituteTest(unittest.TestCase):
    def test_design_and_code_client_checks_keep_reuse_and_lane_filter(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            mod = root / "run/m"
            mod.mkdir(parents=True)
            (mod.parent / "change.yaml").write_text("game_info:\n  game_id: m\n", encoding="utf-8")
            for stage, client_id in (("blueprint", "client-check"), ("land-source", "client-dup-symbol")):
                with self.subTest(stage=stage):
                    original = yaml.safe_load((COMMON / "phase_gates" / (stage + ".yaml")).read_text(encoding="utf-8"))
                    client = next(row for row in original["checks"] if row["id"] == client_id)
                    server_id = {"blueprint": "structure", "land-source": "input-check"}[stage]
                    server = next(row for row in original["checks"] if row["id"] == server_id)
                    timings = next(row for row in original["checks"] if row["id"] == "step-timings")
                    manifest = root / (stage + ".yaml")
                    manifest.write_text(yaml.safe_dump({"stage": stage, "preflight": False,
                        "checks": [server, timings, client]}), encoding="utf-8")
                    calls = []
                    def substitute(cmd, cwd, timeout):
                        calls.append(cmd)
                        if client["cmd"][2] in cmd:
                            report = Path(MODULE.expand(client["report"], {"module_dir": str(mod)}))
                            report.parent.mkdir(parents=True, exist_ok=True)
                            report.write_text("替身报告", encoding="utf-8")
                        if timings["cmd"][2] in cmd:
                            report = mod / "runtime/step_timings.md"
                            report.parent.mkdir(parents=True, exist_ok=True)
                            report.write_text("替身报告", encoding="utf-8")
                        return 0, "替身", ""
                    base = ["--module", "m", "--stage", stage, "--lane", "client", "--manifest", str(manifest)]
                    with patch.object(MODULE, "repo_root", return_value=root), \
                         patch.object(MODULE, "profile_data", return_value={"lanes": {"server": True, "client": True}}), \
                         patch.object(MODULE, "run_cmd", side_effect=substitute), \
                         patch.object(MODULE.flow_log, "record_gate"), \
                         patch.object(MODULE, "_record_stage_failure"):
                        self.assertEqual(MODULE.main(base), 0)
                        self.assertEqual(sum(client["cmd"][2] in cmd for cmd in calls), 1)
                        self.assertEqual(sum(timings["cmd"][2] in cmd for cmd in calls), 1)
                        calls.clear()
                        self.assertEqual(MODULE.main(base + ["--only-failed"]), 0)
                        self.assertFalse(any(client["cmd"][2] in cmd or timings["cmd"][2] in cmd for cmd in calls))
                        calls.clear()
                        self.assertEqual(MODULE.main(base + ["--rerun-passed"]), 0)
                        self.assertEqual(sum(client["cmd"][2] in cmd for cmd in calls), 1)
                        self.assertEqual(sum(timings["cmd"][2] in cmd for cmd in calls), 1)
                        self.assertFalse(any(server["cmd"][2] in " ".join(cmd) for cmd in calls))


class PhaseGateTest(unittest.TestCase):
    def test_only_failed_keeps_fresh_pass_and_reruns_stale_or_failed(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            checker = root / "checker.py"
            checker.write_text("checker", encoding="utf-8")
            report_ok = root / "ok.md"
            report_stale = root / "stale.md"
            report_ok.write_text("ok\n", encoding="utf-8")
            report_stale.write_text("stale\n", encoding="utf-8")
            source = root / "input.md"
            source.write_text("A\n", encoding="utf-8")
            checks = [
                {"id": "keep", "cmd": ["python", str(checker)], "report": str(report_ok)},
                {"id": "rerun", "cmd": ["python", str(checker)], "report": str(report_stale),
                 "inputs": [str(source)]},
                {"id": "failed", "cmd": ["python", str(checker)], "report": str(report_ok)},
            ]
            ctx = {"repo": str(root)}
            keep_ev = MODULE.check_evidence(checks[0], ctx, root, "R")
            rerun_ev = MODULE.check_evidence(checks[1], ctx, root, "R")
            prev = [
                {"id": "keep", "status": "pass", "evidence": keep_ev, "run_id": "R"},
                {"id": "rerun", "status": "pass", "evidence": rerun_ev, "run_id": "R"},
                {"id": "failed", "status": "fail", "evidence": keep_ev, "run_id": "R"},
            ]
            # 输入内容变化 -> 证据变化 -> 重跑；失败项也重跑；内容/身份未变的已通过项复用
            source.write_text("B\n", encoding="utf-8")
            fresh = MODULE.passed_ids_still_fresh(prev, checks, ctx, root, "R")
            self.assertEqual(fresh, {"keep"})

    def test_design_server_gate_keeps_structure_and_drops_shard_analysis(self):
        manifest = yaml.safe_load((COMMON / "phase_gates/blueprint.yaml").read_text(encoding="utf-8"))
        ids = [row.get("id") for row in manifest["checks"]]
        self.assertNotIn("analysis", ids)
        self.assertNotIn("contract-design", ids)
        structure = next(row for row in manifest["checks"] if row.get("id") == "structure")
        self.assertIn("server", structure.get("lanes", []))
        self.assertIn("design_structure", structure["cmd"])

    def test_design_test_checks_stay_on_test_lane(self):
        manifest = yaml.safe_load((COMMON / "phase_gates/blueprint.yaml").read_text(encoding="utf-8"))
        specified = next(row for row in manifest["checks"] if row.get("id") == "test-design-specified")
        self.assertEqual(specified.get("lanes"), ["test"])
        required = [
            row for row in manifest["require_files"]
            if isinstance(row, dict) and "blueprint/test/" in str(row.get("path") or "")
            or isinstance(row, dict) and "runtime/test/" in str(row.get("path") or "")
        ]
        self.assertEqual(
            [row.get("path") for row in required],
            [
                "{module_dir}/blueprint/test/7-check/PLAN.md",
                "{module_dir}/blueprint/runtime/test/7-check/status.json",
            ],
        )
        for row in required:
            self.assertEqual(row.get("lanes"), ["test"])
        for lane in ("client", "server", "both", "three"):
            selected = MODULE.selected_lanes(lane)
            self.assertFalse(MODULE.item_enabled(specified, selected, False))
            for row in required:
                self.assertFalse(MODULE.item_enabled(row, selected, False))
        test = MODULE.selected_lanes("test")
        self.assertTrue(MODULE.item_enabled(specified, test, False))
        for row in required:
            self.assertTrue(MODULE.item_enabled(row, test, False))

    def test_final_client_verify_requires_current_full_success(self):
        import json
        with tempfile.TemporaryDirectory() as d:
            mod = Path(d)
            run = mod / "runtime/stage_runs/blueprint.client.start.json"
            run.parent.mkdir(parents=True)
            run.write_text('{"run_id":"r", "lane":"client", "started_at":1}', encoding="utf-8")
            report = mod / "blueprint/runtime/client_verify_design.json"
            report.parent.mkdir(parents=True)
            data = {"clean": True, "partial": False, "dry_run": False, "run_id": "r",
                    "steps_run": ["design-check", "runtime-acceptance-design"],
                    "phase_gate": {"status": "pass"}, "snapshot": MODULE.snapshot(mod, "blueprint", "client")}
            report.write_text(json.dumps(data), encoding="utf-8")
            self.assertEqual("", MODULE.client_design_verify_issue(mod))
            both = run.with_name("blueprint.start.json")
            both.write_text('{"run_id":"both", "lane":"both", "started_at":2}', encoding="utf-8")
            self.assertTrue(MODULE.client_design_verify_issue(mod))
            both.unlink()
            for field, value in (("clean", False), ("partial", True), ("dry_run", True), ("run_id", "old")):
                changed = dict(data, **{field: value})
                report.write_text(json.dumps(changed), encoding="utf-8")
                self.assertTrue(MODULE.client_design_verify_issue(mod))
            report.write_text(json.dumps(data), encoding="utf-8")
            doc = mod / "blueprint/client/M-client-cmd.md"
            doc.parent.mkdir(parents=True)
            doc.write_text("changed", encoding="utf-8")
            self.assertTrue(MODULE.client_design_verify_issue(mod))

    def test_client_provisional_gate_does_not_require_final_mark(self):
        self.assertTrue(MODULE.provisional_client_check("blueprint", "client", False))
        self.assertTrue(MODULE.provisional_client_check("land-source", "client", False))
        self.assertFalse(MODULE.provisional_client_check("blueprint", "client", True))
        self.assertFalse(MODULE.provisional_client_check("blueprint", "server", False))

    def test_provisional_check_does_not_create_lane_completion(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            mod = root / "run/m"
            (mod / "runtime").mkdir(parents=True)
            (mod / "runtime/clean_stale.yaml").write_text("stages:\n  blueprint:\n    event_id: e\n    at: 1\n", encoding="utf-8")
            change = root / "run/change.yaml"
            change.write_text("project_profile: demo\ngame_info:\n  game_id: m\n", encoding="utf-8")
            manifest = root / "gate.yaml"
            manifest.write_text("stage: blueprint\nphase: blueprint_ready\npreflight: false\nchecks: []\n", encoding="utf-8")
            with patch.object(MODULE, "repo_root", return_value=root), \
                 patch.object(MODULE, "profile_data", return_value={"lanes": {"server": True, "client": True}}), \
                 patch.object(MODULE, "run_cmd", return_value=(0, "ok", "")):
                self.assertEqual(MODULE.main(["--module", "m", "--stage", "blueprint", "--lane", "client", "--clear-stale", "--manifest", str(manifest)]), 0)
                self.assertNotEqual(MODULE.main(["--module", "m", "--stage", "blueprint", "--lane", "client", "--clear-stale", "--set-phase", "--manifest", str(manifest)]), 0)
            self.assertFalse((mod / "runtime/lane_done/blueprint.client.json").exists())
            self.assertTrue((mod / "runtime/clean_stale.yaml").is_file())
    def test_both_run_creates_separate_validated_lane_markers(self):
        import json
        with tempfile.TemporaryDirectory() as d:
            mod = Path(d)
            runs = mod / "runtime/stage_runs"
            runs.mkdir(parents=True)
            snapshots = {lane: MODULE.snapshot(mod, "blueprint", lane) for lane in ("server", "client")}
            record = {"run_id": "both-run", "stage": "blueprint", "lane": "both", "analysis_passed": True,
                      "lane_snapshots": snapshots}
            (runs / "blueprint.json").write_text(json.dumps(record), encoding="utf-8")
            (runs / "blueprint.start.json").write_text('{"run_id":"both-run","lane":"both"}', encoding="utf-8")
            for lane in snapshots:
                MODULE.write_lane_done(mod, "blueprint", lane, {}, run=record)
            self.assertTrue(MODULE.all_lanes_done(mod, "blueprint", {"server", "client"}, {}))
    def test_single_enabled_lane_writes_gate_marker(self):
        self.assertTrue(MODULE.needs_lane_marker("blueprint", "server"))
        self.assertTrue(MODULE.needs_lane_marker("land-source", "client"))
        self.assertFalse(MODULE.needs_lane_marker("blueprint", "both"))
    def test_preflight_payload_comes_from_current_output(self):
        payload = MODULE.preflight_payload('{"status":"warn","lane":"client"}')
        self.assertEqual(payload["lane"], "client")
        self.assertEqual(MODULE.preflight_payload("无效输出"), {})

    def test_lane_finalization_does_not_advance_shared_phase(self):
        self.assertFalse(MODULE.should_advance_phase("blueprint", "client", {"server", "client"}))
        self.assertFalse(MODULE.should_advance_phase("land-source", "server", {"server", "client"}))
        self.assertTrue(MODULE.should_advance_phase("blueprint", "both", {"server", "client"}))
        self.assertTrue(MODULE.should_advance_phase("land-source", "server", {"server"}))

    def test_single_started_lane_is_the_close_scope(self):
        profile = {"server", "client"}
        self.assertEqual(MODULE.close_scope("blueprint", "server", profile, {"server"}), {"server"})
        self.assertEqual(MODULE.close_scope("blueprint", "server", profile, {"server", "client"}), {"server", "client"})
        self.assertEqual(MODULE.close_scope("land-source", "both", profile, {"server"}), profile)

    def test_server_design_and_code_do_not_use_analysis_fields(self):
        import json
        with tempfile.TemporaryDirectory() as d:
            mod = Path(d)
            runs = mod / "runtime/stage_runs"
            runs.mkdir(parents=True)
            for stage in ("blueprint", "land-source"):
                snap = MODULE.snapshot(mod, stage, "server")
                record = {"run_id": "server-run", "stage": stage, "lane": "server",
                          "inputs_snapshot": snap["inputs"], "artifacts_snapshot": snap["artifacts"]}
                (runs / ("%s.start.json" % stage)).write_text(
                    json.dumps({"run_id": "server-run", "lane": "server"}), encoding="utf-8")
                (runs / ("%s.json" % stage)).write_text(json.dumps(record), encoding="utf-8")
                self.assertEqual(MODULE.lane_run_issues(mod, stage, "server"), [])
            snap = MODULE.snapshot(mod, "contract", "server")
            record = {"run_id": "arch-run", "stage": "contract", "lane": "server",
                      "analysis_passed": False, "analysis_skipped": False,
                      "inputs_snapshot": snap["inputs"], "artifacts_snapshot": snap["artifacts"]}
            (runs / "contract.start.json").write_text(
                json.dumps({"run_id": "arch-run", "lane": "server"}), encoding="utf-8")
            (runs / "contract.json").write_text(json.dumps(record), encoding="utf-8")
            self.assertTrue(MODULE.lane_run_issues(mod, "contract", "server"))
    def test_lane_commit_rejects_missing_wrong_and_stale_run(self):
        with tempfile.TemporaryDirectory() as d:
            mod = Path(d)
            runs = mod / "runtime/stage_runs"
            runs.mkdir(parents=True)
            snap = MODULE.snapshot(mod, "blueprint", "client")
            record = {"run_id": "client-run", "stage": "blueprint", "lane": "client",
                      "analysis_skipped": True, "inputs_snapshot": snap["inputs"],
                      "artifacts_snapshot": snap["artifacts"]}
            (runs / "blueprint.client.start.json").write_text('{"run_id":"client-run","lane":"client"}', encoding="utf-8")
            self.assertTrue(MODULE.lane_run_issues(mod, "blueprint", "client"))

    def test_client_lane_accepts_both_start(self):
        import json
        with tempfile.TemporaryDirectory() as d:
            mod = Path(d)
            runs = mod / "runtime/stage_runs"
            runs.mkdir(parents=True)
            snap = MODULE.snapshot(mod, "blueprint", "client")
            record = {"run_id": "both-run", "stage": "blueprint", "lane": "client",
                      "analysis_skipped": True, "inputs_snapshot": snap["inputs"],
                      "artifacts_snapshot": snap["artifacts"]}
            (runs / "blueprint.start.json").write_text(
                json.dumps({"run_id": "both-run", "lane": "both", "started_at": 2}), encoding="utf-8")
            (runs / "blueprint.client.json").write_text(json.dumps(record), encoding="utf-8")
            self.assertEqual(MODULE.lane_run_issues(mod, "blueprint", "client"), [])
            path = runs / "blueprint.client.json"
            path.write_text(__import__("json").dumps(record), encoding="utf-8")
            self.assertEqual(MODULE.lane_run_issues(mod, "blueprint", "client"), [])
            record["lane"] = "server"
            path.write_text(__import__("json").dumps(record), encoding="utf-8")
            self.assertTrue(MODULE.lane_run_issues(mod, "blueprint", "client"))
            record["lane"] = "client"
            path.write_text(__import__("json").dumps(record), encoding="utf-8")
            proto = mod / "contract/protocol/game.proto"
            proto.parent.mkdir(parents=True)
            proto.write_text("changed", encoding="utf-8")
            self.assertTrue(MODULE.lane_run_issues(mod, "blueprint", "client"))

    def test_server_lane_accepts_both_start(self):
        import json
        with tempfile.TemporaryDirectory() as d:
            mod = Path(d)
            runs = mod / "runtime/stage_runs"
            runs.mkdir(parents=True)
            snap = MODULE.snapshot(mod, "land-source", "server")
            record = {"run_id": "both-run", "stage": "land-source", "lane": "server",
                      "analysis_passed": True, "analysis_skipped": False,
                      "inputs_snapshot": snap["inputs"], "artifacts_snapshot": snap["artifacts"]}
            (runs / "land-source.start.json").write_text(
                json.dumps({"run_id": "both-run", "lane": "both"}), encoding="utf-8")
            (runs / "land-source.json").write_text(json.dumps(record), encoding="utf-8")
            self.assertEqual(MODULE.lane_run_issues(mod, "land-source", "server"), [])

    def test_both_close_reads_lane_markers_without_rerunning_checks(self):
        import json
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            mod = root / "run/m"
            runs = mod / "runtime/stage_runs"
            runs.mkdir(parents=True)
            change = root / "run/change.yaml"
            change.write_text("project_profile: demo\ngame_info:\n  game_id: m\n", encoding="utf-8")
            manifest = root / "gate.yaml"
            manifest.write_text(
                "stage: blueprint\nphase: blueprint_ready\npreflight: true\nchecks:\n- id: analysis\n  cmd: [py, -3, should-not-run]\n",
                encoding="utf-8")
            calls = []

            def fake_run(cmd, _root, _timeout):
                calls.append(list(cmd))
                return (0, "phase=blueprint_ready", "")

            base = ["--module", "m", "--stage", "blueprint", "--lane", "both", "--set-phase", "--manifest", str(manifest)]
            with patch.object(MODULE, "repo_root", return_value=root), \
                 patch.object(MODULE, "profile_data", return_value={"lanes": {"server": True, "client": True}}), \
                 patch.object(MODULE, "run_cmd", side_effect=fake_run):
                self.assertEqual(MODULE.main(base), 1)
            self.assertEqual(calls, [])
            self.assertIn("尚未写", (mod / "runtime/phase_gate/blueprint.md").read_text(encoding="utf-8"))

            (runs / "blueprint.start.json").write_text(
                json.dumps({"run_id": "both-run", "lane": "both"}), encoding="utf-8")
            plan = mod / "blueprint/test/7-check/PLAN.md"
            status = mod / "blueprint/runtime/test/7-check/status.json"
            plan.parent.mkdir(parents=True)
            status.parent.mkdir(parents=True)
            plan.write_text("# plan\n", encoding="utf-8")
            status.write_text("{}\n", encoding="utf-8")
            for side in ("server", "client"):
                snap = MODULE.snapshot(mod, "blueprint", side)
                record = {"run_id": "both-run", "stage": "blueprint", "lane": side,
                          "analysis_passed": side == "server", "analysis_skipped": side == "client",
                          "inputs_snapshot": snap["inputs"], "artifacts_snapshot": snap["artifacts"]}
                name = "blueprint.client.json" if side == "client" else "blueprint.json"
                (runs / name).write_text(json.dumps(record), encoding="utf-8")
                MODULE.write_lane_done(mod, "blueprint", side, {}, run=record)
            calls.clear()
            with patch.object(MODULE, "repo_root", return_value=root), \
                 patch.object(MODULE, "profile_data", return_value={"lanes": {"server": True, "client": True}}), \
                 patch.object(MODULE, "run_cmd", side_effect=fake_run):
                self.assertEqual(MODULE.main(base), 0)
            self.assertTrue(any("tool-common-change-phase.py" in " ".join(cmd) for cmd in calls))
            self.assertFalse(any("should-not-run" in " ".join(cmd) for cmd in calls))
            self.assertNotIn("测试设计尚未 specified", (mod / "runtime/phase_gate/blueprint.md").read_text(encoding="utf-8"))

    def test_lane_commit_rejects_old_mark_after_restart(self):
        import json
        with tempfile.TemporaryDirectory() as d:
            mod = Path(d)
            runs = mod / "runtime/stage_runs"
            runs.mkdir(parents=True)
            snap = MODULE.snapshot(mod, "blueprint", "client")
            record = {"run_id": "old", "stage": "blueprint", "lane": "client", "analysis_skipped": True,
                      "inputs_snapshot": snap["inputs"], "artifacts_snapshot": snap["artifacts"]}
            (runs / "blueprint.client.json").write_text(json.dumps(record), encoding="utf-8")
            (runs / "blueprint.client.start.json").write_text('{"run_id":"new","lane":"client"}', encoding="utf-8")
            self.assertTrue(MODULE.lane_run_issues(mod, "blueprint", "client"))

    def test_clean_event_change_after_start_blocks_lane(self):
        import json
        with tempfile.TemporaryDirectory() as d:
            mod = Path(d)
            runs = mod / "runtime/stage_runs"
            runs.mkdir(parents=True)
            snap = MODULE.snapshot(mod, "blueprint", "client")
            record = {"run_id": "r", "stage": "blueprint", "lane": "client", "analysis_skipped": True,
                      "clean_event_id": "old", "inputs_snapshot": snap["inputs"], "artifacts_snapshot": snap["artifacts"]}
            (runs / "blueprint.client.json").write_text(json.dumps(record), encoding="utf-8")
            (runs / "blueprint.client.start.json").write_text('{"run_id":"r","lane":"client"}', encoding="utf-8")
            (mod / "runtime/clean_stale.yaml").write_text("stages:\n  blueprint:\n    event_id: new\n    at: 1\n", encoding="utf-8")
            self.assertTrue(MODULE.lane_run_issues(mod, "blueprint", "client"))

    def test_lane_marker_is_snapshot_from_validated_run(self):
        with tempfile.TemporaryDirectory() as d:
            mod = Path(d)
            runs = mod / "runtime/stage_runs"
            runs.mkdir(parents=True)
            (mod / "blueprint/client").mkdir(parents=True)
            doc = mod / "blueprint/client/M-client-cmd.md"
            doc.write_text("first", encoding="utf-8")
            snap = MODULE.snapshot(mod, "blueprint", "client")
            record = {"run_id": "r", "stage": "blueprint", "lane": "client", "analysis_skipped": True,
                      "inputs_snapshot": snap["inputs"], "artifacts_snapshot": snap["artifacts"]}
            (runs / "blueprint.client.json").write_text(__import__("json").dumps(record), encoding="utf-8")
            doc.write_text("changed", encoding="utf-8")
            MODULE.write_lane_done(mod, "blueprint", "client", {})
            self.assertFalse(MODULE.all_lanes_done(mod, "blueprint", {"client"}, {}))

    def test_restart_invalidates_previous_lane_marker(self):
        import json
        with tempfile.TemporaryDirectory() as d:
            mod = Path(d)
            runs = mod / "runtime/stage_runs"
            runs.mkdir(parents=True)
            snap = MODULE.snapshot(mod, "blueprint", "client")
            record = {"run_id": "old", "stage": "blueprint", "lane": "client", "analysis_skipped": True,
                      "inputs_snapshot": snap["inputs"], "artifacts_snapshot": snap["artifacts"]}
            (runs / "blueprint.client.json").write_text(json.dumps(record), encoding="utf-8")
            (runs / "blueprint.client.start.json").write_text('{"run_id":"new","lane":"client"}', encoding="utf-8")
            MODULE.write_lane_done(mod, "blueprint", "client", {})
            self.assertFalse(MODULE.all_lanes_done(mod, "blueprint", {"client"}, {}))
    def test_stage_aliases(self):
        self.assertEqual(MODULE.STAGE_ALIASES["4"], "land-source")
        self.assertEqual(MODULE.STAGE_ALIASES["design"], "blueprint")
        self.assertEqual(MODULE.STAGE_ALIASES["2"], "contract")

    def test_expand_placeholders(self):
        ctx = {"module": "42295", "module_dir": "/m", "code_root": "/c",
               "series": "paohuzi", "game": "hyshk", "profile": "game-zipai"}
        self.assertEqual(MODULE.expand("{module_dir}/a/{game}.md", ctx), "/m/a/hyshk.md")
        self.assertEqual(MODULE.expand("{unknown}", ctx), "{unknown}")

    def test_merge_status_monotonic(self):
        self.assertEqual(MODULE.merge_status(1, True, False), "fail")
        self.assertEqual(MODULE.merge_status(1, True, True), "fail")
        self.assertEqual(MODULE.merge_status(0, True, False), "warn")
        self.assertEqual(MODULE.merge_status(0, True, True), "fail")
        self.assertEqual(MODULE.merge_status(0, False, False), "pass")

    def test_preflight_status_structured(self):
        self.assertEqual(MODULE.preflight_status(0, {"status": "warn"}, False), "warn")
        self.assertEqual(MODULE.preflight_status(0, {"status": "warn"}, True), "fail")
        self.assertEqual(MODULE.preflight_status(0, {"status": "fail"}, False), "fail")
        self.assertEqual(MODULE.preflight_status(1, {}, False), "fail")

    def test_required_lanes(self):
        self.assertEqual(MODULE.required_lanes("brief", {}), {"server"})
        self.assertEqual(MODULE.required_lanes("contract", {"design_detail_server": []}), {"server", "client"})
        self.assertEqual(MODULE.required_lanes("blueprint", {}), {"server", "client"})
        self.assertEqual(MODULE.required_lanes("blueprint", {"design_detail_server": []}), {"server", "client"})
        self.assertEqual(MODULE.required_lanes("land-source", {"code_client": []}), {"server", "client"})
        self.assertEqual(MODULE.resolve_lane("brief", "auto", {}), "server")
        self.assertEqual(MODULE.resolve_lane("blueprint", "auto", {"design_detail_server": []}), "three")
        self.assertEqual(MODULE.resolve_lane("blueprint", "auto", {}, {"server": True, "client": True, "test": False}), "both")
        self.assertEqual(MODULE.resolve_lane("blueprint", "both", {}, {"server": True, "client": True, "test": True}), "both")
        self.assertEqual(MODULE.resolve_lane("land-source", "auto", {}), "both")

    def test_lanes_disable_client(self):
        lanes = {"server": True, "client": False}
        self.assertEqual(MODULE.required_lanes("contract", {}, lanes), {"server"})
        self.assertEqual(MODULE.required_lanes("blueprint", {}, lanes), {"server"})
        self.assertEqual(MODULE.required_lanes("land-source", {}, lanes), {"server"})
        self.assertEqual(MODULE.resolve_lane("blueprint", "auto", {}, lanes), "server")
        self.assertEqual(MODULE.required_lanes("blueprint", {}), {"server", "client"})
        self.assertEqual(MODULE.resolve_lane("blueprint", "auto", {}), "three")
        with self.assertRaises(SystemExit):
            MODULE.resolve_lane("land-source", "both", {}, lanes)
        self.assertEqual(MODULE.resolve_lane("blueprint", "auto", {}, {"server": False, "client": True}), "client")
        with self.assertRaises(SystemExit):
            MODULE.resolve_lane("blueprint", "auto", {}, {"server": False, "client": False})

    def test_design_specified_skipped_when_test_disabled(self):
        from lane_lib import test_design_required
        self.assertTrue(test_design_required({}))
        self.assertTrue(test_design_required({"test": True}))
        self.assertFalse(test_design_required({"test": False}))
        self.assertTrue(MODULE.test_design_required({"server": True, "client": True}))
        self.assertFalse(MODULE.test_design_required({"test": False}))

    def test_spec_ui_uses_profile_flows(self):
        root = Path(__file__).resolve().parents[2]
        self.assertFalse(MODULE.spec_ui_enabled({}, root))
        self.assertFalse(MODULE.spec_ui_enabled({"spec": [{"skill": "brief-source-skill"}]}, root))
        self.assertTrue(MODULE.spec_ui_enabled({"spec": [{"skill": "7-ui-spec-skill"}]}, root))

    def test_all_lanes_done(self):
        with tempfile.TemporaryDirectory() as d:
            mod = Path(d)
            (mod / "runtime").mkdir(parents=True)
            (mod / "runtime" / "stage_runs").mkdir(parents=True)
            (mod / "land-source" / "ir").mkdir(parents=True)
            (mod / "land-source" / "ir" / "a.yaml").write_text("a: 1\n", encoding="utf-8")
            import json
            for lane, name in (("server", "land-source.json"), ("client", "land-source.client.json")):
                snap = MODULE.snapshot(mod, "land-source", lane)
                payload = {"run_id": lane, "inputs_snapshot": snap["inputs"], "artifacts_snapshot": snap["artifacts"]}
                (mod / "runtime/stage_runs" / name).write_text(json.dumps(payload), encoding="utf-8")
                start_name = "land-source.client.start.json" if lane == "client" else "land-source.start.json"
                (mod / "runtime/stage_runs" / start_name).write_text(json.dumps({"run_id": lane, "lane": lane}), encoding="utf-8")
            entry = {"event_id": "evt1", "at": 1}
            MODULE.write_lane_done(mod, "land-source", "server", entry)
            self.assertFalse(MODULE.all_lanes_done(mod, "land-source", {"server", "client"}, entry))
            MODULE.write_lane_done(mod, "land-source", "client", entry)
            self.assertTrue(MODULE.all_lanes_done(mod, "land-source", {"server", "client"}, entry))
            self.assertFalse(MODULE.all_lanes_done(mod, "land-source", {"server", "client"}, {"event_id": "evt2", "at": 1}))
            (mod / "land-source" / "ir" / "a.yaml").write_text("a: 2\n", encoding="utf-8")
            self.assertFalse(MODULE.all_lanes_done(mod, "land-source", {"server", "client"}, entry))

    def test_client_gate_reads_only_client_run(self):
        with tempfile.TemporaryDirectory() as d:
            mod = Path(d)
            runs = mod / "runtime/stage_runs"
            runs.mkdir(parents=True)
            (runs / "blueprint.json").write_text('{"run_id":"server"}', encoding="utf-8")
            (runs / "blueprint.client.json").write_text('{"run_id":"client"}', encoding="utf-8")
            MODULE.write_lane_done(mod, "blueprint", "client", {})
            import json
            data = json.loads((mod / "runtime/lane_done/blueprint.client.json").read_text(encoding="utf-8"))
            self.assertEqual(data["run_id"], "client")

    def test_module_mismatch(self):
        self.assertTrue(MODULE.module_mismatch("A", "B"))
        self.assertFalse(MODULE.module_mismatch("A", "A"))
        self.assertFalse(MODULE.module_mismatch("", "B"))
        self.assertFalse(MODULE.module_mismatch("A", ""))

    def test_lane_filter(self):
        both = MODULE.selected_lanes("both")
        self.assertTrue(MODULE.item_enabled({"lanes": ["server"]}, both, True))
        self.assertTrue(MODULE.item_enabled({"lanes": ["client"]}, both, True))
        self.assertTrue(MODULE.item_enabled({}, both, True))
        self.assertFalse(MODULE.item_enabled({"when": "spec_ui"}, both, False))
        server = MODULE.selected_lanes("server")
        self.assertTrue(MODULE.item_enabled({"lanes": ["server"]}, server, True))
        self.assertTrue(MODULE.item_enabled({"lanes": "server"}, server, True))
        self.assertFalse(MODULE.item_enabled({"lanes": ["client"]}, server, True))
        client = MODULE.selected_lanes("client")
        self.assertTrue(MODULE.item_enabled({"lanes": ["client"]}, client, True))
        self.assertFalse(MODULE.item_enabled({"lanes": ["server"]}, client, True))

    def test_disabled_item_is_skipped(self):
        """enabled: false 对 checks 与 require_files 一致生效（知识库等按需项）。"""
        client = MODULE.selected_lanes("client")
        self.assertFalse(MODULE.item_enabled({"enabled": False, "lanes": ["client"]}, client, True))
        self.assertTrue(MODULE.item_enabled({"enabled": True, "lanes": ["client"]}, client, True))
        self.assertTrue(MODULE.item_enabled({"lanes": ["client"]}, client, True))

    def test_client_has_edits_gate(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d:
            mod = Path(d)
            client = MODULE.selected_lanes("client")
            self.assertFalse(MODULE.item_enabled({"when": "client_has_edits"}, client, True, mod))
            plan = mod / "land-source/runtime/client_action_plan.json"
            plan.parent.mkdir(parents=True)
            plan.write_text('{"entries": [{"file": "a.ts", "action": "edit"}]}', encoding="utf-8")
            self.assertTrue(MODULE.item_enabled({"when": "client_has_edits"}, client, True, mod))
            plan.write_text('{"entries": [{"file": "a.ts", "action": "no-change"}]}', encoding="utf-8")
            self.assertFalse(MODULE.item_enabled({"when": "client_has_edits"}, client, True, mod))

    def test_active_hooks(self):
        data = {"plugins": {"checks": [
            {"stage": "land-source", "hook": "close", "enabled": True, "order": 2},
            {"stage": "land-source", "hook": "close", "enabled": True, "order": 1},
            {"stage": "blueprint", "hook": "x", "enabled": True},
            {"stage": "land-source", "hook": "off", "enabled": False},
        ]}}
        self.assertEqual(MODULE.active_hooks(data, "land-source"), ["close"])
        self.assertEqual(MODULE.active_hooks(data, "blueprint"), ["x"])

    def test_stale_helpers(self):
        with tempfile.TemporaryDirectory() as d:
            mod = Path(d)
            (mod / "runtime").mkdir()
            marker = mod / "runtime" / "clean_stale.yaml"
            marker.write_text(
                "version: 1\nstages:\n  land-source:\n    from: blueprint\n    at: 10\n    event_id: evt1\n",
                encoding="utf-8",
            )
            path, entry = MODULE.stale_entry(mod, "land-source")
            self.assertEqual(path.name, "clean_stale.yaml")
            self.assertTrue(entry)
            snap = {"inputs": {"hash": "i"}, "artifacts": {"hash": "a"}}
            record = {"lane": "server", "clean_event_id": "evt1", "started_at": 11, "finished_at": 12,
                      "analysis_passed": True, "inputs_snapshot": {"hash": "i"},
                      "artifacts_snapshot": {"hash": "a"}}
            self.assertEqual(MODULE.stale_decision(path, entry, False, "pass", record, snap, "server")["status"], "fail")
            self.assertEqual(MODULE.stale_decision(path, entry, True, "fail", record, snap, "server")["status"], "fail")
            self.assertEqual(MODULE.stale_decision(path, entry, True, "pass", {}, snap, "server")["status"], "fail")
            old = dict(record, clean_event_id="evt0")
            self.assertEqual(MODULE.stale_decision(path, entry, True, "pass", old, snap, "server")["status"], "fail")
            early = dict(record, started_at=9)
            self.assertEqual(MODULE.stale_decision(path, entry, True, "pass", early, snap, "server")["status"], "fail")
            bad_input = {"inputs": {"hash": "x"}, "artifacts": {"hash": "a"}}
            self.assertEqual(MODULE.stale_decision(path, entry, True, "pass", record, bad_input, "server")["status"], "fail")
            wrong_lane = dict(record, lane="client")
            self.assertEqual(MODULE.stale_decision(path, entry, True, "pass", wrong_lane, snap, "server")["status"], "fail")
            self.assertEqual(MODULE.stale_decision(path, entry, True, "pass", record, snap, "server")["status"], "pass")
            MODULE.clear_stale(mod, "land-source")
            self.assertFalse(MODULE.stale_entry(mod, "land-source")[1])

    def test_all_stage_manifests_exist_and_parse(self):
        for stage in ("brief", "contract", "blueprint", "land-source"):
            path = COMMON / "phase_gates" / (stage + ".yaml")
            self.assertTrue(path.is_file(), path)
            data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
            self.assertEqual(data.get("stage"), stage)
            self.assertTrue(data.get("phase"), "%s 缺 phase" % stage)
            self.assertTrue(data.get("checks"), "%s 缺 checks" % stage)



    def test_read_yaml_strict_rejects_duplicate_key(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "dup.yaml"
            path.write_text("checks:\n- id: a\n  lanes: [server]\n  lanes: [server]\n", encoding="utf-8")
            doc, err = MODULE.read_yaml_strict(path)
            self.assertTrue(err)

    def test_duplicate_check_ids_detected(self):
        doc = {"checks": [{"id": "a"}, {"id": "b"}, {"id": "a"}]}
        self.assertEqual(MODULE.duplicate_check_ids(doc), ["a"])



    def test_baseline_identity(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            module = root / "run" / "42324"
            module.mkdir(parents=True)
            (module.parent / "change.yaml").write_text(
                "game_info:\n  logic_series: hzmj\n", encoding="utf-8")
            status, _ = MODULE.baseline_identity(root, module)
            self.assertEqual(status, "unverified")
            stable = root / "run" / "stable" / "hzmj" / "42324"
            stable.mkdir(parents=True)
            (stable / "baseline_ref.yaml").write_text(
                "identity_status: verified\naccepted_version:\n  reviewer: qa\n  accepted_at: 2026-11-18T10:00:00\n",
                encoding="utf-8")
            status, note = MODULE.baseline_identity(root, module)
            self.assertEqual(status, "verified")
            self.assertIn("qa", note)

    def test_baseline_identity_skips_new_series(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            module = root / "run" / "42324"
            owned = module / "contract" / "runtime"
            owned.mkdir(parents=True)
            (module.parent / "change.yaml").write_text(
                "game_info:\n  logic_series: hzmj\n", encoding="utf-8")
            (owned / "code_ownership.yaml").write_text(
                "series_state: new\n", encoding="utf-8")
            stable = root / "run" / "stable" / "hzmj" / "42324"
            stable.mkdir(parents=True)
            (stable / "baseline_ref.yaml").write_text(
                "identity_status: verified\n", encoding="utf-8")
            self.assertEqual(MODULE.baseline_identity(root, module), ("", ""))
            (owned / "code_ownership.yaml").write_text(
                "series_state: existing\n", encoding="utf-8")
            status, _ = MODULE.baseline_identity(root, module)
            self.assertEqual(status, "verified")


class PhaseGateReuseEvidenceTest(unittest.TestCase):
    """复用硬化：证据键绑定命令/检查器内容/输入内容/运行身份，不靠 mtime。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.mod = self.root / "run/m"
        (self.mod / "runtime/stage_runs").mkdir(parents=True)
        (self.mod.parent / "change.yaml").write_text(
            "project_profile: demo\ngame_info:\n  game_id: m\n", encoding="utf-8")
        self.input = self.root / "input.md"
        self.input.write_text("input-A", encoding="utf-8")
        self.checker = self.root / "checker.py"
        self.checker.write_text("checker-v1", encoding="utf-8")
        self.report = self.root / "check.md"
        self.check_rc = 0
        self.calls = 0
        self.manifest = self.root / "gate.yaml"
        self.item = {"id": "a", "cmd": ["python", str(self.checker)],
                     "report": str(self.report), "inputs": [str(self.input)]}
        self.save_manifest()
        self.set_run("R1")

    # ---------------------------------------------------------------- helpers

    def save_manifest(self, stage="contract"):
        self.manifest.write_text(yaml.safe_dump(
            {"stage": stage, "phase": "contract_frozen", "preflight": False, "checks": [self.item]}),
            encoding="utf-8")

    def set_run(self, run_id, stage="contract", lane="server"):
        suffix = ".client" if lane == "client" and stage in ("blueprint", "land-source") else ""
        name = stage + suffix + ".start.json"
        (self.mod / "runtime/stage_runs" / name).write_text(
            json.dumps({"run_id": run_id, "lane": lane, "started_at": 1}), encoding="utf-8")

    def report_stage(self, stage, lane):
        return stage + (".client" if lane == "client" and stage in ("blueprint", "land-source") else "")

    def read_row(self, stage="contract", lane="server"):
        path = self.mod / "runtime/phase_gate" / (self.report_stage(stage, lane) + ".json")
        payload = json.loads(path.read_text(encoding="utf-8"))
        return next(row for row in payload["checks"] if row["id"] == "a")

    def run_gate(self, *args, lane="server", stage="contract"):
        def run(cmd, _root, _timeout):
            if str(self.checker) in cmd:
                self.calls += 1
                if self.check_rc == 0:
                    self.report.write_text("pass", encoding="utf-8")
                return self.check_rc, "checker", ""
            return 0, "ok", ""
        with patch.object(MODULE, "repo_root", return_value=self.root), \
             patch.object(MODULE, "profile_data", return_value={"lanes": {"server": True, "client": True}}), \
             patch.object(MODULE, "run_cmd", side_effect=run), \
             patch.object(MODULE.flow_log, "record_gate"), \
             patch.object(MODULE, "_record_stage_failure"):
            rc = MODULE.main(["--module", "m", "--stage", stage, "--lane", lane,
                              "--manifest", str(self.manifest), *args])
        return rc, self.read_row(stage, lane)

    # ---------------------------------------------------------------- tests

    def test_current_run_id_reads_start_record(self):
        self.assertEqual(MODULE.current_run_id(self.mod, "contract", "server"), "R1")
        self.set_run("R2")
        self.assertEqual(MODULE.current_run_id(self.mod, "contract", "server"), "R2")

    def test_same_run_second_gate_reuses(self):
        self.assertEqual(self.run_gate()[0], 0)
        self.assertEqual(self.calls, 1)
        rc, row = self.run_gate()
        self.assertEqual(rc, 0)
        self.assertEqual(self.calls, 1)
        self.assertEqual(row["status"], "pass")

    def test_mtime_only_change_still_reuses(self):
        self.assertEqual(self.run_gate()[0], 0)
        os.utime(self.input, (10, 10))
        os.utime(self.report, (5, 5))
        self.assertEqual(self.run_gate("--only-failed")[0], 0)
        self.assertEqual(self.calls, 1)

    def test_changed_checker_content_forces_rerun(self):
        self.assertEqual(self.run_gate()[0], 0)
        self.assertEqual(self.calls, 1)
        self.checker.write_text("checker-v2", encoding="utf-8")
        self.run_gate("--only-failed")
        self.assertEqual(self.calls, 2)

    def test_changed_input_content_forces_rerun(self):
        self.assertEqual(self.run_gate()[0], 0)
        self.assertEqual(self.calls, 1)
        self.input.write_text("input-B", encoding="utf-8")
        self.run_gate("--only-failed")
        self.assertEqual(self.calls, 2)

    def test_changed_run_forces_rerun(self):
        self.assertEqual(self.run_gate()[0], 0)
        self.assertEqual(self.calls, 1)
        self.set_run("R2")
        self.run_gate("--only-failed")
        self.assertEqual(self.calls, 2)

    def test_old_record_without_evidence_is_not_reused(self):
        self.previous = self.mod / "runtime/phase_gate/contract.json"
        self.previous.parent.mkdir(parents=True, exist_ok=True)
        self.previous.write_text(json.dumps({"checks": [
            {"id": "a", "status": "pass", "report": str(self.report)}]}), encoding="utf-8")
        self.report.write_text("pass", encoding="utf-8")
        self.assertEqual(self.run_gate("--only-failed")[0], 0)
        self.assertEqual(self.calls, 1)

    def test_skip_without_any_evidence_reruns_not_pass(self):
        self.check_rc = 1
        rc, row = self.run_gate("--skip-check-ids", "a")
        self.assertNotEqual(rc, 0)
        self.assertEqual(self.calls, 1)
        self.assertEqual(row["status"], "fail")

    def test_skip_after_run_change_reruns(self):
        self.assertEqual(self.run_gate()[0], 0)
        self.assertEqual(self.calls, 1)
        self.set_run("R2")
        self.check_rc = 1
        rc, _ = self.run_gate("--skip-check-ids", "a")
        self.assertNotEqual(rc, 0)
        self.assertEqual(self.calls, 2)

    def test_skip_with_same_run_evidence_reuses(self):
        self.assertEqual(self.run_gate()[0], 0)
        self.check_rc = 1
        rc, row = self.run_gate("--skip-check-ids", "a")
        self.assertEqual(rc, 0)
        self.assertEqual(self.calls, 1)
        self.assertEqual(row["status"], "pass")

    def test_skip_same_run_but_missing_report_reruns(self):
        self.assertEqual(self.run_gate()[0], 0)
        self.report.unlink()
        self.check_rc = 1
        rc, _ = self.run_gate("--skip-check-ids", "a")
        self.assertNotEqual(rc, 0)
        self.assertEqual(self.calls, 2)

    def test_client_double_gate_second_reuses_first_without_invalidation(self):
        self.item["lanes"] = ["client"]
        self.save_manifest("blueprint")
        self.set_run("RC", stage="blueprint", lane="client")
        rc, row = self.run_gate(lane="client", stage="blueprint")
        self.assertEqual(rc, 0)
        self.assertEqual(self.calls, 1)
        self.assertEqual(row["status"], "pass")
        # 两次 gate 之间写出临时文件并改动 mtime，不能造成反复失效
        (self.mod / "runtime/scratch.txt").write_text("tmp", encoding="utf-8")
        os.utime(self.input, (3, 3))
        os.utime(self.report, (2, 2))
        rc, row2 = self.run_gate(lane="client", stage="blueprint")
        self.assertEqual(rc, 0)
        self.assertEqual(self.calls, 1)
        self.assertEqual(row2["status"], "pass")


class CoverageAnalysisDependencyTest(unittest.TestCase):
    """分析失败时 coverage 不得被视为有效；分析通过时 coverage 正常。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.mod = self.root / "run/m"
        self.mod.mkdir(parents=True)
        (self.mod.parent / "change.yaml").write_text(
            "project_profile: demo\ngame_info:\n  game_id: m\n", encoding="utf-8")
        self.analysis_script = self.root / "scripts/common/tool-common-analysis.py"
        self.analysis_script.parent.mkdir(parents=True)
        self.analysis_script.write_text("raise SystemExit(0)\n", encoding="utf-8")
        self.coverage_script = self.root / "coverage.py"
        self.coverage_script.write_text("pass\n", encoding="utf-8")
        self.coverage_marker = self.root / "coverage_ran.txt"
        self.coverage_report = self.mod / "land-source/reports/coverage_report.md"
        self.coverage_report.parent.mkdir(parents=True)
        self.coverage_report.write_text("旧覆盖报告\n", encoding="utf-8")
        self.analysis_report = self.mod / "land-source/runtime/analysis/check.md"
        self.manifest = self.root / "gate.yaml"
        self.checks = [
            {"id": "analysis-p0", "lanes": ["server"],
             "cmd": ["py", "-3", str(self.analysis_script), "check"],
             "report": str(self.analysis_report),
             "inputs": [str(self.mod / "land-source/runtime/analysis/shards/*.json")]},
            {"id": "coverage-report", "lanes": ["server"], "depends_on": ["analysis-p0"],
             "cmd": [sys.executable, str(self.coverage_script)],
             "report": str(self.coverage_report)},
        ]
        self.analysis_rc = 0
        self.save()

    def save(self):
        self.manifest.write_text(yaml.safe_dump(
            {"stage": "land-source", "phase": "source_landed", "preflight": False, "checks": self.checks},
            allow_unicode=True), encoding="utf-8")

    def run_gate(self, *flags):
        coverage_calls = []

        def run(cmd, _root, _timeout):
            joined = " ".join(str(x) for x in cmd)
            if str(self.analysis_script) in joined:
                self.analysis_report.parent.mkdir(parents=True, exist_ok=True)
                self.analysis_report.write_text(
                    "结果：%s\n" % ("通过" if self.analysis_rc == 0 else "失败"), encoding="utf-8")
                return self.analysis_rc, "analysis", ""
            if str(self.coverage_script) in joined:
                coverage_calls.append(list(cmd))
                self.coverage_marker.write_text("ran", encoding="utf-8")
                self.coverage_report.write_text("本轮覆盖报告\n", encoding="utf-8")
                return 0, "coverage", ""
            return 0, "ok", ""

        with patch.object(MODULE, "repo_root", return_value=self.root), \
             patch.object(MODULE, "profile_data", return_value={"lanes": {"server": True, "client": True}}), \
             patch.object(MODULE, "run_cmd", side_effect=run), \
             patch.object(MODULE.flow_log, "record_gate"), \
             patch.object(MODULE, "_record_stage_failure"), \
             patch.dict(os.environ, {"XC_FLOW_MODULE_DIR": ""}):
            rc = MODULE.main(["--module", "m", "--stage", "land-source", "--lane", "server",
                              "--manifest", str(self.manifest), *flags])
        payload = json.loads((self.mod / "runtime/phase_gate/land-source.json").read_text(encoding="utf-8"))
        rows = {row["id"]: row for row in payload["checks"]}
        return rc, payload, rows, coverage_calls

    def test_analysis_fail_blocks_coverage_and_aggregate_fails(self):
        self.analysis_rc = 1
        rc, payload, rows, calls = self.run_gate()
        self.assertNotEqual(rc, 0)
        self.assertEqual(payload["status"], "fail")
        self.assertEqual(rows["analysis-p0"]["status"], "fail")
        self.assertEqual(rows["coverage-report"]["status"], "blocked")
        self.assertEqual(calls, [])
        self.assertFalse(self.coverage_marker.exists())
        self.assertEqual(self.coverage_report.read_text(encoding="utf-8"), "旧覆盖报告\n")

    def test_analysis_pass_runs_coverage_normally(self):
        rc, payload, rows, calls = self.run_gate()
        self.assertEqual(rc, 0)
        self.assertEqual(payload["status"], "pass")
        self.assertEqual(rows["analysis-p0"]["status"], "pass")
        self.assertEqual(rows["coverage-report"]["status"], "pass")
        self.assertEqual(len(calls), 1)
        self.assertEqual(self.coverage_report.read_text(encoding="utf-8"), "本轮覆盖报告\n")

    def test_analysis_fail_blocks_previous_coverage_reuse(self):
        self.analysis_rc = 1
        prev = self.mod / "runtime/phase_gate/land-source.json"
        prev.parent.mkdir(parents=True, exist_ok=True)
        prev.write_text(json.dumps({"status": "pass", "checks": [
            {"id": "analysis-p0", "status": "pass"},
            {"id": "coverage-report", "status": "pass", "report": str(self.coverage_report)},
        ]}), encoding="utf-8")
        rc, payload, rows, calls = self.run_gate("--only-failed")
        self.assertNotEqual(rc, 0)
        self.assertEqual(rows["coverage-report"]["status"], "blocked")
        self.assertEqual(calls, [])
        self.assertFalse(self.coverage_marker.exists())

    def test_dependency_must_exist_and_precede(self):
        self.checks[1]["depends_on"] = ["missing-check"]
        self.save()
        self.assertIn("不存在", "；".join(MODULE.dependency_errors(
            yaml.safe_load(self.manifest.read_text(encoding="utf-8")))))
        self.checks[0], self.checks[1] = self.checks[1], self.checks[0]
        self.checks[0]["depends_on"] = ["analysis-p0"]
        self.checks[1]["depends_on"] = []
        self.save()
        self.assertIn("必须排在其之前", "；".join(MODULE.dependency_errors(
            yaml.safe_load(self.manifest.read_text(encoding="utf-8")))))


class CodeGateDependencyOrderTest(unittest.TestCase):
    def test_analysis_p0_precedes_coverage_chain_with_declared_deps(self):
        doc = yaml.safe_load((COMMON / "phase_gates/land-source.yaml").read_text(encoding="utf-8"))
        ids = [row["id"] for row in doc["checks"]]
        self.assertNotIn("analysis-p0", ids)
        self.assertNotIn("req-compare", ids)
        self.assertNotIn("contract-code", ids)
        self.assertLess(ids.index("structure-code"), ids.index("coverage-report"))
        rows = {row["id"]: row for row in doc["checks"]}
        self.assertEqual(rows["coverage-report"].get("depends_on"), ["structure-code"])
        self.assertNotIn("blueprint/server", " ".join(rows["structure-code"]["inputs"]))
        self.assertEqual(rows["coverage-gate"].get("depends_on"), ["coverage-report"])
        self.assertEqual(rows["reports-check"].get("depends_on"), ["coverage-report"])


class AggregateEvidenceInputBindingTest(unittest.TestCase):
    """land-source 聚合证据键必须随真实输入内容变化，防同 run 内改源码/产物后复用旧结果。

    反例：先按原输入通过；改一条已声明 input 的内容 -> 证据键变化 -> 不再复用（重跑）。
    自失效防护：检查自己写出的报告不得当作自己的 input；coverage-gate 只读上游报告，允许绑定。
    """

    MANIFEST = MODULE.COMMON / "phase_gates/land-source.yaml"
    SELF_WRITES_REPORT = (
        "input-check", "compile-evidence", "existing-code-unchanged",
        "coverage-report", "reports-check", "simulator-config",
        "structure-code", "baseline-code",
    )
    BINDS_INPUTS = SELF_WRITES_REPORT + ("coverage-gate",)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.mod = self.root / "run/m"
        self.mod.mkdir(parents=True)
        self.code_root = self.root / "code"
        self.ctx = {
            "repo": str(self.root), "module": "m", "client_res_id": "m",
            "module_dir": str(self.mod), "code_root": str(self.code_root),
            "client_code_root": str(self.root / "client"),
            "series": "s", "game": "g", "profile": "demo",
        }
        doc = yaml.safe_load(self.MANIFEST.read_text(encoding="utf-8"))
        self.checks = {row["id"]: row for row in doc["checks"]}

    def _isolate(self, item):
        """把相对引擎路径钉到临时根，避免测试写真实仓库。"""
        clone = dict(item)
        patterns = []
        for pattern in item["inputs"]:
            expanded = MODULE.expand(pattern, self.ctx)
            if not Path(expanded).is_absolute():
                expanded = str(self.root / expanded)
            patterns.append(expanded)
        clone["inputs"] = patterns
        self._materialize_combo_manifest(clone)
        return clone

    def _materialize_combo_manifest(self, item):
        """组合闸门的清单/子脚本锚到临时根，保证证据可解析。"""
        cmd = [str(x) for x in item.get("cmd") or []]
        if not MODULE._is_stage_gate_cmd(cmd):
            return
        manifest = MODULE._cmd_option(cmd, "--manifest")
        if not manifest:
            return
        path = Path(manifest)
        if not path.is_absolute():
            path = self.root / path
        child_rel = "_test_combo_child.py"
        child = self.root / child_rel
        child.parent.mkdir(parents=True, exist_ok=True)
        child.write_text("pass\n", encoding="utf-8")
        path.parent.mkdir(parents=True, exist_ok=True)
        group = MODULE._cmd_option(cmd, "--group") or "input"
        path.write_text(yaml.safe_dump(
            {"groups": {group: [{"name": "child", "script": child_rel}]}},
            allow_unicode=True), encoding="utf-8")

    def _materialize(self, pattern):
        """按声明 glob 落一个真实文件，保证证据键一定绑定到内容。"""
        sample = pattern.replace("**", "sub")
        sample = re.sub(r"\*", "x", sample)
        path = Path(sample)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("A", encoding="utf-8")
        return path

    def test_target_checks_declare_real_inputs_without_self_output(self):
        for cid in self.BINDS_INPUTS:
            with self.subTest(check=cid):
                item = self.checks[cid]
                self.assertTrue(item.get("inputs"), "%s 未声明 inputs" % cid)
                report = str(item.get("report") or "")
                if cid in self.SELF_WRITES_REPORT:
                    self.assertNotIn(report, item["inputs"],
                                     "%s 不得把自己的产物当 input（会自失效）" % cid)
                for pattern in item["inputs"]:
                    self.assertIsInstance(pattern, str)
                    self.assertTrue(pattern.strip(), "%s 有空 input" % cid)

    def test_changed_declared_input_changes_evidence_and_forces_rerun(self):
        for cid in self.BINDS_INPUTS:
            with self.subTest(check=cid):
                item = self._isolate(self.checks[cid])
                materialized = [self._materialize(p) for p in item["inputs"]]
                # 每个声明的路径/glob 都要真命中，避免“声明了但绑不住”。
                for pattern in item["inputs"]:
                    self.assertTrue(glob.glob(pattern, recursive=True),
                                    "%s input 未命中真实文件：%s" % (cid, pattern))
                report = Path(MODULE.expand(item["report"], self.ctx))
                report.parent.mkdir(parents=True, exist_ok=True)
                report.write_text("pass", encoding="utf-8")
                ev_before = MODULE.check_evidence(item, self.ctx, self.root, "R")
                prev = [{"id": cid, "status": "pass", "evidence": ev_before, "run_id": "R",
                         "report": str(report)}]
                self.assertIn(cid, MODULE.passed_ids_still_fresh(prev, [item], self.ctx, self.root, "R"))
                # 改一条真实的已声明 input（优先避开 report 自身）。
                candidates = [p for p in materialized if p != report] or materialized
                target = candidates[0]
                target.write_text("B", encoding="utf-8")
                ev_after = MODULE.check_evidence(item, self.ctx, self.root, "R")
                self.assertNotEqual(ev_before, ev_after, "%s 输入内容变化必须改变证据键" % cid)
                self.assertNotIn(cid, MODULE.passed_ids_still_fresh(
                    prev, [item], self.ctx, self.root, "R"),
                    "%s 输入变化后不得复用旧证据" % cid)

    def test_server_evidence_checks_no_longer_reuse_after_source_edit(self):
        """变异其中一条真实源码 glob，覆盖“源码改了仍复用”的历史漏洞。"""
        item = self.checks["existing-code-unchanged"]
        source = self.code_root / "src/game_s/g_server/main.cpp"
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_text("v1", encoding="utf-8")
        (self.mod / "land-source/runtime").mkdir(parents=True)
        (self.mod / "land-source/runtime/existing_code_hashes.json").write_text("{}", encoding="utf-8")
        report = self.mod / "land-source/runtime/existing_code_check.md"
        report.write_text("pass", encoding="utf-8")
        ev1 = MODULE.check_evidence(item, self.ctx, self.root, "R")
        prev = [{"id": "existing-code-unchanged", "status": "pass", "evidence": ev1,
                 "run_id": "R", "report": str(report)}]
        self.assertIn("existing-code-unchanged",
                      MODULE.passed_ids_still_fresh(prev, [item], self.ctx, self.root, "R"))
        source.write_text("v2", encoding="utf-8")
        ev2 = MODULE.check_evidence(item, self.ctx, self.root, "R")
        self.assertNotEqual(ev1, ev2)
        self.assertNotIn("existing-code-unchanged",
                         MODULE.passed_ids_still_fresh(prev, [item], self.ctx, self.root, "R"))


class EvidenceHardeningTest(unittest.TestCase):
    """聚合证据硬化：目录输入递归、env 绑定、profile/动态 import 脚本绑定、自产出不绑。"""

    MANIFEST = MODULE.COMMON / "phase_gates/land-source.yaml"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.mod = self.root / "run/m"
        self.mod.mkdir(parents=True)
        (self.mod.parent / "change.yaml").write_text(
            "project_profile: demo\ngame_info:\n  game_id: m\n", encoding="utf-8")
        self.ctx = {
            "repo": str(self.root), "module": "m", "client_res_id": "m",
            "module_dir": str(self.mod), "code_root": str(self.root / "code"),
            "client_code_root": str(self.root / "client"),
            "series": "s", "game": "g", "profile": "demo",
        }
        doc = yaml.safe_load(self.MANIFEST.read_text(encoding="utf-8"))
        self.checks = {row["id"]: row for row in doc["checks"]}

    def _isolate(self, item):
        clone = dict(item)
        patterns = []
        for pattern in item.get("inputs") or []:
            expanded = MODULE.expand(pattern, self.ctx)
            if not Path(expanded).is_absolute():
                expanded = str(self.root / expanded)
            patterns.append(expanded)
        clone["inputs"] = patterns
        return clone

    def _write(self, path: Path, text: str) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def _report_path(self, item) -> Path:
        return Path(MODULE.expand(str(item.get("report") or ""), self.ctx))

    # ---------------------------------------------------------- directory inputs

    def test_directory_input_recurses_into_nested_files(self):
        item = {"id": "dir", "cmd": ["python", str(self.root / "checker.py")],
                "inputs": [str(self.root / "input_dir")]}
        nested = self._write(self.root / "input_dir/nested/a.txt", "A")
        ev_before = MODULE.check_evidence(item, {"repo": str(self.root)}, self.root, "R")
        nested.write_text("B", encoding="utf-8")
        ev_after = MODULE.check_evidence(item, {"repo": str(self.root)}, self.root, "R")
        self.assertNotEqual(ev_before, ev_after)
        # 目录内新增文件同样改变证据键
        self._write(self.root / "input_dir/nested/b.txt", "new")
        ev_added = MODULE.check_evidence(item, {"repo": str(self.root)}, self.root, "R")
        self.assertNotEqual(ev_after, ev_added)

    def test_directory_input_change_forces_rerun_same_run(self):
        item = {"id": "dir", "cmd": ["python", str(self.root / "checker.py")],
                "report": str(self.root / "dir_report.md"),
                "inputs": [str(self.root / "input_dir")]}
        nested = self._write(self.root / "input_dir/a.txt", "A")
        self._write(Path(item["report"]), "pass")
        ev = MODULE.check_evidence(item, {"repo": str(self.root)}, self.root, "R")
        prev = [{"id": "dir", "status": "pass", "evidence": ev, "run_id": "R",
                 "report": item["report"]}]
        self.assertIn("dir", MODULE.passed_ids_still_fresh(
            prev, [item], {"repo": str(self.root)}, self.root, "R"))
        nested.write_text("B", encoding="utf-8")
        self.assertNotIn("dir", MODULE.passed_ids_still_fresh(
            prev, [item], {"repo": str(self.root)}, self.root, "R"))

    # ------------------------------------------------------------- evidence_env

    def test_compile_evidence_env_change_changes_evidence_and_reruns(self):
        item = self._isolate(self.checks["compile-evidence"])
        self.assertEqual(item.get("evidence_env"), ["XC_LOCAL_COMPILE", "XC_COMPILE_MODE"])
        self._write(self._report_path(item), "pass")
        with patch.dict(os.environ, {"XC_LOCAL_COMPILE": "1", "XC_COMPILE_MODE": "local"}):
            ev_on = MODULE.check_evidence(item, self.ctx, self.root, "R")
        with patch.dict(os.environ, {"XC_LOCAL_COMPILE": "0", "XC_COMPILE_MODE": "local"}):
            ev_off = MODULE.check_evidence(item, self.ctx, self.root, "R")
        self.assertNotEqual(ev_on, ev_off)
        prev = [{"id": "compile-evidence", "status": "pass", "evidence": ev_on, "run_id": "R",
                 "report": str(self._report_path(item))}]
        with patch.dict(os.environ, {"XC_LOCAL_COMPILE": "0", "XC_COMPILE_MODE": "local"}):
            self.assertNotIn("compile-evidence", MODULE.passed_ids_still_fresh(
                prev, [item], self.ctx, self.root, "R"))

    def test_undeclared_evidence_env_keeps_old_evidence_key(self):
        item = {"id": "plain", "cmd": ["python", str(self.root / "checker.py")],
                "inputs": [str(self.root / "input.md")]}
        self._write(Path(item["inputs"][0]), "A")
        with patch.dict(os.environ, {"XC_LOCAL_COMPILE": "1"}):
            ev_a = MODULE.check_evidence(item, {"repo": str(self.root)}, self.root, "R")
        with patch.dict(os.environ, {"XC_LOCAL_COMPILE": "0"}):
            ev_b = MODULE.check_evidence(item, {"repo": str(self.root)}, self.root, "R")
        self.assertEqual(ev_a, ev_b)

    # --------------------------------------------------------- profile / scripts

    def test_profile_change_changes_compile_evidence_and_reruns(self):
        item = self._isolate(self.checks["compile-evidence"])
        profile = next(Path(p) for p in item["inputs"] if p.replace("\\", "/").endswith("/profile.yaml"))
        self._write(profile, "common: {}\n")
        self._write(self._report_path(item), "pass")
        ev1 = MODULE.check_evidence(item, self.ctx, self.root, "R")
        prev = [{"id": "compile-evidence", "status": "pass", "evidence": ev1, "run_id": "R",
                 "report": str(self._report_path(item))}]
        self.assertIn("compile-evidence", MODULE.passed_ids_still_fresh(
            prev, [item], self.ctx, self.root, "R"))
        profile.write_text("common: {lanes: {server: true}}\n", encoding="utf-8")
        ev2 = MODULE.check_evidence(item, self.ctx, self.root, "R")
        self.assertNotEqual(ev1, ev2)
        self.assertNotIn("compile-evidence", MODULE.passed_ids_still_fresh(
            prev, [item], self.ctx, self.root, "R"))

    def test_coverage_dynamic_import_scripts_change_evidence_and_rerun(self):
        item = self._isolate(self.checks["coverage-report"])
        scripts = {Path(p).name: Path(p) for p in item["inputs"]}
        blueprint = scripts["tool-dd-check-blueprint.py"]
        entries = scripts["dd_step_entries.py"]
        self._write(blueprint, "V1\n")
        self._write(entries, "V1\n")
        self._write(self._report_path(item), "pass")
        ev1 = MODULE.check_evidence(item, self.ctx, self.root, "R")
        prev = [{"id": "coverage-report", "status": "pass", "evidence": ev1, "run_id": "R",
                 "report": str(self._report_path(item))}]
        self.assertIn("coverage-report", MODULE.passed_ids_still_fresh(
            prev, [item], self.ctx, self.root, "R"))
        blueprint.write_text("V2\n", encoding="utf-8")
        ev2 = MODULE.check_evidence(item, self.ctx, self.root, "R")
        self.assertNotEqual(ev1, ev2)
        self.assertNotIn("coverage-report", MODULE.passed_ids_still_fresh(
            prev, [item], self.ctx, self.root, "R"))
        entries.write_text("V2\n", encoding="utf-8")
        self.assertNotEqual(ev2, MODULE.check_evidence(item, self.ctx, self.root, "R"))

    # ------------------------------------------------------- cwd-independent inputs

    def test_relative_input_is_anchored_to_root_regardless_of_cwd(self):
        rel = "skills/write-blueprint/6-blueprint-check-skill/scripts/dd_step_entries.py"
        target = self._write(self.root / rel, "V1")
        item = {"id": "rel", "cmd": ["python", str(self.root / "checker.py")],
                "report": str(self.root / "rel_report.md"),
                "inputs": [rel]}
        self._write(Path(item["report"]), "pass")
        with tempfile.TemporaryDirectory() as other:
            old = os.getcwd()
            try:
                os.chdir(other)
                ev1 = MODULE.check_evidence(item, {"repo": str(self.root)}, self.root, "R")
                prev = [{"id": "rel", "status": "pass", "evidence": ev1, "run_id": "R",
                         "report": item["report"]}]
                self.assertIn("rel", MODULE.passed_ids_still_fresh(
                    prev, [item], {"repo": str(self.root)}, self.root, "R"))
                target.write_text("V2", encoding="utf-8")
                ev2 = MODULE.check_evidence(item, {"repo": str(self.root)}, self.root, "R")
                self.assertNotIn("rel", MODULE.passed_ids_still_fresh(
                    prev, [item], {"repo": str(self.root)}, self.root, "R"))
            finally:
                os.chdir(old)
        self.assertNotEqual(ev1, ev2)

    # --------------------------------------------------------------- self output

    def test_check_own_report_is_not_its_input_and_does_not_self_invalidate(self):
        item = self._isolate(self.checks["compile-evidence"])
        report = str(item.get("report") or "")
        self.assertNotIn(report, item["inputs"])
        self._write(self._report_path(item), "first")
        ev1 = MODULE.check_evidence(item, self.ctx, self.root, "R")
        self._write(self._report_path(item), "second rewritten by checker")
        ev2 = MODULE.check_evidence(item, self.ctx, self.root, "R")
        self.assertEqual(ev1, ev2)


class StageManifestInputBindingTest(unittest.TestCase):
    """各阶段依赖产物的检查必须声明真实 inputs，且不绑自己的报告。"""

    def load(self, stage):
        doc = yaml.safe_load((MODULE.COMMON / "phase_gates" / (stage + ".yaml")).read_text(encoding="utf-8"))
        return {row["id"]: row for row in doc["checks"]}

    def assert_inputs(self, stage, cid):
        item = self.load(stage)[cid]
        self.assertTrue(item.get("inputs"), "%s/%s 缺 inputs" % (stage, cid))
        report = str(item.get("report") or "")
        if report:
            self.assertNotIn(report, item["inputs"], "%s/%s 不得绑自身报告" % (stage, cid))

    def test_arch_checks_bind_real_inputs(self):
        for cid in ("truth-index", "ir-strict"):
            with self.subTest(check=cid):
                self.assert_inputs("contract", cid)

    def test_arch_proto_sync_does_not_bind_whole_code_root(self):
        item = self.load("contract")["proto-sync-check"]
        self.assertNotIn("{code_root}", item["inputs"])
        self.assertIn("{code_root}/src/**/*.proto", item["inputs"])

    def test_design_checks_bind_real_inputs(self):
        for cid in ("truth-index", "structure"):
            with self.subTest(check=cid):
                self.assert_inputs("blueprint", cid)

    def test_coverage_report_binds_dynamic_import_siblings(self):
        item = self.load("land-source")["coverage-report"]
        inputs = set(item["inputs"])
        for rel in (
            "skills/write-blueprint/6-blueprint-check-skill/scripts/tool-dd-check-blueprint.py",
            "skills/write-blueprint/6-blueprint-check-skill/scripts/dd_step_entries.py",
            "scripts/common/profile_yaml.py",
            "scripts/common/coverage_base.py",
            "scripts/common/server/fan_ident.py",
            "scripts/common/requirement_cards.py",
        ):
            self.assertIn(rel, inputs)

    def test_spec_checks_bind_real_inputs(self):
        for cid in ("requirement-cards", "md-encoding"):
            with self.subTest(check=cid):
                self.assert_inputs("brief", cid)


class ContractAndInvariantEvidenceBindingTest(unittest.TestCase):
    """详设闸门不再跑契约覆盖。"""

    def test_design_gate_no_longer_scores_requirement_contract(self):
        doc = yaml.safe_load((MODULE.COMMON / "phase_gates/blueprint.yaml").read_text(encoding="utf-8"))
        self.assertNotIn("contract-design", [row["id"] for row in doc["checks"]])


class TransitiveLocalImportEvidenceTest(unittest.TestCase):
    """反例（隔离）：入口脚本的本地 import 链内容变化必须改变证据键。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.common = self._write(
            "scripts/common/profile_yaml.py", "VALUE = 1\n")
        self.ct = self._write(
            "scripts/common/server/tool-common-import-sample.py",
            "import os\n"
            "from server import common_asserts\n"
            "from server import fan_ident\n"
            "from server import hld_proto_contract\n")
        self.asserts = self._write(
            "scripts/common/server/common_asserts.py",
            "import profile_yaml\nVALUE = 1\n")
        self.fan = self._write(
            "scripts/common/server/fan_ident.py", "VALUE = 1\n")
        self.hld = self._write(
            "scripts/common/server/hld_proto_contract.py", "VALUE = 1\n")
        self.item = {"id": "import-sample",
                     "cmd": ["py", "-3",
                             "scripts/common/server/tool-common-import-sample.py",
                             "check"]}
        self.ctx = {"repo": str(self.root)}

    def _write(self, rel, text):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def _evidence(self):
        return MODULE.check_evidence(self.item, self.ctx, self.root, "R")

    def test_transitive_imports_are_bound_and_indirect_change_invalidates(self):
        paths = {row["path"] for row in MODULE._evidence_scripts(self.item["cmd"], self.root)}
        for path in (self.ct, self.common, self.asserts, self.fan, self.hld):
            self.assertIn(path.as_posix(), paths)
        # stdlib / 第三方不进入绑定
        self.assertFalse(any(path.endswith("/os.py") for path in paths))

        ev = self._evidence()
        prev = [{"id": "import-sample", "status": "pass", "evidence": ev, "run_id": "R"}]
        self.assertIn("import-sample", MODULE.passed_ids_still_fresh(
            prev, [self.item], self.ctx, self.root, "R"))

        self.asserts.write_text("import profile_yaml\nVALUE = 2\n", encoding="utf-8")
        self.assertNotEqual(ev, self._evidence())
        self.assertNotIn("import-sample", MODULE.passed_ids_still_fresh(
            prev, [self.item], self.ctx, self.root, "R"))

        self.asserts.write_text("import profile_yaml\nVALUE = 1\n", encoding="utf-8")
        ev_reset = self._evidence()
        self.fan.write_text("VALUE = 2\n", encoding="utf-8")
        self.assertNotEqual(ev_reset, self._evidence())
        self.assertNotIn("import-sample", MODULE.passed_ids_still_fresh(
            prev, [self.item], self.ctx, self.root, "R"))


class ReuseForbiddenCheckTest(unittest.TestCase):
    """reuse: false 的检查上次 pass 也必重跑；skip / only-failed 也不跳过。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.mod = self.root / "run/m"
        (self.mod / "runtime/stage_runs").mkdir(parents=True)
        (self.mod.parent / "change.yaml").write_text(
            "project_profile: demo\ngame_info:\n  game_id: m\n", encoding="utf-8")
        (self.mod / "runtime/stage_runs/contract.start.json").write_text(
            json.dumps({"run_id": "R", "lane": "server", "started_at": 1}), encoding="utf-8")
        self.checker = self.root / "checker.py"
        self.checker.write_text("checker", encoding="utf-8")
        self.report = self.root / "check.md"
        self.report.write_text("pass", encoding="utf-8")
        self.manifest = self.root / "gate.yaml"
        self.item = {"id": "a", "reuse": False, "cmd": ["python", str(self.checker)],
                     "report": str(self.report)}
        self.manifest.write_text(yaml.safe_dump({"stage": "contract", "phase": "contract_frozen",
                                                "preflight": False, "checks": [self.item]}),
                                 encoding="utf-8")
        self.calls = 0

    def run_gate(self, *args):
        def run(cmd, _root, _timeout):
            if str(self.checker) in cmd:
                self.calls += 1
                return 0, "checker", ""
            return 0, "ok", ""
        with patch.object(MODULE, "repo_root", return_value=self.root), \
             patch.object(MODULE, "profile_data", return_value={"lanes": {"server": True}}), \
             patch.object(MODULE, "run_cmd", side_effect=run), \
             patch.object(MODULE.flow_log, "record_gate"), \
             patch.object(MODULE, "_record_stage_failure"):
            return MODULE.main(["--module", "m", "--stage", "contract", "--lane", "server",
                                "--manifest", str(self.manifest), *args])

    def test_reuse_false_never_reuses_even_on_skip_flags(self):
        self.assertEqual(self.run_gate(), 0)
        self.assertEqual(self.calls, 1)
        self.assertEqual(self.run_gate(), 0)
        self.assertEqual(self.calls, 2)
        self.assertEqual(self.run_gate("--only-failed"), 0)
        self.assertEqual(self.calls, 3)
        self.assertEqual(self.run_gate("--skip-check-ids", "a"), 0)
        self.assertEqual(self.calls, 4)

    def test_reuse_false_is_excluded_from_fresh_evidence(self):
        evidence = MODULE.check_evidence(self.item, {"repo": str(self.root)}, self.root, "R")
        prev = [{"id": "a", "status": "pass", "evidence": evidence, "run_id": "R",
                 "report": str(self.report)}]
        self.assertEqual(MODULE.passed_ids_still_fresh(
            prev, [self.item], {"repo": str(self.root)}, self.root, "R"), set())


class ReuseForbiddenManifestTest(unittest.TestCase):
    def test_scanned_input_checks_are_marked_reuse_false(self):
        for stage in ("brief", "contract", "blueprint", "land-source"):
            doc = yaml.safe_load((COMMON / "phase_gates" / (stage + ".yaml")).read_text(encoding="utf-8"))
            rows = {row["id"]: row for row in doc["checks"]}
            with self.subTest(stage=stage):
                for cid in ("stage-direction", "gate-catalog"):
                    self.assertIs(rows[cid].get("reuse"), False, "%s/%s" % (stage, cid))


class ComboGateEvidenceTest(unittest.TestCase):
    """组合闸门（tool-common-stage-gate.py）必须绑定清单、子检查器、子输入与嵌套清单。"""

    GATE = (
        "groups:\n"
        "  main:\n"
        "    - name: child\n"
        "      script: skills/demo/scripts/child.py\n"
        "      inputs: [input/child.txt]\n"
        "    - name: nested\n"
        "      script: scripts/common/tool-common-stage-gate.py\n"
        "      args: [--manifest, gates/nested.yaml, --group, sub]\n"
    )
    NESTED = (
        "groups:\n"
        "  sub:\n"
        "    - name: leaf\n"
        "      script: skills/demo/scripts/leaf.py\n"
    )

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.mod = self.root / "run/m"
        (self.mod / "runtime/stage_runs").mkdir(parents=True)
        (self.mod.parent / "change.yaml").write_text(
            "project_profile: demo\ngame_info:\n  game_id: m\n", encoding="utf-8")
        self.ctx = {"repo": str(self.root), "module": "m", "module_dir": str(self.mod),
                    "code_root": str(self.root / "code"), "client_res_id": "m",
                    "client_code_root": str(self.root / "client"),
                    "series": "s", "game": "g", "profile": "demo"}
        self.stage_gate = self._write("scripts/common/tool-common-stage-gate.py",
                                      "stage-gate-v1\n")
        self.child = self._write("skills/demo/scripts/child.py", "child-v1\n")
        self.leaf = self._write("skills/demo/scripts/leaf.py", "leaf-v1\n")
        self.input = self._write("input/child.txt", "A\n")
        self.gate = self._write("gates/gate.yaml", self.GATE)
        self.nested = self._write("gates/nested.yaml", self.NESTED)
        self.item = {
            "id": "combo",
            "cmd": ["py", "-3", "scripts/common/tool-common-stage-gate.py",
                    "--manifest", "gates/gate.yaml", "--group", "main",
                    "--module-dir", "{module_dir}"],
        }

    def _write(self, rel, text):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def _evidence(self):
        return MODULE.check_evidence(self.item, self.ctx, self.root, "R")

    def _fresh(self, evidence):
        prev = [{"id": "combo", "status": "pass", "evidence": evidence, "run_id": "R"}]
        return MODULE.passed_ids_still_fresh(prev, [self.item], self.ctx, self.root, "R")

    def test_combo_binds_manifest_scripts_inputs_and_nested(self):
        self.assertFalse(MODULE.combo_evidence_unresolved(self.item, self.ctx, self.root))
        payload, resolved = MODULE._evidence_payload(self.item, self.ctx, self.root, "R")
        self.assertTrue(resolved)
        names = {Path(row["path"]).name for row in payload["checker"]}
        self.assertTrue({"tool-common-stage-gate.py", "child.py", "leaf.py"} <= names)
        manifests = {row["path"] for row in payload["combo_manifests"]}
        self.assertEqual(manifests, {self.gate.as_posix(), self.nested.as_posix()})
        self.assertIn(self.input.as_posix(), {row[0] for row in payload["inputs"]})
        base = self._evidence()
        self.assertIn("combo", self._fresh(base))

        # 清单内容变化
        self.gate.write_text(self.GATE.replace("name: child", "name: child-renamed"), encoding="utf-8")
        self.assertNotEqual(base, self._evidence())
        self.assertNotIn("combo", self._fresh(base))
        self.gate.write_text(self.GATE, encoding="utf-8")

        # 子检查器脚本变化
        base = self._evidence()
        self.child.write_text("child-v2\n", encoding="utf-8")
        self.assertNotEqual(base, self._evidence())
        self.assertNotIn("combo", self._fresh(base))
        self.child.write_text("child-v1\n", encoding="utf-8")

        # 子检查声明的 input 变化
        base = self._evidence()
        self.input.write_text("B\n", encoding="utf-8")
        self.assertNotEqual(base, self._evidence())
        self.assertNotIn("combo", self._fresh(base))
        self.input.write_text("A\n", encoding="utf-8")

        # 嵌套清单与其子脚本变化
        base = self._evidence()
        self.nested.write_text(self.NESTED.replace("name: leaf", "name: leaf-renamed"), encoding="utf-8")
        self.assertNotEqual(base, self._evidence())
        self.assertNotIn("combo", self._fresh(base))
        self.nested.write_text(self.NESTED, encoding="utf-8")
        base = self._evidence()
        self.leaf.write_text("leaf-v2\n", encoding="utf-8")
        self.assertNotEqual(base, self._evidence())
        self.assertNotIn("combo", self._fresh(base))

    def test_missing_or_bad_manifest_is_never_reusable(self):
        evidence = self._evidence()
        self.assertIn("combo", self._fresh(evidence))
        self.gate.unlink()
        self.assertTrue(MODULE.combo_evidence_unresolved(self.item, self.ctx, self.root))
        self.assertNotIn("combo", self._fresh(evidence))
        self.gate.write_text("groups: [broken\n", encoding="utf-8")
        self.assertTrue(MODULE.combo_evidence_unresolved(self.item, self.ctx, self.root))
        self.assertNotIn("combo", self._fresh(evidence))

    def test_missing_manifest_check_actually_reruns(self):
        self.gate.unlink()
        phase_manifest = self.root / "phase.yaml"
        phase_manifest.write_text(yaml.safe_dump(
            {"stage": "contract", "phase": "contract_frozen", "preflight": False,
             "checks": [self.item]}, allow_unicode=True), encoding="utf-8")
        (self.mod / "runtime/stage_runs/contract.start.json").write_text(
            json.dumps({"run_id": "R", "lane": "server", "started_at": 1}), encoding="utf-8")
        calls = 0

        def run(cmd, _root, _timeout):
            nonlocal calls
            if MODULE._is_stage_gate_cmd([str(x) for x in cmd]):
                calls += 1
                return 0, "ok", ""
            return 0, "ok", ""

        base = ["--module", "m", "--stage", "contract", "--lane", "server",
                "--manifest", str(phase_manifest)]
        with patch.object(MODULE, "repo_root", return_value=self.root), \
             patch.object(MODULE, "profile_data", return_value={"lanes": {"server": True}}), \
             patch.object(MODULE, "run_cmd", side_effect=run), \
             patch.object(MODULE.flow_log, "record_gate"), \
             patch.object(MODULE, "_record_stage_failure"):
            self.assertEqual(MODULE.main(base), 0)
            self.assertEqual(MODULE.main(base + ["--only-failed"]), 0)
            self.assertEqual(MODULE.main(base + ["--skip-check-ids", "combo"]), 0)
        self.assertEqual(calls, 3)


class ComboGateManifestScanTest(unittest.TestCase):
    """覆盖四个 phase_gates 中实际扫到的组合闸门。"""

    REPO = COMMON.parents[2]
    EXPECTED = {("contract", "proto-stage-gate"),
                ("blueprint", "structure"),
                ("land-source", "input-check"),
                ("land-source", "structure-code"),
                ("land-source", "baseline-code")}

    def test_all_discovered_combo_gates_bind_resolved_manifests(self):
        found = set()
        ctx = {"repo": str(self.REPO), "module": "m",
               "module_dir": str(self.REPO / "run/m"),
               "code_root": str(self.REPO / "code"), "client_res_id": "m",
               "client_code_root": str(self.REPO / "client"),
               "series": "s", "game": "g", "profile": "demo"}
        for stage in ("brief", "contract", "blueprint", "land-source"):
            doc = yaml.safe_load((COMMON / "phase_gates" / (stage + ".yaml")).read_text(encoding="utf-8"))
            for row in doc.get("checks") or []:
                cmd = [str(x) for x in (row.get("cmd") or [])]
                if not MODULE._is_stage_gate_cmd(cmd):
                    continue
                found.add((stage, str(row.get("id") or "")))
                with self.subTest(stage=stage, check=row.get("id")):
                    self.assertFalse(MODULE.combo_evidence_unresolved(row, ctx, self.REPO))
                    payload, resolved = MODULE._evidence_payload(row, ctx, self.REPO, "R")
                    self.assertTrue(resolved)
                    self.assertTrue(payload["combo_manifests"])
                    names = {Path(item["path"]).name for item in payload["checker"]}
                    self.assertGreater(len(names), 1)
        self.assertEqual(found, self.EXPECTED)

    def test_real_combo_manifests_cover_known_sub_checkers(self):
        expected = {
            ("contract", "proto-stage-gate"): "tool-da-check-settle-shape.py",
            ("blueprint", "structure"): "tool-dd-check-units.py",
            ("land-source", "input-check"): "tool-ci-check-dd-proto-fields.py",
        }
        ctx = {"repo": str(self.REPO), "module": "m",
               "module_dir": str(self.REPO / "run/m"),
               "code_root": str(self.REPO / "code"), "client_res_id": "m",
               "client_code_root": str(self.REPO / "client"),
               "series": "s", "game": "g", "profile": "demo"}
        for (stage, cid), script in expected.items():
            doc = yaml.safe_load((COMMON / "phase_gates" / (stage + ".yaml")).read_text(encoding="utf-8"))
            row = next(item for item in doc["checks"] if item["id"] == cid)
            payload, _ = MODULE._evidence_payload(row, ctx, self.REPO, "R")
            names = {Path(item["path"]).name for item in payload["checker"]}
            self.assertIn(script, names, (stage, cid))


class ComboManifestInputBindingTest(unittest.TestCase):
    """反例（隔离）：真实组合清单的子行 inputs 必须把子检查独有上游文件绑进证据键。"""

    CASES = {
        ("contract", "proto-stage-gate"): ["ref-protocol-render.yaml"],
        ("blueprint", "structure"): ["hld_proto.md", "hld_flow.md"],
        ("land-source", "input-check"): ["bindings.yaml", "dd_*.md"],
    }

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.mod = self.root / "run/m"
        self.mod.mkdir(parents=True)
        (self.mod.parent / "change.yaml").write_text(
            "project_profile: game-mahjong\ngame_info:\n  game_id: m\n", encoding="utf-8")
        self.ctx = {"repo": str(self.root), "module": "m", "module_dir": str(self.mod),
                    "code_root": str(self.root / "code"), "client_res_id": "m",
                    "client_code_root": str(self.root / "client"),
                    "series": "s", "game": "g", "profile": "game-mahjong"}

    def _materialize(self, expanded):
        path = Path(expanded)
        if not path.is_absolute():
            path = self.root / path
        sample = str(path).replace("**", "sub")
        sample = re.sub(r"\*", "x", sample)
        sample = re.sub(r"\?", "q", sample)
        target = Path(sample)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("A", encoding="utf-8")
        return target

    def _prepare(self, row):
        manifest_rel = MODULE._cmd_option(row["cmd"], "--manifest")
        manifest = self.root / manifest_rel
        manifest.parent.mkdir(parents=True, exist_ok=True)
        manifest.write_text(
            (MODULE.COMMON.parents[2] / manifest_rel).read_text(encoding="utf-8"), encoding="utf-8")
        doc = yaml.safe_load(manifest.read_text(encoding="utf-8")) or {}
        rows = MODULE._manifest_rows(doc, MODULE._cmd_option(row["cmd"], "--group"),
                                     MODULE._cmd_option(row["cmd"], "--check")) or []
        mapped = {}
        for sub in rows:
            script = str(sub.get("script") or "")
            if script:
                target = self.root / script
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text("stub", encoding="utf-8")
            for pattern in sub.get("inputs") or []:
                expanded = MODULE._combo_expand(str(pattern), self.ctx)
                mapped.setdefault(str(pattern), []).append(self._materialize(expanded))
        return mapped

    def test_real_manifest_row_inputs_change_evidence_and_block_reuse(self):
        for (stage, cid), targets in self.CASES.items():
            with self.subTest(stage=stage, check=cid):
                self.tmp.cleanup()
                self.tmp = tempfile.TemporaryDirectory()
                self.addCleanup(self.tmp.cleanup)
                self.root = Path(self.tmp.name)
                self.mod = self.root / "run/m"
                self.mod.mkdir(parents=True)
                (self.mod.parent / "change.yaml").write_text(
                    "project_profile: game-mahjong\ngame_info:\n  game_id: m\n", encoding="utf-8")
                self.ctx = dict(self.ctx, repo=str(self.root), module_dir=str(self.mod),
                                code_root=str(self.root / "code"))
                doc = yaml.safe_load((MODULE.COMMON / "phase_gates" / (stage + ".yaml")).read_text(encoding="utf-8"))
                row = dict(next(item for item in doc["checks"] if item["id"] == cid))
                mapped = self._prepare(row)
                selected = []
                for substring in targets:
                    paths = [p for pattern, items in mapped.items() if substring in pattern for p in items]
                    self.assertTrue(paths, (stage, cid, "未声明 input：%s" % substring))
                    selected.append(paths[0])
                item = {"id": cid, "cmd": row["cmd"], "inputs": row.get("inputs") or []}
                evidence = MODULE.check_evidence(item, self.ctx, self.root, "R")
                prev = [{"id": cid, "status": "pass", "evidence": evidence, "run_id": "R"}]
                self.assertIn(cid, MODULE.passed_ids_still_fresh(
                    prev, [item], self.ctx, self.root, "R"))
                for path in selected:
                    path.write_text("B", encoding="utf-8")
                    changed = MODULE.check_evidence(item, self.ctx, self.root, "R")
                    self.assertNotEqual(evidence, changed, (stage, cid, str(path)))
                    self.assertNotIn(cid, MODULE.passed_ids_still_fresh(
                        prev, [item], self.ctx, self.root, "R"))
                    path.write_text("A", encoding="utf-8")


if __name__ == "__main__":
    unittest.main()
