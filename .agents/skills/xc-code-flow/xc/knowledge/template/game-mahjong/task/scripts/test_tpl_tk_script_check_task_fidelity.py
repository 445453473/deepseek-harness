# -*- coding: utf-8 -*-
"""闸门：FN 不得只挂契约；③ 枚举须进任务；W2 禁删 shard 标识凑 180。"""
from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path


def _load():
    path = Path(__file__).with_name("tpl-tk-script-check-task-md.py")
    spec = importlib.util.spec_from_file_location("tpl_tk_check_task_md", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


def _write_fn(module_dir: Path, name: str, heading: str) -> None:
    d = module_dir / "design" / "server"
    d.mkdir(parents=True, exist_ok=True)
    (d / name).write_text(
        "# m\n\n### %s\n\nsteps\n" % heading,
        encoding="utf-8",
    )


class FnImplCardTests(unittest.TestCase):
    def test_send_only_on_contract_fails(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            _write_fn(
                root,
                "M-context.md",
                "FN-context-18 `CommonGameContext::SendScoreFlow`",
            )
            items = [
                {
                    "id": "T020",
                    "goal": "P0 落地 Context `src/game_scmj/common_game/common_game_context.h`",
                    "设计锚点": "FN-context-18",
                    "完成标准": "声明 SendXxx/FillMsgXxx（仅签名）",
                }
            ]
            errs = mod.check_fn_impl_not_contract_only(items, root)
            self.assertTrue(errs, errs)
            self.assertTrue(any("SendScoreFlow" in e for e in errs), errs)

    def test_send_on_p0_cpp_passes(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            _write_fn(
                root,
                "M-context.md",
                "FN-context-18 `CommonGameContext::SendScoreFlow`",
            )
            items = [
                {
                    "id": "T020f",
                    "goal": "P0 实现即时流水 `src/x/common_game_context.cpp`",
                    "设计锚点": "FN-context-18",
                    "完成标准": "实现 SendScoreFlow，score_type 非法则不下发",
                }
            ]
            self.assertEqual(mod.check_fn_impl_not_contract_only(items, root), [])

    def test_send_only_p1_review_fails(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            _write_fn(
                root,
                "M-context.md",
                "FN-context-18 `CommonGameContext::SendScoreFlow`",
            )
            items = [
                {
                    "id": "T020e",
                    "goal": "P1 中态边界核对 `src/x/common_game_context.cpp`",
                    "设计锚点": "FN-context-18",
                    "完成标准": "已胡 D 类禁一律 SendGameState；核对 SendScoreFlow 边界",
                }
            ]
            errs = mod.check_fn_impl_not_contract_only(items, root)
            self.assertTrue(any("P0" in e or "SendScoreFlow" in e for e in errs), errs)

    def test_execute_only_signature_fails(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            _write_fn(
                root,
                "M-step-hu-choose.md",
                "FN-hu-choose-04 `CommonGameHuChooseStep::Execute`",
            )
            items = [
                {
                    "id": "T047a",
                    "goal": "P0 契约 `src/x/common_game_com_hu_choose.h`",
                    "设计锚点": "FN-hu-choose-04",
                    "完成标准": "override 声明 Execute 仅签名",
                }
            ]
            errs = mod.check_fn_impl_not_contract_only(items, root)
            self.assertTrue(any("Execute" in e for e in errs), errs)


class DefineEnumTests(unittest.TestCase):
    def test_collect_section_32_new_enums(self):
        mod = _load()
        text = (
            "### §3.2 枚举落点\n\n"
            "| 枚举 | 值 | 落点 | 策略 |\n"
            "| --- | --- | --- | --- |\n"
            "| `FirstZhuangType` | 0/1 | define.h | ① 复用 |\n"
            "| `HuanZhangDirection` | 0/1/2 | define.h | ③ 新增 |\n"
            "| `ScoreFlowType` | 0/1/2/3 | define.h | ③ 新增 |\n"
        )
        names = mod.collect_data_config_new_enums(text)
        self.assertIn("HuanZhangDirection", names)
        self.assertIn("ScoreFlowType", names)
        self.assertNotIn("FirstZhuangType", names)

    def test_missing_enum_fails(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            d = root / "design" / "server"
            d.mkdir(parents=True)
            (d / "M-data-config.md").write_text(
                "### §3.2 枚举落点\n\n"
                "| 枚举 | 值 | 落点 | 策略 |\n"
                "| `FooBarType` | 0 | define.h | ③ 新增 |\n",
                encoding="utf-8",
            )
            items = [
                {
                    "id": "T013",
                    "goal": "P0 枚举 `src/x/common_game_define.h`",
                    "完成标准": "登记段新增 HuanZhangType",
                }
            ]
            errs = mod.check_define_enums_in_task(items, root)
            self.assertTrue(any("FooBarType" in e for e in errs), errs)

    def test_enum_in_acceptance_passes(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            d = root / "design" / "server"
            d.mkdir(parents=True)
            (d / "M-data-config.md").write_text(
                "### §3.2 枚举落点\n\n"
                "| 枚举 | 值 | 落点 | 策略 |\n"
                "| `FooBarType` | 0 | define.h | ③ 新增 |\n",
                encoding="utf-8",
            )
            items = [
                {
                    "id": "T013",
                    "goal": "P0 枚举 `src/x/common_game_define.h`",
                    "完成标准": "登记段新增 FooBarType",
                }
            ]
            self.assertEqual(mod.check_define_enums_in_task(items, root), [])


class ShardFidelityTests(unittest.TestCase):
    def test_dropped_msg_token_fails(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            shard = root / "runtime" / "tasks" / "server" / "shards"
            shard.mkdir(parents=True)
            (shard / "M-context.md").write_text(
                "- [ ] T020e P1 中态 `src/x/common_game_context.cpp`\n"
                "  完成标准: 行中即时分必带 MsgScoreFlow.score_type\n",
                encoding="utf-8",
            )
            items = [
                {
                    "id": "T020e",
                    "goal": "P1 中态 `src/x/common_game_context.cpp`",
                    "完成标准": "已胡 D 类经 Relink 快照",
                }
            ]
            errs = mod.check_shard_acceptance_tokens(items, root)
            self.assertTrue(any("MsgScoreFlow" in e for e in errs), errs)

    def test_token_moved_to_sibling_same_path_passes(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            shard = root / "runtime" / "tasks" / "server" / "shards"
            shard.mkdir(parents=True)
            (shard / "M-context.md").write_text(
                "- [ ] T020e P1 中态 `src/x/common_game_context.cpp`\n"
                "  完成标准: 行中即时分必带 MsgScoreFlow.score_type\n",
                encoding="utf-8",
            )
            items = [
                {
                    "id": "T020e",
                    "goal": "P1 中态 `src/x/common_game_context.cpp`",
                    "完成标准": "已胡 D 类经 Relink 快照",
                },
                {
                    "id": "T020f",
                    "goal": "P0 即时流水 `src/x/common_game_context.cpp`",
                    "完成标准": "实现 SendScoreFlow 下发 MsgScoreFlow",
                },
            ]
            self.assertEqual(mod.check_shard_acceptance_tokens(items, root), [])


class DuoXiangTaskWeldTests(unittest.TestCase):
    def test_multi_play_positive_set_false_fails(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            srv = root / "design" / "server"
            srv.mkdir(parents=True)
            (root / "hld.md").write_text("本玩法一炮多响。\n", encoding="utf-8")
            (root / "spec_index.md").write_text("| HU-001 | 一炮多响 |\n", encoding="utf-8")
            (srv / "M-flow.md").write_text("行牌含一炮多响。\n", encoding="utf-8")
            (srv / "M-step-action.md").write_text(
                "冻结位：仅当单响才 SetDuoXiang(false)；多响基线不调\n",
                encoding="utf-8",
            )
            items = [
                {
                    "id": "T031c",
                    "goal": "P0 Logic `src/x/common_game_logic.cpp`",
                    "完成标准": (
                        "LoadBoxJsonConfig 解析 JSON；"
                        "`SetDuoXiang(false)` 落本卡单响冻结位（血战多响基线不调）"
                    ),
                }
            ]
            errs = mod.check_duo_xiang_hu_weld_from_design(items, root, "")
            self.assertTrue(any("SetDuoXiang(false)" in e for e in errs), errs)
            self.assertFalse(
                any("has no acceptance literal" in e for e in errs), errs
            )

    def test_multi_play_freeze_note_without_positive_cmd_passes(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            srv = root / "design" / "server"
            srv.mkdir(parents=True)
            (root / "hld.md").write_text("本玩法一炮多响。\n", encoding="utf-8")
            (root / "spec_index.md").write_text("| HU-001 | 一炮多响 |\n", encoding="utf-8")
            (srv / "M-flow.md").write_text("行牌含一炮多响。\n", encoding="utf-8")
            (srv / "M-step-action.md").write_text(
                "冻结位 SetDuoXiang(false) 仅当单响才调用。\n",
                encoding="utf-8",
            )
            items = [
                {
                    "id": "T031c",
                    "goal": "P0 Logic `src/x/common_game_logic.cpp`",
                    "完成标准": (
                        "LoadBoxJsonConfig 解析 JSON；"
                        "禁止调用 SetDuoXiang(false)（仅当单响才）"
                    ),
                }
            ]
            self.assertEqual(
                mod.check_duo_xiang_hu_weld_from_design(items, root, ""), []
            )

    def test_single_play_still_requires_literal(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            srv = root / "design" / "server"
            srv.mkdir(parents=True)
            (root / "hld.md").write_text("本玩法一炮单响。\n", encoding="utf-8")
            (root / "spec_index.md").write_text("| HU-001 | 一炮单响 |\n", encoding="utf-8")
            (srv / "M-flow.md").write_text("行牌含一炮单响。\n", encoding="utf-8")
            (srv / "M-data-config.md").write_text(
                "一炮单响须 SetDuoXiang(false)\n", encoding="utf-8"
            )
            items = [
                {
                    "id": "T031c",
                    "goal": "P0 Logic `src/x/common_game_logic.cpp`",
                    "完成标准": "LoadBoxJsonConfig 解析换张档位",
                }
            ]
            errs = mod.check_duo_xiang_hu_weld_from_design(items, root, "")
            self.assertTrue(any("has no acceptance literal" in e for e in errs), errs)


class LoadBoxHldKeyTests(unittest.TestCase):
    def _hld(self) -> str:
        return (
            "### 3.1 字段清单（配置 key 冻结）\n\n"
            "| JSON 字段名 | 类型 | 说明 |\n"
            "| --- | --- | --- |\n"
            "| `round_count` | int | 局数（CFG-031） |\n"
            "| `timely_rain` | bool | 及时雨（CFG-040） |\n"
            "| `huanzhang_mode` | int | 换张（CFG-033） |\n"
            "\n### 3.2 取值宏\n"
        )

    def test_loadbox_card_missing_hld_keys_fails(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            (root / "hld.md").write_text(self._hld(), encoding="utf-8")
            items = [
                {
                    "id": "T031c",
                    "goal": "P0 Logic LoadBoxJsonConfig `src/x/common_game_logic.cpp`",
                    "覆盖": "CFG-033",
                    "完成标准": "LoadBoxJsonConfig 解析换张档位/轮庄等",
                }
            ]
            errs = mod.check_loadbox_hld_json_keys(items, root)
            self.assertTrue(any("round_count" in e for e in errs), errs)
            self.assertTrue(any("timely_rain" in e for e in errs), errs)

    def test_loadbox_union_covers_all_keys_passes(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            (root / "hld.md").write_text(self._hld(), encoding="utf-8")
            items = [
                {
                    "id": "T031c",
                    "goal": "P0 Logic LoadBoxJsonConfig",
                    "覆盖": "CFG-031 CFG-033 CFG-040",
                    "完成标准": (
                        "LoadBoxJsonConfig contains `round_count` "
                        "`timely_rain` `huanzhang_mode`"
                    ),
                }
            ]
            self.assertEqual(mod.check_loadbox_hld_json_keys(items, root), [])

    def test_no_loadbox_card_skips(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            (root / "hld.md").write_text(self._hld(), encoding="utf-8")
            items = [
                {
                    "id": "T012b",
                    "goal": "P0 Config InitConfigByBox 默认值",
                    "覆盖": "CFG-031",
                    "完成标准": "InitConfigByBox 只设默认，不解析 JSON",
                }
            ]
            self.assertEqual(mod.check_loadbox_hld_json_keys(items, root), [])


if __name__ == "__main__":
    unittest.main()
