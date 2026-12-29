# -*- coding: utf-8 -*-
"""A⊥B 分席 / KB failed+not_run 仍 execute / B 线头卡死放行后续。"""
from __future__ import annotations

from core.pipeline import ladder_list, state as state_mod, wave


def _st(sid, *, typ="OP", suite="NJ", class_id="main-chain", subclass=None,
        requires=None, order=0, status="enabled"):
    return {
        "id": sid, "type": typ, "suite": suite, "class_id": class_id,
        "subclass_id": subclass, "requires": list(requires or []),
        "order": order, "status": status,
    }


def test_kb_failed_with_not_run_still_execute():
    """L1.1：KB 批 exec=failed 且仍有 case not_run → repair 与 execute 同波。"""
    pool = wave.build_pool(
        lanes=[], by_id={}, stages_status={}, state_stages={},
        waived=set(), runnable=[], need_fx=[], need_data=[],
        need_draft=[], need_limits=[],
    )
    out = wave.include_batches(
        pool, batch_ids=["KB-OP", "KB-FAN"],
        stages_status={
            "KB-OP": {"exec": "failed", "fixture_ready": "pass", "data_ready": "pass"},
            "KB-FAN": {"exec": "not_run", "data_ready": "fail"},
        },
        state_stages={"KB-OP": {"fix_attempt": 1}},
        runnable=["KB-OP"], need_fx=[], need_data=["KB-FAN"],
        need_draft=["KB-FAN"], need_limits=[],
        stages_with_not_run={"KB-OP"},
    )
    by = {(w["stage_id"], w["kind"]): w for w in out["wave_pool"]}
    assert ("KB-OP", "repair") in by
    assert ("KB-OP", "execute") in by
    assert by[("KB-OP", "execute")]["action"] == "run"
    assert "KB-OP" in out["ready_repair"]
    assert "KB-OP" in out["ready_execute"]
    assert ("KB-FAN", "execute") in by


def test_kb_failed_exhausted_still_runs_remaining_not_run():
    """卡死后若仍有 not_run，继续派 execute（不冻批）。"""
    pool = wave.build_pool(
        lanes=[], by_id={}, stages_status={}, state_stages={},
        waived=set(), runnable=[], need_fx=[], need_data=[],
        need_draft=[], need_limits=[],
    )
    out = wave.include_batches(
        pool, batch_ids=["KB-FAN"],
        stages_status={
            "KB-FAN": {"exec": "failed", "fixture_ready": "pass", "data_ready": "pass"},
        },
        state_stages={"KB-FAN": {"pending_human": "修复耗尽", "fix_attempt": state_mod.FIX_LIMIT}},
        runnable=["KB-FAN"], need_fx=[], need_data=[],
        need_draft=[], need_limits=[],
        stages_with_not_run={"KB-FAN"},
    )
    assert "KB-FAN" in out["failed_exhausted"]
    kinds = {w["kind"] for w in out["wave_pool"] if w["stage_id"] == "KB-FAN"}
    assert kinds == {"execute"}
    assert "KB-FAN" in out["ready_execute"]


def test_seat_merge_keeps_both_sides():
    """max_pool 截断时 A/B 分席，两侧各至少一席。"""
    by_id = {
        "OP-NJ-DRAW": _st("OP-NJ-DRAW", subclass="draw", order=1),
        "OP-NJ-CHI": _st("OP-NJ-CHI", subclass="chi", requires=["OP-NJ-DRAW"], order=2),
    }
    for i in range(6):
        sid = "OP-NJ-X%02d" % i
        by_id[sid] = _st(sid, subclass="s%d" % i, requires=["OP-NJ-DRAW"], order=10 + i)
    lanes = ladder_list.derive_lanes(by_id)
    stages_status = {sid: {"exec": "not_run", "fixture_ready": "pass", "data_ready": "pass"}
                     for sid in by_id}
    stages_status["OP-NJ-DRAW"] = {"exec": "passed"}
    runnable = [s for s in by_id if s != "OP-NJ-DRAW"]
    pool = wave.build_pool(
        lanes=lanes, by_id=by_id, stages_status=stages_status, state_stages={},
        waived=set(), runnable=runnable, need_fx=[], need_data=[],
        need_draft=[], need_limits=[], max_pool=3,
    )
    # B 已占满 3；再塞 KB 批时应挤出分席
    out = wave.include_batches(
        pool, batch_ids=["KB-OP"],
        stages_status={"KB-OP": {"exec": "not_run", "fixture_ready": "pass", "data_ready": "pass"}},
        state_stages={},
        runnable=["KB-OP"], need_fx=[], need_data=[],
        need_draft=[], need_limits=[], max_pool=3,
        stages_with_not_run={"KB-OP"},
    )
    sids = {w["stage_id"] for w in out["wave_pool"]}
    assert "KB-OP" in sids, out["wave_pool"]
    assert any(s.startswith("OP-") for s in sids), out["wave_pool"]
    assert len(out["wave_pool"]) <= 3


def test_lane_stuck_releases_downstream():
    """L1.2：同线头卡死后，后续阶 requires 视终态满足 → 进 execute。"""
    by_id = {
        "OP-NJ-AN-GANG": _st("OP-NJ-AN-GANG", subclass="gang", order=7),
        "OP-NJ-LIAN-GANG": _st(
            "OP-NJ-LIAN-GANG", subclass="gang",
            requires=["OP-NJ-AN-GANG"], order=8,
        ),
    }
    lanes = ladder_list.derive_lanes(by_id)
    assert any(ln["stages"] == ["OP-NJ-AN-GANG", "OP-NJ-LIAN-GANG"] for ln in lanes), lanes
    stages_status = {
        "OP-NJ-AN-GANG": {"exec": "failed", "fixture_ready": "pass"},
        "OP-NJ-LIAN-GANG": {"exec": "not_run", "fixture_ready": "pass", "data_ready": "pass"},
    }
    state_stages = {
        "OP-NJ-AN-GANG": {"fix_attempt": state_mod.FIX_LIMIT, "pending_human": "耗尽"},
    }
    out = wave.build_pool(
        lanes=lanes, by_id=by_id, stages_status=stages_status, state_stages=state_stages,
        waived=set(), runnable=["OP-NJ-LIAN-GANG"], need_fx=[], need_data=[],
        need_draft=[], need_limits=[],
    )
    assert "OP-NJ-AN-GANG" in out["failed_exhausted"]
    assert "OP-NJ-AN-GANG" not in {w["stage_id"] for w in out["wave_pool"]}
    assert "OP-NJ-LIAN-GANG" in out["ready_execute"]
    entry = next(w for w in out["wave_pool"] if w["stage_id"] == "OP-NJ-LIAN-GANG")
    assert entry["kind"] == "execute"
    assert "上游已卡死" in (entry.get("note") or "")


def test_a_failed_does_not_block_b_lane():
    """A handoff/failed 不取消 B 线头进池。"""
    by_id = {
        "OP-NJ-DRAW": _st("OP-NJ-DRAW", subclass="draw", order=1),
        "OP-NJ-CHI": _st("OP-NJ-CHI", subclass="chi", requires=["OP-NJ-DRAW"], order=2),
    }
    lanes = ladder_list.derive_lanes(by_id)
    stages_status = {
        "OP-NJ-DRAW": {"exec": "passed"},
        "OP-NJ-CHI": {"exec": "not_run", "fixture_ready": "pass", "data_ready": "pass"},
        "KB-OP": {"exec": "failed", "fixture_ready": "pass"},
    }
    pool = wave.build_pool(
        lanes=lanes, by_id=by_id, stages_status=stages_status,
        state_stages={"KB-OP": {"handed_off": True}},
        waived=set(), runnable=["OP-NJ-CHI"], need_fx=[], need_data=[],
        need_draft=[], need_limits=[],
    )
    out = wave.include_batches(
        pool, batch_ids=["KB-OP"],
        stages_status=stages_status,
        state_stages={"KB-OP": {"handed_off": True}},
        runnable=[], need_fx=[], need_data=[],
        need_draft=[], need_limits=[],
        stages_with_not_run=set(),
    )
    assert "OP-NJ-CHI" in out["ready_execute"]
    assert "KB-OP" in out["failed_exhausted"]
    assert "KB-OP" not in {w["stage_id"] for w in out["wave_pool"] if w["kind"] == "repair"}


def test_lane_heads_terminal_skips_stuck():
    by_id = {
        "OP-NJ-AN-GANG": _st("OP-NJ-AN-GANG", subclass="gang", order=7),
        "OP-NJ-LIAN-GANG": _st(
            "OP-NJ-LIAN-GANG", subclass="gang",
            requires=["OP-NJ-AN-GANG"], order=8,
        ),
    }
    lanes = ladder_list.derive_lanes(by_id)
    heads = ladder_list.lane_heads(
        lanes, passed=set(), by_id=by_id, terminal={"OP-NJ-AN-GANG"},
    )
    assert heads == ["OP-NJ-LIAN-GANG"]
