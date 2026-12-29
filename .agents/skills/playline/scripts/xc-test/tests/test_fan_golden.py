# -*- coding: utf-8 -*-
"""fan 金标支付形态：三摊承包/普通自摸/点炮的负分座位形状。"""
from __future__ import annotations

from features.fan import settlement as C


def _result(net: dict[int, int], *, method: str = "self", **extra):
    rows = [{"seat": s, "score": v} for s, v in sorted(net.items())]
    doc = {"id": "R1", "fan_hand_id": "FH1", "method": method, "winner": 0,
           "win_results": rows, "end_type": 1,
           "contract": {"config_key": "enable_three_tan_bao", "min_tan": 3,
                        "tan_types": ["chi", "peng", "ming_gang", "bu_gang"]}}
    doc.update(extra)
    return doc


def _hand(melds: int):
    return {"id": "FH1", "methods": ["self", "discard"],
            "final": {"melds": [{"type": "chi"} for _ in range(melds)]}}


def test_three_tan_contract_shape_passes():
    result = _result({0: 48, 1: 0, 2: 0, 3: -48},
                     rules={"enable_three_tan_bao": 1})
    assert C.pay_shape(result, _hand(4)) == []
    assert C.result_problems(result, _hand(4)) == []


def test_three_tan_contract_shape_rejects_three_payers():
    result = _result({0: 48, 1: -16, 2: -16, 3: -16},
                     rules={"enable_three_tan_bao": 1})
    problems = C.pay_shape(result, _hand(4))
    assert any("单一承包方" in p for p in problems)


def test_plain_self_draw_shape_passes():
    result = _result({0: 48, 1: -16, 2: -16, 3: -16},
                     rules={"enable_three_tan_bao": 0})
    assert C.pay_shape(result, _hand(2)) == []


def test_discard_only_payer_passes():
    result = _result({0: 32, 1: 0, 2: 0, 3: -32}, method="discard", from_seat=3,
                     rules={"enable_three_tan_bao": 1})
    assert C.pay_shape(result, _hand(3)) == []


def test_discard_third_party_payment_rejected():
    result = _result({0: 32, 1: -32, 2: 0, 3: 0}, method="discard", from_seat=3,
                     rules={"enable_three_tan_bao": 1})
    problems = C.pay_shape(result, _hand(1))
    assert any("放铳者" in p for p in problems)
