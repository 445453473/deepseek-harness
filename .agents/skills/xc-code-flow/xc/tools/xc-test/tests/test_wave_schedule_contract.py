# -*- coding: utf-8 -*-
"""check.schedule 波次字段契约。"""
from __future__ import annotations

from core.pipeline import wave


WAVE_KEYS = ("wave_pool", "ready_repair", "ready_execute", "failed_exhausted", "ready_stages")


def test_build_pool_returns_required_keys():
    out = wave.build_pool(
        lanes=[], by_id={}, stages_status={}, state_stages={},
        waived=set(), runnable=[], need_fx=[], need_data=[],
        need_draft=[], need_limits=[],
    )
    for k in WAVE_KEYS:
        assert k in out


def test_plan_render_includes_wave_section():
    from core.pipeline import flow, gates
    from unittest.mock import MagicMock

    ctx = MagicMock()
    ctx.stage_cases = MagicMock(return_value=[])
    order = {"order": [{"stage_id": "OP-NJ-CHI"}]}
    status = {
        "gates": {k: "pass" for k in ("req_ready", "case_ready", "plan_ready", "spec_ready")},
        "verify_gates": {},
        "stages": {"OP-NJ-CHI": {"design": "specified", "spec_ready": "pass", "exec": "not_run"}},
        "schedule": {
            "wave_pool": [{"stage_id": "OP-NJ-CHI", "kind": "execute", "action": "run",
                           "lane_id": "OP-NJ-main-chain-chi-chi"}],
            "ready_repair": [],
            "ready_execute": ["OP-NJ-CHI"],
            "failed_exhausted": [],
        },
    }
    md = flow.render_design_plan(ctx, order, status)
    assert "## 本波 wave_pool" in md
    assert "OP-NJ-CHI" in md
    assert "execute" in md


def test_limits_incomplete_stays_limits_not_schema():
    from core.pipeline import flow
    assert flow.classify_data_failures(["限制未全过"]) == "limits"
    assert flow.classify_data_failures(["限制未核对（limits）；下一步：limits"]) == "limits"
    assert flow.classify_data_failures(["limits-check 过期"]) == "limits"
    assert flow.classify_data_failures(["scenario.md 缺失"]) == "draft"
    assert flow.classify_data_failures(["限制未全过", "data schema 手牌张数"]) == "schema"
    assert flow.classify_data_failures([]) == "schema"
