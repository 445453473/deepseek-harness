#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""tool-dd-check-contracts 的合成模块回归：不依赖任何真实玩法。"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("tool-dd-check-contracts.py")
SPEC = importlib.util.spec_from_file_location("dd_contracts", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


class ContractFixture(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        (self.root / "contract" / "runtime").mkdir(parents=True)
        (self.root / "contract" / "protocol").mkdir(parents=True)
        (self.root / "blueprint" / "server").mkdir(parents=True)
        self.write(
            "contract/hld_config.md",
            "| 原子项 ID | JSON 字段名 | 类型 |\n| --- | --- | --- |\n"
            "| `AT-ST-001-001` | `mode` | enum |\n"
            "| `AT-ST-001-002` | `round_count` | enum |\n",
        )
        self.write(
            "contract/hld_flow.md",
            "| 原子项 ID | Step |\n| --- | --- |\n| `AT-ST-003-005` | `zhuang` |\n",
        )
        self.write(
            "contract/hld_fan.md",
            "| 原子项 ID | 番型名称 | 枚举字段 |\n| --- | --- | --- |\n"
            "| `AT-ST-007-001` | 甲 | `kGftidA` |\n",
        )
        self.write(
            "contract/hld_proto.md",
            "## 协议冻结\n| 消息 | XYID | 方向 | 层 | 角色 | 字段 |\n"
            "| --- | --- | --- | --- | --- | --- |\n"
            "| MsgGameConfig | 1001 | S→C | ② | state | mode, round_count |\n",
        )
        self.write(
            "contract/protocol/x_protocol.proto",
            "message MsgGameConfig {\n  int32 mode = 1;\n  int32 round_count = 2;\n}\n",
        )
        self.write(
            "blueprint/server/dd_define.md",
            "| 符号 |\n| --- |\n| `ModeType`：`kModeA = 0`、`kModeB = 1` |\n",
        )
        self.write(
            "blueprint/server/dd_config.md",
            "| 原子项 ID | JSON key | 策略 | SetXxx | 缺省 | 档位含义 |\n| --- | --- | --- | --- | --- | --- |\n"
            "| `AT-ST-001-001` | `mode` | 新增 | `SetMode` + `SetFanMult(kGftidA, 1)` | `0=甲` | `0=甲(kModeA) / 1=乙(kModeB)` |\n"
            "| `AT-ST-001-002` | `round_count` | 新增 | `SetRoundCount` | `8` | `8 / 16` |\n",
        )
        self.write(
            "blueprint/server/dd_logic.md",
            "## 1. 清单\n\n## 2. 函数蓝图\n\n### `LoadBoxJsonConfig`\n"
            '1. `contains("mode")` → `SetMode(true)`、`SetFanMult(kGftidA, 1)`。\n'
            '2. `contains("round_count")` → `SetRoundCount(8)`。\n',
        )

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def write(self, rel: str, text: str) -> None:
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def findings(self) -> set[str]:
        ir = MODULE.build_ir(self.root, MODULE.DEFAULT_SCHEMA)
        return {f["code"] for f in MODULE.check(ir)}

    def test_clean_module_passes(self) -> None:
        self.assertEqual(self.findings(), set())

    def test_config_message_comes_from_hld_without_old_registry(self) -> None:
        ir = MODULE.build_ir(self.root, MODULE.DEFAULT_SCHEMA)
        self.assertEqual(ir["config_messages"], ["MsgGameConfig"])
        self.assertIn("contract/hld_proto.md", ir["inputs"])

    def test_config_key_source_is_preserved_from_hld(self) -> None:
        self.write("contract/hld_config.md",
                   "| 原卡 ID | JSON 字段名 | 类型 | 作用域 | key 来源 |\n"
                   "| --- | --- | --- | --- | --- |\n"
                   "| R-X-01 | mode | enum | both | fixed |\n")
        rows = MODULE.parse_config_spec(self.root)
        self.assertEqual(rows[0]["key_source"], "fixed")

    def test_unknown_config_key(self) -> None:
        self.write(
            "contract/hld_config.md",
            "| 原子项 ID | JSON 字段名 |\n| --- | --- |\n| `AT-ST-001-001` | `mode` |\n",
        )
        self.assertIn("config.key_subset", self.findings())

    def test_fan_without_mult(self) -> None:
        self.write(
            "blueprint/server/dd_config.md",
            "| 原子项 ID | JSON key | 策略 | SetXxx | 缺省 | 档位含义 |\n| --- | --- | --- | --- | --- | --- |\n"
            "| `AT-ST-001-001` | `mode` | 新增 | `SetMode` | `0=甲` | `0=甲(kModeA) / 1=乙(kModeB)` |\n",
        )
        self.assertIn("fan.coverage", self.findings())

    def test_step_atom_cannot_own_logic_step(self) -> None:
        self.write(
            "blueprint/server/dd_logic.md",
            "| 原子项 ID | 符号 | 策略 |\n| --- | --- | --- |\n"
            "| `AT-ST-003-005` | `OnGameStart` | 新增 |\n",
        )
        self.assertIn("owner.unique", self.findings())

    def test_enum_binding_required(self) -> None:
        self.write(
            "blueprint/server/dd_config.md",
            "| 原子项 ID | JSON key | 策略 | SetXxx | 缺省 | 档位含义 |\n| --- | --- | --- | --- | --- | --- |\n"
            "| `AT-ST-001-001` | `mode` | 新增 | `SetMode` + `SetFanMult(kGftidA, 1)` | `0=甲` | `0=甲 / 1=乙` |\n"
            "| `AT-ST-001-002` | `round_count` | 新增 | `SetRoundCount` | `8` | `8 / 16` |\n",
        )
        self.assertIn("enum.binding", self.findings())

    def test_enum_name_without_type_suffix_binds_its_own_values(self) -> None:
        self.write(
            "contract/hld_config.md",
            "| 原子项 ID | JSON 字段名 | 类型 |\n| --- | --- | --- |\n"
            "| `AT-ST-001-001` | `yang_zhu` | enum |\n",
        )
        self.write(
            "blueprint/server/dd_define.md",
            "| 符号 |\n| --- |\n"
            "| `enum LiuShuiType：kLTNone=0、kLTGuaFeng=1` |\n"
            "| `enum LiuShuiType：kLTDianJi=13` |\n"
            "| `enum WanFaMoShi：kWanFaMoShiFeiXiaoJi=0` |\n"
            "| `enum WanFaMoShi：kWanFaMoShiYingMaJiang=3` |\n"
            "| `enum YangZhu：kYangZhuBuYang=0、kYangZhuYang1=2` |\n",
        )
        self.write(
            "blueprint/server/dd_config.md",
            "| 原子项 ID | JSON key | 策略 | SetXxx | 缺省 | 档位含义 | 档位枚举来源 |\n"
            "| --- | --- | --- | --- | --- | --- | --- |\n"
            "| `AT-ST-001-001` | `yang_zhu` | 新增 | `SetYangZhu` | `0` | "
            "`kYangZhuBuYang（0，不养） / kYangZhuYang1（2，养1）` | "
            "`enum YangZhu`：`0=kYangZhuBuYang`、`2=kYangZhuYang1` |\n",
        )
        ir = MODULE.build_ir(self.root, MODULE.DEFAULT_SCHEMA)
        self.assertEqual(
            ir["enums"]["LiuShuiType"],
            {"kLTNone": 0, "kLTGuaFeng": 1, "kLTDianJi": 13},
        )
        self.assertEqual(ir["enums"]["YangZhu"]["kYangZhuBuYang"], 0)
        self.assertEqual(
            ir["enums"]["WanFaMoShi"],
            {"kWanFaMoShiFeiXiaoJi": 0, "kWanFaMoShiYingMaJiang": 3},
        )
        config_bad, define_bad = MODULE.enum_binding_gaps(ir)
        self.assertEqual(config_bad, [])
        self.assertEqual(define_bad, [])

    def test_shared_number_on_another_enum_does_not_bind(self) -> None:
        self.write(
            "contract/hld_config.md",
            "| 原子项 ID | JSON 字段名 | 类型 |\n| --- | --- | --- |\n"
            "| `AT-ST-001-001` | `yang_zhu` | enum |\n",
        )
        self.write(
            "blueprint/server/dd_define.md",
            "| 符号 |\n| --- |\n| `enum LiuShuiType：kLTNone=0、kLTGuaFeng=1、kLTBeiGuaFeng=2、kLTXiaYu=3` |\n",
        )
        self.write(
            "blueprint/server/dd_config.md",
            "| 原子项 ID | JSON key | 策略 | SetXxx | 缺省 | 档位含义 |\n| --- | --- | --- | --- | --- | --- |\n"
            "| `AT-ST-001-001` | `yang_zhu` | 新增 | `SetYangZhu` | `0=kYangZhuBuYang` | "
            "`0=kYangZhuBuYang / 1=kYangZhuZiYouYang` |\n",
        )
        ir = MODULE.build_ir(self.root, MODULE.DEFAULT_SCHEMA)
        config_bad, define_bad = MODULE.enum_binding_gaps(ir)
        self.assertEqual(config_bad, [])
        self.assertTrue(any("kYangZhuBuYang=0 未写入 dd_define" in item for item in define_bad))

    def test_swapped_member_value_is_define_gap(self) -> None:
        self.write(
            "contract/hld_config.md",
            "| 原子项 ID | JSON 字段名 | 类型 |\n| --- | --- | --- |\n"
            "| `AT-ST-001-001` | `yang_zhu` | enum |\n",
        )
        self.write(
            "blueprint/server/dd_define.md",
            "| 符号 |\n| --- |\n| `enum YangZhu：kYangZhuBuYang=0、kYangZhuYang1=2` |\n"
            "| `enum LiuShuiType：kLTNone=0、kYangZhuYang1=2` |\n",
        )
        self.write(
            "blueprint/server/dd_config.md",
            "| 原子项 ID | JSON key | 策略 | SetXxx | 缺省 | 档位含义 |\n| --- | --- | --- | --- | --- | --- |\n"
            "| `AT-ST-001-001` | `yang_zhu` | 新增 | `SetYangZhu` | `0=kYangZhuYang1` | "
            "`enum YangZhu`：`0=kYangZhuYang1` |\n",
        )
        ir = MODULE.build_ir(self.root, MODULE.DEFAULT_SCHEMA)
        hits = [item for item in MODULE.check(ir) if item["code"] == "enum.define_binding"]
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["file"], "dd_define.md")
        self.assertIn("kYangZhuYang1 在 YangZhu 中是 2，本行写成 0", hits[0]["sample"][0])
        self.assertNotIn("enum.binding", {item["code"] for item in MODULE.check(ir)})

    def test_loadbox_requires_same_setter(self) -> None:
        self.write(
            "blueprint/server/dd_logic.md",
            "## 1. 清单\n\n## 2. 函数蓝图\n\n### `LoadBoxJsonConfig`\n"
            '1. `contains("mode")` → `SetMode(true)`。\n',
        )
        self.assertIn("loadbox.setter", self.findings())
        self.write(
            "blueprint/server/dd_logic.md",
            "## 1. 清单\n\n## 2. 函数蓝图\n\n### `LoadBoxJsonConfig`\n"
            '1. `contains("mode")` → `SetMode(true)`、`SetFanMult(kGftidA, 1)`。\n',
        )
        self.assertNotIn("loadbox.setter", self.findings())

    def test_loadbox_key_coverage(self) -> None:
        self.write(
            "blueprint/server/dd_logic.md",
            "## 1. 清单\n\n## 2. 函数蓝图\n\n### `LoadBoxJsonConfig`\n"
            '1. `contains("mode")` → `SetMode(true)`、`SetFanMult(kGftidA, 1)`。\n',
        )
        self.assertIn("loadbox.key_coverage", self.findings())

    def test_algorithm_heading_placeholder(self) -> None:
        self.write(
            "blueprint/server/dd_algorithm.md",
            "## 1. 清单\n\n## 2. 函数蓝图\n\n### `InitFanType`\n1. 占位。\n",
        )
        self.assertIn("algorithm.heading", self.findings())

    def test_loadbox_placeholder(self) -> None:
        self.write(
            "blueprint/server/dd_logic.md",
            "## 1. 清单\n\n## 2. 函数蓝图\n\n### `LoadBoxJsonConfig`\n"
            '1. `contains("<key>")`。\n',
        )
        self.assertIn("loadbox.placeholder", self.findings())

    def test_logic_cannot_weld(self) -> None:
        self.write(
            "blueprint/server/dd_logic.md",
            "## 1. 清单\n\n## 2. 函数蓝图\n\n### `OnGameStart`\n"
            "1. `CreateStep<X>(gi)`。\n",
        )
        self.assertIn("logic.weld", self.findings())

    def test_ident_star_placeholder(self) -> None:
        self.write(
            "blueprint/server/dd_config.md",
            "| 原子项 ID | JSON key | 策略 | SetXxx | 缺省 | 档位含义 |\n| --- | --- | --- | --- | --- | --- |\n"
            "| `AT-ST-001-001` | `mode` | 新增 | `SetFanMult(kGftid*, 1)` | `0=甲` | `0=甲(kModeA) / 1=乙(kModeB)` |\n",
        )
        self.assertIn("ident.star", self.findings())

    def test_step_cannot_weld(self) -> None:
        self.write(
            "blueprint/server/dd_step_play.md",
            "## 1. 清单\n\n## 2. 函数蓝图\n\n### `PlayStep`\n"
            "1. `CreateStep<GamePlay>(gi)`。\n",
        )
        self.assertIn("step.weld", self.findings())

    def test_data_rec_bag(self) -> None:
        self.write(
            "contract/hld_proto.md",
            "| 消息 | XYID | 方向 | 层 | 角色 | 字段 |\n| --- | --- | --- | --- | --- | --- |\n"
            "| MsgGameConfig | 1 | S→C | ② | state | mode,round_count |\n| MsgModeRec | 2 | S→C | ② | state | value |\n",
        )
        self.assertIn("data.rec_bag", self.findings())

    def test_init_must_copy_strategy(self) -> None:
        self.write(
            "blueprint/runtime/step_strategy.md",
            "| StepKey | 策略 | 落点 | 焊装类 | 派生依据 |\n| --- | --- | --- | --- | --- |\n"
            "| `StartStep` | 调整 | ② 系列 | `CommonGameStart` | `StartStep::Execute` |\n",
        )
        self.write(
            "blueprint/server/dd_init.md",
            "## 1. 清单\n\n"
            "| StepKey | 策略 | 落点 | 系列类 | 玩法类 |\n| --- | --- | --- | --- | --- |\n"
            "| `StartStep` | 复用 | ① 框架 | — | — |\n",
        )
        self.assertIn("init.strategy_copy", self.findings())

    def test_init_strategy_basis_required(self) -> None:
        self.write(
            "blueprint/runtime/step_strategy.md",
            "| StepKey | 策略 | 落点 | 焊装类 | 派生依据 |\n| --- | --- | --- | --- | --- |\n"
            "| `StartStep` | 调整 | ② 系列 | `CommonGameStart` | — |\n",
        )
        self.write(
            "blueprint/server/dd_init.md",
            "## 1. 清单\n\n"
            "| StepKey | 策略 | 落点 | 系列类 | 玩法类 |\n| --- | --- | --- | --- | --- |\n"
            "| `StartStep` | 调整 | ② 系列 | `CommonGameStart` | — |\n",
        )
        self.assertIn("init.strategy_basis", self.findings())

    def test_init_roster_coverage(self) -> None:
        self.write(
            "blueprint/runtime/step_strategy.md",
            "| StepKey | 策略 | 落点 | 焊装类 | 派生依据 |\n| --- | --- | --- | --- | --- |\n"
            "| `StartStep` | 调整 | ② 系列 | `CommonGameStart` | `StartStep::Execute` |\n",
        )
        self.write(
            "blueprint/server/dd_init.md",
            "## 1. 清单\n\n| StepKey | 策略 | 落点 | 系列类 | 玩法类 |\n| --- | --- | --- | --- | --- |\n",
        )
        self.assertIn("init.roster_coverage", self.findings())

    def test_context_rec_send(self) -> None:
        self.write(
            "contract/hld_proto.md",
            "| 消息 | XYID | 方向 | 层 | 角色 | 字段 |\n| --- | --- | --- | --- | --- | --- |\n"
            "| MsgGameConfig | 1 | S→C | ② | state | mode,round_count |\n| MsgModeRec | 2 | S→C | ② | state | value |\n",
        )
        self.write(
            "blueprint/server/dd_context.md",
            "## 1. 清单\n\n## 2. 函数蓝图\n\n### `SendGameConfig`\n1. 组包。\n",
        )
        self.assertIn("context.rec_send", self.findings())

    def test_rec_without_algorithm_call_does_not_require_recommend(self) -> None:
        self.write(
            "contract/hld_proto.md",
            "| 消息 | XYID | 方向 | 层 | 角色 | 字段 |\n| --- | --- | --- | --- | --- | --- |\n"
            "| MsgGameConfig | 1 | S→C | ② | state | mode,round_count |\n| MsgModeRec | 2 | S→C | ② | state | value |\n",
        )
        self.write(
            "blueprint/server/dd_algorithm.md",
            "## 1. 清单\n\n## 2. 函数蓝图\n\n### `CommonGameAlgorithm` / `TestFan`\n1. 占位。\n",
        )
        self.assertNotIn("algorithm.recommend_coverage", self.findings())

    def test_explicit_recommend_call_requires_algorithm_declaration(self) -> None:
        self.write(
            "blueprint/server/dd_algorithm.md",
            "## 1. 清单\n\n## 2. 函数蓝图\n\n### `TestFan`\n1. 判番。\n",
        )
        self.write(
            "blueprint/server/dd_step_mode.md",
            "## 1. 清单\n\n## 2. 函数蓝图\n\n### `Execute`\n"
            "1. 调 `GetAlgorithm()->RecommendMode(candidates)`。\n",
        )
        self.assertIn("algorithm.recommend_coverage", self.findings())

    def test_recommend_field_alone_does_not_determine_ownership(self) -> None:
        self.write(
            "contract/hld_proto.md",
            "| 消息 | XYID | 方向 | 层 | 角色 | 字段 |\n| --- | --- | --- | --- | --- | --- |\n"
            "| MsgModeRec | 2 | S→C | ② | state | candidates,recommend |\n",
        )
        self.write("blueprint/server/dd_algorithm.md", "## 2. 函数蓝图\n\n### `TestFan`\n1. 判番。\n")
        self.assertNotIn("algorithm.recommend_coverage", self.findings())

    def test_explicit_recommend_call_with_declaration_passes(self) -> None:
        self.write(
            "blueprint/server/dd_algorithm.md",
            "## 1. 清单\n\n## 2. 函数蓝图\n\n"
            "### `int RecommendMode(int candidates)`\n1. 返回候选。\n",
        )
        self.write(
            "blueprint/server/dd_step_mode.md",
            "## 1. 清单\n\n## 2. 函数蓝图\n\n### `Execute`\n"
            "1. 调 `GetAlgorithm()->RecommendMode(candidates)`。\n",
        )
        self.assertNotIn("algorithm.recommend_coverage", self.findings())

    def test_explicit_recommend_call_checks_parameter_count(self) -> None:
        self.write("blueprint/server/dd_algorithm.md", "## 2. 函数蓝图\n\n### `int RecommendMode(int a, int b)`\n1. 返回候选。\n")
        self.write("blueprint/server/dd_step_mode.md", "## 2. 函数蓝图\n\n### `Execute`\n1. `GetAlgorithm()->RecommendMode(a)`。\n")
        self.assertIn("signature.recommend", self.findings())

    def test_prohibited_call_is_not_a_requirement(self) -> None:
        self.write("blueprint/server/dd_algorithm.md", "## 2. 函数蓝图\n\n### `TestFan`\n1. 判番。\n")
        self.write("blueprint/server/dd_step_mode.md", "## 2. 函数蓝图\n\n### `Execute`\n1. 禁止调用 `GetAlgorithm()->RecommendMode(x)`。\n")
        self.assertNotIn("algorithm.recommend_coverage", self.findings())

    def test_fantype_cannot_read_config_key(self) -> None:
        self.write(
            "blueprint/server/dd_fantype.md",
            "## 1. 清单\n\n## 2. 函数蓝图\n\n### `IsFanTypeA`\n1. 读 `mode`。\n",
        )
        self.assertIn("fantype.config_key_read", self.findings())

    def test_fantype_merged_heading(self) -> None:
        self.write(
            "blueprint/server/dd_fantype.md",
            "## 1. 清单\n\n## 2. 函数蓝图\n\n"
            "### `kGftidA` / `IsFanTypeB`\n1. 占位。\n",
        )
        self.assertIn("fantype.merged_heading", self.findings())

    def test_context_send_channel(self) -> None:
        self.write(
            "blueprint/server/dd_context.md",
            "## 1. 清单\n\n## 2. 函数蓝图\n\n### `SendMode`\n"
            "1. `SendScene(msg.ID, msg, seat)`。\n",
        )
        self.assertIn("context.send_channel", self.findings())

    def test_fan_init_coverage(self) -> None:
        self.write(
            "blueprint/server/dd_init.md",
            "## 1. 清单\n\n## 2. 函数蓝图\n\n### `InitFanType`\n1. `AddFanType(kGftidOther)`。\n",
        )
        self.assertIn("fan.init_coverage", self.findings())

    def test_fan_fantype_coverage(self) -> None:
        self.write(
            "blueprint/server/dd_fantype.md",
            "## 1. 清单\n\n## 2. 函数蓝图\n\n### `IsFanTypeOther`\n1. 返回 false。\n",
        )
        self.assertIn("fan.fantype_coverage", self.findings())

    def test_ir_hash_is_stable(self) -> None:
        first = MODULE.build_ir(self.root, MODULE.DEFAULT_SCHEMA)
        second = MODULE.build_ir(self.root, MODULE.DEFAULT_SCHEMA)
        self.assertEqual(MODULE.ir_hash(first), MODULE.ir_hash(second))

    def test_ir_hash_changes_with_value(self) -> None:
        ir = MODULE.build_ir(self.root, MODULE.DEFAULT_SCHEMA)
        before = MODULE.ir_hash(ir)
        ir["config"][0]["default"] = "changed"
        self.assertNotEqual(before, MODULE.ir_hash(ir))

    def test_normalize_sorts_sets(self) -> None:
        self.assertEqual(
            MODULE.normalize_ir({"x": {"b", "a"}, "root": "/tmp", "inputs": {}}),
            {"x": ["a", "b"]},
        )

    def test_compare_detects_drift(self) -> None:
        ir = MODULE.build_ir(self.root, MODULE.DEFAULT_SCHEMA)
        snap = self.root / "blueprint" / "runtime" / "contract_snapshot.json"
        snap.parent.mkdir(parents=True, exist_ok=True)
        snap.write_text(
            json.dumps(
                {
                    "version": 1,
                    "schema_version": MODULE.SCHEMA_VERSION,
                    "inputs": ir["inputs"],
                    "ir_hash": "deadbeef",
                    "ir": {},
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        proc = subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                "--module-dir",
                str(self.root),
                "--compare",
                str(snap),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        self.assertEqual(proc.returncode, 1)
        self.assertIn("determinism.drift", proc.stdout)
        again = subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                "--module-dir",
                str(self.root),
                "--compare",
                str(snap),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        self.assertEqual(again.returncode, 1)
        subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                "--module-dir",
                str(self.root),
                "--snapshot",
                str(snap),
            ],
            check=True,
        )
        settled = subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                "--module-dir",
                str(self.root),
                "--compare",
                str(snap),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        self.assertEqual(settled.returncode, 0)

    def test_excluded_hld_key_is_not_frozen(self) -> None:
        self.write(
            "contract/hld_config.md",
            "| 原子项 ID | JSON 字段名 | 类型 | 处置 |\n| --- | --- | --- | --- |\n"
            "| `AT-ST-001-001` | `mode` | enum | 新增 |\n"
            "| `AT-ST-001-002` | `player_count` | int32 | 排除 |\n",
        )
        self.write(
            "blueprint/server/dd_config.md",
            "| 原子项 ID | JSON key | 策略 | SetXxx | 缺省 | 档位含义 |\n| --- | --- | --- | --- | --- | --- |\n"
            "| `AT-ST-001-001` | `mode` | 新增 | `SetMode` + `SetFanMult(kGftidA, 1)` | `0=甲` | `0=甲(kModeA) / 1=乙(kModeB)` |\n"
            "| `AT-ST-001-002` | `player_count` | 新增 | `SetPlayerCount` | `4` | `4` |\n",
        )
        self.assertIn("config.key_subset", self.findings())

    def test_dd_define_must_copy_hld_define_names(self) -> None:
        self.write(
            "contract/hld_define.md",
            "| 名称 | 符号 | 值 |\n| --- | --- | --- |\n"
            "| 自由养 | `YangZhuType::kYangZhuFree` | `1` |\n",
        )
        self.write(
            "blueprint/server/dd_define.md",
            "| 符号 |\n| --- |\n| `YangZhu::kYangZhuZiYou` |\n",
        )
        self.assertIn("define.hld_copy", self.findings())

    def test_dd_define_copying_frozen_name_passes_copy_gate(self) -> None:
        self.write(
            "contract/hld_define.md",
            "| 名称 | 符号 | 值 |\n| --- | --- | --- |\n"
            "| 自由养 | `YangZhuType::kYangZhuFree` | `1` |\n",
        )
        self.write(
            "blueprint/server/dd_define.md",
            "| 符号 |\n| --- |\n"
            "| `YangZhuType::kYangZhuFree` |\n"
            "| `FlowRecord` |\n",
        )
        self.assertNotIn("define.hld_copy", self.findings())

    def test_duplicate_config_key(self) -> None:
        self.write(
            "blueprint/server/dd_config.md",
            "| 原子项 ID | JSON key | 策略 | SetXxx | 缺省 | 档位含义 |\n| --- | --- | --- | --- | --- | --- |\n"
            "| `AT-ST-001-001` | `mode` | 新增 | `SetMode` + `SetFanMult(kGftidA, 1)` | `0=甲` | `0=甲(kModeA) / 1=乙(kModeB)` |\n"
            "| `AT-ST-001-002` | `mode` | 新增 | `SetMode` | `0=甲` | `0=甲(kModeA) / 1=乙(kModeB)` |\n",
        )
        self.assertIn("determinism.dup_key", self.findings())


if __name__ == "__main__":
    unittest.main()
