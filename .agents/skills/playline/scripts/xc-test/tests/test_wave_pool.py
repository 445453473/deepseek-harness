# -*- coding: utf-8 -*-
"""wave.build_pool：repair vs execute / exhausted / max_pool。"""
from __future__ import annotations

from core.pipeline import ladder_list, state as state_mod, wave


def _st(sid, *, typ="OP", suite="NJ", class_id="main-chain", subclass=None,
        requires=None, order=0, status="enabled"):
    return {
        "id": sid, "type": typ, "suite": suite, "class_id": class_id,
        "subclass_id": subclass, "requires": list(requires or []),
        "order": order, "status": status,
    }


def _mini_by_id():
    return {
        "OP-NJ-DRAW": _st("OP-NJ-DRAW", subclass="draw", order=1),
        "OP-NJ-CHI": _st("OP-NJ-CHI", subclass="chi", requires=["OP-NJ-DRAW"], order=2),
        "OP-NJ-PENG": _st("OP-NJ-PENG", subclass="peng", requires=["OP-NJ-DRAW"], order=3),
    }


def test_failed_head_is_repair_not_execute():
    by_id = _mini_by_id()
    lanes = ladder_list.derive_lanes(by_id)
    stages_status = {
        "OP-NJ-DRAW": {"exec": "passed", "fixture_ready": "pass", "data_ready": "pass"},
        "OP-NJ-CHI": {"exec": "failed", "fixture_ready": "pass", "data_ready": "pass"},
        "OP-NJ-PENG": {"exec": "not_run", "fixture_ready": "pass", "data_ready": "pass"},
    }
    out = wave.build_pool(
        lanes=lanes, by_id=by_id, stages_status=stages_status, state_stages={},
        waived=set(), runnable=["OP-NJ-PENG"], need_fx=[], need_data=[],
        need_draft=[], need_limits=[],
    )
    assert "OP-NJ-CHI" in out["ready_repair"]
    assert "OP-NJ-CHI" not in out["ready_execute"]
    assert "OP-NJ-PENG" in out["ready_execute"]
    kinds = {w["stage_id"]: w["kind"] for w in out["wave_pool"]}
    assert kinds["OP-NJ-CHI"] == "repair"
    assert kinds["OP-NJ-PENG"] == "execute"


def test_exhausted_failed_not_in_pool():
    by_id = _mini_by_id()
    lanes = ladder_list.derive_lanes(by_id)
    stages_status = {
        "OP-NJ-DRAW": {"exec": "passed"},
        "OP-NJ-CHI": {"exec": "failed"},
        "OP-NJ-PENG": {"exec": "not_run", "fixture_ready": "pass", "data_ready": "pass"},
    }
    state_stages = {"OP-NJ-CHI": {"fix_attempt": state_mod.FIX_LIMIT, "exec": "failed"}}
    out = wave.build_pool(
        lanes=lanes, by_id=by_id, stages_status=stages_status, state_stages=state_stages,
        waived=set(), runnable=["OP-NJ-PENG"], need_fx=[], need_data=[],
        need_draft=[], need_limits=[],
    )
    assert "OP-NJ-CHI" in out["failed_exhausted"]
    assert "OP-NJ-CHI" not in {w["stage_id"] for w in out["wave_pool"]}
    assert "OP-NJ-PENG" in out["ready_execute"]


def test_pending_human_exhausted():
    by_id = _mini_by_id()
    lanes = ladder_list.derive_lanes(by_id)
    stages_status = {
        "OP-NJ-DRAW": {"exec": "passed"},
        "OP-NJ-CHI": {"exec": "failed"},
        "OP-NJ-PENG": {"exec": "passed"},
    }
    out = wave.build_pool(
        lanes=lanes, by_id=by_id, stages_status=stages_status,
        state_stages={"OP-NJ-CHI": {"pending_human": "修复耗尽", "fix_attempt": 3}},
        waived=set(), runnable=[], need_fx=[], need_data=[], need_draft=[], need_limits=[],
    )
    assert out["wave_pool"] == []
    assert "OP-NJ-CHI" in out["failed_exhausted"]


def test_empty_pool_picks_up_kb_batch():
    pool = wave.build_pool(
        lanes=[], by_id={}, stages_status={}, state_stages={},
        waived=set(), runnable=[], need_fx=[], need_data=[],
        need_draft=[], need_limits=[],
    )
    out = wave.include_batches(
        pool, batch_ids=["KB-OP", "KB-FAN"],
        stages_status={
            "KB-OP": {"exec": "not_run", "data_ready": "fail"},
            "KB-FAN": {"exec": "failed", "data_ready": "pass", "fixture_ready": "pass"},
        },
        state_stages={},
        runnable=[], need_fx=[], need_data=["KB-OP"],
        need_draft=["KB-OP"], need_limits=[],
        stages_with_not_run=set(),  # 无剩余 not_run → 仅 repair
    )
    kinds = {w["stage_id"]: w for w in out["wave_pool"]}
    assert kinds["KB-OP"]["kind"] == "execute"
    assert kinds["KB-OP"]["action"] == "data_draft"
    assert kinds["KB-FAN"]["kind"] == "repair"
    assert "KB-FAN" not in out["ready_execute"]
    assert "KB-OP" in out["ready_execute"]


def test_run_targets_repair_before_execute():
    pool = {
        "wave_pool": [
            {"stage_id": "OP-NJ-CHI", "kind": "repair", "action": "diagnose_fix_rerun"},
            {"stage_id": "OP-NJ-PENG", "kind": "execute", "action": "run"},
            {"stage_id": "OP-NJ-TING", "kind": "execute", "action": "fixtures"},
        ],
    }
    assert wave.run_targets(pool) == ["OP-NJ-CHI", "OP-NJ-PENG"]


def test_max_pool_caps_wave_repair_first():
    by_id = {}
    for i in range(10):
        sid = "OP-NJ-X%02d" % i
        by_id[sid] = _st(sid, subclass="chi" if i < 5 else "peng",
                         requires=[], order=i + 1, class_id="main-chain")
    # force unique subclasses so each is own line head with no deps
    for i, sid in enumerate(list(by_id)):
        by_id[sid]["subclass_id"] = "s%d" % i
    lanes = ladder_list.derive_lanes(by_id)
    stages_status = {sid: {"exec": "not_run", "fixture_ready": "pass", "data_ready": "pass"}
                     for sid in by_id}
    # mark two as failed repair candidates
    failed = list(by_id)[:2]
    for sid in failed:
        stages_status[sid]["exec"] = "failed"
    runnable = [s for s in by_id if s not in failed]
    out = wave.build_pool(
        lanes=lanes, by_id=by_id, stages_status=stages_status, state_stages={},
        waived=set(), runnable=runnable, need_fx=[], need_data=[],
        need_draft=[], need_limits=[], max_pool=8,
    )
    assert len(out["wave_pool"]) == 8
    # repair 优先进入池
    assert out["wave_pool"][0]["kind"] == "repair"
    assert out["wave_pool"][1]["kind"] == "repair"
    assert sum(1 for w in out["wave_pool"] if w["kind"] == "repair") == 2
