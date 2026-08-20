# -*- coding: utf-8 -*-
"""有 Config/D 类时 TakeFirst/Action/SubHu/PlayEnd 凡存在必须嵌同一只。"""
from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path


def _load():
    path = Path(__file__).resolve().parent / "tpl-da-script-validate-proto-artifacts.py"
    spec = importlib.util.spec_from_file_location("validate_proto", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


CFG = "message MsgGameConfig { int32 ju_count = 1; }\n"
MID = "message MsgMidState { repeated int32 hu_seats = 1; }\n"
ACTION = """
message MsgRelinkOnAction {
    lml_protocol.MsgPower power = 11;
    scmj_protocol.MsgGameConfig game_config = 15;
    scmj_protocol.MsgMidState game_state = 16;
}
"""
SUBHU_BARE = """
message MsgRelinkOnSubHu {
    repeated lml_protocol.MsgHuEx hu_ex = 12;
}
"""
SUBHU_FULL = """
message MsgRelinkOnSubHu {
    repeated lml_protocol.MsgHuEx hu_ex = 12;
    scmj_protocol.MsgGameConfig game_config = 15;
    scmj_protocol.MsgMidState game_state = 16;
}
"""
PLAYEND_FULL = """
message MsgRelinkOnPlayEnd {
    repeated lml_protocol.MsgHuEx hu_ex = 11;
    scmj_protocol.MsgGameConfig game_config = 15;
    scmj_protocol.MsgMidState game_state = 16;
}
"""


class RelinkNestTests(unittest.TestCase):
    def test_subhu_missing_state_fails(self):
        impl = _load()
        text = CFG + MID + ACTION + SUBHU_BARE
        errs = impl._check_relink_nested_config_state(text, "t.proto", True, True)
        self.assertTrue(any("MsgRelinkOnSubHu" in e and "RELINK_" in e for e in errs), errs)

    def test_all_existing_nested_passes(self):
        impl = _load()
        text = CFG + MID + ACTION + SUBHU_FULL + PLAYEND_FULL
        errs = impl._check_relink_nested_config_state(text, "t.proto", True, True)
        self.assertEqual(errs, [])

    def test_absent_subhu_not_required(self):
        impl = _load()
        text = CFG + MID + ACTION
        errs = impl._check_relink_nested_config_state(text, "t.proto", True, True)
        self.assertEqual(errs, [])

    def test_no_mid_state_msg_skips_state_check(self):
        impl = _load()
        text = CFG + ACTION
        errs = impl._check_relink_nested_config_state(text, "t.proto", True, False)
        self.assertEqual(errs, [])


GOOD_SHELL = """syntax = "proto3";
package xzmj_protocol;

// xzmj 玩法协议说明
enum XZMJ_XYID {
    XZMJ_NONE  = 0;
    XZMJ_FIRST = 1736;  // 起始标记，不实际发送
    XZMJ_LAST  = 1936;  // 结束标记，不实际发送
}
"""

BAD_SHELL_SERIES_COMMENTS = """syntax = "proto3";
package xzmj_protocol;

// xzmj 玩法协议枚举
enum XZMJ_XYID {
    XZMJ_NONE  = 0;    // 未知协议（protobuf3要求第一个枚举值为0）
    XZMJ_FIRST = 1736; // 玩法专属段起始（不实际发送）
    XZMJ_LAST  = 1936; // 玩法专属段结束（不实际发送）
}
"""


class PlayShellXyidTests(unittest.TestCase):
    def test_series_style_comments_fail(self):
        impl = _load()
        errs = impl._check_play_shell_xyid(BAD_SHELL_SERIES_COMMENTS, "xzmj.proto")
        self.assertTrue(any("PLAY_SHELL_XYID_STYLE" in e for e in errs), errs)

    def test_simple_style_comments_pass(self):
        impl = _load()
        errs = impl._check_play_shell_xyid(GOOD_SHELL, "xzmj.proto")
        self.assertEqual(errs, [])

    def test_payload_proto_skips_shell_style(self):
        impl = _load()
        text = (
            "syntax = \"proto3\";\npackage scmj_protocol;\n"
            "enum SCMJ_XYID {\n"
            "    SCMJ_NONE = 0; // 未知协议（protobuf3要求第一个枚举值为0）\n"
            "    SCMJ_FIRST = 1280;\n"
            "    SCMJ_LAST = 1536;\n"
            "}\n"
            "message MsgGameConfig {\n"
            "    int32 ju_count = 1;\n"
            "}\n"
        )
        errs = impl._check_play_shell_xyid(text, "scmj.proto")
        self.assertEqual(errs, [])


class PlaceholderVersionTests(unittest.TestCase):
    def test_leftover_10000_with_real_id_fails(self):
        import tempfile

        impl = _load()
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            vdir = root / "src" / "game_scmj" / "xzmj_server" / "version"
            vdir.mkdir(parents=True)
            (vdir / "10000.cpp").write_text("// placeholder\n", encoding="utf-8")
            (vdir / "42272.cpp").write_text("// real\n", encoding="utf-8")
            errs = impl._check_placeholder_version(root, "scmj", "xzmj")
            self.assertTrue(any("PLACEHOLDER_VERSION_10000" in e for e in errs), errs)

    def test_simple_keeps_10000(self):
        import tempfile

        impl = _load()
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            vdir = root / "src" / "game_simple" / "simple_server" / "version"
            vdir.mkdir(parents=True)
            (vdir / "10000.cpp").write_text("// canonical\n", encoding="utf-8")
            errs = impl._check_placeholder_version(root, "simple", "simple")
            self.assertEqual(errs, [])

    def test_real_ids_only_pass(self):
        import tempfile

        impl = _load()
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            vdir = root / "src" / "game_scmj" / "xzmj_server" / "version"
            vdir.mkdir(parents=True)
            (vdir / "42272.cpp").write_text("// real\n", encoding="utf-8")
            (vdir / "42274.cpp").write_text("// real\n", encoding="utf-8")
            errs = impl._check_placeholder_version(root, "scmj", "xzmj")
            self.assertEqual(errs, [])


class RelinkOwnStageTests(unittest.TestCase):
    def test_recommend_without_own_relink_fails(self):
        impl = _load()
        text = (
            "message MsgFooRecommend { repeated int32 xs = 1; }\n"
            "message MsgRelinkOnTakeFirst { int32 x = 1; }\n"
        )
        errs = impl._check_relink_own_stage(text, "t.proto")
        self.assertTrue(any("RELINK_STAGE_NO_OWN_MSG" in e for e in errs), errs)

    def test_recommend_with_own_relink_passes(self):
        impl = _load()
        text = (
            "message MsgFooRecommend { repeated int32 xs = 1; }\n"
            "message MsgRelinkOnFoo { int32 x = 1; }\n"
        )
        errs = impl._check_relink_own_stage(text, "t.proto")
        self.assertEqual(errs, [])


if __name__ == "__main__":
    unittest.main()
