# -*- coding: utf-8 -*-
"""用例范围：基座全覆盖 / 需求冲突排除 / 全局复用 / 阶梯派生；知识库批次 KB-OP / KB-FAN。"""
from __future__ import annotations

import pytest

from core import artifacts, paths
from core.pipeline import data as data_mod
from core.pipeline import flow, gates, ids
from tests.test_pipeline_flow import (
    BASE, BASELINE_DRAW, CASES, M, REQS, items, kb_catalog, write_cases, write_reqs,
)
from tests.test_pipeline_flow import module  # noqa: F401  (fixture)

BASE_REQ = ("| REQ-OP-MOPAI-01 | 操作 | — | main-chain | — | 摸牌出牌过 | — | — | — | — | — | 摸打 | — | FLOW "
            "| 1-spec R-DRAW-01 | 基座 | in |")
KB_DRAW = ("| %s | 基座 | in | REQ-OP-MOPAI-01 | 操作 | — | — | 摸打 | — | FLOW | — | exact | %s | — | — |"
           % (BASELINE_DRAW, BASELINE_DRAW))


def _case_check():
    out = flow.check(M)
    return out, artifacts.read_json(paths.layer_check(M, "4-case"))


def _kb_setup(kb_rows):
    write_reqs([BASE_REQ, REQS[1]])
    write_cases(kb_rows + [CASES[1].replace("OP-NJ-DRAW-FLOW-01", "GD-DRAW-001"), CASES[2]])


def _foreign_card() -> str:
    for r in kb_catalog.case_rows():
        if str(r.get("base")) != BASE and r.get("feature") == "operation" and r.get("kb_path"):
            return r["case_id"]
    pytest.skip("无他基座操作卡（base-only 预期）")


def test_ids_kb_case_rules():
    assert ids.kb_case_id_problem(BASELINE_DRAW, BASELINE_DRAW, "exact") == ""
    assert "禁止" in ids.kb_case_id_problem(BASELINE_DRAW + "-M01", BASELINE_DRAW, "exact")
    assert "多卡" in ids.kb_case_id_problem("X", "GD-A-001+GD-B-002", "exact")
    assert ids.is_batch("KB-OP") and ids.stage_type("KB-FAN") == "FAN"


def test_base_cover_requires_every_base_card(module):
    write_reqs([BASE_REQ, REQS[1]])
    write_cases([KB_DRAW, CASES[1].replace("OP-NJ-DRAW-FLOW-01", BASELINE_DRAW), CASES[2]], base=[])
    _, check = _case_check()
    assert "base_cover" in {r for _, r in items(check)}


def test_excluded_needs_basis_and_only_base(module):
    foreign = _foreign_card()
    _kb_setup([KB_DRAW])
    p = paths.base_cases_md(M)
    text = artifacts.read_text(p)
    line = next(l for l in text.splitlines() if "| 基座 | excluded |" in l)
    text = text.replace(line, line.replace("| 测试不纳入 |", "| — |"))
    text += "| %s | 复用 | excluded | REQ-OP-NJ-CHI-01 | 操作 | — | — | x | — | POS | — | exact | %s | — | — | 冲突 |\n" % (
        foreign, foreign)
    artifacts.write_text(p, text)
    _, check = _case_check()
    got = items(check)
    assert (line.split("|")[1].strip(), "excluded") in got
    assert (foreign, "excluded") in got or (foreign, "status") in got


def test_reuse_rejects_adapt_and_m_suffix(module):
    foreign = _foreign_card()
    _kb_setup([KB_DRAW,
               "| %s-M01 | 复用 | in | REQ-OP-NJ-CHI-01 | 操作 | — | — | x | — | POS | — | adapt | %s | — | 类似 |"
               % (foreign, foreign),
               "| GD-PENG-001-M01 | 复用 | in | REQ-OP-NJ-CHI-01 | 操作 | — | — | x | — | POS | — | adapt | GD-PENG-001 "
               "| 改配置 | 类似 |"])
    _, check = _case_check()
    got = items(check)
    assert (foreign + "-M01", "kb_match") in got or (foreign + "-M01", "id") in got
    assert ("GD-PENG-001-M01", "kb_match") in got or ("GD-PENG-001-M01", "id") in got or ("GD-PENG-001-M01", "kb_ref") in got


def test_kb_case_rejects_stage_anchor(module):
    _kb_setup([KB_DRAW.replace("| 操作 | — | — | 摸打 |", "| 操作 | OP-NJ-DRAW | 是 | 摸打 |")])
    _, check = _case_check()
    assert (BASELINE_DRAW, "kb_stage") in items(check)


def test_batch_draft_copies_exact_card_and_gates(module):
    _kb_setup([KB_DRAW])
    out = flow.check(M)
    assert out["gates"]["plan_ready"] == "pass", artifacts.read_json(paths.layer_check(M, "5-plan"))
    flow.draft(M, ["KB-OP"])
    ctx = gates.Ctx(M)
    data = paths.case_scenario(M, "KB-OP", BASELINE_DRAW)
    assert artifacts.read_text(data) == artifacts.read_text(data_mod.kb_card(ctx.cases_by_id[BASELINE_DRAW]))
    assert not paths.case_index(M, "KB-OP", BASELINE_DRAW).is_file(), "exact 不写 index.md"
    flow.check(M)
    sc = artifacts.read_json(paths.runtime_stage(M, "KB-OP", "check.json"))
    assert sc["gates"]["spec_ready"]["status"] == "pass", sc
    artifacts.write_text(data, artifacts.read_text(data) + "\n改了\n")
    flow.check(M)
    sc = artifacts.read_json(paths.runtime_stage(M, "KB-OP", "check.json"))
    st = sc["gates"]["data_ready"]["items"] if "data_ready" in sc["gates"] else []
    assert any("知识库卡" in i["detail"] for i in st + sc["gates"]["spec_ready"]["items"]), sc


def test_limits_skips_kb_case(module):
    _kb_setup([KB_DRAW])
    flow.check(M)
    doc = flow.limits(M, BASELINE_DRAW, {})
    assert doc["status"] == "skipped"
    assert doc["problems"] == []
    assert "知识库来源" in doc["reason"]


def test_promote_confirm_for_exact_kb_case(module):
    _kb_setup([KB_DRAW])
    flow.check(M)
    flow.draft(M, ["KB-OP"])
    from core.pipeline import state as state_mod
    doc = state_mod.load(M)
    doc.setdefault("cases", {})[BASELINE_DRAW] = {"exec": "passed"}
    state_mod.save(M, doc)
    plan = flow.promote_plan(M, {BASELINE_DRAW: "confirm"})
    item = next(i for i in plan["items"] if i["case_id"] == BASELINE_DRAW)
    assert item["kind"] == "confirm" and item["kind_by"] == "agent" and item["ladder_map"] is None


KB_DRAW_FIX = ("| %s | 基座 | in | REQ-OP-MOPAI-01 | 操作 | — | — | 摸打 | — | FLOW | — | exact "
               "| %s | — | — |" % (BASELINE_DRAW, BASELINE_DRAW))


def _kb_promote(monkeypatch, tmp_path, rows, cid, kind="confirm"):
    import shutil
    from core import sources
    from core.pipeline import state as state_mod
    kb = tmp_path / "kb"
    shutil.copytree(paths.KB_ROOT / BASE, kb / BASE)
    # 规则链 extends `_common`：tmp KB 必须带公共标准层，否则 draft/promote 与 live 偏离
    common = paths.KB_ROOT / "_common"
    if common.is_dir():
        shutil.copytree(common, kb / "_common")
    monkeypatch.setattr(paths, "KB_ROOT", kb)
    monkeypatch.setattr(sources, "load", lambda m, write=False: None)
    _kb_setup(rows)
    flow.check(M)
    flow.draft(M, ["KB-OP"])
    data = paths.case_scenario(M, "KB-OP", cid)
    if not data.is_file():
        artifacts.write_text(data, "# %s 改后\n" % cid)
    doc = state_mod.load(M)
    doc.setdefault("cases", {})[cid] = {"stage_id": "KB-OP", "exec": "passed"}
    state_mod.save(M, doc)
    artifacts.write_json(paths.run_result(M), {"results": [
        {"case_id": cid, "players": 4, "result": "pass", "so": "f.so", "formal_so": True, "live_run": True}]})
    return kb / BASE / "operation", flow.promote_plan(M, {cid: kind})


def test_promote_confirm_leaves_kb_unchanged(module, monkeypatch, tmp_path):
    fdir, plan = _kb_promote(monkeypatch, tmp_path, [KB_DRAW], BASELINE_DRAW, kind="confirm")
    item = next(i for i in plan["items"] if i["case_id"] == BASELINE_DRAW)
    assert item["kind"] == "confirm" and item["kb_base"] == BASE
    card = fdir / "data" / ("%s.md" % BASELINE_DRAW)
    before_card = artifacts.read_text(card)
    before_map = artifacts.read_text(fdir / "ladder-map.md")
    out = flow.promote_apply(M)
    assert BASELINE_DRAW in out["applied"], out
    assert artifacts.read_text(card) == before_card, "confirm 不改卡"
    text = artifacts.read_text(fdir / "ladder-map.md")
    assert text == before_map
    assert "## 实跑证据" not in text and "## 实跑记录" not in text
    assert BASELINE_DRAW in artifacts.read_text(paths.kb_evolve_record(M))


def test_promote_fix_overwrites_own_base_card_with_backup(module, monkeypatch, tmp_path):
    fdir, plan = _kb_promote(monkeypatch, tmp_path, [KB_DRAW_FIX], BASELINE_DRAW, kind="fix")
    doc = artifacts.read_json(paths.promote_path(M))
    item = next(i for i in doc["items"] if i["case_id"] == BASELINE_DRAW)
    assert item["kind"] == "fix" and item["kind_by"] == "agent"
    # 改 scenario 使与卡不同，fix 才有内容可写
    data = paths.case_scenario(M, "KB-OP", BASELINE_DRAW)
    artifacts.write_text(data, artifacts.read_text(data) + "\n# patched\n")
    item.update({"kind_by": "agent", "kb_id": BASELINE_DRAW, "index_row": "| %s | 摸打 |" % BASELINE_DRAW,
                 "target_base": BASE, "kb_base": BASE,
                 "scenario_md": str(data.relative_to(paths.module_dir(M))),
                 "scenario_sha256": artifacts.sha256_file(data)})
    artifacts.write_json(paths.promote_path(M), doc)
    card = fdir / "data" / ("%s.md" % BASELINE_DRAW)
    old = artifacts.read_text(card)
    out = flow.promote_apply(M)
    assert out["applied"] == [BASELINE_DRAW], out
    new = artifacts.read_text(card)
    assert new != old
    got = next(i for i in artifacts.read_json(paths.promote_path(M))["items"]
               if i["case_id"] == BASELINE_DRAW)
    assert artifacts.read_text(paths.module_dir(M) / got["backup"]) == old
    text = artifacts.read_text(fdir / "ladder-map.md")
    assert "## 实跑证据" not in text and "## 实跑记录" not in text


def test_promote_fix_rejects_foreign_base(module, monkeypatch, tmp_path):
    fdir, _ = _kb_promote(monkeypatch, tmp_path, [KB_DRAW_FIX], BASELINE_DRAW, kind="fix")
    real = gates.Ctx.kb_row
    monkeypatch.setattr(gates.Ctx, "kb_row", lambda self, ref: {**(real(self, ref) or {}), "base": "77001"})
    doc = artifacts.read_json(paths.promote_path(M))
    doc["items"][0].update({"kind": "fix", "kind_by": "agent", "kb_id": BASELINE_DRAW})
    artifacts.write_json(paths.promote_path(M), doc)
    assert "改用 add" in flow.promote_apply(M)["skipped"][BASELINE_DRAW]


def test_inherit_conflict_blocks_unchanged_exact_row(module):
    from core.pipeline import state as state_mod
    _kb_setup([KB_DRAW])
    doc = state_mod.load(M)
    doc.setdefault("cases", {})[BASELINE_DRAW] = {"stage_id": "KB-OP", "exec": "failed",
                                                   "failure_class": "inherit_conflict"}
    state_mod.save(M, doc)
    _, check = _case_check()
    assert (BASELINE_DRAW, "inherit_conflict") in items(check)
