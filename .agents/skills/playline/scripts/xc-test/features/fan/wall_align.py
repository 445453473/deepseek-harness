# -*- coding: utf-8 -*-
"""墙序对齐 —— 移植自 feat/casetest build_fixtures.py 的 _align_wall/apply_wall_alignment。

引擎口径：普通摸牌取墙头，杠后补牌取墙尾；按动作流模拟一遍并把需要的牌换到
本次摸牌位置，保证终局手牌闭平。只调整未消费的牌，不改变牌池计数。
"""
from __future__ import annotations

from collections import Counter

from features.fan import planner_core as P
from features.fan import settlement as C


def _suit(tile: int) -> str | None:
    tile = C.catalog().by_value(int(tile)) if C._is_suited(int(tile)) else None
    return tile.suit if tile is not None else None


def _find_chow(hand: list[int], tile: int) -> tuple[int, int] | None:
    suit = _suit(tile)
    if not suit:
        return None
    for i, a in enumerate(hand):
        if _suit(a) != suit:
            continue
        for j, b in enumerate(hand):
            if i == j or _suit(b) != suit:
                continue
            group = sorted([tile, a, b])
            if group[1] == group[0] + 1 and group[2] == group[1] + 1:
                return a, b
    return None


def _align_wall(wall: list[int], hands: dict[int, list[int]], actions: list[dict],
                banker: int, target_concealed: dict[int, list[int]] | None = None,
                win_tile: int | None = None,
                trace: dict | None = None) -> list[int] | None:
    player_count = len(hands)
    wall = list(wall)
    hands = {int(k): list(v) for k, v in hands.items()}
    target = {int(k): list(v) for k, v in (target_concealed or {}).items()}
    head = 0
    tail = len(wall) - 1
    winner = next(iter(target), banker)
    used: set[int] = set()
    drawn: list[dict] = []
    must_draw = True
    draw_tail = False
    current = banker
    last_discard: int | None = None
    last_discard_seat = -1

    def note(idx: int, seat: int, card: int, typ: int) -> None:
        if trace is not None:
            trace.setdefault("used", set()).add(idx)
            trace.setdefault("drawn", []).append(
                {"index": idx, "seat": seat, "card": int(card), "action_type": typ})

    def pick_free(seat: int) -> int | None:
        tgt = target.get(seat)
        if not tgt:
            return None
        cur = Counter(hands[seat])
        need = Counter(tgt)
        if win_tile is not None:
            need[win_tile] -= 1
            if need[win_tile] <= 0:
                need.pop(win_tile, None)
        for value, count in need.items():
            if cur[value] < count:
                return int(value)
        return None

    def consume(card: int | None, seat: int | None = None) -> int | None:
        nonlocal head, tail
        idx = tail if draw_tail else head
        if idx in used:
            return None
        if card is None and seat is not None:
            card = pick_free(seat)
        if card is not None and wall[idx] != card:
            candidates = [j for j, v in enumerate(wall)
                          if v == card and j not in used and j != idx]
            if not candidates:
                return None
            j = candidates[0]
            wall[idx], wall[j] = wall[j], wall[idx]
        drawn = wall[idx]
        used.add(idx)
        note(idx, seat if seat is not None else -1, drawn, 1)
        if draw_tail:
            tail -= 1
        else:
            head += 1
        return drawn

    for step in actions or []:
        for item in step.get("action_items") or []:
            typ = int(item.get("action_type") or 0)
            seat = int(item.get("seat", -1))
            values = [int(v) for v in (item.get("card_values") or [])]
            if typ in (6, 8):
                continue  # 过 / 起手报听：不占摸牌回合
            if typ == 2 and not values:
                continue  # 跟飘应答（piao-follow ack，引擎 mask=2）：不占摸牌回合
            if typ == 1:
                if seat != current:
                    continue
                card = values[0] if values else None
                if must_draw:
                    want = None
                    if card is not None:
                        cur = hands.get(seat, []).count(card)
                        need = (target.get(seat) or []).count(card)
                        # 他家摸打同张（引擎按定张校验弃牌）；赢家保持原口径：
                        # 打出牌不在手牌、或终局仍需要该牌时，让本次摸牌补同值。
                        if seat != winner or card not in hands.get(seat, []) or need >= cur:
                            want = card
                    drawn = consume(want, seat)
                    if drawn is None:
                        return None
                    hands[seat].append(drawn)
                if card is None or card not in hands.get(seat, []):
                    return None
                hands[seat].remove(card)
                last_discard = card
                last_discard_seat = seat
                current = (seat + 1) % player_count
                must_draw = True
                draw_tail = False
                continue
            if typ in (2, 3, 4):
                is_claim = (must_draw and last_discard is not None
                            and seat != last_discard_seat
                            and values and (last_discard in values
                                            or (typ == 2 and _find_chow(hands[seat], last_discard) is not None)))
                if is_claim:
                    if typ == 2:
                        pair = _find_chow(hands[seat], last_discard)
                        if pair is None:
                            return None
                        hands[seat].remove(pair[0])
                        hands[seat].remove(pair[1])
                        must_draw = False
                        draw_tail = False
                    elif typ == 3:
                        if hands[seat].count(last_discard) < 2:
                            return None
                        hands[seat].remove(last_discard)
                        hands[seat].remove(last_discard)
                        must_draw = False
                        draw_tail = False
                    else:
                        if hands[seat].count(last_discard) < 3:
                            return None
                        for _ in range(3):
                            hands[seat].remove(last_discard)
                        must_draw = True
                        draw_tail = True
                    current = seat
                    last_discard = None
                    last_discard_seat = -1
                    continue
                # 自杠 / 补杠
                if seat != current:
                    return None
                value = values[0] if values else None
                if value is None:
                    return None
                if must_draw:
                    # 手里不足 4 张时，第 4 张必须就是本次摸牌（暗杠/补杠同口径）
                    want = value if hands[seat].count(value) < P.KONG_SIZE else None
                    drawn = consume(want, seat)
                    if drawn is None:
                        return None
                    hands[seat].append(drawn)
                for _ in range(P.KONG_SIZE):
                    if value in hands[seat]:
                        hands[seat].remove(value)
                must_draw = True
                draw_tail = True
                continue
            if typ == 5:
                card = values[0] if values else None
                if last_discard is not None and seat != last_discard_seat and card == last_discard:
                    continue
                if seat != current or card is None:
                    continue
                if must_draw:
                    drawn = consume(card, seat)
                    if drawn is None:
                        return None
                    hands[seat].append(drawn)
                continue
    return wall


def align_plan_wall(plan: dict, fan_hand: dict) -> bool:
    """把动作流需要的摸牌/杠后补牌对齐到墙头/墙尾（plan dict 直改，返回是否对齐）。"""
    wall = [int(v) for v in (plan.get("wall") or [])]
    hands = {int(plan["winner"]): [int(v) for v in plan["target_hand"]]}
    for seat, cards in (plan.get("other_hands") or {}).items():
        hands[int(seat)] = [int(v) for v in cards]
    if len(hands) != P.T().players or len(wall) != P.T().wall:
        return False
    final = fan_hand.get("final") or {}
    concealed = [int(v) for v in (final.get("concealed") if final.get("concealed") is not None
                                  else final.get("tiles") or [])]
    cai = plan.get("cai_context") or {}
    if cai.get("hand_uses_cai"):
        joker = int(cai.get("hand_joker") or 0)
        concealed = [joker if v == -1 else v for v in concealed]
    target = {int(plan["winner"]): concealed}
    win_tile = int(final.get("win_tile") or 0) or None
    aligned = _align_wall(wall, hands, plan.get("actions") or [],
                          int(plan.get("banker") or 0), target, win_tile)
    if aligned is not None:
        plan["wall"] = aligned
        return True
    return False


def guard_joker_placement(plan: dict, fan_hand: dict, joker: int,
                          winner_hand_joker: bool = False,
                          winner_draw_joker: bool = False) -> bool:
    """§5.5 财神放置守卫：财神只允许在 赢家手牌(带财) / 赢家专属摸牌位 / 墙尾。

    违规的 consumed 位财神迁移到未消费的高位（非财神），迁移后重放模拟必须仍对齐；
    其他座位手牌出现财神直接判失败。
    """
    winner = int(plan["winner"])
    hands = {winner: [int(v) for v in plan["target_hand"]]}
    for seat, cards in (plan.get("other_hands") or {}).items():
        hands[int(seat)] = [int(v) for v in cards]
    for seat, cards in hands.items():
        hits = cards.count(joker)
        if seat == winner and winner_hand_joker:
            if hits != 1:
                return False
        elif hits:
            return False

    def simulate(wall: list[int]) -> tuple[set[int], list[dict]] | None:
        trace: dict = {}
        aligned = _align_wall(wall, {s: list(v) for s, v in hands.items()},
                              plan.get("actions") or [], int(plan.get("banker") or 0),
                              None, None, trace=trace)
        if aligned is None:
            return None
        if aligned != list(wall):
            return None
        return trace["used"], trace["drawn"]

    wall = [int(v) for v in plan["wall"]]
    sim = simulate(wall)
    if sim is None:
        return False
    used, drawn = sim

    def is_allowed(entry: dict) -> bool:
        return (int(entry["seat"]) == winner and winner_draw_joker)

    flip_index = len(wall) - P.FLIP_FROM_END if plan.get("flip_index") is None else int(plan["flip_index"])
    fixed_slots = {int(plan.get("win_wall_index") or -1)}
    offenders = sorted({
        int(e["index"]) for e in drawn
        if int(e["card"]) == joker and int(e["index"]) not in fixed_slots
        and not is_allowed(e)
    } | {i for i, v in enumerate(wall) if v == joker and i in used
         and i != flip_index and i not in fixed_slots and not any(
             e["index"] == i and is_allowed(e) for e in drawn)})
    free = [i for i in range(len(wall) - 1, -1, -1)
            if i not in used and wall[i] != joker and i != flip_index]
    for idx in offenders:
        if wall[idx] != joker:
            continue
        while free and (free[-1] in used or wall[free[-1]] == joker):
            free.pop()
        if not free:
            return False
        target = free.pop()
        wall[idx], wall[target] = wall[target], wall[idx]
    if offenders:
        plan["wall"] = wall
        sim2 = simulate(plan["wall"])
        if sim2 is None:
            return False
        used, drawn = sim2
    plan["joker_guard"] = {
        "joker": joker,
        "used_slots": sorted(used),
        "drawn_joker": [{"index": int(e["index"]), "seat": int(e["seat"]),
                         "action_type": int(e["action_type"])}
                        for e in drawn if int(e["card"]) == joker],
    }
    return True
