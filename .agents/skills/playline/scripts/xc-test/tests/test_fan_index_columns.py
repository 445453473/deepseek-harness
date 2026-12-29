# -*- coding: utf-8 -*-
"""fan index 去番型ID列：schema / KB 表头 / 与 data 语义键一致。"""
from pathlib import Path

from adapters import feature_rules, kb
from core import markdown, paths
from tests.kb_env import LIVE_BASES


def test_fan_index_columns_have_semantic_key_not_fan_id():
    pack = feature_rules.load("10001", "fan")
    cols = list((pack.get("rules") or {}).get("schema", {}).get("index_columns") or [])
    assert cols == ["用例ID", "模式", "语义键", "番型名", "胡法", "边界"]
    assert "番型ID" not in cols


def test_kb_fan_indexes_match_schema_and_data_semantic_key():
    pack = feature_rules.load("10001", "fan")
    cols = list((pack.get("rules") or {}).get("schema", {}).get("index_columns") or [])
    assert LIVE_BASES, "live KB 无游戏基座"
    for base in LIVE_BASES:
        cases, problems = kb._parse_index(base, "fan", pack)
        assert not any("列须为" in p for p in problems), problems
        assert cases
        for case in cases:
            assert list(case.extra.keys())[:6] == cols or set(cols) <= set(case.extra)
            data = paths.base_dir(base) / "fan" / "data" / ("%s.md" % case.case_id)
            assert data.is_file(), case.case_id
            kv = markdown.kv_table(markdown.section_text(data.read_text(encoding="utf-8"), "语义定义"))
            assert case.extra.get("语义键") == kv.get("语义键"), case.case_id
            assert "番型ID" not in case.extra or not str(case.extra.get("番型ID") or "").strip()


def test_audit_script_finds_no_unified_cards_on_live_kb():
    from scripts import audit_kb_unified_cards as audit
    hits = audit.iter_hits(None, "fan")
    assert hits == [], "live KB 仍有一体卡: %s" % [
        "%s/%s" % (h.base, h.case_id) for h in hits]


def test_audit_script_splits_unified_fixture(tmp_path, monkeypatch):
    from scripts import audit_kb_unified_cards as audit
    from features.fan import scenario_settle

    base = "99001"
    feature = "fan"
    kb_root = tmp_path / "kb"
    data = kb_root / base / feature / "data"
    data.mkdir(parents=True)
    card = data / "T-FAN-001.md"
    body = (
        "# T-FAN-001 平胡\n\n## 语义定义\n\n| 项 | 值 |\n| --- | --- |\n"
        "| 用例ID | T-FAN-001 |\n| 番型ID | 1000 |\n| 语义键 | pinghu |\n| 番型名 | 平胡 |\n\n"
        "## 期望结算\n\n| 胡法 | 赢家 | 放铳 | 番型ID列表 | 番型分 | point | 逐座位净分 | 文案 |\n"
        "| --- | --- | --- | --- | --- | --- | --- | --- |\n"
        "| 自摸 | 0 | — | [1000] | [1] | 1 | 0:3,1:-1,2:-1,3:-1 | x |\n\n"
        "## 断言\n\nsettlement_full\n"
    )
    card.write_text(body, encoding="utf-8")
    monkeypatch.setattr(paths, "KB_ROOT", kb_root)
    monkeypatch.setattr(paths, "base_dir", lambda b: kb_root / str(b))
    monkeypatch.setattr(
        paths, "kb_settlement",
        lambda b, f, c: kb_root / str(b) / f / "settlement" / ("%s.md" % c))
    monkeypatch.setattr(
        paths, "kb_scenario",
        lambda b, f, c: kb_root / str(b) / f / "data" / ("%s.md" % c))

    hits = audit.iter_hits([base], feature)
    assert len(hits) == 1 and hits[0].can_split
    msgs = audit.apply_split(hits[0])
    assert any(m.startswith("wrote") for m in msgs)
    scenario = card.read_text(encoding="utf-8")
    settle = (kb_root / base / feature / "settlement" / "T-FAN-001.md").read_text(encoding="utf-8")
    assert scenario_settle.scenario_bind_problems(scenario) == []
    assert "| 番型ID |" not in scenario
    assert "期望结算" not in [ln[3:].strip() for ln in scenario.splitlines() if ln.startswith("## ")]
    assert "| 番型ID | 1000 |" in settle
    assert "## 期望结算" in settle
    assert (data / ".unified-bak" / "T-FAN-001.md").is_file()


def test_resolve_fan_id_uses_column_then_upstream_id():
    from features.fan import scenario_settle

    rows = [
        {"上游ID": "hld_fan#1031", "名称": "平胡", "fan_id": "1031"},
        {"上游ID": "hld_fan#1004", "名称": "混七对", "fan_id": ""},
    ]
    cited = [{"stage_ids": ["S1"], "source": "hld_fan#1004", "name": "平胡"}]
    assert scenario_settle.resolve_fan_id(rows, cited, stage_id="S1", fan_name="平胡") == "1004"
    assert scenario_settle.resolve_fan_id(rows, [], fan_name="平胡") == "1031"
    assert scenario_settle.resolve_fan_id(rows, [], fan_name="") == ""


def test_stamp_bind_id_fills_blank_and_keeps_existing():
    from features.fan import scenario_settle

    blank = "| 番型ID |  |\n"
    assert "| 番型ID | 1031 |" in scenario_settle.stamp_bind_id(blank, "1031")
    filled = "| 番型ID | 1000 |\n"
    assert scenario_settle.stamp_bind_id(filled, "1031") == filled


def test_bind_from_upstream_stamps_named_case(monkeypatch):
    from core.pipeline import docs
    from features.fan import scenario_settle

    rows = [{"上游ID": "hld_fan#1031", "名称": "平胡", "fan_id": "1031"}]
    monkeypatch.setattr(docs, "read_upstream", lambda module: (rows, []))
    monkeypatch.setattr(docs, "read_requirements", lambda module: ([], []))
    scenario = "## 语义定义\n\n| 项 | 值 |\n| --- | --- |\n| 番型名 | 平胡 |\n"
    settlement = "# C 结算\n\n## 绑定\n\n| 项 | 值 |\n| --- | --- |\n| 番型ID |  |\n"
    out = scenario_settle.bind_from_upstream("m", {"stage_id": "S", "case_id": "C"}, settlement, scenario)
    assert "| 番型ID | 1031 |" in out
