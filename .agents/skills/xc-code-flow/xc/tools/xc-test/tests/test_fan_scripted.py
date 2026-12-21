# -*- coding: utf-8 -*-
"""脚本化番型卡：触发条件 / 期望结算成对；补牌消息座位 0 缺省；FAN 结算表不对拍。"""
from __future__ import annotations

from dataclasses import replace as dc_replace
from types import SimpleNamespace

import pytest

import tests.test_codec as tc
from features.fan import codec as fan_codec
from features.fan import scripted
from features.fan.assertions import compare_settlement_full
from features.operation.assertions import _gang_draw_events
from tests.test_gang_draw import SPEC, _f, _packed

OFFER, RESULT = SPEC["trace"]["offer"]["msg_id"], SPEC["trace"]["result"]["msg_id"]


def _msg(msg_id: int, payload: bytes) -> dict:
    return {"msg_id": msg_id, "payload": payload}


def test_seat_zero_defaults_when_proto3_omits_field():
    messages = [
        _msg(RESULT, _f(2, -1) + _packed(4, [24, 37])),          # 开局广播：未选
        _msg(OFFER, _f(2, 14) + _packed(3, [24, 37])),            # 座位 0 省略
        _msg(RESULT, _f(1, 14) + _f(3, 24)),                      # 座位 0 省略，有选中张
        _msg(RESULT, _f(1, 15) + _packed(4, [37])),               # 无选中张：不算已选
    ]
    offers, picks = _gang_draw_events(SPEC["trace"], messages)
    assert offers == [{"seat": 0, "cards": [24, 37]}]
    assert picks == [{"seat": 0, "card": 24}]


def _settlement(fan_ids, fan_points, point=8):
    return {"success": True, "end_type": 1,
            "hu_results": [{"seat": 0, "code": "zi_mo", "from_seat": -1, "point": point,
                            "fan_ids": fan_ids, "fan_points": fan_points, "win_card": 20}],
            "win_results": [{"seat": 0, "score": 24}] + [{"seat": s, "score": -8} for s in (1, 2, 3)]}


def test_fan_settlement_ignores_fan_points_pairs():
    expect = {"settlement": _settlement([1031, 1022, 1027], [0, 2, 1])}
    same = compare_settlement_full(expect, _settlement([1022, 1027, 1031], [2, 1, 0]))
    assert same["status"] == "pass", same["diffs"]
    swapped = compare_settlement_full(expect, _settlement([1022, 1027, 1031], [1, 2, 0]))
    assert swapped["status"] == "pass", swapped["diffs"]
    assert any("fan_ids/point/score/fan_points 跳过" in g for g in swapped["gaps"])


def test_fan_settlement_requires_target_fan():
    expect = {"settlement": _settlement([1004], [4]), "target_fan_ids": [1004]}
    hit = compare_settlement_full(expect, _settlement([1004, 1031], [4, 0]))
    assert hit["status"] == "pass", hit["diffs"]
    miss = compare_settlement_full(expect, _settlement([1011], [3]))
    assert miss["status"] == "fail"
    assert miss["diffs"][0]["kind"] == "target_fan_missing"
    no_hu = compare_settlement_full(expect, {"success": True, "end_type": 2, "hu_results": []})
    assert no_hu["status"] == "fail"


def test_scripted_applies_by_mode_or_capability():
    ctx = tc._ctx(tc._catalog())
    assert scripted.applies(SimpleNamespace(wildcard_type="none", game_def=None)) is True
    assert scripted.applies(None) is False
    chosen = dc_replace(ctx, wildcard_type="flip",
                        game_def={"capabilities": {"kong": {"draw": dict(SPEC)}}})
    assert scripted.applies(chosen) is True
    plain = dc_replace(ctx, wildcard_type="flip", game_def={"capabilities": {}})
    assert scripted.applies(plain) is False


def _fc(row):
    return SimpleNamespace(case_id="T-01", expected={row.pop("method"): row}, win_value=20,
                           fan_names={1022: "a", 1027: "b"})


def test_settlement_of_pairs_and_requirements():
    fc = _fc({"method": "self", "winner": 0, "point": 8, "vector": [1022, 1027], "fan_points": [2, 1],
              "net": {0: 24, 1: -8, 2: -8, 3: -8}})
    hu = scripted.settlement_of(fc, "self")["hu_results"][0]
    assert hu["fan_ids"] == [1022, 1027] and hu["fan_points"] == [2, 1] and hu["from_seat"] == -1
    with pytest.raises(fan_codec.EncodeError, match="长度不一致"):
        scripted.settlement_of(_fc({"method": "self", "winner": 0, "point": 8, "vector": [1022],
                                    "fan_points": [2, 1]}), "self")
    rob = next(k for k in fan_codec.METHOD_CN if k != "self")
    with pytest.raises(fan_codec.EncodeError, match="放铳座位"):
        scripted.settlement_of(_fc({"method": rob, "winner": 1, "point": 2, "vector": [1022],
                                    "fan_points": [1]}), rob)
    with pytest.raises(fan_codec.EncodeError, match="缺胡法行"):
        scripted.settlement_of(_fc({"method": "self", "winner": 0, "point": 1, "vector": []}), rob)
