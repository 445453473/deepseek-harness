import importlib.util
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location("check_routes", Path(__file__).with_name("tool-da-check-routes.py"))
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)


def test_many_to_many_and_exclusions():
    route = {"cards": {"R-X-01": {"modules": ["config", "flow", "proto"], "evidence": "原卡"},
                       "R-X-02": {"modules": [], "excluded": "沿用基线", "evidence": "基线:位置"}}}
    assert tool.check_routes(route, {"R-X-01", "R-X-02"}, {"config", "flow", "proto"}) == []


@pytest.mark.parametrize("route, expected", [
    ({"cards": {}}, "未分流"),
    ({"cards": {"R-X-01": {"modules": ["unknown"], "evidence": "原卡"}}}, "未知模块"),
    ({"cards": {"R-X-01": {"modules": [], "evidence": "原卡"}}}, "排除依据"),
    ({"cards": {"R-X-01": {"modules": ["flow"], "evidence": ""}}}, "依据"),
    ({"cards": {"R-X-01": {"modules": ["flow", "flow"], "evidence": "原卡"}}}, "重复"),
    ({"cards": {"R-X-01": {"modules": ["flow"], "evidence": "原卡", "pending": "待确认"}}}, "未决"),
    ({"cards": {"R-X-01": {"modules": ["flow"], "evidence": "原卡", "message": "MsgX"}}}, "字段"),
])
def test_invalid_routes(route, expected):
    assert any(expected in issue for issue in tool.check_routes(route, {"R-X-01"}, {"flow"}))


def test_unknown_cards_and_invalid_structure():
    route = {"cards": {"R-X-02": {"modules": ["flow"], "evidence": "原卡"}}}
    errors = tool.check_routes(route, {"R-X-01"}, {"flow"})
    assert any("R-X-01" in x for x in errors)
    assert any("R-X-02" in x for x in errors)
    assert tool.check_routes({"cards": []}, {"R-X-01"}, {"flow"})


def test_cli_uses_delivered_cards_not_original_source(tmp_path, monkeypatch):
    import sys
    source = tmp_path / "source"
    source.mkdir()
    (source / "stage.md").write_text("# ST-001 阶段\n#### R-X-01 规则\n", encoding="utf-8")
    tool.cards.copy_source(source, tmp_path / "1-spec")
    (source / "stage.md").unlink()
    source.rmdir()
    route = tmp_path / "routes.yaml"
    route.write_text("cards:\n  R-X-01: {modules: [flow, proto], evidence: 原卡}\n", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["check", "--module-dir", str(tmp_path), "--routes", str(route), "--modules", "flow,proto"])
    assert tool.main() == 0
