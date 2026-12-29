# -*- coding: utf-8 -*-
from __future__ import annotations

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("check_config_spec", HERE / "tool-da-check-config-spec.py")
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


def write_hld(arch, rows=""):
    (arch / "hld_config.md").write_text(
        "| 原卡 ID | JSON 字段名 | 类型 | 合法取值 | 默认 | 说明 | 配置来源 | 作用域 | 配置类别 | key 来源 | key 依据 | 代码字段 |\n"
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |\n" + rows +
        "\n| 名称 | 原卡 ID | 配置来源 | 排除原因 |\n| --- | --- | --- | --- |\n"
        "\n| 项 | 内容 |\n| --- | --- |\n", encoding="utf-8")


class ProtoKeySourceTests(unittest.TestCase):
    def test_proto_field_must_match_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            arch = Path(tmp) / "contract"
            proto = arch / "protocol" / "kwx_protocol.proto"
            proto.parent.mkdir(parents=True)
            proto.write_text(
                'syntax = "proto3";\nmessage MsgGameConfig {\n int32 play_mode = 1;\n}\n',
                encoding="utf-8",
            )
            self.assertTrue(MODULE.proto_field_exists(arch, "MsgGameConfig.play_mode", "play_mode"))
            self.assertFalse(MODULE.proto_field_exists(arch, "MsgGameConfig.play_mode", "mo_shi"))
            self.assertFalse(MODULE.proto_field_exists(arch, "MsgGameConfig.missing", "missing"))
            ext = Path(tmp) / "external_keys.json"
            ext.write_text('{"mo_shi": 1}', encoding="utf-8")
            self.assertTrue(MODULE.external_key_exists(Path(tmp), "external_keys.json#mo_shi", "mo_shi"))
            self.assertFalse(MODULE.external_key_exists(Path(tmp), "external_keys.json#mo_shi", "play_mode"))

    def test_default_zero_and_false_are_present(self):
        with tempfile.TemporaryDirectory() as tmp:
            arch = Path(tmp) / "contract"
            runtime = arch / "runtime"
            runtime.mkdir(parents=True)
            write_hld(arch, "| — | first | int32 | — | 0 | 数值 | 基线 | both | — | external | source | — |\n"
                            "| — | second | bool | 0/1 | false | 开关 | 基线 | both | — | external | source | — |\n"
                            "| — | third | int32 | — | — | 缺失 | 基线 | both | — | external | source | — |\n")
            captured = []
            def collect(_runtime, errors, _stats):
                captured.extend(errors)
                return 0
            with patch.object(sys, "argv", ["check", "--module-dir", str(arch)]), \
                 patch.object(MODULE, "external_key_exists", return_value=True), \
                 patch.object(MODULE, "report", side_effect=collect):
                MODULE.main()
            missing = [message for message in captured if "缺默认值" in message]
            self.assertEqual(missing, ["缺失(third): 缺默认值"])

    def test_check_requires_source_contract(self):
        with tempfile.TemporaryDirectory() as tmp:
            arch = Path(tmp) / "contract"
            (arch / "runtime").mkdir(parents=True)
            write_hld(arch)
            errors = []
            with patch.object(sys, "argv", ["check", "--module-dir", str(arch)]), \
                 patch.object(MODULE, "report", side_effect=lambda _path, result, _stats: errors.extend(result) or 0):
                MODULE.main()
            self.assertTrue(any("需求交付不可读取" in error for error in errors))

    def test_invalid_item_is_reported_not_crashed(self):
        with tempfile.TemporaryDirectory() as tmp:
            arch = Path(tmp) / "contract"
            (arch / "runtime").mkdir(parents=True)
            (arch / "hld_config.md").write_text("# 无效\n", encoding="utf-8")
            errors = []
            with patch.object(sys, "argv", ["check", "--module-dir", str(arch)]), \
                 patch.object(MODULE, "report", side_effect=lambda _path, result, _stats: errors.extend(result) or 0):
                MODULE.main()
            self.assertTrue(any("配置概要不可读取" in error for error in errors))

    def test_unnumbered_config_table_is_not_a_coverage_denominator(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source"
            source.mkdir()
            original = ("# ST-001 阶段\n| 项 | 取值 | 作用域 | 何时生效 |\n"
                        "| --- | --- | --- | --- |\n| A | 1 | 局 | 开始 |\n")
            (source / "阶段.md").write_text(original, encoding="utf-8")
            MODULE.cards.copy_source(source, root / "brief")
            stage = root / "brief/stages/阶段.md"
            extension = "\n".join(f"- **{name}**：值" for name in MODULE.cards.EXTENSIONS)
            stage.write_text(original + "\n配置分析\n#### 配置：A\n"
                             "- **来源文件**：阶段.md\n- **原表行**：2\n- **原行**：4\n"
                             "- **作用域**：局\n" + extension + "\n", encoding="utf-8")
            runtime = root / "contract/runtime"
            runtime.mkdir(parents=True)
            write_hld(root / "contract")
            with patch.object(sys, "argv", ["check", "--module-dir", str(root)]):
                self.assertEqual(MODULE.main(), 0)

    def test_hld_covers_numbered_cards_without_intermediate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source"
            source.mkdir()
            original = "# ST-001 阶段\n#### R-X-01 规则\n- **触发**：开始\n#### R-X-02 规则\n- **触发**：开始\n"
            (source / "阶段.md").write_text(original, encoding="utf-8")
            MODULE.cards.copy_source(source, root / "brief")
            arch = root / "contract"
            (arch / "runtime").mkdir(parents=True)
            write_hld(arch, "| R-X-01 | first | int32 | 1 | 1 | A | — | both | 规则 | external | keylist | first |\n")
            hld = arch / "hld_config.md"
            text = hld.read_text(encoding="utf-8").replace(
                "| --- | --- | --- | --- |\n\n| 项", "| --- | --- | --- | --- |\n| B | R-X-02 | — | 不提供 |\n\n| 项")
            hld.write_text(text, encoding="utf-8")
            with patch.object(sys, "argv", ["check", "--module-dir", str(root)]), \
                 patch.object(MODULE, "external_key_exists", return_value=True):
                self.assertEqual(MODULE.main(), 0)
            self.assertFalse((arch / "runtime/config_spec.yaml").exists())

    def test_excluded_row_cannot_mark_scope_both(self):
        text = (
            "| 原卡 ID | JSON 字段名 | 类型 | 作用域 | 处置 |\n"
            "| --- | --- | --- | --- | --- |\n"
            "| R-X-01 | player_count | int32 | both | 排除 |\n"
        )
        issues = MODULE.excluded_scope_issues(text)
        self.assertTrue(any("player_count" in x and "both" in x for x in issues), issues)


if __name__ == "__main__":
    unittest.main()
