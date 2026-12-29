# -*- coding: utf-8 -*-
"""fan planner 适配层：KB FanCase（无财基型）→ fan_hand/result → plan_for。

转换规则（设计 §5.4/§5.6）：
- 非副露有财番型：final.tiles = 基型14 − 一张胡张值 + [-1]（cai 占位）；
- 副露有财番型：concealed = 基型 − 一张非胡张自然牌 + [-1]（win 必须保留在 concealed）；
- 庄家倍率 = 能力 `settlement.banker_multiplier` 公式（变量为规则键），未声明则无该 buff；
- 规则取值 = 牌桌 rule（游戏定义 rule.file / 基座 test-config）+ 用例配置；公式所需键缺失即 Blocked；
- seed 由 plan_seed_id（带基座前缀）稳定哈希派生，保证同 case 重跑同墙序。
"""
from __future__ import annotations

import ast
import hashlib
import operator
from typing import Any

from features.fan import settlement as C
from features.fan import wall_align
from features.fan import planner_core
from features.fan.planner_core import Blocked  # re-export

def stable_seed(case_id: str) -> int:
    return int(hashlib.sha256(case_id.encode("utf-8")).hexdigest()[:8], 16)


_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
        ast.Pow: operator.pow, ast.FloorDiv: operator.floordiv, ast.USub: operator.neg}


def eval_formula(formula: str, values: dict[str, Any]) -> int:
    """整数四则/幂公式求值（变量取规则键）；缺变量 Blocked。"""
    def walk(node):
        if isinstance(node, ast.Expression):
            return walk(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, int):
            return node.value
        if isinstance(node, ast.Name):
            if node.id not in values:
                raise Blocked("公式 %s 缺规则键：%s" % (formula, node.id))
            return int(values[node.id])
        if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
            return _OPS[type(node.op)](walk(node.left), walk(node.right))
        if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
            return _OPS[type(node.op)](walk(node.operand))
        raise Blocked("公式不支持的语法：%s" % formula)

    return int(walk(ast.parse(str(formula), mode="eval")))


def _int_or_raw(value: Any) -> Any:
    try:
        return int(value)
    except (TypeError, ValueError):
        return value


def _meld_shape(fan_hand: dict) -> str:
    """副露形状 token（与 rules.planner.meld_shape_map 的键一致）。"""
    melds = (fan_hand.get("final") or {}).get("melds") or []
    types = [str(m.get("type")) for m in melds]
    final = fan_hand.get("final") or {}
    piao = int(fan_hand.get("piao_count") or 0)
    if len(types) == planner_core.MAX_CHI_MELDS and all(t == "chi" for t in types):
        return "chi_x4"
    if piao > 0 and final.get("cai") is not None and len(types) == 1 and types[0] in ("ming_gang", "an_gang"):
        return "piao_kong"
    if types == ["ming_gang"]:
        return "ming_gang"
    if types and types[0] == "ming_gang" and any(t == "bu_gang" for t in types[1:]):
        return "ming_bu_chain"
    if types and all(t == "an_gang" for t in types):
        if len(types) > 1 or final.get("cai") is not None:
            return "an_gang_chain"
        return "an_gang"
    return ""


def build_planner_inputs(fan_case, method: str,
                        rules: dict | None = None) -> tuple[dict, dict, dict]:
    """FanCase + method → (fan_hand, result, rule_state)。"""
    fan_id = int(fan_case.fan_id)
    row = (fan_case.expected or {}).get(method)
    if row is None:
        raise Blocked("期望结算缺少胡法行：%s" % method)
    rules = rules or getattr(fan_case, "rules", {}) or {}
    planner_rules = rules.get("planner") or {}
    table = dict(getattr(fan_case, "profile", {}) or {})
    rule_state: dict[str, Any] = {}
    for key, value in (getattr(fan_case, "base_rules", {}) or {}).items():
        if value not in (None, ""):
            rule_state[key] = _int_or_raw(value)
    for key, chosen in (fan_case.config or {}).items():
        if chosen not in (None, "", "—"):
            rule_state[key] = _int_or_raw(chosen)
    formula = table.get("banker_multiplier")
    buffs = []
    if formula:
        buffs = [{"code": C.BANKER_BUFF, "value": eval_formula(str(formula), rule_state),
                  "desc": "牢庄"}]
    pay_rules = ((rules.get("settlement") or {}).get("pay_rules") or {}).values()
    contract = next((dict(r) for r in pay_rules if isinstance(r, dict) and r.get("config_key")), {})

    hand = [int(v) for v in fan_case.hand_values]
    win = int(fan_case.win_value)
    melds = [dict(m) for m in (fan_case.melds or [])]
    has_cai = str(fan_case.cai_rule or "") != "无"
    piao = int(fan_case.piao_count or 0)

    final: dict[str, Any] = {"win_tile": win}
    if melds:
        concealed = list(hand)
        if has_cai:
            # 有财副露：基型(含胡张)整体 + 插入一个占位（win 必须保留在 concealed）
            concealed.append(-1)
        final["concealed"] = concealed
        final["melds"] = melds
        if has_cai:
            final["cai"] = {"count": 1}
    else:
        # 基型（剥财后，含胡张）= 无财终局；有财时直接追加一个占位恢复 14 张
        tiles = list(hand)
        if has_cai:
            tiles.append(-1)
            final["cai"] = {"count": 1}
        final["tiles"] = tiles
        final["melds"] = []
    if win not in (final.get("tiles") or final.get("concealed") or []):
        raise Blocked("win_tile 不在终局牌型")

    history_map = planner_rules.get("history_by_fan") or {}
    shape_map = planner_rules.get("meld_shape_map") or {}
    special_map = planner_rules.get("special_shape_by_fan") or {}
    history = history_map.get(str(fan_id)) or history_map.get(fan_id) or ""
    shape = shape_map.get(_meld_shape({"final": final, "piao_count": piao}), "")
    special = special_map.get(str(fan_id)) or special_map.get(fan_id) or ""
    fan_hand = {
        "id": "FH-%d-01" % fan_id,
        "name": fan_case.fan_name,
        "slug": fan_case.slug,
        "status": "ready",
        "methods": list(fan_case.methods),
        "piao_count": piao,
        "history": {"required": [history] if history else []},
        "constraints": {"special_shape": special},
        "shape": shape,
        "conditions": (["先飘后杠"] if "先飘后杠" in (fan_case.conditions or "") else []),
        "expected": {"fan_ids": [int(v) for v in row["vector"]],
                     "fan_points": [int(v) for v in (row.get("fan_points") or [])]},
        "final": final,
    }
    result = {
        "id": "RES-%d-%s-KB" % (fan_id, method.upper()),
        "fan_hand_id": fan_hand["id"],
        "method": method,
        "winner": int(row["winner"]),
        "banker": 0,
        "from_seat": (-1 if method == "self" else int(row.get("from") or 0)),
        "win_tile": win,
        "fan_ids": [int(v) for v in row["vector"]],
        "fan_points": [int(v) for v in (row.get("fan_points") or [])],
        "point": int(row["point"]),
        "base_multi": int(row["point"]),
        "buffs": buffs,
        "win_results": [{"seat": int(s), "score": int(score)}
                        for s, score in sorted((row.get("net") or {}).items())],
        "end_type": 1,
        "golden": str(row.get("golden") or "confirmed"),
        "content": str(row.get("content") or ""),
        "rules": dict(rule_state),
        "contract": contract,
        "players": int(table.get("players") or len(row.get("net") or {})),
    }
    return fan_hand, result, rule_state


def _insert_window_passes(plan: dict) -> None:
    """补权窗应答（过）：编排未声明、但引擎会开 HU/敲响 窗的他家弃牌。

    - 飘后（赢家打出财神）：每次他家弃牌都开窗；
    - 飘前：弃牌命中赢家「财神百搭等牌集」（allow 字牌替代）时开窗；
    - 漏胡：已过同牌不再补；赢家自家摸打后清锁；
    - 下一组已有该弃牌的声明（吃/碰/杠/胡）或已排过（过）时不重复补。
    """
    from features.fan import planner_core as P

    winner = int(plan.get("winner") or 0)
    joker = int((plan.get("cai_context") or {}).get("actual_joker") or 0)
    hands: dict[int, list[int]] = {winner: [int(v) for v in (plan.get("target_hand") or [])]}
    for seat, cards in (plan.get("other_hands") or {}).items():
        hands[int(seat)] = [int(v) for v in (cards or [])]
    actions = plan.get("actions") or []
    out: list[dict] = []
    step = 0
    passed: set[int] = set()
    piao_seen = False

    def remove(seat: int, value: int, count: int) -> None:
        for _ in range(count):
            if int(value) in hands[seat]:
                hands[seat].remove(int(value))

    for gi, group in enumerate(actions):
        items = [dict(item) for item in (group.get("action_items") or [])]
        out.append({"step": step, "action_items": items})
        step += 1
        next_items = (actions[gi + 1].get("action_items") or []) if gi + 1 < len(actions) else []
        already = any(int(nxt.get("action_type") or 0) == 6
                      and int(nxt.get("seat") or 0) == winner for nxt in next_items)
        for item in items:
            typ = int(item.get("action_type") or 0)
            seat = int(item.get("seat") or 0)
            vals = [int(v) for v in (item.get("card_values") or [])]
            if typ == 1 and vals:
                value = vals[0]
                if seat == winner:
                    passed.clear()
                    if joker and value == joker:
                        piao_seen = True
                    continue
                need = piao_seen
                if not need and joker:
                    need = value in P.waits_pass(hands[winner], [value])
                claimed_here = any(
                    int(nxt.get("action_type") or 0) in (2, 3, 4, 5)
                    and value in [int(v) for v in (nxt.get("card_values") or [])]
                    for nxt in next_items)
                if need and value not in passed and not already and not claimed_here:
                    out.append({"step": step, "action_items": [
                        {"action_type": 6, "seat": winner, "card_values": [], "flag": 0}]})
                    passed.add(value)
                    step += 1
                continue
            if typ == 2 and vals:
                need = [v for v in vals if v != value] if False else vals
                # 吃：手牌扣掉除弃牌外的两张（弃牌值取上一手）
                discard = None
                for prev in reversed(out):
                    plays = [i for i in (prev.get("action_items") or [])
                             if int(i.get("action_type") or 0) == 1]
                    if plays:
                        discard = int((plays[-1].get("card_values") or [0])[0])
                        break
                for v in vals:
                    if discard is None or v != discard:
                        remove(seat, v, 1)
            elif typ == 3 and vals:
                remove(seat, vals[0], 2)
            elif typ == planner_core.KONG and vals:
                remove(seat, vals[0], 1 if len(vals) < planner_core.KONG_SIZE else planner_core.KONG_SIZE)
    plan["actions"] = out


def plan_case(fan_case, method: str, seed: int | None = None,
              rules: dict | None = None) -> dict:
    """KB 用例 → (plan, settlement, fan_hand, result, rule_state)；Blocked 直接上抛。"""
    if not getattr(fan_case, "conditions", "") and str(
            (getattr(fan_case, "condition_values", {}) or {}).get("order") or "") == "piao_first":
        fan_case.conditions = "先飘后杠"
    fan_hand, result, rule_state = build_planner_inputs(fan_case, method, rules=rules)
    seed_id = fan_case.plan_seed_id() if hasattr(fan_case, "plan_seed_id") else fan_case.case_id
    seed = stable_seed(seed_id + "-" + method) if seed is None else int(seed)
    profile = getattr(fan_case, "profile", {}) or {}
    with planner_core.using(planner_core.Table.from_profile(profile)):
        plan, _hu = planner_core.plan_for(
            fan_hand, result, seed=seed,
            tiles=profile.get("tiles") or None,
            copies=int(profile.get("copies") or planner_core.KONG_SIZE))
        _insert_window_passes(plan)
        wall_align.align_plan_wall(plan, fan_hand)
    settlement = C.settlement_from_result(
        result, fan_hand, fan_names=getattr(fan_case, "fan_names", None))
    return {
        "plan": plan,
        "settlement": settlement,
        "fan_hand": fan_hand,
        "result": result,
        "rule_state": rule_state,
        "seed": seed,
    }
