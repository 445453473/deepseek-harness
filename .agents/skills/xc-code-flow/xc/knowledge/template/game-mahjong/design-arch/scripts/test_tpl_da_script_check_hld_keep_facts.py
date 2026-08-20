# -*- coding: utf-8 -*-
"""delta「不得丢」表必须落进 hld 对应章节（无玩法字面写死在闸门）。"""
from __future__ import annotations

import importlib.util
import shutil
import tempfile
import unittest
from pathlib import Path


def _load():
    path = Path(__file__).resolve().parent / "tpl-da-script-check-hld-md.py"
    spec = importlib.util.spec_from_file_location("check_hld_md", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


DELTA = """# flow

## 3. 写入 hld 的要点

### 不得丢（闸门）

| SPEC | 落点 | 事实 |
| --- | --- | --- |
| FLOW-006 | §5 | 庄家先打 |
| FLOW-013 | §5.4.3 | 换张、定缺、Relink |
"""

HLD_MISS = """# hld
## 5. 打牌完整流程
定缺完成后进入行牌。
### 5.4.3 重连机制
只写发牌重连。
"""

HLD_OK = """# hld
## 5. 打牌完整流程
定缺完成后庄家先打，闲家再摸。
### 5.4.3 重连机制
Relink 须覆盖换张与定缺进度。
"""


class KeepFactsTests(unittest.TestCase):
    def test_parse_keep_table(self):
        impl = _load()
        rows = impl.parse_delta_keep_facts(DELTA)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0][0], "FLOW-006")
        self.assertEqual(rows[0][2], ["庄家先打"])
        self.assertEqual(rows[1][2], ["换张", "定缺", "Relink"])

    def test_missing_fact_fails(self):
        impl = _load()
        errs = impl.check_delta_keep_facts(HLD_MISS, impl.parse_delta_keep_facts(DELTA))
        self.assertTrue(any("庄家先打" in e for e in errs), errs)
        self.assertTrue(any("FLOW-013" in e for e in errs), errs)

    def test_present_fact_passes(self):
        impl = _load()
        errs = impl.check_delta_keep_facts(HLD_OK, impl.parse_delta_keep_facts(DELTA))
        self.assertEqual(errs, [])

    def test_ignore_compare_table(self):
        impl = _load()
        mixed = (
            "## 1. 对照表\n\n"
            "| 需求编号 | 基线项 | 判定 |\n| --- | --- | --- |\n"
            "| FLOW-001 | 开局准备 / 码牌 | 复用 |\n\n"
            + DELTA
        )
        rows = impl.parse_delta_keep_facts(mixed)
        self.assertEqual([r[0] for r in rows], ["FLOW-006", "FLOW-013"])

    def test_no_table_is_skip(self):
        impl = _load()
        self.assertEqual(impl.parse_delta_keep_facts("# flow\n\n## 3. 写入 hld 的要点\n- 复用：x\n"), [])

    def test_skip_design_module_anchor(self):
        impl = _load()
        rows = impl.parse_delta_keep_facts(
            "### 不得丢（闸门）\n\n"
            "| SPEC | 落点 | 事实 |\n"
            "| --- | --- | --- |\n"
            "| FLOW-006 | §5 | 庄家先打 |\n"
            "| FLOW-006 | M-flow | AddNexts |\n"
        )
        errs = impl.check_delta_keep_facts(HLD_OK, rows)
        self.assertEqual(errs, [])

    def test_check_hld_reads_runtime_delta(self):
        impl = _load()
        tmp = Path(tempfile.mkdtemp())
        try:
            (tmp / "runtime").mkdir()
            (tmp / "runtime" / "delta_flow.md").write_text(DELTA, encoding="utf-8")
            # 最小能过结构闸的残片不够；只断言 keep 检查被接入后会报丢词
            errs = impl.check_hld(HLD_MISS, "hld.md", module_dir=tmp)
            self.assertTrue(any("不得丢" in e or "庄家先打" in e for e in errs), errs)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


# 号段用虚构前缀，禁止把玩法字面写进闸门断言。
_LAYERS = (
    {"layer": "common", "prefix": "kFTSer", "begin": 5001, "end": 5999},
    {"layer": "next", "prefix": "kFTSerGame", "begin": 6000, "end": 6099},
)


def _fan_table(*rows: str) -> str:
    head = (
        "| FAN | 枚举 | 名称 | 倍数 |\n"
        "| --- | --- | --- | --- |\n"
    )
    return head + "\n".join(rows)


class FanFreezeGateTests(unittest.TestCase):
    def test_multitier_with_kft_fails(self):
        impl = _load()
        blob = _fan_table("| FAN-020 | `kFTSerGen=5020` | 档位 | ×2/4/8/16 |")
        errs = impl.check_fan_multitier_rows(blob, "hld.md")
        self.assertTrue(any("DA_FAN_DISPLAY_BYPASS" in e and "FAN-020" in e for e in errs), errs)

    def test_multitier_dash_enum_still_fails(self):
        impl = _load()
        blob = _fan_table("| FAN-020 | — | 档位 | ×2/×4 |")
        errs = impl.check_fan_multitier_rows(blob, "hld.md")
        self.assertTrue(any("FAN-020" in e for e in errs), errs)

    def test_single_mult_row_passes(self):
        impl = _load()
        blob = _fan_table(
            "| FAN-020 | `kFTSerGen1=5020` | 档1 | ×2 |",
            "| FAN-021 | `kFTSerGen2=5021` | 档2 | ×4 |",
        )
        self.assertEqual(impl.check_fan_multitier_rows(blob, "hld.md"), [])

    def test_kft_id_out_of_range_fails(self):
        impl = _load()
        blob = _fan_table("| FAN-001 | `kFTSerPing=7001` | 平 | ×1 |")
        errs = impl.check_fan_id_segments(blob, _LAYERS, "hld.md")
        self.assertTrue(any("DA_FAN_ID_SEGMENT" in e and "7001" in e for e in errs), errs)

    def test_kft_prefix_mismatch_fails(self):
        impl = _load()
        blob = _fan_table("| FAN-001 | `kFTSerGamePing=5001` | 平 | ×1 |")
        errs = impl.check_fan_id_segments(blob, _LAYERS, "hld.md")
        self.assertTrue(any("DA_FAN_ID_SEGMENT" in e and "prefix" in e.lower() for e in errs), errs)

    def test_kft_split_segments_pass(self):
        impl = _load()
        blob = _fan_table(
            "| FAN-001 | `kFTSerPing=5001` | 平 | ×1 |",
            "| FAN-030 | `kFTSerGameEx=6001` | 扩 | ×2 |",
        )
        self.assertEqual(impl.check_fan_id_segments(blob, _LAYERS, "hld.md"), [])

    def test_common_segment_unused_fails(self):
        impl = _load()
        rows = [
            "| FAN-%03d | `kFTSerGameF%d=%d` | 名%d | ×1 |"
            % (i, i, 6000 + i, i)
            for i in range(8)
        ]
        errs = impl.check_fan_id_segments(_fan_table(*rows), _LAYERS, "hld.md")
        self.assertTrue(any("DA_FAN_ID_SEGMENT" in e and "common" in e.lower() for e in errs), errs)

    def test_few_next_only_rows_pass(self):
        impl = _load()
        blob = _fan_table(
            "| FAN-030 | `kFTSerGameEx=6001` | 扩1 | ×2 |",
            "| FAN-031 | `kFTSerGameEy=6002` | 扩2 | ×2 |",
        )
        self.assertEqual(impl.check_fan_id_segments(blob, _LAYERS, "hld.md"), [])


class CfgBoolAndMidStateTests(unittest.TestCase):
    def test_new_bool_is_prefix_fails(self):
        impl = _load()
        tmp = Path(tempfile.mkdtemp())
        try:
            proto = tmp / "protocol"
            proto.mkdir()
            (proto / "g.proto").write_text(
                "message MsgGameConfig {\n"
                "  bool is_must_que = 1;\n"
                "  bool is_guo_shou_hu = 2;\n"
                "}\n",
                encoding="utf-8",
            )
            errs = impl.check_cfg_bool_is_prefix(tmp, "hld.md")
            self.assertTrue(any("is_must_que" in e for e in errs), errs)
            self.assertFalse(any("is_guo_shou_hu" in e for e in errs), errs)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_baseline_is_prefix_only_passes(self):
        impl = _load()
        tmp = Path(tempfile.mkdtemp())
        try:
            proto = tmp / "protocol"
            proto.mkdir()
            (proto / "g.proto").write_text(
                "message MsgGameConfig {\n"
                "  bool is_guo_shou_hu = 1;\n"
                "  bool must_da_que = 2;\n"
                "}\n",
                encoding="utf-8",
            )
            self.assertEqual(impl.check_cfg_bool_is_prefix(tmp, "hld.md"), [])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_msg_mid_state_fails(self):
        impl = _load()
        tmp = Path(tempfile.mkdtemp())
        try:
            proto = tmp / "protocol"
            proto.mkdir()
            (proto / "g.proto").write_text(
                "message MsgMidState { int32 que = 1; }\n"
                "message MsgGameConfig { int32 n = 1; }\n",
                encoding="utf-8",
            )
            errs = impl.check_msg_mid_state_alias(tmp, "hld.md")
            self.assertTrue(any("MsgMidState" in e for e in errs), errs)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_msg_game_state_passes(self):
        impl = _load()
        tmp = Path(tempfile.mkdtemp())
        try:
            proto = tmp / "protocol"
            proto.mkdir()
            (proto / "g.proto").write_text(
                "message MsgGameState { int32 que = 1; }\n",
                encoding="utf-8",
            )
            self.assertEqual(impl.check_msg_mid_state_alias(tmp, "hld.md"), [])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
