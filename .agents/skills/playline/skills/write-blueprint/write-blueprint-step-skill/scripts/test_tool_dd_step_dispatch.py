# -*- coding: utf-8 -*-
"""Step 派发参数：只转写 Agent 已确认的路径与任务。"""
import importlib.util
import json
import tempfile
import unittest
from unittest import mock
from pathlib import Path

SCRIPT = Path(__file__).with_name("tool-dd-step-dispatch.py")
SPEC = importlib.util.spec_from_file_location("step_dispatch", SCRIPT)
MOD = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MOD)


class StepDispatchTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.module = root / "module"
        self.output = self.module / "blueprint/server/dd_step_alpha.md"
        self.inputs = root / "input.md"
        self.inputs.write_text("输入", encoding="utf-8")
        self.publish = root / "publish.md"
        self.publish.write_text("模板", encoding="utf-8")
        self.rules = root / "rules.md"
        self.rules.write_text("规则", encoding="utf-8")
        self.code_root = root / "code"
        self.code_root.mkdir()
        self.plan = {"lookup_paths": [], "steps": [{"type": "alpha", "input_files": [str(self.inputs)],
                              "publish": str(self.publish), "rules": str(self.rules),
                              "code_root": str(self.code_root), "output": str(self.output)}]}

    def test_renders_type_label_and_exact_supplied_paths(self):
        args = MOD.build_args(self.plan, self.module, ["alpha"])
        item = args["items"][0]
        self.assertEqual(item["key"], "alpha")
        self.assertEqual(item["files"], [str(self.output)])
        self.assertIn(str(self.inputs), item["prompt"])
        self.assertIn("type=alpha", item["prompt"])
        for placeholder in ("{input_files}", "{lookup_paths}", "{type}", "{n}", "{total}", "{output_path}", "{stem}", "<module>"):
            self.assertNotIn(placeholder, item["prompt"])
        self.assertEqual(args["phase"], "blueprint-step")
        self.assertEqual(args["concurrency"], 8)

    def test_lookup_paths_are_injected_and_missing_path_blocks(self):
        self.plan["lookup_paths"] = [str(self.inputs.parent)]
        args = MOD.build_args(self.plan, self.module, ["alpha"])
        self.assertIn(str(self.inputs.parent), args["items"][0]["prompt"])
        self.plan["lookup_paths"] = [str(self.inputs.parent / "missing")]
        args = MOD.build_args(self.plan, self.module, ["alpha"])
        self.assertEqual(args["items"], [])
        self.assertIn("检索路径", args["blocked"][0]["reason"])

    def test_missing_lookup_field_blocks_but_explicit_empty_is_valid(self):
        self.assertEqual(MOD.build_args(self.plan, self.module, ["alpha"])["blocked"], [])
        del self.plan["lookup_paths"]
        result = MOD.build_args(self.plan, self.module, ["alpha"])
        self.assertEqual(result["items"], [])
        self.assertEqual(result["blocked"], [])
        self.assertIn("lookup_paths", result["pending"][0]["reason"])

    def test_rejects_missing_roster_type_and_duplicate_type(self):
        with self.assertRaisesRegex(ValueError, "名册"):
            MOD.build_args(self.plan, self.module, ["alpha", "beta"])
        self.plan["steps"].append(dict(self.plan["steps"][0]))
        with self.assertRaisesRegex(ValueError, "重复"):
            MOD.build_args(self.plan, self.module, ["alpha"])

    def test_missing_input_and_wrong_target_fail_without_dispatch(self):
        self.inputs.unlink()
        args = MOD.build_args(self.plan, self.module, ["alpha"])
        self.assertEqual(args["items"], [])
        self.assertIn("缺输入", args["blocked"][0]["reason"])
        self.inputs.write_text("输入", encoding="utf-8")
        self.plan["steps"][0]["output"] = str(self.module / "blueprint/server/dd_step_beta.md")
        with self.assertRaisesRegex(ValueError, "输出"):
            MOD.build_args(self.plan, self.module, ["alpha"])

    def test_glob_requires_at_least_one_match(self):
        self.plan["steps"][0]["input_files"] = [str(self.inputs.parent / "*.missing")]
        args = MOD.build_args(self.plan, self.module, ["alpha"])
        self.assertIn("缺输入", args["blocked"][0]["reason"])

    def test_recursive_glob_finds_root_and_nested_input(self):
        pattern = str(self.inputs.parent / "**" / "*.md")
        self.assertTrue(MOD.existing_file(pattern))
        nested = self.inputs.parent / "子目录"
        nested.mkdir()
        (nested / "阶段.md").write_text("输入", encoding="utf-8")
        self.inputs.unlink()
        self.assertTrue(MOD.existing_file(pattern))

    def test_blocked_type_is_reported_while_independent_type_is_dispatched(self):
        self.plan["blocked"] = [{"type": "beta", "reason": "缺必需输入"}]
        args = MOD.build_args(self.plan, self.module, ["alpha", "beta"])
        self.assertEqual([item["key"] for item in args["items"]], ["alpha"])
        self.assertEqual(args["blocked"], self.plan["blocked"])
        self.plan["blocked"][0]["reason"] = ""
        with self.assertRaisesRegex(ValueError, "阻塞"):
            MOD.build_args(self.plan, self.module, ["alpha", "beta"])

    def test_explicit_order_and_original_template_are_preserved(self):
        beta = dict(self.plan["steps"][0], type="beta", output=str(self.output.with_name("dd_step_beta.md")))
        self.plan["steps"].insert(0, beta)
        args = MOD.build_args(self.plan, self.module, ["alpha", "beta"])
        self.assertEqual([item["key"] for item in args["items"]], ["beta", "alpha"])
        self.assertIn("【收尾硬卡】", args["items"][0]["prompt"])
        self.assertIn(self.module.resolve().as_posix(), args["items"][0]["prompt"])

    def test_unit_membership_must_match_explicit_input(self):
        server = self.module / "blueprint/server"
        server.mkdir(parents=True)
        (server / "units.yaml").write_text("units:\n  UNIT-S-ALPHA: {}\n", encoding="utf-8")
        args = MOD.build_args(self.plan, self.module, ["alpha"])
        self.assertEqual(args["blocked"], [])
        self.assertIn("units.yaml", args["pending"][0]["reason"])
        self.plan["steps"][0]["input_files"].append(str(server / "units.yaml"))
        args = MOD.build_args(self.plan, self.module, ["alpha"])
        self.assertEqual(args["blocked"], [])
        self.assertEqual(args["pending"], [])
        unit = server / "unit_alpha.md"
        unit.write_text("单元", encoding="utf-8")
        self.plan["steps"][0]["input_files"].append(str(unit))
        args = MOD.build_args(self.plan, self.module, ["alpha"])
        self.assertEqual(args["blocked"], [])
        self.assertIn("禁止注入 unit_", args["pending"][0]["reason"])

    def test_explicit_redispatch_selects_only_failed_items(self):
        beta = dict(self.plan["steps"][0], type="beta", output=str(self.output.with_name("dd_step_beta.md")))
        self.plan["steps"].append(beta)
        self.plan["redispatch"] = ["beta"]
        args = MOD.build_args(self.plan, self.module, ["alpha", "beta"])
        self.assertEqual([item["key"] for item in args["items"]], ["beta"])
        self.plan["redispatch"] = ["missing"]
        with self.assertRaisesRegex(ValueError, "重派"):
            MOD.build_args(self.plan, self.module, ["alpha", "beta"])

    def test_missing_input_does_not_stop_independent_item(self):
        beta_input = self.inputs.parent / "beta.md"
        beta_input.write_text("输入", encoding="utf-8")
        beta = dict(self.plan["steps"][0], type="beta", input_files=[str(beta_input)],
                    output=str(self.output.with_name("dd_step_beta.md")))
        self.plan["steps"].append(beta)
        self.inputs.unlink()
        args = MOD.build_args(self.plan, self.module, ["alpha", "beta"])
        self.assertEqual([item["key"] for item in args["items"]], ["beta"])
        self.assertEqual(args["blocked"][0]["type"], "alpha")

    def test_partial_roster_reports_independent_types_and_conflict(self):
        runtime = self.module / "blueprint/runtime"
        arch = self.module / "contract"
        runtime.mkdir(parents=True)
        arch.mkdir(parents=True)
        (runtime / "step_roster.md").write_text(
            "| type | StepKey | output |\n| --- | --- | --- |\n"
            "| alpha | AlphaStep | dd_step_alpha.md |\n"
            "| beta | BetaStep | dd_step_beta.md |\n", encoding="utf-8")
        (arch / "hld_flow.md").write_text(
            "| Step | 前一步 | 后一步 |\n| --- | --- | --- |\n| alpha | — | — |\n", encoding="utf-8")
        checked = MOD.roster_types(self.module)
        self.assertEqual(checked["types"], ["alpha", "beta"])
        self.assertEqual(checked["unexpected"], ["beta"])

    def test_cli_unexpanded_plan_is_not_a_completed_step(self):
        runtime = self.module / "blueprint/runtime"
        arch = self.module / "contract"
        runtime.mkdir(parents=True)
        arch.mkdir(parents=True)
        (runtime / "step_roster.md").write_text(
            "| type | StepKey | output |\n| --- | --- | --- |\n"
            "| alpha | AlphaStep | dd_step_alpha.md |\n", encoding="utf-8")
        (arch / "hld_flow.md").write_text(
            "| Step | 前一步 | 后一步 |\n| --- | --- | --- |\n| alpha | — | — |\n", encoding="utf-8")
        self.plan["steps"][0]["input_files"] = ["relative/input.md"]
        plan = runtime / "plan.json"
        output = runtime / "args.json"
        plan.write_text(json.dumps(self.plan), encoding="utf-8")
        with mock.patch("sys.argv", ["tool", "--module-dir", str(self.module), "--plan", str(plan), "--out", str(output)]):
            self.assertEqual(MOD.main(), 2)
        result = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(result["items"], [])
        self.assertEqual(result["blocked"], [])
        self.assertTrue(MOD.plan_pending(result))

    def test_cli_dispatches_valid_items_with_roster_conflict_recorded(self):
        runtime = self.module / "blueprint/runtime"
        arch = self.module / "contract"
        runtime.mkdir(parents=True)
        arch.mkdir(parents=True)
        (runtime / "step_roster.md").write_text(
            "| type | StepKey | output |\n| --- | --- | --- |\n"
            "| alpha | AlphaStep | dd_step_alpha.md |\n"
            "| beta | BetaStep | dd_step_beta.md |\n", encoding="utf-8")
        (arch / "hld_flow.md").write_text(
            "| Step | 前一步 | 后一步 |\n| --- | --- | --- |\n| alpha | — | — |\n", encoding="utf-8")
        self.plan["blocked"] = [{"type": "beta", "reason": "阶段链不一致"}]
        plan = runtime / "plan.json"
        output = runtime / "args.json"
        plan.write_text(json.dumps(self.plan), encoding="utf-8")
        with mock.patch("sys.argv", ["tool", "--module-dir", str(self.module), "--plan", str(plan), "--out", str(output)]):
            self.assertEqual(MOD.main(), 0)
        result = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual([item["key"] for item in result["items"]], ["alpha"])
        self.assertEqual(result["blocked"][0]["type"], "beta")

    def test_redispatch_cannot_include_blocked_or_duplicates(self):
        self.plan["blocked"] = [{"type": "beta", "reason": "缺输入"}]
        self.plan["redispatch"] = ["beta"]
        with self.assertRaisesRegex(ValueError, "重派"):
            MOD.build_args(self.plan, self.module, ["alpha", "beta"])
        self.plan["redispatch"] = ["alpha", "alpha"]
        with self.assertRaisesRegex(ValueError, "重派"):
            MOD.build_args(self.plan, self.module, ["alpha", "beta"])

    def test_redispatch_carries_decided_repair_evidence(self):
        self.plan["redispatch"] = ["alpha"]
        self.plan["steps"][0]["repair"] = {"anchors": "章节锚点", "evidence": "已裁定依据"}
        args = MOD.build_args(self.plan, self.module, ["alpha"])
        self.assertIn("章节锚点", args["items"][0]["prompt"])
        self.assertIn("已裁定依据", args["items"][0]["prompt"])
        self.assertIn("【补跑】", args["items"][0]["prompt"])


if __name__ == "__main__":
    unittest.main()
