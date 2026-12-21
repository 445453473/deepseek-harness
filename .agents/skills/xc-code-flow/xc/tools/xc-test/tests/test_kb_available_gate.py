# -*- coding: utf-8 -*-
"""有可用 KB 卡仍标 new → case_ready 硬红（KB 优先）。"""
from __future__ import annotations

from core import artifacts, paths
from core.pipeline import flow, gates
from tests.test_pipeline_flow import (
    CASES, M, REQS, items, module, write_cases, write_reqs,  # noqa: F401
)


def test_case_ready_fails_new_when_card_available(module):
    write_reqs(REQS)
    cat = artifacts.read_json(paths.sources(M, "kb-catalog.json"))
    by_id = {r["case_id"]: r for r in cat["cases"] if r.get("case_id")}
    row = by_id.get("NJ-CHI-001")
    assert row, "fixture 依赖基座卡 NJ-CHI-001"
    row.update({"stage_id": "OP-NJ-CHI", "boundary": "POS", "map_status": "active",
                "standard_example": True, "kb_path": row.get("kb_path") or "x"})
    artifacts.write_json(paths.sources(M, "kb-catalog.json"), cat)
    # 人为把锚点标成 new（无视已挂卡）
    write_cases([
        CASES[0],
        "| OP-NJ-CHI-POS-01 | REQ-OP-NJ-CHI-01 | 操作 | OP-NJ-CHI | 是 | 单吃 | 仅上家 | POS | — | new | — | 无基准例自设计 |",
        "| OP-NJ-CHI-BND-01 | REQ-OP-NJ-CHI-01 | 操作 | OP-NJ-CHI | 否 | 非上家不可吃 | 非上家 | BND | OP-NJ-CHI-POS-01 | exact | NJ-CHI-011 | 有 |",
    ])
    out = flow.check(M)
    assert out["gates"]["case_ready"] == "fail"
    check = artifacts.read_json(paths.layer_check(M, "4-case"))
    assert ("OP-NJ-CHI-POS-01", "kb_available") in items(check) or any(
        i.get("id") == "OP-NJ-CHI-POS-01" and i.get("rule") in ("kb_available", "kb_match")
        and i.get("status") == "fail" and "可用" in str(i.get("detail") or "")
        for i in check.get("items") or [])


def test_new_start_rejected_when_card_for_dim_hits():
    """单元：无 ladder 基准例但 card_for_dim 命中 → new 锚点红。"""
    class _Ctx:
        def __init__(self):
            self.by_id = {"S-NEW": {"id": "S-NEW", "base_stage": None, "requires": []}}
            self.cases_by_id = {}
            self._cards = [{"case_id": "OWN-001", "stage_id": "S-NEW", "boundary": "POS",
                            "map_status": "active", "kb_path": "x", "standard_example": True,
                            "base": "99001"}]

        def stage(self, sid):
            return self.by_id.get(sid) or {}

        def waived(self, _sid):
            return False

        def baseline(self, _sid):
            return None

        def kb_cases(self):
            return self._cards

        def module(self):  # property-like via getattr in card_for_dim uses ctx.module
            return "99001"

    ctx = _Ctx()
    # card_for_dim 读 ctx.module 属性
    type(ctx).module = property(lambda self: "99001")
    case = {"case_id": "S-NEW-POS-01", "stage_id": "S-NEW", "anchor": True, "based_on": "",
            "kb_match": "new", "kb_ref": "", "basis": "自设计", "dimension": "POS"}
    got = []
    gates._new_start_items(ctx, case, None, got)
    assert any(i["rule"] == "kb_match" and i["status"] == "fail" and "OWN-001" in i["detail"]
               for i in got)
