# -*- coding: utf-8 -*-
"""出稿时按番型名改绑定；分数改写提示不当成失败。"""
from types import SimpleNamespace

from cli import split_data_messages
from features.fan import scenario_settle


def _fan(name, fan_id, exp):
    return SimpleNamespace(name=name, id=fan_id, multiplier_value=exp)


SCENARIO = "## 语义定义\n\n| 项 | 值 |\n| --- | --- |\n| 番型名 | 对对胡 |\n"
SETTLEMENT = """# C 结算

## 绑定

| 项 | 值 |
| --- | --- |
| 番型ID | 1031 |

## 期望结算

| 胡法 | 赢家 | 放铳 | 番型ID列表 | 番型分 | point | 逐座位净分 | 文案 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 自摸 | 0 | — | [1031] | [0] | 1 | 0:3,1:-1,2:-1,3:-1 | |
"""


def test_reconcile_named_fan_overwrites_copied_bind():
    text, note = scenario_settle.reconcile_named_fan(
        SETTLEMENT, SCENARIO, [_fan("大对子", "1016", 2), _fan("平胡", "1031", 0)])
    assert "改为 1016" in note
    assert "| 番型ID | 1016 |" in text
    assert "[1016]" in text
    assert "[2]" in text
    assert "[1031]" not in text


def test_reconcile_named_fan_leaves_unknown_name():
    scenario = SCENARIO.replace("对对胡", "没有这个番")
    text, note = scenario_settle.reconcile_named_fan(
        SETTLEMENT, scenario, [_fan("大对子", "1016", 2)])
    assert text == SETTLEMENT
    assert note == ""


def test_reconcile_named_fan_noop_when_bind_already_matches():
    text, note = scenario_settle.reconcile_named_fan(
        SETTLEMENT.replace("1031", "1016"),
        SCENARIO,
        [_fan("大对子", "1016", 2)])
    assert note == ""
    assert "| 番型ID | 1016 |" in text


def test_refresh_skips_unchanged_yaml(tmp_path, monkeypatch):
    from core import artifacts
    from core.pipeline import flow

    path = tmp_path / "case.yaml"
    flow._write_yaml_if_changed(path, {"a": 1})
    before = path.read_text(encoding="utf-8")

    def forbid_write(*_args, **_kwargs):
        raise AssertionError("内容没变却重写了 yaml")

    monkeypatch.setattr(artifacts, "write_text", forbid_write)
    flow._write_yaml_if_changed(path, {"a": 1})
    assert path.read_text(encoding="utf-8") == before


def test_split_data_messages_keeps_rewrite_as_note():
    notes, errors = split_data_messages([
        "settlement 已按本游 settlement.point=pow2_fan 改写 point/净分",
        "settlement 番型ID 按本游番表 对对胡 改为 1016",
        "已按本阶改什么重写 Action步骤",
        "exact 出稿未过本游 schema，须改 new（CASE_ID=X）",
    ])
    assert len(notes) == 3
    assert len(errors) == 1
    assert "须改 new" in errors[0]
