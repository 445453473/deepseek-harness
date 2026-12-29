#!/usr/bin/env python3
"""契约测试：家族 step.yaml 的 framework_steps 与通用回退名单保持一致。"""
from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path
from unittest import mock

import yaml

SCRIPT = Path(__file__).with_name("tool-dd-check-blueprint.py")
SPEC = importlib.util.spec_from_file_location("dd_check_blueprint_family_steps", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)

STEP_SKILL = Path(__file__).resolve().parents[2] / "write-blueprint-step-skill"
FAMILIES = ("game-mahjong", "game-zipai")


class FamilyStepRosterTest(unittest.TestCase):
    def test_strategy_transcribes_step_targets(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            server = Path(tmp) / "blueprint/server"
            server.mkdir(parents=True)
            (server / "dd_step_play.md").write_text(
                "# Step\n\n## 1. 清单\n\n"
                "| 符号 | 策略 | 落点 | 系列类 | 玩法类 | target_h | target_cpp |\n"
                "| --- | --- | --- | --- | --- | --- | --- |\n"
                "| PlayStep | 调整 | ③ | BoxPlay | GamePlayStep | src/game_com_play.h | src/game_com_play.cpp |\n",
                encoding="utf-8")
            with mock.patch.object(MODULE, "required_self_stepkeys", return_value=[]):
                rows = MODULE.step_weld_layers(server, {"play": "PlayStep"})
            self.assertEqual(rows[0]["target_h"], "src/game_com_play.h")
            self.assertEqual(rows[0]["target_cpp"], "src/game_com_play.cpp")
            rendered = MODULE.render_step_strategy(rows)
            self.assertIn("src/game_com_play.h", rendered)

    def test_each_family_declares_framework_steps(self):
        for family in FAMILIES:
            sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "scripts" / "common"))
            from bootstrap import workspace_root
            path = workspace_root() / "packs" / family / "stage-yaml" / STEP_SKILL.name / "step.yaml"
            self.assertTrue(path.is_file(), path)
            data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
            steps = data.get("framework_steps") or {}
            self.assertTrue(steps, "%s step.yaml 缺 framework_steps" % family)
            for typ, key in steps.items():
                self.assertTrue(str(typ).strip(), "%s framework_steps 空 type" % family)
                self.assertTrue(str(key).endswith("Step"),
                                "%s framework_steps[%s] 非 StepKey：%s" % (family, typ, key))

    def test_mahjong_family_steps_cover_legacy_fallback(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "scripts" / "common"))
        from bootstrap import workspace_root
        path = workspace_root() / "packs" / "game-mahjong" / "stage-yaml" / STEP_SKILL.name / "step.yaml"
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        keys = set((data.get("framework_steps") or {}).values())
        self.assertTrue((set(MODULE._FRAMEWORK_STEP_ROSTER) - {"HuChooseStep"}).issubset(keys),
                        "mahjong framework_steps 未覆盖通用回退名单")

    def test_waived_step_leaves_the_roster(self):
        with mock.patch.object(MODULE, "_framework_steps_from_yaml", return_value={}), \
             mock.patch.object(MODULE, "required_self_stepkeys", return_value=[]), \
             mock.patch.object(MODULE, "required_conditional_stepkeys", return_value=["WaitStep"]), \
             mock.patch.object(MODULE, "hld_flow_step_tokens", return_value=["wait", "play"]), \
             mock.patch.object(MODULE, "_unit_yaml", return_value={"step_waivers": {"wait": {"reason": "基线"}}}):
            keys = MODULE.step_roster_keys(None)
        self.assertNotIn("wait", keys)
        self.assertIn("play", keys)

    def test_chain_token_uses_framework_class_name(self):
        with mock.patch.object(MODULE, "_framework_steps_from_yaml",
                               return_value={"zhuangselftake": "ZhuangSelfTakeStep", "huchoose": "HuChooseStep"}), \
             mock.patch.object(MODULE, "required_self_stepkeys", return_value=[]), \
             mock.patch.object(MODULE, "required_conditional_stepkeys", return_value=[]), \
             mock.patch.object(MODULE, "hld_flow_step_tokens", return_value=["zhuang_self"]):
            keys = MODULE.step_roster_keys(None)
        self.assertEqual(keys.get("zhuangselftake"), "ZhuangSelfTakeStep")
        self.assertNotIn("huchoose", keys)

    def test_family_steps_name_chain_steps_only(self):
        with mock.patch.object(MODULE, "_framework_steps_from_yaml",
                               return_value={"x": "XStep", "y": "YStep"}), \
             mock.patch.object(MODULE, "required_self_stepkeys", return_value=[]), \
             mock.patch.object(MODULE, "required_conditional_stepkeys", return_value=[]), \
             mock.patch.object(MODULE, "hld_flow_step_tokens", return_value=["x"]):
            keys = MODULE.step_roster_keys(None)
        self.assertEqual(keys.get("x"), "XStep")
        self.assertNotIn("y", keys)

    def test_hld_flow_stages_not_silently_dropped(self):
        import tempfile
        flow = (
            "| 原子项 ID | 功能点 ID | 序 | Step | 前一步 | 后一步 | 复用/差异 |\n"
            "| --- | --- | --- | --- | --- | --- | --- |\n"
            "| — | — | 1 | start | — | chip | 复用 |\n"
            "| — | — | 2 | chip | start | banker_level | 复用 |\n"
            "| — | — | 3 | banker_level | chip | take_first | 复用 |\n"
            "| — | — | 4 | take_first | banker_level | — | 复用 |\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            module = Path(tmp) / "42324"
            arch = module / "contract"
            arch.mkdir(parents=True)
            (arch / "hld_flow.md").write_text(flow, encoding="utf-8")
            with mock.patch.object(MODULE, "_framework_steps_from_yaml",
                                   return_value={"start": "StartStep", "chip": "ChipStep",
                                                 "takefirst": "TakeFirstStep"}), \
                 mock.patch.object(MODULE, "_unit_yaml",
                                   return_value={"step_waivers": {"banker_level": {"owner": "UNIT-S-CHIP", "reason": "并入"}}}), \
                 mock.patch.object(MODULE, "required_conditional_stepkeys", return_value=[]), \
                 mock.patch.object(MODULE, "required_self_stepkeys", return_value=[]):
                keys = MODULE.step_roster_keys(module)
                coverage = {token: how for token, how, _ in MODULE.roster_stage_coverage(module)}
            self.assertNotIn("bankerlevel", keys)
            self.assertEqual(coverage["banker_level"], "waiver")
            self.assertEqual(coverage["chip"], "framework")

    def test_waiver_beats_framework_class(self):
        with mock.patch.object(MODULE, "_framework_steps_from_yaml",
                               return_value={"action": "ActionStep", "play": "PlayStep"}), \
             mock.patch.object(MODULE, "required_self_stepkeys", return_value=[]), \
             mock.patch.object(MODULE, "required_conditional_stepkeys", return_value=[]), \
             mock.patch.object(MODULE, "hld_flow_step_tokens", return_value=["action", "play"]), \
             mock.patch.object(MODULE, "_unit_yaml",
                               return_value={"step_waivers": {"action": {"reason": "基线承接"}}}):
            keys = MODULE.step_roster_keys(None)
            coverage = {token: how for token, how, _ in MODULE.roster_stage_coverage(None)}
        self.assertNotIn("action", keys)
        self.assertEqual(keys.get("play"), "PlayStep")
        self.assertEqual(coverage["action"], "waiver")
        self.assertEqual(coverage["play"], "framework")

    def test_uncovered_stage_is_derived_into_roster(self):
        import tempfile
        flow = (
            "| 原子项 ID | 功能点 ID | 序 | Step | 前一步 | 后一步 | 复用/差异 |\n"
            "| --- | --- | --- | --- | --- | --- | --- |\n"
            "| — | — | 1 | start | — | extra_stage | 新增 |\n"
            "| — | — | 2 | extra_stage | start | — | 新增 |\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            module = Path(tmp) / "42324"
            arch = module / "contract"
            arch.mkdir(parents=True)
            (arch / "hld_flow.md").write_text(flow, encoding="utf-8")
            with mock.patch.object(MODULE, "_framework_steps_from_yaml",
                                   return_value={"start": "StartStep"}), \
                 mock.patch.object(MODULE, "_unit_yaml", return_value={}), \
                 mock.patch.object(MODULE, "required_conditional_stepkeys", return_value=[]), \
                 mock.patch.object(MODULE, "required_self_stepkeys", return_value=[]):
                keys = MODULE.step_roster_keys(module)
                coverage = {token: how for token, how, _ in MODULE.roster_stage_coverage(module)}
            self.assertIn("extrastage", keys)
            self.assertEqual(keys["extrastage"], "ExtraStageStep")
            self.assertEqual(coverage["extra_stage"], "derived")

    def test_flow_explicit_hub_is_conditional(self):
        with mock.patch.object(MODULE, "load_hld_flow", return_value=(
                "| Step | 前一步 | 后一步 |\n| --- | --- | --- |\n"
                "| hu_choose | — | — |\n")):
            self.assertIn("HuChooseStep", MODULE.required_conditional_stepkeys(None))

    def test_roster_generator_and_consumer_agree_on_derived_types(self):
        import subprocess
        import sys
        import tempfile
        flow = ("| Step | 前一步 | 后一步 |\n| --- | --- | --- |\n"
                "| start | — | banker_level |\n"
                "| banker_level | start | follow_banker_chip |\n"
                "| follow_banker_chip | banker_level | — |\n")
        with tempfile.TemporaryDirectory() as tmp:
            module = Path(tmp) / "module"
            arch = module / "contract"
            runtime = module / "blueprint/runtime"
            arch.mkdir(parents=True)
            runtime.mkdir(parents=True)
            (arch / "hld_flow.md").write_text(flow, encoding="utf-8")
            with mock.patch.object(MODULE, "_framework_steps_from_yaml", return_value={"start": "StartStep"}), \
                 mock.patch.object(MODULE, "_unit_yaml", return_value={}):
                roster = MODULE.step_roster_keys(module)
                coverage = MODULE.roster_stage_coverage(module)
            (runtime / "step_roster.md").write_text(MODULE.render_step_roster(roster, coverage), encoding="utf-8")
            result = subprocess.run([sys.executable, str(STEP_SKILL / "scripts/tool-dd-list-steps.py"),
                                     "--module-dir", str(module)], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("bankerlevel", result.stdout)
            self.assertIn("followbankerchip", result.stdout)



class WeldStrategyGapTest(unittest.TestCase):
    def _module(self, mark: str, strategy: str) -> tuple[Path, Path]:
        import tempfile
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        module = Path(tmp.name)
        arch = module / "contract"
        server = module / "blueprint" / "server"
        arch.mkdir(parents=True)
        server.mkdir(parents=True)
        (arch / "hld_flow.md").write_text(
            "# 流程\n\n## 焊环步骤链\n\n"
            "| 原卡 ID | 序 | Step | state_key | 前一步 | 后一步 | 复用/差异 |\n"
            "| --- | --- | --- | --- | --- | --- | --- |\n"
            "| `R-DRAW-01` | 21 | `next_take` | `kGameStateNextTake` | `action` | `action` | `%s` |\n" % mark,
            encoding="utf-8")
        path = server / "dd_step_nexttake.md"
        path.write_text(
            "# Step\n\n## 1. 清单\n\n"
            "| 符号 | 策略 | 落点 |\n"
            "| --- | --- | --- |\n"
            "| NextTakeStep | %s | ② |\n" % strategy,
            encoding="utf-8")
        return module, path

    def test_reuse_on_weld_allows_detail_adjust(self):
        module, path = self._module("复用", "调整")
        self.assertEqual(MODULE.step_hld_strategy_gaps(path, module), [])

    def test_adjust_on_weld_rejects_detail_reuse(self):
        module, path = self._module("调整", "复用")
        gaps = MODULE.step_hld_strategy_gaps(path, module)
        self.assertEqual(len(gaps), 1)
        self.assertIn("复用", gaps[0]["symbols"])

    def test_reuse_on_weld_rejects_detail_new(self):
        module, path = self._module("复用", "新增")
        gaps = MODULE.step_hld_strategy_gaps(path, module)
        self.assertEqual(len(gaps), 1)
        self.assertIn("新增", gaps[0]["symbols"])

    def test_slash_cell_is_rejected(self):
        module, path = self._module("复用", "复用/调整")
        gaps = MODULE.step_hld_strategy_gaps(path, module)
        self.assertEqual(len(gaps), 1)
        self.assertIn("复用/调整", gaps[0]["symbols"])


if __name__ == "__main__":
    unittest.main()
