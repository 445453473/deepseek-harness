# -*- coding: utf-8 -*-
import importlib.util
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("check_message_source", HERE / "tool-da-check-message-source.py")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


@pytest.fixture
def module(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    (source / "stage.md").write_text("# ST-001 阶段\n#### R-X-01 标题\n", encoding="utf-8")
    MODULE.cards.copy_source(source, tmp_path / "1-spec")
    arch = tmp_path / "2-arch"
    arch.mkdir()
    (arch / "hld_define.md").write_text("## 事件枚举\n本玩法无自定义事件\n", encoding="utf-8")
    return arch


def hld(arch, card_message="MsgA", extra="", source="—"):
    (arch / "hld_proto.md").write_text(
        "## 需求承接\n| 原卡 ID | 承接端 | 协议处置 | 消息 | 依据 |\n"
        "| --- | --- | --- | --- | --- |\n"
        f"| R-X-01 | both | 仅展示 | {card_message} | 依据 |\n"
        "## 协议冻结\n| 消息 | XYID | 方向 | 层 | 角色 | 字段 | 来源依据 |\n"
        "| --- | --- | --- | --- | --- | --- | --- |\n"
        f"| MsgA | 1001 | S→C | ② | state | value | {source} |\n" + extra +
        "\n## 事件与消息\n本玩法无事件映射\n",
        encoding="utf-8")


def run_gate(monkeypatch, arch):
    monkeypatch.setattr(sys, "argv", ["check", "--module-dir", str(arch)])
    result = MODULE.main()
    return result, (arch / "runtime/message_source_check.md").read_text(encoding="utf-8")


def test_bound_message_passes_without_legacy_files(module, monkeypatch):
    hld(module)
    result, report = run_gate(monkeypatch, module)
    assert result == 0
    assert "通过" in report


def test_unbound_relink_is_not_automatically_exempt(module, monkeypatch):
    hld(module, extra="| MsgRelinkOnStart | 1002 | S→C | ② | state | value | — |\n")
    result, report = run_gate(monkeypatch, module)
    assert result == 1
    assert "MsgRelinkOnStart" in report


def test_explicit_baseline_and_first_layer_are_exempt(module, monkeypatch):
    hld(module, extra="| MsgBase | 1002 | S→C | ② | state | value | 基线协议:MsgBase |\n"
                      "| MsgFrame | 1003 | S→C | ① | state | — | — |\n")
    assert run_gate(monkeypatch, module)[0] == 0


def test_dangling_message_fails(module, monkeypatch):
    hld(module, card_message="MsgMissing")
    result, report = run_gate(monkeypatch, module)
    assert result == 1
    assert "MsgMissing" in report and "MsgA" in report


def test_unknown_card_cannot_justify_message(module, monkeypatch):
    hld(module)
    path = module / "hld_proto.md"
    path.write_text(path.read_text(encoding="utf-8").replace("R-X-01", "R-X-99"), encoding="utf-8")
    result, report = run_gate(monkeypatch, module)
    assert result == 1
    assert "未知原卡" in report and "R-X-99" in report
    assert "原卡未承接" in report and "R-X-01" in report


def test_missing_hld_or_spec_fails_closed(module, monkeypatch):
    assert run_gate(monkeypatch, module)[0] == 1


def test_event_mapping_requires_valid_message_and_field(module, monkeypatch):
    hld(module)
    (module / "hld_define.md").write_text(
        "## 事件枚举\n| 事件名 | 值 | 触发时机 | 来源 |\n| --- | --- | --- | --- |\n"
        "| GameEvent.Start | start | 开始 | R-X-01 |\n", encoding="utf-8")
    path = module / "hld_proto.md"
    base = path.read_text(encoding="utf-8").replace("本玩法无事件映射",
        "| 原卡 ID | 触发阶段/条件 | 事件 | 消息 | 字段 | 本地触发依据 | 来源依据 |\n"
        "| --- | --- | --- | --- | --- | --- | --- |\n"
        "| R-X-01 | 开始 | GameEvent.Start | MsgA | value | — | — |")
    path.write_text(base, encoding="utf-8")
    assert run_gate(monkeypatch, module)[0] == 0
    path.write_text(base.replace("| MsgA | value |", "| MsgA | missing |"), encoding="utf-8")
    assert run_gate(monkeypatch, module)[0] == 1
    path.write_text(base.replace("| GameEvent.Start | MsgA |", "| GameEvent.Other | MsgA |"), encoding="utf-8")
    assert run_gate(monkeypatch, module)[0] == 1
    path.write_text(base.replace("| MsgA | value | — |", "| — | — | 客户端本地触发 |"), encoding="utf-8")
    assert run_gate(monkeypatch, module)[0] == 0
    path.write_text(base.replace("| R-X-01 | 开始 | GameEvent.Start", "| — | 开始 | GameEvent.Start"), encoding="utf-8")
    assert run_gate(monkeypatch, module)[0] == 1
    hld(module)
    (module.parent / "1-spec/source_manifest.json").unlink()
    assert run_gate(monkeypatch, module)[0] == 1


def test_malformed_event_mapping_does_not_pass_as_empty_table(module, monkeypatch):
    hld(module)
    path = module / "hld_proto.md"
    text = path.read_text(encoding="utf-8").replace("本玩法无事件映射",
        "| 原卡 ID | 触发阶段/条件 | 事件 | 消息 | 字段 | 本地触发依据 | 来源依据 |\n"
        "| --- | --- | --- | --- | --- | --- | --- |\n"
        "| R-X-01 | 开始 | EventX | MsgA |\n")
    path.write_text(text, encoding="utf-8")
    result, report = run_gate(monkeypatch, module)
    assert result == 1 and "列数" in report


def test_event_mapping_requires_message_field(module, monkeypatch):
    hld(module)
    (module / "hld_define.md").write_text(
        "## 事件枚举\n| 事件名 | 值 | 触发时机 | 来源 |\n| --- | --- | --- | --- |\n"
        "| GameEvent.Start | start | 开始 | R-X-01 |\n", encoding="utf-8")
    path = module / "hld_proto.md"
    base = path.read_text(encoding="utf-8").replace("本玩法无事件映射",
        "| 原卡 ID | 触发阶段/条件 | 事件 | 消息 | 字段 | 本地触发依据 | 来源依据 |\n"
        "| --- | --- | --- | --- | --- | --- | --- |\n"
        "| R-X-01 | 开始 | GameEvent.Start | MsgA | value | — | — |")
    path.write_text(base.replace("| MsgA | value |", "| MsgA | — |"), encoding="utf-8")
    result, report = run_gate(monkeypatch, module)
    assert result == 1 and "字段" in report
