"""配置引用只核对已交付的编号卡或声明的基线依据。"""
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("config_check", Path(__file__).with_name("tool-da-check-config-spec.py"))
impl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(impl)


def test_card_references_are_checked_against_delivery():
    docs = [{"cards": [{"id": "R-X-01"}]}]
    assert impl.config_source_issues({"items": [{"atoms": ["R-X-01"]}]}, docs) == []
    issues = impl.config_source_issues({"items": [{"atoms": ["R-X-02"]}]}, docs)
    assert any("R-X-02" in issue for issue in issues)


def test_missing_and_invalid_sources_are_rejected():
    docs = [{"cards": [{"id": "R-X-01"}]}]
    assert impl.config_source_issues({"items": [{"atoms": "R-X-01"}]}, docs)
    assert impl.config_source_issues({"items": [{"atoms": []}]}, docs)
    assert impl.config_source_issues({"excluded": [{"atoms": ["R-X-01"]}]}, docs)
    assert not impl.config_source_issues({"items": [{"atoms": [], "baseline_evidence": "代码:位置"}]}, docs)


def test_unnumbered_config_rows_are_not_a_requirement_source():
    row = {"path": "阶段.md", "table_line": 3, "line": 5, "item": "人数", "scope": "本局"}
    docs = [{"cards": [], "config": [row]}]
    data = {"items": [{"atoms": [], "source_rows": [row]}]}
    assert any("配置来源" in issue for issue in impl.config_source_issues(data, docs))
    wrong = dict(row, line=6)
    issues = impl.config_source_issues({"items": [{"atoms": [], "source_rows": [wrong]}]}, docs)
    assert any("未知配置来源" in issue for issue in issues)
    assert impl.config_source_issues({"items": []}, docs) == []
    assert any("配置来源" in issue for issue in impl.config_source_issues({"excluded": [{"atoms": [], "source_rows": [row], "reason": "基线承接"}]}, docs))
