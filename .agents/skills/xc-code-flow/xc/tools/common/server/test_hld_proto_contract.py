"""HLD 协议冻结及原卡承接读取契约。"""
import importlib.util
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location("hld_proto_contract", Path(__file__).with_name("hld_proto_contract.py"))
impl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(impl)


def test_many_to_many_and_no_protocol_are_preserved():
    text = ("# 协议设计\n## 需求承接\n"
            "| 原卡 ID | 承接端 | 协议处置 | 消息 | 依据 |\n| --- | --- | --- | --- | --- |\n"
            "| R-X-01, R-X-02 | both | 要提交 | MsgAction | 交互 |\n"
            "| R-X-01, R-X-02 | both | 仅展示 | MsgState | 状态 |\n"
            "| V-X-03 | client | 无 | — | 沿用基座 |\n"
            "## 协议冻结\n| 消息 | XYID | 方向 | 层 | 角色 | 字段 |\n"
            "| --- | --- | --- | --- | --- | --- |\n"
            "| MsgAction | 1001 | C→S | ② | request | value |\n"
            "| MsgState | 1002 | S→C | ② | state | state, seat |\n")
    result = impl.parse(text)
    assert result["bindings"]["R-X-01"] == ["MsgAction", "MsgState"]
    assert result["bindings"]["R-X-02"] == ["MsgAction", "MsgState"]
    assert result["bindings"]["V-X-03"] == []
    assert result["messages"]["MsgState"]["fields"] == ["state", "seat"]
    assert impl.issues(result, {"R-X-01", "R-X-02", "V-X-03"}) == []


def test_list_separators_preserve_bindings_and_fields():
    text = ("| 原卡 ID | 承接端 | 协议处置 | 消息 | 依据 |\n| --- | --- | --- | --- | --- |\n"
            "| R-X-01、R-X-02 | both | 要提交 | MsgAction、MsgState | 交互 |\n\n"
            "| 消息 | XYID | 方向 | 层 | 角色 | 字段 |\n| --- | --- | --- | --- | --- | --- |\n"
            "| MsgAction | 1001 | C→S | ② | request | value、seat |\n"
            "| MsgState | 1002 | S→C | ② | state | state，seat |\n")
    result = impl.parse(text)
    assert result["bindings"]["R-X-01"] == ["MsgAction", "MsgState"]
    assert result["bindings"]["R-X-02"] == ["MsgAction", "MsgState"]
    assert result["messages"]["MsgAction"]["fields"] == ["value", "seat"]
    assert result["messages"]["MsgState"]["fields"] == ["state", "seat"]
    assert impl.issues(result, {"R-X-01", "R-X-02"}) == []


def test_missing_or_unknown_references_fail():
    result = impl.parse("## 需求承接\n| 原卡 ID | 协议处置 | 消息 | 依据 |\n| --- | --- | --- | --- |\n| R-X-01 | 仅展示 | MsgMissing | — |\n")
    errors = impl.issues(result, {"R-X-01", "R-X-02"})
    assert any("R-X-02" in error for error in errors)
    assert any("MsgMissing" in error for error in errors)


def test_invalid_or_duplicate_message_is_rejected():
    text = ("## 协议冻结\n| 消息 | XYID | 方向 | 层 | 角色 | 字段 |\n"
            "| --- | --- | --- | --- | --- | --- |\n"
            "| MsgX | 1 | S→C | ① | state | a |\n"
            "| MsgX | 2 | S→C | ① | state | b |\n")
    with pytest.raises(ValueError, match="重复"):
        impl.parse(text)


def test_load_requires_hld_and_rejects_missing_cards(tmp_path):
    with pytest.raises((OSError, ValueError)):
        impl.load(tmp_path, {"R-X-01"})
    path = tmp_path / "hld_proto.md"
    path.write_text("## 需求承接\n| 原卡 ID | 承接端 | 协议处置 | 消息 | 依据 |\n| --- | --- | --- | --- | --- |\n| R-X-01 | server | 无 | — | 沿用 |\n## 协议冻结\n| 消息 | XYID | 方向 | 层 | 角色 | 字段 |\n| --- | --- | --- | --- | --- | --- |\n", encoding="utf-8")
    assert impl.load(tmp_path, {"R-X-01"})["bindings"]["R-X-01"] == []
    with pytest.raises(ValueError, match="未承接"):
        impl.load(tmp_path, {"R-X-01", "R-X-02"})


def test_declared_responsibility_is_preserved_and_conflicts_are_reported():
    text = ("## 需求承接\n| 原卡 ID | 承接端 | 协议处置 | 消息 | 依据 |\n"
            "| --- | --- | --- | --- | --- |\n"
            "| R-X-01 | both | 无 | — | 沿用 |\n"
            "| R-X-01 | server | 无 | — | 沿用 |\n")
    result = impl.parse(text)
    assert result["duties"]["R-X-01"] == ["both", "server"]
    assert any("承接端" in error for error in impl.issues(result, {"R-X-01"}))


@pytest.mark.parametrize("disposition,message,direction", [
    ("错误值", "—", "S→C"), ("要提交", "—", "S→C"),
    ("无", "MsgState", "S→C"), ("仅展示", "MsgState", "C→S"),
])
def test_invalid_disposition_or_direction_is_rejected(disposition, message, direction):
    text = ("## 需求承接\n| 原卡 ID | 承接端 | 协议处置 | 消息 | 依据 |\n"
            "| --- | --- | --- | --- | --- |\n"
            f"| R-X-01 | both | {disposition} | {message} | 依据 |\n"
            "## 协议冻结\n| 消息 | XYID | 方向 | 层 | 角色 | 字段 |\n"
            "| --- | --- | --- | --- | --- | --- |\n"
            f"| MsgState | 1001 | {direction} | ② | state | value |\n")
    assert impl.issues(impl.parse(text), {"R-X-01"})


def test_frozen_message_requires_valid_fields_and_unique_number():
    text = ("## 需求承接\n| 原卡 ID | 承接端 | 协议处置 | 消息 | 依据 |\n"
            "| --- | --- | --- | --- | --- |\n"
            "| R-X-01 | both | 仅展示 | MsgA | 依据 |\n"
            "## 协议冻结\n| 消息 | XYID | 方向 | 层 | 角色 | 字段 |\n"
            "| --- | --- | --- | --- | --- | --- |\n"
            "| MsgA | 1001 | S→C | ② | state | — |\n"
            "| MsgB | 1001 | 错误 | ② | unknown | x |\n")
    errors = impl.issues(impl.parse(text), {"R-X-01"})
    assert any("字段" in x for x in errors)
    assert any("重复" in x for x in errors)
    assert any("方向" in x for x in errors)


def test_require_freeze_table_even_if_all_cards_need_no_protocol():
    text = ("## 需求承接\n| 原卡 ID | 承接端 | 协议处置 | 消息 | 依据 |\n"
            "| --- | --- | --- | --- | --- |\n| R-X-01 | client | 无 | — | 沿用 |\n")
    assert any("协议冻结" in x for x in impl.issues(impl.parse(text), {"R-X-01"}))


def test_submission_requires_request_and_success_or_declared_no_response():
    text = ("## 需求承接\n| 原卡 ID | 承接端 | 协议处置 | 消息 | 依据 |\n"
            "| --- | --- | --- | --- | --- |\n| R-X-01 | server | 要提交 | MsgC | 依据 |\n"
            "## 协议冻结\n| 消息 | XYID | 方向 | 层 | 角色 | 字段 |\n"
            "| --- | --- | --- | --- | --- | --- |\n| MsgC | 1001 | C→S | ② | request | value |\n")
    assert any("成功" in error for error in impl.issues(impl.parse(text), {"R-X-01"}))


def test_no_response_requires_client_request_not_server_message():
    text = ("| 原卡 ID | 承接端 | 协议处置 | 消息 | 依据 |\n| --- | --- | --- | --- | --- |\n"
            "| R-X-01 | both | 要提交 | MsgC, MsgS | 依据 |\n\n"
            "| 消息 | XYID | 方向 | 层 | 角色 | 字段 |\n| --- | --- | --- | --- | --- | --- |\n"
            "| MsgC | 1 | C→S | ③ | request | value |\n"
            "| MsgS | 2 | S→C | ③ | no_response | value |\n")
    assert any("成功" in error for error in impl.issues(impl.parse(text), {"R-X-01"}))
    valid = text.replace("MsgC | 1 | C→S | ③ | request", "MsgC | 1 | C→S | ③ | no_response")
    assert not any("成功" in error for error in impl.issues(impl.parse(valid), {"R-X-01"}))


def test_message_without_card_requires_explicit_baseline_evidence():
    text = ("## 需求承接\n| 原卡 ID | 承接端 | 协议处置 | 消息 | 依据 |\n"
            "| --- | --- | --- | --- | --- |\n| R-X-01 | server | 无 | — | 基座 |\n"
            "## 协议冻结\n| 消息 | XYID | 方向 | 层 | 角色 | 字段 | 来源依据 |\n"
            "| --- | --- | --- | --- | --- | --- | --- |\n"
            "| MsgExtra | 1001 | S→C | ② | state | value | — |\n")
    assert any("来源" in e for e in impl.issues(impl.parse(text), {"R-X-01"}))
    text = text.replace("value | —", "value | 基线协议:MsgExtra")
    assert not impl.issues(impl.parse(text), {"R-X-01"})


def test_malformed_relevant_table_row_fails_instead_of_disappearing():
    text = ("## 协议冻结\n| 消息 | XYID | 方向 | 层 | 角色 | 字段 |\n"
            "| --- | --- | --- | --- | --- | --- |\n"
            "| MsgA | 1001 | S→C | ② | state | value |\n"
            "| MsgMissing | 1002 | S→C | ② | state |\n")
    with pytest.raises(ValueError, match="列数"):
        impl.parse(text)


def test_malformed_unrelated_table_does_not_hide_valid_contract():
    text = ("## 其他\n| 列1 | 列2 |\n| --- | --- |\n| 内容 |\n"
            "## 协议冻结\n| 消息 | XYID | 方向 | 层 | 角色 | 字段 |\n"
            "| --- | --- | --- | --- | --- | --- |\n"
            "| MsgA | 1001 | S→C | ② | state | value |\n")
    assert "MsgA" in impl.parse(text)["messages"]


def test_event_mapping_declares_correct_card_message_pairs():
    proto = ("| 原卡 ID | 承接端 | 协议处置 | 消息 | 依据 |\n| --- | --- | --- | --- | --- |\n"
             "| R-X-01 | both | 仅展示 | MsgA | 依据 |\n"
             "| R-X-02 | both | 仅展示 | MsgB | 依据 |\n\n"
             "| 消息 | XYID | 方向 | 层 | 角色 | 字段 |\n| --- | --- | --- | --- | --- | --- |\n"
             "| MsgA | 1 | S→C | ② | state | value |\n| MsgB | 2 | S→C | ② | state | value |\n\n"
             "## 事件与消息\n| 原卡 ID | 触发阶段/条件 | 事件 | 消息 | 字段 | 本地触发依据 | 来源依据 |\n"
             "| --- | --- | --- | --- | --- | --- | --- |\n| R-X-01 | 触发 | Evt | MsgB | value | — | 依据 |\n")
    define = "## 事件枚举\n| 事件名 | 触发时机 |\n| --- | --- |\n| Evt | 触发 |\n"
    issues = impl.event_issues(define, proto, impl.parse(proto), {"R-X-01", "R-X-02"})
    assert any("未关联" in error for error in issues)
