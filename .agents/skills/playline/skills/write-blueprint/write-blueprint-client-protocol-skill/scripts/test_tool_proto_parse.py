# -*- coding: utf-8 -*-
"""tool-proto-parse: 字段注释抽取 + hld 协议表解析"""

from __future__ import annotations

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path


def _load():
    path = Path(__file__).resolve().parent / "tool-proto-parse.py"
    spec = importlib.util.spec_from_file_location("tool_proto_parse", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


class ParseProtoMessagesTest(unittest.TestCase):
    def setUp(self):
        self.mod = _load()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def _write(self, text):
        path = Path(self.tmp.name) / "x.proto"
        path.write_text(text, encoding="utf-8")
        return path

    def test_inline_comment(self):
        proto = self._write(
            "message MsgA {\n"
            "    int32 seat = 1; // 座位号（0~3），必有值\n"
            "    repeated uint32 mahs = 2; // 牌值列表，无牌时为空\n"
            "}\n"
        )
        fields = self.mod.parse_proto_messages(proto)["MsgA"]["fields"]
        self.assertEqual(fields[0]["comment"], "座位号（0~3），必有值")
        self.assertEqual(fields[1]["comment"], "牌值列表，无牌时为空")
        self.assertTrue(fields[1]["repeated"])

    def test_line_comment_fallback(self):
        proto = self._write(
            "message MsgB {\n"
            "    // 整行注释：得分\n"
            "    int64 score = 1;\n"
            "}\n"
        )
        fields = self.mod.parse_proto_messages(proto)["MsgB"]["fields"]
        self.assertEqual(fields[0]["comment"], "整行注释：得分")

    def test_nested_message_kept_in_parent(self):
        proto = self._write(
            "message MsgDrawn {\n"
            "    enum MSGID { NONE = 0; ID = 778; }\n"
            "    message MsgHands {\n"
            "        int32 seat = 1; // 座位\n"
            "    }\n"
            "    uint32 type = 1; // 结算类型\n"
            "    repeated MsgHands hands = 2; // 手牌\n"
            "}\n"
        )
        msgs = self.mod.parse_proto_messages(proto)
        self.assertIn("MsgDrawn", msgs)
        self.assertEqual([f["name"] for f in msgs["MsgDrawn"]["fields"]], ["type", "hands"])

    def test_inline_wins_over_prev_comment(self):
        proto = self._write(
            "message MsgC {\n"
            "    // 旧的整行注释\n"
            "    int32 flag = 1; // 行尾注释优先\n"
            "}\n"
        )
        fields = self.mod.parse_proto_messages(proto)["MsgC"]["fields"]
        self.assertEqual(fields[0]["comment"], "行尾注释优先")


class ParseHldProtoTest(unittest.TestCase):
    def setUp(self):
        self.mod = _load()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def _write(self, text):
        path = Path(self.tmp.name) / "hld_proto.md"
        path.write_text(text, encoding="utf-8")
        return path

    def test_only_freeze_section(self):
        hld = self._write(
            "## 协议冻结\n\n"
            "| 消息 | XYID | 方向 | 层 | 角色 | 字段 | 来源依据 |\n"
            "| --- | --- | --- | --- | --- | --- | --- |\n"
            "| `MsgGameConfig` | 1281 | S→C | ② | 配置袋 | bag | 原卡 |\n"
            "| `MsgOutMah` | — | S→C | ① | 嵌套 | mah | — |\n\n"
            "## 协议清单\n\n"
            "| 原子项 ID | XYID | 全限定消息名 | 方向 | 来源层 | 主流程阶段 | 说明 |\n"
            "| --- | --- | --- | --- | --- | --- | --- |\n"
            "| `atom-1` | 1999 | `whmj_protocol.MsgOther` | S→C | ② | 行牌 | 不该被收 |\n"
        )
        msgs = self.mod.parse_hld_proto(hld)
        self.assertEqual([m["xyid"] for m in msgs], [1281])
        self.assertEqual(msgs[0]["message_name"], "MsgGameConfig")
        self.assertEqual(msgs[0]["semantic"], "配置袋")

    def test_missing_freeze_section_is_empty(self):
        hld = self._write(
            "| XYID | 全限定消息名 | 方向 | 来源层 | 主流程阶段 | 说明 |\n"
            "| --- | --- | --- | --- | --- | --- |\n"
            "| 782 | `lml_protocol.MsgPlayC` | C→S | ① | 行牌 | 出牌 |\n"
        )
        self.assertEqual(self.mod.parse_hld_proto(hld), [])

    def test_freeze_section_ignores_protocol_list(self):
        hld = self._write(
            "## 协议冻结\n\n"
            "| 消息 | XYID | 方向 | 层 | 角色 | 字段 | 来源依据 |\n"
            "| --- | --- | --- | --- | --- | --- | --- |\n"
            "| `MsgGameConfig` | 1281 | S→C | ② | 配置 | bag | 原卡 A |\n\n"
            "## 协议设计\n\n"
            "### 协议清单（消息冻结 · 强制）\n\n"
            "| 原子项 ID | XYID | 全限定消息名 | 方向 | 来源层①②③ | 主流程阶段 | 说明 |\n"
            "| --- | --- | --- | --- | --- | --- | --- |\n"
            "| `atom-9` | 1999 | `whmj_protocol.MsgOther` | S→C | ② | 行牌 | 不该被收 |\n"
        )
        msgs = self.mod.parse_hld_proto(hld)
        self.assertEqual([m["xyid"] for m in msgs], [1281])
        self.assertEqual(msgs[0]["message_name"], "MsgGameConfig")
        self.assertEqual(msgs[0]["semantic"], "配置")
        self.assertEqual(msgs[0]["role"], "配置")

    def test_event_and_consumption_tables(self):
        hld = self._write(
            "## 事件与消息\n\n"
            "| 原卡 ID | 触发阶段/条件 | 事件 | 消息 | 字段 | 本地触发依据 | 来源依据 |\n"
            "| --- | --- | --- | --- | --- | --- | --- |\n"
            "| AT-1 | 行牌 | DemoGamePlay | MsgPlay | mah | — | 原卡 |\n"
            "| AT-2 | 本地 | DemoGameHint | — | — | 本地按钮 | 基线 |\n\n"
            "### 客户端消费（状态 → 数据 → 承载）\n\n"
            "| 阶段 | 客户端状态 | 需要的数据 | 承载消息 / 字段 |\n"
            "| --- | --- | --- | --- |\n"
            "| 行牌 | 操作 | 手牌 | MsgPlay / mah |\n"
        )
        events, consumption = self.mod.parse_hld_relations(hld)
        self.assertEqual(events[0]["event"], "DemoGamePlay")
        self.assertEqual(events[1]["message"], "—")
        self.assertEqual(events[1]["local"], "本地按钮")
        self.assertEqual(consumption[0]["carrier"], "MsgPlay / mah")

    def test_xyid_in_old_range_is_not_relink(self):
        out = self.mod.build_output(
            {"PlayKey": "DemoGame", "game": "other", "series": "hzmj", "game_id": "1"},
            [{"xyid": 45, "message_name": "MsgTake", "direction": "S→C", "semantic": "摸牌", "role": ""}],
            {"HZMJ_TAKE": 45},
            {},
            {},
        )
        self.assertEqual(out["messages"]["relink"], [])
        self.assertEqual(out["messages"]["sc"][0]["message_name"], "MsgTake")

    def test_role_marks_relink_without_enum_name(self):
        out = self.mod.build_output(
            {"PlayKey": "DemoGame", "game": "other", "series": "hzmj", "game_id": "1"},
            [{"xyid": 2080, "message_name": "MsgScene", "direction": "S→C", "semantic": "重连", "role": "重连"}],
            {"HZMJ_SCENE": 2080},
            {},
            {},
        )
        self.assertEqual(len(out["messages"]["relink"]), 1)
        self.assertTrue(out["messages"]["relink"][0]["single"])
        self.assertEqual(out["messages"]["sc"], [])


class ClientPlayKeyTest(unittest.TestCase):
    def setUp(self):
        self.mod = _load()

    def test_play_key_wins(self):
        self.assertEqual(
            self.mod.client_play_key({"game_key": "alphaGame", "play_key": "AlphaPlay"}),
            "AlphaPlay",
        )

    def test_game_key_not_used(self):
        self.assertEqual(self.mod.client_play_key({"game_key": "xueZhan"}), "")

    def test_cmd_semantic_strips_msg_and_play_token(self):
        self.assertEqual(self.mod.cmd_semantic("MsgAlphaPlayGameConfig", "AlphaPlay", "AlphaGame"), "GameConfig")
        self.assertEqual(self.mod.cmd_semantic("MsgAlphaPlaySettle", "AlphaPlay", "AlphaGame"), "Settle")
        self.assertEqual(self.mod.cmd_semantic("MsgJuData", "AlphaPlay", "AlphaGame"), "JuData")

    def test_single_relink_outputs_one_all_cmd(self):
        out = self.mod.build_output(
            {"PlayKey": "DemoGame", "game": "other", "series": "hzmj", "game_id": "1"},
            [{"xyid": 2080, "message_name": "MsgRelinkScene", "direction": "S→C", "semantic": "重连"}],
            {"HZMJ_RELINK_SCENE": 2080},
            {"MsgRelinkScene": {"fields": [{"name": "state"}, {"name": "start_relink"}]}},
            {},
        )
        self.assertEqual(len(out["messages"]["relink"]), 1)
        self.assertEqual(out["messages"]["relink"][0]["stage"], "All")
        self.assertTrue(out["messages"]["relink"][0]["single"])
        self.assertEqual(out["messages"]["relink"][0]["cmd_class"], "DemoGameMsgRelinkSceneCmd")

    def test_empty(self):
        self.assertEqual(self.mod.client_play_key({}), "")


if __name__ == "__main__":
    unittest.main()
