# -*- coding: utf-8 -*-
from execution import compare
from features.operation import assertions as op_assert


def _settlement(power, groups=None, operations=None, step=1, seat=1):
    return {
        "traceRounds": [{
            "step": step,
            "players": [{
                "seat": seat,
                "powers": [{"actionType": p, "cardGroups": [{"cardValues": g} for g in (groups or {}).get(p, [])]}
                           for p in power],
                "operations": operations or [],
            }],
        }]
    }


def test_window_pass():
    expect = {"actions": [{"step": 1, "action_items": [{
        "seat": 1, "power": [2, 6], "2": [[33, 34, 35]], "card_values": [33, 34, 35], "result": "ok",
    }]}]}
    settlement = _settlement([2, 6], {2: [[33, 34, 35]]},
                             [{"actionType": 2, "cardValues": [33, 34, 35], "result": "ok"}])
    result = op_assert.compare_window(expect, settlement)
    assert result["status"] == "pass", result


def test_window_power_mismatch():
    expect = {"actions": [{"step": 1, "action_items": [{
        "seat": 1, "power": [2, 6], "2": [[33, 34, 35]], "card_values": [33, 34, 35], "result": "ok",
    }]}]}
    settlement = _settlement([6], {})
    result = op_assert.compare_window(expect, settlement)
    assert result["status"] == "fail"
    assert any(d["kind"] == "power" for d in result["diffs"])


def test_window_reject():
    expect = {"actions": [{"step": 1, "action_items": [{
        "seat": 1, "power": [], "card_values": [35], "result": "fail",
    }]}]}
    settlement = _settlement([], {}, [{"actionType": 2, "cardValues": [35], "result": "fail"}])
    assert op_assert.compare_window(expect, settlement)["status"] == "pass"


def test_window_groups_missing_and_extra_detail():
    expect = {"actions": [{"step": 1, "action_items": [{
        "seat": 1, "power": [2], "2": [[33, 34, 35]], "card_values": [33, 34, 35], "result": "ok",
    }]}]}
    settlement = _settlement([2], {2: [[34, 35, 36]]},
                             [{"actionType": 2, "cardValues": [34, 35, 36], "result": "ok"}])
    diffs = op_assert.compare_window(expect, settlement)["diffs"]
    group = next(d for d in diffs if d["kind"] == "groups")
    assert group["missing"] == [[33, 34, 35]]
    assert group["extra"] == [[34, 35, 36]]


def test_unsupported_profile_is_inconclusive():
    # settlement_full 已实现（M3）；仍无实现的 profile（config/flow，三期）保持 inconclusive
    assert compare.compare("config", {}, {})["status"] == "inconclusive"
    assert compare.compare("flow", {}, {})["status"] == "inconclusive"


def test_settlement_full_pass_and_fail():
    expect = {"settlement": {
        "success": True, "end_type": 1,
        "hu_results": [{"seat": 0, "code": "zi_mo", "from_seat": -1, "point": 2,
                        "win_card": 66, "fan_ids": [2401, 2402], "fan_points": [1, 2]}],
        "win_results": [{"seat": 0, "score": 48}, {"seat": 1, "score": -16},
                        {"seat": 2, "score": -16}, {"seat": 3, "score": -16}],
    }}
    observed = {
        "success": True, "endType": 1,
        "huResults": [{"seat": 0, "code": "zi_mo", "fromSeat": 0, "point": 99,
                       "winCard": 66, "fanIds": [999]}],
        "winResults": [{"seat": 0, "score": 1}, {"seat": 1, "score": -1},
                       {"seat": 2, "score": 0}, {"seat": 3, "score": 0}],
    }
    result = compare.compare("settlement_full", expect, observed)
    assert result["status"] == "pass", result["diffs"]
    assert any("fan_ids/point/score/fan_points 跳过" in g for g in result["gaps"])
    # 无胡 / 缺 settlement / success=false → fail
    bare = {**observed, "huResults": [], "endType": 0}
    assert compare.compare("settlement_full", expect, bare)["status"] == "fail"
    assert compare.compare("settlement_full", expect, {})["status"] == "fail"
    assert compare.compare("settlement_full", expect, {**observed, "success": False})["status"] == "fail"


def test_settlement_reach_passes_with_score_mismatch():
    expect = {"settlement": {
        "success": True, "end_type": 1,
        "hu_results": [{"seat": 0, "code": "zi_mo", "from_seat": -1, "point": 2,
                        "fan_ids": [2401, 2402], "fan_points": [1, 2]}],
        "win_results": [{"seat": 0, "score": 48}, {"seat": 1, "score": -16},
                        {"seat": 2, "score": -16}, {"seat": 3, "score": -16}],
    }}
    observed = {
        "success": True, "endType": 1,
        "huResults": [{"seat": 0, "code": "zi_mo", "fromSeat": -1, "point": 99,
                       "fanIds": [999], "fanPoints": [9, 9]}],
        "winResults": [{"seat": 0, "score": 1}, {"seat": 1, "score": -1},
                       {"seat": 2, "score": 0}, {"seat": 3, "score": 0}],
    }
    result = compare.compare("settlement_reach", expect, observed)
    assert result["status"] == "pass", result
    assert any("fan_ids/point/score/fan_points 跳过" in g for g in result["gaps"])
    # 缺 settlement / success=false → fail
    assert compare.compare("settlement_reach", expect, {})["status"] == "fail"
    assert compare.compare("settlement_reach", expect, {**observed, "success": False})["status"] == "fail"


def test_settlement_reach_fixture_requires_fan_ids_not_win_results():
    from core import contracts
    scenario = {
        "schema_version": "xflow-test-scenario", "id": "F1", "feature": "fan",
        "scenario_kind": "fan", "scenario_scope": "full", "assertion_profile": "settlement_reach",
        "players": 4, "rule": {}, "initial_data": {}, "actions": [], "source": {},
    }
    expect = {
        "schema_version": "xflow-test-expect", "assertion_profile": "settlement_reach",
        "actions": [],
        "settlement": {"end_type": 1, "hu_results": [{"seat": 0, "fan_ids": [1]}]},
    }
    assert contracts.validate_fixture_pair(scenario, expect) == []
    bad = {**expect, "settlement": {"end_type": 1, "hu_results": [{"seat": 0}]}}
    assert any("fan_ids" in p for p in contracts.validate_fixture_pair(scenario, bad))


def test_no_window_profile_passes_when_seat_has_no_claim():
    expect = {"actions": [{"step": 1, "action_items": [
        {"seat": 1, "power": [], "card_values": [], "result": "ok"}]}]}
    assert compare.compare("no_window", expect, _settlement([]))["status"] == "pass"
    got = compare.compare("no_window", expect, _settlement([2], {2: [[33, 34, 35]]}))
    assert got["status"] == "fail" and got["diffs"][0]["kind"] == "power"


def test_no_window_absent_passes_when_seat_omitted_from_round():
    """下家弃牌等：目标座不在认领广播里 + absent → 通过（非 seat_missing）。"""
    expect = {"actions": [{"step": 1, "action_items": [
        {"seat": 1, "power": [], "card_values": [], "result": "ok", "absent": [2]}]}]}
    # step 存在但只有其他座位
    settlement = {"traceRounds": [{"step": 1, "players": [{"seat": 3, "powers": [
        {"actionType": 4, "cardGroups": []}]}]}]}
    assert compare.compare("no_window", expect, settlement)["status"] == "pass"
    # 无 absent 仍 seat_missing
    bare = {"actions": [{"step": 1, "action_items": [
        {"seat": 1, "power": [], "card_values": [], "result": "ok"}]}]}
    bad = compare.compare("no_window", bare, settlement)
    assert bad["status"] == "fail" and any(d["kind"] == "seat_missing" for d in bad["diffs"])
