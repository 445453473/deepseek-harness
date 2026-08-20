# -*- coding: utf-8 -*-
"""行中即时分：score_type 必须冻在 §3.2；冻了该袋则 mermaid 必须画出。无玩法字面。"""
from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path


def _load():
    path = Path(__file__).resolve().parent / "tpl-da-script-check-hld-md.py"
    spec = importlib.util.spec_from_file_location("check_hld_md_score", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


PROTO_WITH_FLOW = """
syntax = "proto3";
message MsgScoreFlow {
  int32 score_type = 1;
  repeated int32 seat_delta = 2;
}
message MsgOther { int32 x = 1; }
"""

PROTO_WITHOUT = """
syntax = "proto3";
message MsgOther { int32 x = 1; }
"""

HLD_ENUM_OK = """
### 3.2 线上枚举
`score_type`：`kStFoo=1`、`kStBar=2`
"""

HLD_SEE_DEFINE = """
### 3.2 线上枚举
`score_type` 取值见 `*_define.h`
"""

HLD_NO_SECTION = """
### 3.1 配置
foo
"""


class ScoreTypeProtoParseTests(unittest.TestCase):
    def test_parse_message_with_score_type(self):
        impl = _load()
        names = impl.parse_proto_score_type_messages(PROTO_WITH_FLOW)
        self.assertEqual(names, ["MsgScoreFlow"])

    def test_parse_skips_when_absent(self):
        impl = _load()
        self.assertEqual(impl.parse_proto_score_type_messages(PROTO_WITHOUT), [])


class KeepLayerTests(unittest.TestCase):
    def test_score_type_on_mflow_fails(self):
        impl = _load()
        rows = [
            ("SETTLE-003", "M-flow", ["杠分", "score_type"]),
        ]
        errs = impl.check_keep_wire_enum_layer(rows)
        self.assertTrue(any("DA_KEEP_LAYER" in e and "3.2" in e for e in errs), errs)

    def test_score_type_on_32_passes(self):
        impl = _load()
        rows = [("SETTLE-003", "3.2", ["score_type"])]
        self.assertEqual(impl.check_keep_wire_enum_layer(rows), [])

    def test_other_mflow_tokens_unaffected(self):
        impl = _load()
        rows = [("FLOW-006", "M-flow", ["AddNexts"])]
        self.assertEqual(impl.check_keep_wire_enum_layer(rows), [])


class ScoreTypeEnumTests(unittest.TestCase):
    def test_no_proto_field_skips(self):
        impl = _load()
        self.assertEqual(
            impl.check_score_type_enum(HLD_SEE_DEFINE, has_proto_field=False),
            [],
        )

    def test_see_define_h_fails(self):
        impl = _load()
        errs = impl.check_score_type_enum(HLD_SEE_DEFINE, has_proto_field=True)
        self.assertTrue(any("DA_SCORE_TYPE_ENUM" in e for e in errs), errs)

    def test_k_assign_passes(self):
        impl = _load()
        self.assertEqual(
            impl.check_score_type_enum(HLD_ENUM_OK, has_proto_field=True),
            [],
        )

    def test_missing_32_fails(self):
        impl = _load()
        errs = impl.check_score_type_enum(HLD_NO_SECTION, has_proto_field=True)
        self.assertTrue(any("DA_SCORE_TYPE_ENUM" in e for e in errs), errs)


class ScoreFlowSeqTests(unittest.TestCase):
    def test_frozen_but_omitted_in_mermaid_fails(self):
        impl = _load()
        errs = impl.check_frozen_score_msgs_in_seq(
            freeze_names={"MsgScoreFlow", "MsgKongC"},
            seq_blob="MsgKongC\nMsgKongS\nMsgTake",
            score_msgs=["MsgScoreFlow"],
            label="hld.md",
        )
        self.assertTrue(any("DA_SCORE_FLOW_SEQ" in e for e in errs), errs)

    def test_frozen_and_drawn_passes(self):
        impl = _load()
        self.assertEqual(
            impl.check_frozen_score_msgs_in_seq(
                freeze_names={"MsgScoreFlow", "MsgKongC"},
                seq_blob="MsgKongC\nMsgScoreFlow\nMsgTake",
                score_msgs=["MsgScoreFlow"],
                label="hld.md",
            ),
            [],
        )

    def test_proto_msg_not_frozen_fails(self):
        impl = _load()
        errs = impl.check_frozen_score_msgs_in_seq(
            freeze_names={"MsgKongC"},
            seq_blob="MsgKongC\nMsgScoreFlow",
            score_msgs=["MsgScoreFlow"],
            label="hld.md",
        )
        self.assertTrue(any("DA_SCORE_FLOW_SEQ" in e for e in errs), errs)

    def test_no_score_msgs_skips(self):
        impl = _load()
        self.assertEqual(
            impl.check_frozen_score_msgs_in_seq(
                freeze_names={"MsgKongC"},
                seq_blob="MsgKongC",
                score_msgs=[],
                label="hld.md",
            ),
            [],
        )


if __name__ == "__main__":
    unittest.main()
