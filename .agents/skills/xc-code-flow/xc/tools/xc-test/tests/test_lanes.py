# -*- coding: utf-8 -*-
"""并行线 derive_lanes / lane_heads / lane_problems。"""
from __future__ import annotations

from core.pipeline import ladder_list


def _st(sid, *, typ="OP", suite="NJ", class_id="main-chain", subclass=None,
        requires=None, order=0, status="enabled"):
    return {
        "id": sid, "type": typ, "suite": suite, "class_id": class_id,
        "subclass_id": subclass, "requires": list(requires or []),
        "order": order, "status": status,
    }


def test_derive_lanes_op_main_chain_parallel_after_draw():
    by_id = {
        "OP-NJ-DRAW": _st("OP-NJ-DRAW", subclass="draw", order=1),
        "OP-NJ-CHI": _st("OP-NJ-CHI", subclass="chi", requires=["OP-NJ-DRAW"], order=2),
        "OP-NJ-PENG": _st("OP-NJ-PENG", subclass="peng", requires=["OP-NJ-DRAW"], order=3),
        "OP-NJ-WINDOW": _st("OP-NJ-WINDOW", subclass="window",
                            requires=["OP-NJ-CHI", "OP-NJ-PENG"], order=4),
        "OP-NJ-TING": _st("OP-NJ-TING", subclass="ting", requires=["OP-NJ-DRAW"], order=9),
        "OP-NJ-AN-GANG": _st("OP-NJ-AN-GANG", subclass="gang", requires=["OP-NJ-DRAW"], order=7),
        "OP-NJ-LIAN-GANG": _st("OP-NJ-LIAN-GANG", subclass="gang",
                              requires=["OP-NJ-AN-GANG"], order=8),
        "OP-NJ-MING-GANG": _st("OP-NJ-MING-GANG", subclass="gang",
                              requires=["OP-NJ-PENG"], order=5),
        "OP-NJ-BU-GANG": _st("OP-NJ-BU-GANG", subclass="gang",
                            requires=["OP-NJ-PENG"], order=6),
        "OP-NJ-HOLD": _st("OP-NJ-HOLD", subclass="gang",
                          requires=["OP-NJ-AN-GANG", "OP-NJ-MING-GANG"], order=20),
    }
    lanes = ladder_list.derive_lanes(by_id)
    assert ladder_list.lane_problems(by_id, lanes) == []
    by_lane = {ln["lane_id"]: ln["stages"] for ln in lanes}
    assert any(v == ["OP-NJ-CHI"] for v in by_lane.values())
    assert any(v == ["OP-NJ-PENG"] for v in by_lane.values())
    assert any(v == ["OP-NJ-TING"] for v in by_lane.values())
    assert any(v == ["OP-NJ-AN-GANG", "OP-NJ-LIAN-GANG"] for v in by_lane.values())
    assert any(v == ["OP-NJ-HOLD"] for v in by_lane.values())
    heads = ladder_list.lane_heads(lanes, passed=set(), by_id=by_id)
    assert "OP-NJ-DRAW" in heads
    assert "OP-NJ-CHI" not in heads  # 等 DRAW
    heads2 = ladder_list.lane_heads(lanes, passed={"OP-NJ-DRAW"}, by_id=by_id)
    assert set(heads2) >= {"OP-NJ-CHI", "OP-NJ-PENG", "OP-NJ-TING", "OP-NJ-AN-GANG"}
    assert "OP-NJ-LIAN-GANG" not in heads2
    assert "OP-NJ-WINDOW" not in heads2
    assert "OP-NJ-HOLD" not in heads2


def test_lane_problems_detects_gap():
    by_id = {
        "OP-NJ-DRAW": _st("OP-NJ-DRAW", subclass="draw", order=1),
        "OP-NJ-CHI": _st("OP-NJ-CHI", subclass="chi", requires=["OP-NJ-DRAW"], order=2),
    }
    lanes = [{"lane_id": "OP-NJ-main-chain-draw-draw", "stages": ["OP-NJ-DRAW"],
              "type": "OP", "suite": "NJ", "class_id": "main-chain"}]
    probs = ladder_list.lane_problems(by_id, lanes)
    assert any("未覆盖" in p for p in probs)


def test_real_ladder_lanes_clean():
    ladder = ladder_list.build_ladder()
    by_id = {s["id"]: s for s in ladder["stages"] if s.get("status") == "enabled"}
    lanes = ladder_list.derive_lanes(by_id)
    assert ladder_list.lane_problems(by_id, lanes) == []
    # DRAW 过后应出现多线头（CHI∥PENG∥…）
    heads = ladder_list.lane_heads(lanes, passed={"OP-NJ-DRAW"}, by_id=by_id)
    assert "OP-NJ-CHI" in heads and "OP-NJ-PENG" in heads
    assert len(heads) >= 3


def test_failed_head_stays_on_lane_for_repair():
    """失败线头仍是该线第一未 passed 阶，供下一波 repair（不跳到下游开工）。"""
    by_id = {
        "OP-NJ-DRAW": _st("OP-NJ-DRAW", subclass="draw", order=1),
        "OP-NJ-CHI": _st("OP-NJ-CHI", subclass="chi", requires=["OP-NJ-DRAW"], order=2),
        "OP-NJ-PENG": _st("OP-NJ-PENG", subclass="peng", requires=["OP-NJ-DRAW"], order=3),
    }
    lanes = ladder_list.derive_lanes(by_id)
    # DRAW passed、CHI failed：CHI 线头仍在，且依赖满足 → 进候选（调度侧标 repair）
    heads = ladder_list.lane_heads(lanes, passed={"OP-NJ-DRAW"}, by_id=by_id)
    assert "OP-NJ-CHI" in heads
    assert "OP-NJ-PENG" in heads
    # CHI 若也算 passed 才前进；failed 不算 passed
    heads2 = ladder_list.lane_heads(lanes, passed={"OP-NJ-DRAW", "OP-NJ-CHI"}, by_id=by_id)
    assert "OP-NJ-CHI" not in heads2
