# -*- coding: utf-8 -*-
"""fan 结算与胡型工具 —— 移植自 feat/casetest casetest/case_common.py（分支 a17e85b8）。

仅保留 planner/编码所需核心：牌值池、规则键、胡型判定、结算构造与自校验。
"""
from __future__ import annotations

import math
from collections import Counter
from functools import lru_cache
from typing import Any, Iterable

SUITED = ("wan", "tiao", "tong")
STANDARD_SUITS = ("wan", "tiao", "tong", "feng", "jian")
METHOD_CODES = {"self": "zi_mo", "discard": "dian_pao", "rob": "qiang_gang"}


@lru_cache(maxsize=1)
def catalog():
    """标准牌目录（vendored tiles.yaml）：数牌/字牌分类唯一来源。"""
    from features.shared import game_ctx, kb_ctx

    return game_ctx.TileCatalog(kb_ctx.tiles_doc())


@lru_cache(maxsize=1)
def default_tiles() -> tuple[int, ...]:
    return tuple(catalog().pool_values(list(STANDARD_SUITS)))


@lru_cache(maxsize=1)
def _suited() -> frozenset[int]:
    return frozenset(catalog().suited_values())


def counts(values: Iterable[int]) -> Counter:
    return Counter(int(v) for v in values)


def check_tile_pool(values: Iterable[int], tiles: Iterable[int], copies: int = 4) -> dict:
    value_set = set(int(v) for v in tiles)
    physical = [int(v) for v in values]
    bad = sorted({v for v in physical if v not in value_set})
    over = {v: n for v, n in counts(physical).items() if n > copies}
    return {"unknown": bad, "over": over, "total": len(physical)}


def _is_suited(value: int) -> bool:
    return int(value) in _suited()


def _can_meld(cnt: Counter) -> bool:
    values = sorted(v for v, n in cnt.items() if n > 0)
    if not values:
        return True
    first = values[0]
    if cnt[first] >= 3:
        nxt = cnt.copy()
        nxt[first] -= 3
        if _can_meld(nxt):
            return True
    if _is_suited(first) and cnt[first] and cnt[first + 1] and cnt[first + 2]:
        nxt = cnt.copy()
        nxt[first] -= 1
        nxt[first + 1] -= 1
        nxt[first + 2] -= 1
        if _can_meld(nxt):
            return True
    return False


def is_standard_win(tiles: Iterable[int]) -> bool:
    """3N2 标准胡型；不处理财神替代。"""
    vals = sorted(int(v) for v in tiles)
    if len(vals) != 14:
        return False
    cnt = Counter(vals)
    for pair in sorted(set(vals)):
        if cnt[pair] < 2:
            continue
        rest = cnt.copy()
        rest[pair] -= 2
        if _can_meld(rest):
            return True
    return False


def is_seven_pairs(tiles: Iterable[int]) -> bool:
    vals = [int(v) for v in tiles]
    if len(vals) != 14:
        return False
    counter = Counter(vals)
    # 历史口径（case_common.is_seven_pairs）：四张组按两对折算，牌面数 = 7 - 四张组数
    return (all(n in (2, 4) for n in counter.values())
            and len(counter) == 7 - sum(1 for n in counter.values() if n == KONG_SIZE))


def is_winning_hand(tiles: Iterable[int]) -> bool:
    return is_standard_win(tiles) or is_seven_pairs(tiles)


GANG_TYPES = ("ming_gang", "an_gang", "bu_gang")
BANKER_BUFF = "lao_zhuang"
KONG_SIZE = 4


def kong_count(fan_hand: dict) -> int:
    """赢家本小局成立的杠数（明杠/暗杠/补杠各计 1）。"""
    melds = ((fan_hand or {}).get("final") or {}).get("melds") or []
    return sum(1 for meld in melds if str(meld.get("type")) in GANG_TYPES)


def settlement_win_results(result: dict, fan_hand: dict,
                           banker_multiplier: int | None = None) -> list[dict]:
    """按牌局/过程推导净分：自摸 = 其余各家各付 番型分×庄家倍率 + 杠分；点炮只放炮者付。"""
    point = int(result.get("point") or 1)
    method = str(result.get("method") or "self")
    winner = int(result.get("winner", 0))
    players = int(result["players"])
    if banker_multiplier is None:
        banker_multiplier = next(
            (int(buff.get("value") or 0) for buff in (result.get("buffs") or [])
             if buff.get("code") == BANKER_BUFF),
            1,
        )
    pay = point * max(1, int(banker_multiplier))
    if method == "self":
        pay += kong_count(fan_hand)
        return [{"seat": seat, "score": (players - 1) * pay if seat == winner else -pay}
                for seat in range(players)]
    payer = int(result.get("from_seat", 0))
    return [{"seat": seat,
             "score": pay if seat == winner else (-pay if seat == payer else 0)}
            for seat in range(players)]


def settlement_from_result(result: dict, fan_hand: dict,
                           fan_names: dict[int, str] | None = None) -> dict:
    """把 result 目标转成归档层 settlement（snake_case；对拍前统一归一）。"""
    winner = int(result["winner"])
    method = str(result["method"])
    code = METHOD_CODES[method]
    win_tile = int(result.get("win_tile") or fan_hand["final"]["win_tile"])
    fan_ids = [int(v) for v in (result.get("fan_ids") or fan_hand["expected"]["fan_ids"])]
    fan_points = [int(v) for v in (result.get("fan_points") or fan_hand["expected"]["fan_points"])]
    fan_codes = list(result.get("fan_codes")
                     or [(fan_names or {}).get(v, str(v)) for v in fan_ids])
    from_seat = int(result.get("from_seat", -1 if method == "self" else 0))
    hu = {
        "seat": winner,
        "code": code,
        "from_seat": -1 if method == "self" else from_seat,
        "base_multi": int(result.get("base_multi") or result.get("point") or 1),
        "point": int(result.get("point") or 1),
        "win_card": win_tile,
        "fan_ids": fan_ids,
        "fan_codes": fan_codes,
        "fan_points": fan_points,
        "buffs": [dict(x) for x in (result.get("buffs") or [])],
        "result": [dict(x) for x in (result.get("win_results") or [])],
    }
    return {
        "success": True,
        "content": str(result.get("content") or ""),
        "end_type": int(result.get("end_type") or 1),
        "hu_results": [hu],
        "win_results": [dict(x) for x in (result.get("win_results") or [])],
        "details": [],
    }


def pay_shape(result: dict, fan_hand: dict | None = None,
              rule_state: dict | None = None) -> list[str]:
    """校验净分支付形态（不推导具体金额，金额由金标/引擎结算校准）。

    - 承包规则（规则包 settlement.pay_rules 的承包项，`result.contract`）开启且赢家摊数达门槛：
      自摸应为单一方承包（仅一个输家为负）；承包开关键缺取值即报错；
    - 否则自摸为其余各家各付；
    - 点炮：仅放铳者负，其余非赢家为 0。
    """
    problems: list[str] = []
    rows = result.get("win_results") or []
    if not rows:
        return problems
    scores = {int(x.get("seat")): int(x.get("score") or 0) for x in rows}
    winner = int(result.get("winner", -1))
    method = str(result.get("method") or "self")
    rules = rule_state or result.get("rules") or {}
    contract = result.get("contract") or {}
    contract_on = False
    key = str(contract.get("config_key") or "")
    if key:
        if key not in rules:
            problems.append("承包规则开关键缺取值：%s（规则文件/用例配置未给出）" % key)
        else:
            try:
                contract_on = int(rules[key]) > 0
            except (TypeError, ValueError):
                problems.append("承包规则开关键取值非法：%s=%r" % (key, rules[key]))
    tan_types = tuple(str(t) for t in (contract.get("tan_types") or ()))
    min_tan = int(contract.get("min_tan") or 0)
    meld_count = sum(1 for m in (((fan_hand or {}).get("final") or {}).get("melds") or [])
                     if str((m or {}).get("type")) in tan_types)
    others = [s for s in sorted(scores) if s != winner]
    negatives = [s for s in others if scores[s] < 0]
    if method == "self":
        if contract_on and min_tan and meld_count >= min_tan:
            if len(negatives) != 1:
                problems.append("承包支付形态应为单一承包方，实际负分座位=%s" % negatives)
        elif len(negatives) != len(others):
            problems.append("自摸支付形态应为其余各家各付，实际负分座位=%s" % negatives)
    elif method in ("discard", "rob"):
        payer = int(result.get("from_seat", -1))
        if payer not in scores or scores.get(payer) >= 0:
            problems.append("点炮支付形态应为放铳者付，实际放铳者分=%s" % scores.get(payer))
        for seat in others:
            if seat != payer and scores[seat] != 0:
                problems.append("点炮非放铳者不应付分：seat=%s score=%s" % (seat, scores[seat]))
    return problems


POINT_MODES = {
    "pow2_fan": lambda pts: 2 ** sum(pts),
    "sum_fan": sum,
    "product": lambda pts: math.prod(max(1, p) for p in pts),
}


def point_problems(point: int, fan_points: list[int], mode: str | None) -> list[str]:
    """能力 `settlement.point`：期望 point 与番型分按口径一致；番型分未声明（—）或口径未声明不校验。"""
    if not mode or not fan_points:
        return []
    rule = POINT_MODES.get(str(mode))
    if rule is None:
        return ["settlement.point 口径未知: %s（可选 %s）" % (mode, "/".join(POINT_MODES))]
    want = rule([int(p) for p in fan_points])
    return [] if int(point) == want else ["point=%s 与番型分 %s 按 %s 应为 %s" % (point, fan_points, mode, want)]


def result_problems(result: dict, fan_hand: dict | None = None) -> list[str]:
    problems: list[str] = []
    for key in ("id", "fan_hand_id", "method", "winner", "win_results", "end_type"):
        if key not in result:
            problems.append("result 缺字段：%s" % key)
    if result.get("method") not in ("self", "discard", "rob"):
        problems.append("result.method 非法：%s" % result.get("method"))
    if fan_hand is not None:
        if str(result.get("fan_hand_id")) != str(fan_hand.get("id")):
            problems.append("result.fan_hand_id 与 fan_hand 不一致")
        if result.get("method") not in (fan_hand.get("methods") or []):
            problems.append("result.method 不在 fan_hand.methods")
        expected = fan_hand.get("expected") or {}
        expected_ids = [int(v) for v in (expected.get("vector") or expected.get("fan_ids") or [])]
        result_ids = [int(v) for v in (result.get("fan_ids") or [])]
        if expected_ids and result_ids and sorted(expected_ids) != sorted(result_ids):
            problems.append("result.fan_ids 与 fan_hand.expected.vector/fan_ids 不一致")
        expected_win = (fan_hand.get("final") or {}).get("win_tile")
        if expected_win is not None and result.get("win_tile") is not None:
            if int(expected_win) != int(result["win_tile"]):
                problems.append("result.win_tile 与 fan_hand.final.win_tile 不一致")
    fan_ids = [int(v) for v in (result.get("fan_ids") or [])]
    fan_points = [int(v) for v in (result.get("fan_points") or [])]
    if fan_ids and fan_points and len(fan_ids) != len(fan_points):
        problems.append("fan_ids/fan_points 长度不一致")
    if fan_points and result.get("point"):
        prod = 1
        for p in fan_points:
            prod *= max(1, p)
        if int(result["point"]) != prod:
            problems.append("point=%s 与 fan_points 乘积 %s 不一致" % (result["point"], prod))
    rows = result.get("win_results") or []
    if rows:
        if sum(int(x.get("score") or 0) for x in rows) != 0:
            problems.append("win_results 净分和不为 0")
        scores = {int(x.get("seat")): int(x.get("score") or 0) for x in rows}
        winner = int(result.get("winner", -1))
        if winner in scores and scores[winner] <= 0:
            problems.append("赢家净分不为正")
        if int(result.get("end_type") or 0) != 1:
            problems.append("positive result.end_type 应为 1")
        problems.extend(pay_shape(result, fan_hand))
    return problems
