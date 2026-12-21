# -*- coding: utf-8 -*-
"""全局消费面 / kb_id 唯一 / warn：CONSUME + catalog 门禁。"""
from __future__ import annotations

from core import kb_catalog, paths


def test_consume_doc_written_and_fresh():
    assert kb_catalog.check() == []
    path = paths.KB_ROOT / kb_catalog.CONSUME_DOC
    assert path.is_file()
    text = path.read_text(encoding="utf-8")
    assert "operation/rules/catalog.md" in text
    assert "fan/rules/families.md" in text
    assert "ladder-list.md" in text
    assert "req-coverage.md" in text
    # 与学习脊柱对齐：CONSUME 是附录，不是入口
    assert "附录" in text
    assert "学习脊柱" in text
    assert "差分行" in text


def test_sources_input_paths_include_ladder_and_vocab():
    import inspect
    from core import sources as sources_mod
    src = inspect.getsource(sources_mod._input_paths)
    for name in ("ladder-list.md", "taxonomy.md", "req-coverage.md",
                 "fan-stages.md", "operation-stages.md", "composition-vocab.md"):
        assert name in src, name
    ladder = paths.ladder_common_dir()
    assert (ladder / "req-coverage.md").is_file()
    assert (ladder / "fan-stages.md").is_file()
    assert (paths.KB_ROOT / "_common" / "fan" / "composition-vocab.md").is_file()


def test_global_case_id_unique_on_live_kb():
    assert kb_catalog.global_case_id_problems() == []


def test_global_case_id_collision_is_red(tmp_path, monkeypatch):
    root = tmp_path / "kb"
    for base, cid in (("77001", "XX-DRAW-001"), ("77002", "XX-DRAW-001")):
        b = root / base
        (b / "operation" / "data").mkdir(parents=True)
        (b / "test-config.yaml").write_text("players: [4]\n", encoding="utf-8")
        (b / "operation" / "index.md").write_text("# x\n", encoding="utf-8")
        (b / "operation" / "data" / ("%s.md" % cid)).write_text("# %s\n" % cid, encoding="utf-8")
    monkeypatch.setattr(paths, "KB_ROOT", root)
    monkeypatch.setattr(kb_catalog, "case_rows", lambda: [
        {"base": "77001", "feature": "operation", "case_id": "XX-DRAW-001",
         "kb_path": "77001/operation/data/XX-DRAW-001.md"},
        {"base": "77002", "feature": "operation", "case_id": "XX-DRAW-001",
         "kb_path": "77002/operation/data/XX-DRAW-001.md"},
    ])
    probs = kb_catalog.global_case_id_problems()
    assert any("全局 kb_id 冲突" in p and "XX-DRAW-001" in p for p in probs), probs


def test_live_kb_hygiene_no_unmapped_or_identical_warn():
    """挂阶外卡须登记「未挂」；同名同功能的重复卡须删除。live 应无这两类 warn。"""
    warns = kb_catalog.warnings()
    assert not any("未挂 ladder-map" in w for w in warns), warns
    assert not any("identical" in w for w in warns), warns


def test_filter_only_when_name_and_function_match():
    """杠的功能项不同则不过滤；同名且同功能再进来才并成 identical。"""
    from features.operation.catalog import collapse_same_function, split_name_function

    assert split_name_function("吃碰杠操作-吃碰杠选择：直杠后从墙尾两张里选补") == (
        "吃碰杠操作-吃碰杠选择", "直杠后从墙尾两张里选补")
    assert split_name_function("杠操作-单杠选择：补杠被抢杠胡")[1] == "补杠被抢杠胡"
    assert split_name_function("杠操作-单杠选择：有杠权直接出牌")[1] == "有杠权直接出牌"
    assert split_name_function("杠操作-单杠选择") == ("杠操作-单杠选择", "")
    assert split_name_function("杠操作-单杠选择:有杠权直接出牌") == (
        "杠操作-单杠选择", "有杠权直接出牌")

    kept = collapse_same_function([
        {"action": "gang", "dimension": "杠操作-单杠选择：补杠被抢杠胡", "buttons": "{碰}",
         "representative_case": "YN-GANG-013", "relation": "unique",
         "group": [{"base": "42355", "case_id": "YN-GANG-013", "mode": "none"}]},
        {"action": "gang", "dimension": "杠操作-单杠选择：有杠权直接出牌", "buttons": "{杠}",
         "representative_case": "YN-GANG-016", "relation": "unique",
         "group": [{"base": "42355", "case_id": "YN-GANG-016", "mode": "none"}]},
        {"action": "gang", "dimension": "吃碰杠操作-吃碰杠选择：直杠后从墙尾两张里选补",
         "buttons": "{吃,碰,杠,胡}", "representative_case": "YN-GANG-012", "relation": "unique",
         "group": [{"base": "42355", "case_id": "YN-GANG-012", "mode": "none"}]},
    ])
    assert len(kept) == 3
    assert {r["relation"] for r in kept} == {"unique"}

    filtered = collapse_same_function(kept + [{
        "action": "gang", "dimension": "杠操作-单杠选择：补杠被抢杠胡", "buttons": "{杠,过}",
        "representative_case": "YN-GANG-099", "relation": "unique",
        "group": [{"base": "42355", "case_id": "YN-GANG-099", "mode": "none"}],
    }])
    robbed = [r for r in filtered if "补杠被抢杠胡" in r["dimension"]]
    assert len(robbed) == 1 and robbed[0]["relation"] == "identical"
    assert {g["case_id"] for g in robbed[0]["group"]} == {"YN-GANG-013", "YN-GANG-099"}
    assert len(filtered) == 3

    from features.operation.catalog import operation_rows
    rows, _probs = operation_rows()
    hit = {}
    for row in rows:
        for g in row["group"]:
            if g["case_id"] in ("YN-GANG-012", "YN-GANG-013", "YN-GANG-016"):
                hit[g["case_id"]] = row
    assert set(hit) == {"YN-GANG-012", "YN-GANG-013", "YN-GANG-016"}
    fns = {split_name_function(hit[c]["dimension"])[1] for c in hit}
    assert fns == {"直杠后从墙尾两张里选补", "补杠被抢杠胡", "有杠权直接出牌"}
    assert all(len(hit[c]["group"]) == 1 for c in hit)


def test_warnings_unmapped_without_deferred(monkeypatch):
    monkeypatch.setattr(kb_catalog, "_deferred_case_ids", lambda: set())
    monkeypatch.setattr(kb_catalog, "case_rows", lambda: [
        {"base": "10001", "feature": "operation", "case_id": "XX-UNMAPPED",
         "kb_path": "10001/operation/data/XX-UNMAPPED.md"},
    ])
    monkeypatch.setattr(kb_catalog, "build_parts", lambda: ({}, {"operation_dimensions": []}, []))
    warns = kb_catalog.warn_items()
    assert any("未挂 ladder-map" in w and "XX-UNMAPPED" in w for w in warns), warns


def test_lou_jin_gap_states_use_and_drops_missing_refs():
    """缺口必须写用途；参考编号没有卡就不能当成匹配结果。"""
    from core import paths
    doc = kb_catalog.ladder_map(paths.base_dir("10001") / "operation")
    gap = next(g for g in doc["gaps"] if g["stage_id"] == "OP-NJ-LOU-JIN")
    assert gap["use"].startswith("漏碰")
    assert gap["refs"] == []
    assert not any("缺口参考用例无卡" in p and "OP-NJ-LOU-JIN" in p for p in kb_catalog.ladder_map_problems())


def test_use_match_requires_name_and_function():
    from core.pipeline import case_scaffold
    assert case_scaffold.use_matches("杠操作-单杠选择：补杠被抢杠胡", "杠操作-单杠选择：补杠被抢杠胡")
    assert case_scaffold.use_matches("漏碰", "漏碰")
    assert not case_scaffold.use_matches("杠操作-单杠选择", "杠操作-单杠选择：补杠被抢杠胡")
    assert not case_scaffold.use_matches("杠操作-单杠选择：有杠权直接出牌", "杠操作-单杠选择：补杠被抢杠胡")
    assert not case_scaffold.use_matches("漏碰", "漏碰：放过后再出同面无碰窗")
    assert not case_scaffold.use_matches("碰操作-单碰选择", "漏碰：放过后再出同面无碰窗")
    # 复合缺口用途：卡对上任一段即命中
    compound = "漏碰：放过后再出同面无碰窗；吃碰满两次后第三次无吃碰"
    assert case_scaffold.use_matches("漏碰：放过后再出同面无碰窗", compound)
    assert case_scaffold.use_matches("吃碰满两次后第三次无吃碰", compound)
    assert not case_scaffold.use_matches("碰操作-单碰选择：普通碰", compound)


def test_add_skips_existing_name_and_function(monkeypatch):
    from core.pipeline import flow
    monkeypatch.setattr("core.kb_catalog.case_rows", lambda: [
        {"base": "42355", "feature": "operation", "case_id": "YN-GANG-013",
         "use": "杠操作-单杠选择：补杠被抢杠胡"},
        {"base": "42355", "feature": "operation", "case_id": "YN-GANG-016",
         "use": "杠操作-单杠选择：有杠权直接出牌"},
    ])
    assert flow.same_function_owner(
        "operation", "杠操作-单杠选择：补杠被抢杠胡", "YN-GANG-099") == "42355/YN-GANG-013"
    assert flow.same_function_owner(
        "operation", "杠操作-单杠选择：有杠权直接出牌", "YN-GANG-016") == ""
    assert flow.same_function_owner("operation", "杠操作-单杠选择", "X") == ""
    assert flow.same_function_owner(
        "operation", "吃碰杠操作-吃碰杠选择：直杠后从墙尾两张里选补", "X") == ""


def test_add_skips_same_fan_name_and_rule():
    from core.pipeline import flow
    fan = (
        "## 语义定义\n\n| 项 | 值 |\n| --- | --- |\n| 番型名 | 清七对 |\n\n"
        "## 验什么\n\nA 自摸：七对∧清一色∧无财∧门清；结算出现清七对\n"
    )
    assert flow.same_function_owner("fan", fan, "YN-FAN-NEW") == "10001/NJ-FAN-QINGQIDUI"
    changed = fan.replace("七对∧清一色∧无财∧门清", "七对∧混色")
    assert flow.same_function_owner("fan", changed, "YN-FAN-NEW") == ""


def test_stale_consume_fails_check(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "KB_ROOT", tmp_path)
    (tmp_path / "_common").mkdir(parents=True)
    (tmp_path / kb_catalog.CONSUME_DOC).write_text("# stale\n", encoding="utf-8")
    monkeypatch.setattr(kb_catalog, "build_parts", lambda: ({}, {}, []))
    monkeypatch.setattr(kb_catalog, "case_rows", lambda: [])
    monkeypatch.setattr(kb_catalog, "ladder_map_problems", lambda: [])
    monkeypatch.setattr(kb_catalog, "format_problems", lambda: [])
    monkeypatch.setattr(kb_catalog, "global_case_id_problems", lambda rows=None: [])
    probs = kb_catalog.check()
    assert any("目录文档未更新" in p and "CONSUME.md" in p for p in probs), probs
