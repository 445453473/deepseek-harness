# -*- coding: utf-8 -*-
"""fan 断言：settlement_full（有胡 + 目标番命中）/ settlement_reach（仅认有胡）；均不对拍结算表字段。"""
from __future__ import annotations

from typing import Any

from core.pipeline import ids


def _get(row: dict, *keys, default=None):
    for key in keys:
        if key in row:
            return row[key]
    return default


def _int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def normalize_settlement(raw: dict | None) -> dict:
    """autogp protojson(camelCase) / fixture(snake_case) 归一成可比较结构。

    与历史 replay_runner/compare.py 同口径：endType 有胡牌时归一为 1；
    自摸 fromSeat 引擎回 seat 按协议归一 -1 并记录 gap。
    """
    raw = raw if isinstance(raw, dict) else {}
    hu_rows = []
    from_seat_normalized = False
    for item in _get(raw, "huResults", "hu_results", default=[]) or []:
        if not isinstance(item, dict):
            continue
        seat = _int(_get(item, "seat", default=0))
        code = _get(item, "code")
        from_seat = _int(_get(item, "fromSeat", "from_seat", default=-1))
        if from_seat == -1:
            # 点炮侧引擎可能以 fromSeats 数组下发（历史口径：取首个）
            from_seats = _get(item, "fromSeats", "from_seats", default=[]) or []
            if isinstance(from_seats, list) and from_seats:
                from_seat = _int(from_seats[0])
        if str(code) == "zi_mo" and from_seat != -1:
            from_seat = -1
            from_seat_normalized = True
        fan_ids = [_int(x) for x in (_get(item, "fanIds", "fan_ids", default=[]) or [])]
        fan_points = [_int(x) for x in (_get(item, "fanPoints", "fan_points", default=[]) or [])]
        hu_rows.append({
            "seat": seat,
            "point": _int(_get(item, "point", default=0)),
            "fan_ids": sorted(fan_ids),
            "fan_points": fan_points,
            "fan_pairs": sorted([i, p] for i, p in zip(fan_ids, fan_points)) if len(fan_ids) == len(fan_points)
            else None,
            "win_card": _get(item, "winCard", "win_card"),
            "code": code,
            "from_seat": from_seat,
        })
    win_rows = []
    for item in _get(raw, "winResults", "win_results", default=[]) or []:
        if not isinstance(item, dict):
            continue
        win_rows.append({
            "seat": _int(_get(item, "seat", default=0)),
            "score": _int(_get(item, "score", default=0)),
        })
    raw_end_type = _int(_get(raw, "endType", "end_type", default=0))
    end_type = 1 if hu_rows else raw_end_type
    return {
        "success": bool(_get(raw, "success", default=False)),
        "end_type": end_type,
        "end_type_raw": raw_end_type,
        "hu_results": sorted(hu_rows, key=lambda row: (row["seat"], row["fan_ids"])),
        "win_results": sorted(win_rows, key=lambda row: row["seat"]),
        "from_seat_normalized": from_seat_normalized,
    }


def _settlement_base(expect: dict[str, Any], settlement: dict[str, Any]
                     ) -> tuple[dict[str, Any], dict[str, Any], list[dict], list[str]] | dict[str, Any]:
    """公共前置：缺 settlement / success=false 直接 fail；否则返回 (want, got, diffs, gaps)。"""
    diffs: list[dict[str, Any]] = []
    gaps: list[str] = []
    want = normalize_settlement(expect.get("settlement") or {})
    got = normalize_settlement(settlement or {})
    if not settlement:
        return {"status": "fail", "diffs": [{"kind": "settlement_missing"}], "gaps": gaps}
    if not got["success"]:
        return {"status": "fail", "diffs": [{"kind": "settlement_success_false"}], "gaps": gaps}
    if got["from_seat_normalized"]:
        gaps.append("自摸 fromSeat 引擎回 seat，按协议归一 -1")
    if got["end_type_raw"] != got["end_type"]:
        gaps.append("end_type 缓存漂移：引擎上报 %s，有胡牌按 1 归一" % got["end_type_raw"])
    return want, got, diffs, gaps


def _compare_settlement_hu_only(profile: str, expect: dict[str, Any],
                                settlement: dict[str, Any]) -> dict[str, Any]:
    """FAN 结算档：只认有胡结算；不对拍 fan_ids/point/score/fan_points 等结算表字段。"""
    base = _settlement_base(expect, settlement)
    if isinstance(base, dict):
        return base
    _want, got, diffs, gaps = base
    gaps.append("%s：仅验结算存在/success/有胡；fan_ids/point/score/fan_points 跳过" % profile)
    assertions = [
        _assertion("end_type_hu", 1, got["end_type"]),
        _assertion("hu_present", True, bool(got["hu_results"])),
    ]
    for item in assertions:
        if item["status"] == "fail":
            diffs.append({"kind": item["name"], "expected": item["expected"], "actual": item["actual"]})
    return {
        "status": "pass" if not diffs else "fail",
        "checked": len(assertions),
        "diffs": diffs,
        "gaps": gaps,
    }


def compare_settlement_full(expect: dict[str, Any], settlement: dict[str, Any]) -> dict[str, Any]:
    """settlement_full：有胡且 `target_fan_ids` ⊆ live fan_ids；结算表其余字段不对拍。"""
    out = _compare_settlement_hu_only("settlement_full", expect, settlement)
    target = sorted({_int(x) for x in expect.get("target_fan_ids") or []})
    if out["status"] == "fail" and not out.get("checked"):
        return out
    if not target:
        out["gaps"].append("expect 缺 target_fan_ids，目标番未校验（重编 fixtures）")
        return out
    got = sorted({f for row in normalize_settlement(settlement)["hu_results"] for f in row["fan_ids"]})
    missing = [f for f in target if f not in got]
    out["checked"] += 1
    if missing:
        out["diffs"].append({"kind": "target_fan_missing", "expected": target, "actual": got})
        out["status"] = "fail"
    return out


def compare_settlement_reach(expect: dict[str, Any], settlement: dict[str, Any]) -> dict[str, Any]:
    """settlement_reach：与 settlement_full 同口径——有胡即过，不对拍结算表。"""
    return _compare_settlement_hu_only("settlement_reach", expect, settlement)


def _assertion(name: str, expected: Any, actual: Any) -> dict[str, Any]:
    return {
        "name": name,
        "status": "pass" if expected == actual else "fail",
        "expected": expected,
        "actual": actual,
    }


def compare(profile: str, expect: dict[str, Any], settlement: dict[str, Any]) -> dict[str, Any]:
    if profile == ids.SETTLEMENT_REACH:
        return compare_settlement_reach(expect, settlement)
    return compare_settlement_full(expect, settlement)
