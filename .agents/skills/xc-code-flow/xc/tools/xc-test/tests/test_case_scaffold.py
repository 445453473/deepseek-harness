# -*- coding: utf-8 -*-
"""cases scaffold：基座全覆盖 + 派生维表；功能差 → new；fan-match/baseline 种子。"""
from __future__ import annotations

import pytest

from core import artifacts, paths
from core.pipeline import case_scaffold, docs, flow, gates, ids
from tests.test_pipeline_flow import (
    BASE,
    BASELINE_DRAW,
    CASE_HEAD,
    M,
    REQS,
    UPSTREAM,
    write_reqs,
)
from tests.test_pipeline_flow import module  # noqa: F401


def _patch_assets_tail(module_id: str = M) -> None:
    path = paths.sources(module_id, "assets.yaml")
    doc = artifacts.read_yaml_or(path, None) or {}
    gd = doc.setdefault("game_def", {})
    caps = gd.setdefault("capabilities", {})
    caps["kong"] = {"draw": {"from": "tail", "choose": True, "pool": 2, "refill": 1}}
    caps.setdefault("action", {}).setdefault("switches", {})["chi"] = "chi_pai"
    artifacts.write_yaml(path, doc)


def test_scaffold_covers_base_cards_and_derived_dims(module):
    # 覆盖显式派生，逼出种子；有卡应迁 base，派生可为 0
    write_reqs([
        "| REQ-OP-NJ-DRAW-01 | 操作 | OP-NJ-DRAW | main-chain | — | 摸牌出牌过 | — | — | — | — | — | 摸打 | — | FLOW | 1-spec R-DRAW-01 | 派生 | in |",
        "| REQ-OP-NJ-CHI-01 | 操作 | OP-NJ-CHI | main-chain | — | 单吃与不可吃 | — | — | — | — | — | 吃 | 仅上家 | POS,BND | 1-spec R-CHI-01 | 派生 | in |",
    ])
    _patch_assets_tail()
    for p in (paths.base_cases_md(M), paths.derived_cases_md(M), paths.cases_md(M)):
        if p.is_file():
            p.unlink()
    out = case_scaffold.write(M, force=True)
    assert out["base_rows"] >= 1
    assert out.get("tips"), "有卡迁 base 应有 tips"
    cases, probs = docs.read_cases(M)
    assert not probs
    refs = {c["kb_ref"] for c in cases if c["source"] == "base"}
    ctx = gates.Ctx(M)
    for card in ctx.base_cards():
        assert card["case_id"] in refs
    # 有卡种子进 base，不留派生+exact
    assert not any(c["source"] == "derived" and c["kb_match"] == "exact" for c in cases)
    assert any(c["kb_ref"] == BASELINE_DRAW and c["source"] == "base" and c["case_status"] == "in"
               for c in cases)


def test_scaffold_module_delta_keeps_inventory_exact_not_adapt(module):
    """模块规则差分不产 -M01；库存行仍 exact，提示派生 new。"""
    write_reqs(REQS)
    _patch_assets_tail()
    cat = artifacts.read_json(paths.sources(M, "kb-catalog.json"))
    cat["cases"].append({
        "case_id": "NJ-GANG-TEST-018", "base": BASE, "feature": "operation",
        "kb_path": "x", "summary": "流局-末局杠补 牌墙余2 直杠补",
    })
    artifacts.write_json(paths.sources(M, "kb-catalog.json"), cat)
    for p in (paths.base_cases_md(M), paths.derived_cases_md(M)):
        if p.is_file():
            p.unlink()
    case_scaffold.write(M, force=True)
    cases, _ = docs.read_cases(M)
    hit = next(c for c in cases if c["kb_ref"] == "NJ-GANG-TEST-018")
    assert hit["kb_match"] == "exact"
    assert hit["case_id"] == "NJ-GANG-TEST-018"
    assert "派生 new" in (hit.get("basis") or "")


def test_scaffold_skips_parent_when_game_has_same_name_function(module):
    write_reqs(REQS)
    _patch_assets_tail()
    cat = artifacts.read_json(paths.sources(M, "kb-catalog.json"))
    cat["cases"].append({
        "case_id": "NJ-GANG-012", "base": BASE, "feature": "operation",
        "kb_path": "x", "summary": "直杠", "use": "吃碰杠操作-吃碰杠选择",
    })
    cat["cases"].append({
        "case_id": "YN-GANG-012", "base": M, "feature": "operation",
        "kb_path": "y", "summary": "墙尾选补",
        "use": "吃碰杠操作-吃碰杠选择：直杠后从墙尾两张里选补",
    })
    cat["cases"].append({
        "case_id": "NJ-GANG-099", "base": BASE, "feature": "operation",
        "kb_path": "z", "summary": "另一张单杠", "use": "杠操作-单杠选择",
    })
    artifacts.write_json(paths.sources(M, "kb-catalog.json"), cat)
    for p in (paths.base_cases_md(M), paths.derived_cases_md(M)):
        if p.is_file():
            p.unlink()
    case_scaffold.write(M, force=True)
    cases, probs = docs.read_cases(M)
    assert not probs
    refs = {c["kb_ref"] for c in cases if c["source"] == "base"}
    assert "NJ-GANG-012" not in refs
    assert "NJ-GANG-099" in refs


def test_scaffold_refuses_without_force_if_exists(module):
    write_reqs(REQS)
    artifacts.write_text(paths.base_cases_md(M), CASE_HEAD)
    artifacts.write_text(paths.derived_cases_md(M), CASE_HEAD)
    with pytest.raises(case_scaffold.ScaffoldError):
        case_scaffold.write(M, force=False)


def test_scaffold_start_fan_fan_match_diff_becomes_new(module, monkeypatch):
    """fan-match 组合有差 → 派生 new，可 based_on 近邻；不产 -M01。"""
    write_reqs([
        "| REQ-OP-NJ-DRAW-01 | 操作 | OP-NJ-DRAW | main-chain | — | 摸牌出牌过 | 摸打 | — | FLOW | 1-spec R-DRAW-01 | in |",
        "| REQ-FAN-NJ-PINGHU-01 | 番型 | FAN-NJ-PINGHU | main-chain | — | 平胡 | FB | shape=3n2; shun>=1 | — | new | — | 平胡 | — | POS | hld_fan#平胡 | 派生 | in |",
    ])
    from tests.test_pipeline_flow import sync_ladder
    sync_ladder()
    cat = artifacts.read_json(paths.sources(M, "kb-catalog.json"))
    if not any(r.get("case_id") == "NJ-FAN-PINGHU" for r in cat["cases"]):
        cat["cases"].append({
            "case_id": "NJ-FAN-PINGHU", "base": BASE, "feature": "fan", "kb_path": "x",
            "summary": "平胡",
        })
        artifacts.write_json(paths.sources(M, "kb-catalog.json"), cat)
    import core.pipeline.case_scaffold as cs
    monkeypatch.setattr(cs, "_fan_match_map", lambda _m: {
        "REQ-FAN-NJ-PINGHU-01": {"match": "adapt", "kb_ref": "NJ-FAN-PINGHU", "diff_text": "src: x→y"},
    })
    for p in (paths.base_cases_md(M), paths.derived_cases_md(M)):
        if p.is_file():
            p.unlink()
    case_scaffold.write(M, force=True)
    cases, _ = docs.read_cases(M)
    fan = next(c for c in cases if c.get("req_id") == "REQ-FAN-NJ-PINGHU-01")
    assert fan["kb_match"] == "new"
    assert fan["source"] == "derived"
    assert fan.get("based_on") in ("NJ-FAN-PINGHU", "—") or "based_on" in (fan.get("basis") or "")
    assert not str(fan.get("case_id") or "").endswith("-M01")


def test_own_card_not_adapted_and_parent_mirror_dropped(module):
    write_reqs(REQS)
    _patch_assets_tail()
    cat = artifacts.read_json(paths.sources(M, "kb-catalog.json"))
    cat["cases"].append({
        "case_id": "NJ-GANG-OWN-1", "base": BASE, "feature": "operation",
        "kb_path": "x", "summary": "直杠",
    })
    cat["cases"].append({
        "case_id": "YN-OP-OWN-1", "base": M, "feature": "operation",
        "kb_path": "y", "summary": "直杠已按本游写成",
        "mirror_of": "%s/NJ-GANG-OWN-1" % BASE,
    })
    artifacts.write_json(paths.sources(M, "kb-catalog.json"), cat)
    for p in (paths.base_cases_md(M), paths.derived_cases_md(M)):
        if p.is_file():
            p.unlink()
    case_scaffold.write(M, force=True)
    cases, probs = docs.read_cases(M)
    assert not probs
    refs = {c["kb_ref"] for c in cases if c["source"] == "base"}
    assert "NJ-GANG-OWN-1" not in refs
    # 99001 没有自己的知识库配置，库存链不含模块号，本卡不进基座行；父卡被镜像剔除即可。


def test_hung_boundary_card_seeds_that_dim(module):
    write_reqs(REQS + [
        "| REQ-OP-NJ-LIAN-GANG-01 | 操作 | OP-NJ-LIAN-GANG | main-chain | — | 连杠 | 连杠 | — | MULTI,BND | 1-spec R-DRAW-01 | in |",
    ])
    from tests.test_pipeline_flow import sync_ladder
    sync_ladder()
    cat = artifacts.read_json(paths.sources(M, "kb-catalog.json"))
    cat["cases"].append({
        "case_id": "NJ-GANG-LIAN", "base": M, "feature": "operation", "kb_path": "x",
        "summary": "连杠", "stage_id": "OP-NJ-LIAN-GANG", "boundary": "MULTI",
        "map_status": "active", "standard_example": True,
    })
    artifacts.write_json(paths.sources(M, "kb-catalog.json"), cat)
    for p in (paths.base_cases_md(M), paths.derived_cases_md(M)):
        if p.is_file():
            p.unlink()
    case_scaffold.write(M, force=True)
    cases, _ = docs.read_cases(M)
    hit = next(c for c in cases if c.get("kb_ref") == "NJ-GANG-LIAN")
    assert hit["kb_match"] == "exact" and hit["source"] in ("base", "reuse")
    assert hit["case_id"] == "NJ-GANG-LIAN"


def test_cross_stage_copy_detected(monkeypatch, tmp_path):
    from core.pipeline import data as data_mod
    src = tmp_path / "scenario.md"
    src.write_text("### Action步骤\n\n```text\n1 A: play=1万\n```\n", encoding="utf-8")
    monkeypatch.setattr("core.pipeline.docs.read_cases",
                        lambda _m: ([{"case_id": "SRC-01", "stage_id": "OP-OTHER"}], []))
    monkeypatch.setattr(data_mod.paths, "case_scenario", lambda *_a, **_k: src)
    case = {"based_on": "SRC-01", "stage_id": "OP-MINE", "kb_match": "new", "source": "派生"}
    assert "跨阶照抄" in data_mod.cross_stage_copy("m", case, src.read_text(encoding="utf-8"))
    assert data_mod.cross_stage_copy("m", {**case, "kb_match": "exact"}, src.read_text(encoding="utf-8")) == ""
    assert data_mod.cross_stage_copy("m", {**case, "stage_id": "OP-OTHER"}, src.read_text(encoding="utf-8")) == ""
    monkeypatch.setattr(data_mod, "stage_purpose", lambda *_a, **_k: "漏碰：放过后再出同面无碰窗")
    monkeypatch.setattr(data_mod, "bound_card", lambda *_a, **_k: None)
    judged = data_mod.cross_stage_copy("m", case, src.read_text(encoding="utf-8"))
    assert "用途未匹配" in judged and "跨阶照抄" not in judged
    monkeypatch.setattr(data_mod, "bound_card", lambda *_a, **_k: {"case_id": "NJ-LOU-001", "kb_path": "x"})
    assert data_mod.cross_stage_copy("m", case, src.read_text(encoding="utf-8")) == ""


def test_scaffold_base_neg_from_index_boundary(module):
    write_reqs(REQS)
    _patch_assets_tail()
    cat = artifacts.read_json(paths.sources(M, "kb-catalog.json"))
    if not any(r.get("case_id") == "NJ-CHI-011" for r in cat["cases"]):
        cat["cases"].append({
            "case_id": "NJ-CHI-011", "base": BASE, "feature": "operation", "kb_path": "x",
            "summary": "下家弃牌不可吃", "boundary": "负向",
        })
        artifacts.write_json(paths.sources(M, "kb-catalog.json"), cat)
    for p in (paths.base_cases_md(M), paths.derived_cases_md(M)):
        if p.is_file():
            p.unlink()
    case_scaffold.write(M, force=True)
    cases, _ = docs.read_cases(M)
    hit = next((c for c in cases if c.get("kb_ref") == "NJ-CHI-011" and c["source"] == "base"), None)
    if hit is None:
        pytest.skip("本基座无 NJ-CHI-011")
    assert hit["dimension"] == "POS"
