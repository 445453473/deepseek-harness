# -*- coding: utf-8 -*-
"""状态机闸门：已豁免的步骤不因缺文件失败。"""
from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "tool-dd-check-state-machine.py"
SPEC = importlib.util.spec_from_file_location("tool_dd_check_state_machine", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


def _overrides(root: Path, body: str) -> None:
    runtime = root / "blueprint" / "runtime"
    runtime.mkdir(parents=True)
    (runtime / "unit_overrides.yaml").write_text(body, encoding="utf-8")


class StateMachineWaiverTest(unittest.TestCase):
    def test_default_checks_files_on_disk_and_skips_waived(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            server = root / "blueprint" / "server"
            server.mkdir(parents=True)
            (server / "dd_step_wait.md").write_text("# wait\n", encoding="utf-8")
            (server / "dd_step_play.md").write_text("# play\n", encoding="utf-8")
            _overrides(root, "step_waivers:\n  wait:\n    reason: 基线承接\n")
            code = MODULE.main(["--module-dir", str(root), "--gate"])
            report = (root / "blueprint" / "runtime" / "state_machine_check.md").read_text(encoding="utf-8")
            self.assertEqual(code, 1)
            self.assertIn("豁免 `dd_step_wait.md`", report)
            self.assertIn("dd_step_play.md", report)
            self.assertNotIn("dd_step_action.md", report)

    def test_alias_waiver_covers_compact_type(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _overrides(root, "step_waivers:\n  zhuang_self:\n    reason: 基线承接\n")
            code = MODULE.main(["--module-dir", str(root), "--types", "zhuangselftake", "--gate"])
            report = (root / "blueprint" / "runtime" / "state_machine_check.md").read_text(encoding="utf-8")
            self.assertEqual(code, 0)
            self.assertIn("豁免 `dd_step_zhuangselftake.md`", report)

    def test_unwaived_missing_file_fails_the_gate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "blueprint" / "runtime").mkdir(parents=True)
            code = MODULE.main(["--module-dir", str(root), "--types", "play", "--gate"])
            report = (root / "blueprint" / "runtime" / "state_machine_check.md").read_text(encoding="utf-8")
            self.assertEqual(code, 1)
            self.assertIn("缺文件", report)
            self.assertIn("结果：失败", report)


def _step(section3: str, prelude: str = "") -> str:
    return (
        "# Step\n\n## 1. 清单\n\n"
        "| 原子项 ID | 一句话 | 符号 | 策略 | 落点 |\n| --- | --- | --- | --- | --- |\n"
        + prelude
        + "\n## 3. 状态机\n\n"
        "| 状态 | 事件 | 守卫 | 动作 | 下一状态 | 超时/重连 |\n| --- | --- | --- | --- | --- | --- |\n"
        + section3
        + "\n## 4. 禁令\n\n- 禁止另收 MsgKongC。\n"
    )


class StateMachineRuleTest(unittest.TestCase):
    def test_one_row_without_card_interfaces_passes(self):
        errs = MODULE.check_text(_step("| 定庄 | 无 | 开局完成 | 交环 chip | chip | 无 |"))
        self.assertEqual(errs, [])

    def test_bare_none_without_a_note_fails(self):
        text = "# Step\n\n## 3. 状态机\n\n无\n\n## 4. 禁令\n\n- 不另造行。\n"
        self.assertEqual(MODULE.check_text(text, []), ["「无」后缺一句说明"])

    def test_none_with_a_note_passes_when_this_step_has_no_request(self):
        text = "# Step\n\n## 3. 状态机\n\n无。协议清单没有本步 C→S。\n\n## 4. 禁令\n\n- 不另造行。\n"
        self.assertEqual(MODULE.check_text(text, []), [])

    def test_bare_none_fails_when_this_step_has_a_request(self):
        text = "# Step\n\n## 3. 状态机\n\n无\n\n## 4. 禁令\n\n- 不另造行。\n"
        errs = MODULE.check_text(text, ["MsgPickC"])
        self.assertEqual(errs, ["状态机未覆盖需求接口: MsgPickC"])

    def test_chinese_stage_still_binds_the_cited_card(self):
        proto = """
| 原卡 ID | XYID | 全限定消息名 | 方向 | 来源层 | 主流程阶段 | 说明 |
| --- | --- | --- | --- | --- | --- | --- |
| R-TAIL-01, T-KONG-01 | 1290 | `ynmjong_protocol.MsgPickC` | C→S | ② | 选牌 | 选牌提交 |
| T-PIG-01 | 1287 | `ynmjong_protocol.MsgPigSelectC` | C→S | ② | 选档 | 选档提交 |
| R-TAIL-01 | 1289 | `ynmjong_protocol.MsgTailFlipS` | S→C | ② | 选牌 | 下发 |
"""
        self.assertEqual(MODULE.interfaces_from_proto(proto, ["R-TAIL-01"], "tail"), ["MsgPickC"])
        self.assertEqual(MODULE.interfaces_from_proto(proto, ["T-KONG-01"], "selftake"), ["MsgPickC"])
        self.assertEqual(MODULE.interfaces_from_proto(proto, ["T-PIG-01"], "pigselect"), ["MsgPigSelectC"])
        self.assertEqual(MODULE.interfaces_from_proto(proto, ["R-DRAW-01"], "play"), [])

    def test_sentence_and_ban_do_not_create_an_interface(self):
        text = _step("| 定庄 | 无 | 开局完成 | 交环 chip | chip | 无 |").replace(
            "## 3. 状态机", "一句话里写了 `MsgKongC` 和 `StartWait`。\n\n## 3. 状态机", 1)
        self.assertEqual(MODULE.check_text(text), [])
        self.assertEqual(MODULE.cited_requirement_ids(text), [])

    def test_requirement_id_column_is_the_only_cite(self):
        prelude = "| `R-DRAW-01`、`R-PIAO-01` | 一句话里的 R-OTHER-09 不算 | `CKongStep` | 复用 | ① |\n"
        ids = MODULE.cited_requirement_ids(_step("| 暗杠 | 无 | 成立 | 交环 | self_take | 无 |", prelude))
        self.assertEqual(ids, ["R-DRAW-01", "R-PIAO-01"])

    def test_card_interface_must_appear_in_the_state_machine(self):
        text = _step("| 出牌 | 无 | 沿用父类 | 交环 | play | 无 |")
        errs = MODULE.check_text(text, ["MsgPlayC"])
        self.assertIn("状态机未覆盖需求接口: MsgPlayC", errs)

    def test_proto_interface_is_the_step_stage_not_the_sentence(self):
        proto = """
| 原卡 ID | XYID | 全限定消息名 | 方向 | 来源层 | 主流程阶段 | 说明 |
| --- | --- | --- | --- | --- | --- | --- |
| R-DRAW-01 | 782 | `lml_protocol.MsgPlayC` | C→S | ① | Play | 出牌请求 |
| R-DRAW-01 | 783 | `lml_protocol.MsgPlayS` | S→C | ① | Play | 出牌广播 |
| R-DRAW-01,R-WIN-04 | 792 | `lml_protocol.MsgKongC` | C→S | ① | Mkong/Ckong/Tkong | 杠请求 |
# 下一节
| R-DRAW-01 | 1 | `lml_protocol.MsgTake` | C→S | ① | Play | 不在协议清单 |
"""
        self.assertEqual(MODULE.interfaces_from_proto(proto, ["R-DRAW-01"], "play"), ["MsgPlayC"])
        self.assertEqual(MODULE.interfaces_from_proto(proto, ["R-WIN-04"], "ckong"), ["MsgKongC"])
        self.assertEqual(MODULE.interfaces_from_proto(proto, ["R-OTHER-01"], "play"), [])


if __name__ == "__main__":
    unittest.main()
