# -*- coding: utf-8 -*-
"""契约测试：series == game 时不再要求 game_dir/protocol 下的 play proto。"""
from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("tool-da-validate-proto-artifacts.py")
SPEC = importlib.util.spec_from_file_location("tool_da_validate_proto_artifacts", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


class PlayProtoExpectationTest(unittest.TestCase):
    def test_series_equals_game_skips_play_proto(self):
        self.assertFalse(MODULE._expects_play_proto("hzmj", "hzmj"))

    def test_series_differs_from_game_requires_play_proto(self):
        self.assertTrue(MODULE._expects_play_proto("hzmj", "xzmj"))

    def test_empty_game_skips_play_proto(self):
        self.assertFalse(MODULE._expects_play_proto("hzmj", ""))


class RegistryLayerTest(unittest.TestCase):
    def test_explicit_layer_wins(self):
        self.assertEqual(MODULE._registry_layer({"layer": "③", "xyid": 1290}), "③")

    def test_infer_from_window_bounds(self):
        row = {"xyid": 769}
        self.assertEqual(MODULE._registry_layer(row, 1280, 1536), "①")
        self.assertEqual(MODULE._registry_layer({"xyid": 1400}, 1280, 1536), "②")
        self.assertEqual(MODULE._registry_layer({"xyid": 1600}, 1280, 1536), "③")

    def test_missing_window_returns_empty(self):
        self.assertEqual(MODULE._registry_layer({"xyid": 1400}), "")

    def test_window_bounds_from_runtime(self):
        with tempfile.TemporaryDirectory() as d:
            runtime = Path(d) / "runtime"
            runtime.mkdir(parents=True)
            (runtime / "xyid_window.md").write_text(
                "| 项 | 值 |\n| --- | --- |\n| series_first | 1280 |\n| series_last | 1536 |\n",
                encoding="utf-8",
            )
            self.assertEqual(MODULE._window_bounds(Path(d)), (1280, 1536))


class RelinkSceneStateTest(unittest.TestCase):
    def setUp(self):
        self._saved = MODULE.RENDER
        MODULE.RENDER = {"relink": {"scene": {
            "message": "MsgRelinkScene",
            "embeds": "RelinkSceneBase",
            "state_field": "state",
        }}}

    def tearDown(self):
        MODULE.RENDER = self._saved

    def test_embedded_base_carries_state(self):
        text = (
            "message MsgRelinkScene {\n enum MSGID { ID = 1480; }\n"
            " lml_protocol.RelinkSceneBase base = 1;\n}\n"
        )
        self.assertEqual(MODULE._check_relink_scene_shape(text, "t.proto"), [])

    def test_flattened_scene_still_needs_state(self):
        text = (
            "message MsgRelinkScene {\n enum MSGID { ID = 1480; }\n"
            " int32 end_wait = 1;\n}\n"
        )
        errs = MODULE._check_relink_scene_shape(text, "t.proto")
        self.assertTrue(any(e.startswith("RELINK_SCENE_NO_STATE") for e in errs), errs)


class ConfigBagExcludedKeyTest(unittest.TestCase):
    HLD = (
        "| 原卡 ID | JSON 字段名 | 类型 | 处置 |\n"
        "| --- | --- | --- | --- |\n"
        "| R-1 | game_key | int32 | 新增 |\n"
        "| — | round_count | int32 | 排除 |\n"
    )

    def test_excluded_key_not_required_in_bag(self):
        with tempfile.TemporaryDirectory() as d:
            arch = Path(d)
            proto = arch / "protocol"
            proto.mkdir()
            (arch / "hld_config.md").write_text(self.HLD, encoding="utf-8")
            (proto / "demo_protocol.proto").write_text(
                "message MsgGameConfig {\n enum MSGID { ID = 1281; }\n"
                " int32 game_key = 1;\n}\n",
                encoding="utf-8",
            )
            self.assertEqual(MODULE._check_config_bag_fields(arch), [])

    def test_excluded_both_scope_is_reported(self):
        with tempfile.TemporaryDirectory() as d:
            arch = Path(d)
            proto = arch / "protocol"
            proto.mkdir()
            (arch / "hld_config.md").write_text(
                "| 原卡 ID | JSON 字段名 | 类型 | 作用域 | 处置 |\n"
                "| --- | --- | --- | --- | --- |\n"
                "| R-1 | game_key | int32 | both | 新增 |\n"
                "| K-ROOM-01 | player_count | int32 | both | 排除 |\n",
                encoding="utf-8",
            )
            (proto / "demo_protocol.proto").write_text(
                "message MsgGameConfig {\n enum MSGID { ID = 1281; }\n"
                " int32 game_key = 1;\n}\n",
                encoding="utf-8",
            )
            errs = MODULE._check_config_bag_fields(arch)
            self.assertTrue(any("player_count" in e and "scope=both" in e for e in errs), errs)
            self.assertFalse(any("game_key" in e for e in errs), errs)

    def test_required_key_still_reported(self):
        with tempfile.TemporaryDirectory() as d:
            arch = Path(d)
            proto = arch / "protocol"
            proto.mkdir()
            (arch / "hld_config.md").write_text(self.HLD, encoding="utf-8")
            (proto / "demo_protocol.proto").write_text(
                "message MsgGameConfig {\n enum MSGID { ID = 1281; }\n"
                " int32 other_key = 1;\n}\n",
                encoding="utf-8",
            )
            errs = MODULE._check_config_bag_fields(arch)
            self.assertTrue(any("game_key" in e for e in errs), errs)


if __name__ == "__main__":
    unittest.main()
