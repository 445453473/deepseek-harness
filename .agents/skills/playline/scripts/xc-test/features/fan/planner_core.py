# -*- coding: utf-8 -*-
"""fan planner 核心 —— 忠实移植自 feat/casetest casetest/plan_case.py（分支 a17e85b8）。

移植约定：
- `_paths`/`fan_hand_catalog` 依赖剥离；牌桌几何（人数/墙长/手牌张数/财神牌值/翻牌位/字牌集）
  全部来自 `Table`（由 GameCtx 能力与牌表派生，`using()` 注入），不写死任何玩法取值；
- 其余规划器（无副露/点炮/天胡/地胡/十风/财飘/副露族）逐行保留原算法与 blocked 语义；
- 输出 plan dict 契约与历史一致：banker/winner/target_hand/other_hands/wall/
  win_wall_index/cai_context/actions(/meld_plan/steps_text)。

财神模式取牌桌 `Table.mode`（fixed / flip）；flip 的替身牌值 = `Table.cai`。
"""
from __future__ import annotations

import contextlib
import contextvars
import random
from collections import Counter
from dataclasses import dataclass
from typing import Any

from features.fan import settlement as C


class Blocked(ValueError):
    pass


CAI = -1
KONG_SIZE = 4            # 杠 = 同值 4 张（每面张数上限同此）
FLIP_FROM_END = 2        # 翻财神缺省翻牌位：牌墙末第二张
MAX_CHI_MELDS = 4        # 大吊车 = 4 副吃 + 单吊
ROB_SEATS = 4            # 抢杠编排固定 4 个不同角色座位（庄/赢家/放碰家/末家）


@dataclass(frozen=True)
class Table:
    players: int
    wall: int
    hand: int
    cai: int                 # fixed：实际财神牌值；flip：替身牌值
    mode: str                # fixed / flip
    flip_index: int
    honors: tuple[int, ...]

    @classmethod
    def from_profile(cls, profile: dict) -> "Table":
        for key in ("players", "wall", "hand", "cai", "mode"):
            if profile.get(key) in (None, ""):
                raise Blocked("牌桌缺 %s（GameCtx 未提供）" % key)
        wall = int(profile["wall"])
        flip = profile.get("flip_index")
        tiles = set(int(v) for v in (profile.get("tiles") or C.default_tiles()))
        honors = tuple(v for v in C.catalog().honor_values() if v in tiles)
        return cls(players=int(profile["players"]), wall=wall, hand=int(profile["hand"]),
                   cai=int(profile["cai"]), mode=str(profile["mode"]),
                   flip_index=int(flip) if flip is not None else wall - FLIP_FROM_END,
                   honors=honors)

    def others(self, seat: int = 0) -> list[int]:
        return [s for s in range(self.players) if s != seat]

    def sizes(self, seats: list[int] | None = None, **override: int) -> dict[int, int]:
        out = {s: self.hand for s in (self.others(0) if seats is None else seats)}
        out.update({int(k[1:]): v for k, v in override.items()})
        return out


_TABLE: contextvars.ContextVar[Table] = contextvars.ContextVar("fan_planner_table")


def T() -> Table:
    try:
        return _TABLE.get()
    except LookupError:
        raise Blocked("planner 牌桌未注入（需 planner_core.using(Table)）") from None


@contextlib.contextmanager
def using(table: Table):
    token = _TABLE.set(table)
    try:
        yield table
    finally:
        _TABLE.reset(token)


def _check_wall(wall: list[int]) -> None:
    if len(wall) != T().wall:
        raise Blocked("牌墙不是 %d 张" % T().wall)


def _full_pool(tiles: list[int], copies: int = 4) -> Counter:
    return Counter({int(v): int(copies) for v in tiles})


def _target_hand(fan_hand: dict) -> tuple[list[int], int, int, str]:
    """返回 (natural_pre_win, cai_count, win, special)；natural 已剔除财神占位。"""
    status = str(fan_hand.get("status") or "ready")
    if status != "ready":
        raise Blocked("fan_hand_status:%s:%s"
                      % (status, fan_hand.get("blocked_reason") or ""))
    final = fan_hand.get("final") or {}
    if final.get("melds"):
        raise Blocked("unsupported_melds")
    cai = final.get("cai") or {}
    cai_count = int(cai.get("count") or 0) if cai else 0
    history = [str(x) for x in ((fan_hand.get("history") or {}).get("required") or [])]
    allowed = {"self_draw", "men_qing", "ten_wind", "tian_hu", "di_hu"}
    if cai_count:
        allowed |= {"qiao_xiang", "piao"}
    if history and not (status == "ready" and set(history) <= allowed):
        raise Blocked("unsupported_history:%s" % history)
    if (fan_hand.get("constraints") or {}).get("qiao_xiang") and not cai_count:
        raise Blocked("unsupported_qiao_xiang")
    special = str((fan_hand.get("constraints") or {}).get("special_shape") or "")
    tiles = [int(v) for v in (final.get("tiles") or [])]
    if len(tiles) != T().hand + 1:
        raise Blocked("final.tiles 不是 %d 张：%s" % (T().hand + 1, len(tiles)))
    win = int(final.get("win_tile"))
    if win not in tiles:
        raise Blocked("win_tile 不在 final.tiles")
    hand = tiles.copy()
    hand.remove(win)
    placeholders = sum(1 for v in hand if v == CAI)
    if placeholders != cai_count:
        raise Blocked("财神占位 %s != cai.count %s" % (placeholders, cai_count))
    natural = [v for v in hand if v != CAI]
    if not special and not cai_count and not (C.is_standard_win(tiles) or C.is_seven_pairs(tiles)):
        raise Blocked("final.tiles 不是 3N2/七对")
    return natural, cai_count, win, special


def _available(remaining: Counter, tiles: list[int], exclude_win: int | None = None,
               exclude_values: set[int] | None = None) -> list[int]:
    banned = set(int(v) for v in (exclude_values or set()))
    return [
        int(v)
        for v in tiles
        if remaining[int(v)] > 0 and int(v) != exclude_win and int(v) not in banned
    ]


def _take(remaining: Counter, value: int, n: int, why: str) -> None:
    value = int(value)
    if remaining[value] < n:
        raise Blocked("%s 缺牌 %s x%d（剩 %d）" % (why, value, n, remaining[value]))
    remaining[value] -= n


def _choose_values(remaining: Counter, tiles: list[int], count: int, rng: random.Random,
                   exclude_win: int | None = None,
                   exclude_values: set[int] | None = None) -> list[int]:
    """从剩余牌值中选 count 个不同值；不够时返回可用值。"""
    pool = _available(remaining, tiles, exclude_win, exclude_values)
    rng.shuffle(pool)
    picked = []
    for value in pool:
        if value in picked:
            continue
        picked.append(value)
        if len(picked) >= count:
            break
    if len(picked) < count:
        raise Blocked("可用的牌值不足以选出 %d 个不同值" % count)
    return picked


def _waits(hand: list[int], tiles: list[int] | None = None) -> set[int]:
    """听牌集：hand + t 成胡型的全部 t（权窗语义：弃牌命中听牌集才开 HU 窗）。

    手内含财神（Table.cai）时按财神百搭补算等牌（只顶数牌、受每面张数限制），
    与引擎开窗口径一致——规划期用它排除危险弃牌，避免编排外的 HU 窗。
    """
    cai = T().cai
    pool = tiles if tiles is not None else list(C.default_tiles())
    waits = {t for t in pool if C.is_winning_hand(list(hand) + [t])}
    if cai in hand:
        suited = [v for v in pool if C._is_suited(v)]
        for t in pool:
            full = list(hand) + [t]
            if cai not in full:
                continue
            idx = full.index(cai)
            rest = full[:idx] + full[idx + 1:]
            if any(rest.count(v) < KONG_SIZE and C.is_winning_hand(rest + [v]) for v in suited):
                waits.add(int(t))
    return waits


def waits_pass(hand: list[int], tiles: list[int] | None = None) -> set[int]:
    """权窗应答判定用等牌集：财神百搭允许顶数牌与字牌（引擎开窗口径）。"""
    cai = T().cai
    pool = tiles if tiles is not None else list(C.default_tiles())
    waits = {t for t in pool if C.is_winning_hand(list(hand) + [t])}
    if cai in hand:
        for t in pool:
            full = list(hand) + [t]
            if cai not in full:
                continue
            idx = full.index(cai)
            rest = full[:idx] + full[idx + 1:]
            if any(rest.count(v) < KONG_SIZE and C.is_winning_hand(rest + [v]) for v in pool):
                waits.add(int(t))
    return waits


def _build_hands(remaining: Counter, tiles: list[int], sizes: dict[int, int],
                 rng: random.Random, include_win: dict[int, int] | None = None,
                 exclude_win: int | None = None,
                 exclude_values: set[int] | None = None) -> dict[int, list[int]]:
    include_win = include_win or {}
    hands = {seat: [] for seat in sizes}
    for seat, size in sizes.items():
        if seat in include_win:
            win = int(include_win[seat])
            _take(remaining, win, 1, "其他座位含胡张")
            hands[seat].append(win)
        while len(hands[seat]) < size:
            pool = _available(remaining, tiles, exclude_win, exclude_values)
            if not pool:
                raise Blocked("无法为座位 %s 填满 %d 张" % (seat, size))
            value = pool[rng.randrange(len(pool))]
            _take(remaining, value, 1, "其他座位填充")
            hands[seat].append(value)
        hands[seat].sort()
    return hands


def _cai_plan(rs: dict, result: dict, hand: list[int], remaining: Counter,
              tiles: list[int], exclude_values: set[int] | None = None,
              requested: dict | None = None) -> tuple[dict, set[int], dict]:
    """确定财神类型与实体牌，再生成 cai_context（fixed：Table.cai 即实际财神；flip：X / Table.cai 替身）。"""
    extra = set(int(v) for v in (exclude_values or set()))
    cai = T().cai
    table_mode = T().mode
    declared = dict(requested or {})
    mode = str(declared.get("mode") or table_mode)
    if mode != table_mode:
        raise Blocked("财神类型与牌桌财神模式不一致：%s != %s" % (mode, table_mode))
    if cai in hand:
        raise Blocked("unsupported_cai_hand:财神牌已在目标手牌")
    if mode == "fixed":
        if declared.get("tile") not in (None, cai):
            raise Blocked("固定财神不能指定其它牌：%s" % declared.get("tile"))
        if cai in extra:
            raise Blocked("fixed 财神与胡张冲突")
        if cai not in remaining or remaining[cai] <= 0:
            raise Blocked("fixed 财神模式缺财神牌")
        context = {
            "mode": "fixed",
            "actual_joker": cai,
            "substitute": None,
            "flip_tile": None,
            "flip_index": None,
            "hand_uses_cai": False,
            "cai_source": "declared" if declared else "rule",
        }
        return context, {cai}, rs
    candidates = [
        int(v) for v in tiles
        if int(v) != cai and int(v) not in hand and int(v) not in extra
        and remaining[int(v)] > 0
    ]
    if not candidates:
        raise Blocked("flip 财神模式无可用翻牌")
    if declared.get("tile") is not None:
        actual = int(declared["tile"])
        if actual == cai or actual not in candidates:
            raise Blocked("声明的翻财神牌不可用：%s" % actual)
    else:
        actual = min(candidates)
    context = {
        "mode": "flip",
        "actual_joker": actual,
        "substitute": cai,
        "flip_tile": actual,
        "flip_index": T().flip_index,
        "hand_uses_cai": False,
        "cai_source": "declared" if declared else "rule",
    }
    return context, {actual, cai}, rs


def _fill_wall(remaining: Counter, tiles: list[int], fixed: dict[int, int],
               rng: random.Random, consume_fixed: bool = True) -> list[int]:
    size = T().wall
    wall = [0] * size
    for index, value in fixed.items():
        if consume_fixed:
            _take(remaining, value, 1, "牌墙固定位 %s" % index)
        wall[index] = int(value)
    for index in range(size):
        if wall[index]:
            continue
        pool = [v for v in tiles if remaining[int(v)] > 0]
        if not pool:
            raise Blocked("牌墙无法补齐到 %d 张" % size)
        value = pool[rng.randrange(len(pool))]
        _take(remaining, value, 1, "牌墙填充")
        wall[index] = int(value)
    return wall


def _candidate_wall(remaining: Counter, tiles: list[int], rng: random.Random,
                    count: int, win: int, exclude_values: set[int] | None = None) -> list[int]:
    return _choose_values(remaining, tiles, count, rng, exclude_win=win,
                          exclude_values=exclude_values)


PLAY, CHI, PONG, KONG, HU, PASS = 1, 2, 3, 4, 5, 6


def _steps(items: list[tuple[int, int, list[int]]], start: int = 0) -> list[dict]:
    """[(action_type, seat, card_values)] → 每步单动作组。"""
    return [{"step": start + i, "action_items": [{"action_type": typ, "seat": seat,
                                                  "card_values": list(values), "flag": 0}]}
            for i, (typ, seat, values) in enumerate(items)]


def _same_run(values: list[int], seats: int) -> bool:
    """连续一整圈（每家一张）同值出牌：触发跟打类规则，编排须避开。"""
    return any(all(values[i + k] == values[i] for k in range(seats))
               for i in range(len(values) - seats + 1))


def _history_set(fan_hand: dict) -> set[str]:
    return {str(x) for x in ((fan_hand.get("history") or {}).get("required") or [])}


# 孤张模板：每花色 9 值按 3 组轮换（组内间距≥3）分配座位 → 家内无吃搭档；
# 每家字牌取异值（财神恒排除）→ 家内无对子 → 对任何弃牌不开 碰/杠/吃/胡 窗。
# 跨家同值仅各持 1 张，不构成碰窗（碰窗需单家持≥2）。
def _suit_bases() -> list[int]:
    """各数牌花色的 1 号牌值（tiles.yaml 派生）。"""
    cat = C.catalog()
    return sorted(t.value for t in cat.tiles if t.suit in C.SUITED and t.num == 1)


def _isolated_honors() -> list[int]:
    return [v for v in T().honors if v != T().cai]


def _isolated_candidates(group: int) -> list[int]:
    """座位孤张候选序列（确定性）：本组三花色值优先，另两组作替补（间距守卫兜底），最后字牌。"""
    suited: list[int] = []
    for base in _suit_bases():
        suited.extend([base + group, base + 3 + group, base + 6 + group])
    for other_group in ((group + 1) % 3, (group + 2) % 3):
        for base in _suit_bases():
            for offset in range(3):
                value = base + offset + 3 * other_group
                if value not in suited:
                    suited.append(value)
    return suited + _isolated_honors()


def _build_isolated_hands(remaining: Counter, tiles: list[int], rng: random.Random,
                          sizes: dict[int, int], exclude_values: set[int],
                          win: int) -> dict[int, list[int]]:
    """孤张手牌构造（模板驱动，确定性）：数牌两两间距≥3 + 字牌异值 → 对任何弃牌不开 吃/碰/杠/胡 窗。

    用于带财（庄0 万能听）/杠链等场景的其他座位填充，从源头消除他家权窗（§权窗应答）：
    - 摸入任意 1 张（含墙 filler）后 14 张仍不可能成胡（无对子无刻子无顺子）；
    - 任何弃牌值不触发他家碰（无对子）/杠/吃（无相邻搭档）/胡窗。

    两阶段分配：数牌按候选序（本组优先）确定各家可占值；字牌按各家缺口做全局
    平衡分配（带重试）——顺序贪心会让末位座位饿死（实证 018：win 排除使
    某家数牌缺口 +1，前面座位先取走字牌后末家仅剩单值多张，异值约束不可满足）。
    """
    plan: dict[int, tuple[list[int], int]] = {}
    usage: Counter = Counter()
    for order, (seat, size) in enumerate(sorted(sizes.items())):
        group = order % 3
        suited: list[int] = []
        for value in _isolated_candidates(group):
            if len(suited) >= size or not C._is_suited(value):
                continue
            if (remaining[value] - usage[value] <= 0 or value == win
                    or value in exclude_values or value in suited
                    or any(C._is_suited(h) and 0 < abs(value - h) < 3 for h in suited)):
                continue
            usage[value] += 1
            suited.append(value)
        need = size - len(suited)
        if need > len(_isolated_honors()):
            raise Blocked("孤张手牌不足 seat %d（需 %d 仅得 %d）" % (seat, size, len(suited)))
        plan[seat] = (suited, need)
    honor_pool = [v for v in _isolated_honors()
                  if v != win and v not in exclude_values]
    assign: dict[int, list[int]] = {}
    for _attempt in range(64):
        used: Counter = Counter()
        trial: dict[int, list[int]] = {}
        ok = True
        for seat in sorted(plan):
            need = plan[seat][1]
            pool = [v for v in honor_pool if used[v] + 1 <= remaining[v] - usage[v]]
            rng.shuffle(pool)
            picked = pool[:need]
            if len(picked) < need:
                ok = False
                break
            for value in picked:
                used[value] += 1
            trial[seat] = picked
        if ok:
            assign = trial
            break
    if not assign:
        raise Blocked("孤张字牌分配失败（异值约束下池不足）")
    hands: dict[int, list[int]] = {}
    for seat, (suited, _need) in plan.items():
        hand = suited + assign[seat]
        for value in hand:
            _take(remaining, value, 1, "孤张填充")
        hands[seat] = sorted(hand)
    return hands


def _plan_self_tian_hu(rs: dict, fan_hand: dict, result: dict, rng: random.Random,
                       tiles: list[int], copies: int) -> dict:
    """天胡：庄家起手 14 张自摸，无任何出牌/副露。"""
    winner = int(result.get("winner", 0))
    banker = int(result.get("banker", winner))
    if winner != 0 or banker != 0:
        raise Blocked("tian_hu_only_supports_banker0")
    hand, cai_count, win, special = _target_hand(fan_hand)
    if cai_count:
        raise Blocked("tian_hu_with_cai_not_supported")
    if special or not C.is_winning_hand(hand + [win]):
        raise Blocked("tian_hu final 不是胡型")
    for _ in range(128):
        remaining = _full_pool(tiles, copies)
        for value, n in Counter(hand).items():
            remaining[int(value)] -= int(n)
        if any(n < 0 for n in remaining.values()):
            raise Blocked("目标手牌超过牌池")
        cai_context, cai_excluded, _ = _cai_plan(rs, result, hand, remaining, tiles,
                                                 exclude_values={win},
                                                 requested=result.get("cai"))
        wall_fixed = {0: win}
        _take(remaining, win, 1, "天胡胡张")
        cai = int(cai_context["actual_joker"])
        wall_fixed[T().flip_index] = cai
        _take(remaining, cai, 1, "财神位")
        other = _build_hands(remaining, tiles, T().sizes(),
                             rng, exclude_win=win,
                             exclude_values={win} | cai_excluded)
        if any(C.is_winning_hand(other[s]) for s in T().others()):
            continue
        wall = _fill_wall(remaining, tiles, wall_fixed, rng, consume_fixed=False)
        _check_wall(wall)
        return {
            "banker": 0,
            "winner": 0,
            "target_hand": hand,
            "other_hands": other,
            "wall": wall,
            "win_wall_index": 0,
            "cai_context": cai_context,
            "actions": [
                {"step": 0, "action_items": [{"action_type": 5, "seat": 0,
                                              "card_values": [win], "flag": 0}]},
            ],
        }
    raise Blocked("无法生成天胡 self case")


def _plan_self_di_hu(rs: dict, fan_hand: dict, result: dict, rng: random.Random,
                     tiles: list[int], copies: int) -> dict:
    """地胡：庄家只打出 1 张，下家首次摸牌自摸，无人吃碰杠。"""
    winner = int(result.get("winner", 1))
    banker = int(result.get("banker", 0))
    if banker != 0 or winner != 1:
        raise Blocked("di_hu_only_supports_banker0_winner1")
    hand, cai_count, win, special = _target_hand(fan_hand)
    if cai_count:
        raise Blocked("di_hu_with_cai_not_supported")
    if special or not C.is_winning_hand(hand + [win]):
        raise Blocked("di_hu final 不是胡型")
    for _ in range(128):
        remaining = _full_pool(tiles, copies)
        for value, n in Counter(hand).items():
            remaining[int(value)] -= int(n)
        if any(n < 0 for n in remaining.values()):
            raise Blocked("目标手牌超过牌池")
        cai_context, cai_excluded, _ = _cai_plan(rs, result, hand, remaining, tiles,
                                                 exclude_values={win},
                                                 requested=result.get("cai"))
        pool = _available(remaining, tiles, exclude_win=win,
                          exclude_values=set(hand) | cai_excluded)
        if not pool:
            continue
        wall0 = pool[rng.randrange(len(pool))]
        if C.is_winning_hand(hand + [wall0]):
            continue
        _take(remaining, wall0, 1, "地胡庄家弃牌")
        _take(remaining, win, 1, "地胡胡张")
        cai = int(cai_context["actual_joker"])
        _take(remaining, cai, 1, "财神位")
        wall_fixed = {0: wall0, 1: win, T().flip_index: cai}
        other = _build_hands(remaining, tiles, T().sizes(T().others(1)),
                             rng, exclude_win=win,
                             exclude_values={wall0, win} | cai_excluded)
        if C.is_winning_hand(other[0] + [wall0]):
            continue
        if any(C.is_winning_hand(other[s] + [wall0]) for s in T().others(1) if s != 0):
            continue
        wall = _fill_wall(remaining, tiles, wall_fixed, rng, consume_fixed=False)
        _check_wall(wall)
        return {
            "banker": 0,
            "winner": 1,
            "target_hand": hand,
            "other_hands": other,
            "wall": wall,
            "win_wall_index": 1,
            "cai_context": cai_context,
            "actions": [
                {"step": 0, "action_items": [{"action_type": 1, "seat": 0,
                                              "card_values": [wall0], "flag": 0}]},
                {"step": 1, "action_items": [{"action_type": 5, "seat": 1,
                                              "card_values": [win], "flag": 0}]},
            ],
        }
    raise Blocked("无法生成地胡 self case")


def _plan_self_ten_wind(rs: dict, fan_hand: dict, result: dict, rng: random.Random,
                        tiles: list[int], copies: int) -> dict:
    """十风：胡牌者本人连续打出 ≥10 张字牌后自摸。"""
    winner = int(result.get("winner", 0))
    banker = int(result.get("banker", winner))
    if winner != 0 or banker != 0:
        raise Blocked("ten_wind_only_supports_banker0")
    hand, cai_count, win, special = _target_hand(fan_hand)
    if cai_count:
        raise Blocked("ten_wind_with_cai_not_supported")
    if special or not C.is_winning_hand(hand + [win]):
        raise Blocked("ten_wind final 不是胡型")
    if win in T().honors:
        raise Blocked("ten_wind 胡张不能是字牌（摸到字牌需继续打出）")
    own_rounds = 10
    seats = T().players
    total_plays = own_rounds * seats
    for _ in range(512):
        remaining = _full_pool(tiles, copies)
        for value, n in Counter(hand).items():
            remaining[int(value)] -= int(n)
        if any(n < 0 for n in remaining.values()):
            raise Blocked("目标手牌超过牌池")
        cai_context, cai_excluded, _ = _cai_plan(rs, result, hand, remaining, tiles,
                                                 exclude_values={win},
                                                 requested=result.get("cai"))
        honor_pool = [v for v in T().honors if v not in cai_excluded and v != win]
        rng.shuffle(honor_pool)
        picks = [0] * total_plays
        used: Counter = Counter()
        exhausted = False
        for index in range(0, total_plays, seats):
            options = [v for v in honor_pool if used[v] < copies and remaining[v] > used[v]]
            if not options:
                exhausted = True
                break
            value = options[rng.randrange(len(options))]
            picks[index] = value
            used[value] += 1
            _take(remaining, value, 1, "十风字牌")
        if exhausted:
            raise Blocked("字牌不足以生成十风")
        # 孤张他家先于弃牌 pick 构建：孤张需要 13 个互异牌值，后置会被
        # 30 张随机 pick 抽干（实证 seat 2 仅得 11）
        other = _build_isolated_hands(remaining, tiles, rng, T().sizes(),
                                      cai_excluded | {win}, win)
        for index in range(total_plays):
            if index % seats == 0:
                continue
            # 弃牌 pick 排除庄0 手牌值：手内对子（234/456 条交叠 34/35/36）
            # 命中弃牌即开未应答 PONG 窗（018 实证 tmp_power=18）
            options = [v for v in tiles
                       if v not in cai_excluded and v != win and v not in set(hand)
                       and remaining[v] > 0]
            if not options:
                exhausted = True
                break
            value = options[rng.randrange(len(options))]
            picks[index] = value
            _take(remaining, value, 1, "十风其他家出牌")
        if exhausted:
            continue
        _take(remaining, win, 1, "十风胡张")
        cai = int(cai_context["actual_joker"])
        _take(remaining, cai, 1, "财神位")
        wall_fixed = {i: picks[i] for i in range(total_plays)}
        wall_fixed[total_plays] = win
        wall_fixed[T().flip_index] = cai
        if any(C.is_winning_hand(hand + [wall_fixed[i]])
               for i in range(0, total_plays, seats)):
            continue
        if any(C.is_winning_hand(other[index % seats] + [wall_fixed[index]])
               for index in range(1, total_plays) if index % seats != 0):
            continue
        if _same_run(picks, seats):
            continue
        wall = _fill_wall(remaining, tiles, wall_fixed, rng, consume_fixed=False)
        _check_wall(wall)
        actions = []
        step = 0
        for index in range(total_plays):
            # 庄0 单吊听 win、他家弃牌/字牌 pick 均排除 win、孤张他家不开碰/吃窗
            # → 全程零权窗，无需过应答（实证：窗与应答必须 1:1，多发即停摆）
            actions.append({"step": step,
                            "action_items": [{"action_type": 1, "seat": index % seats,
                                              "card_values": [picks[index]], "flag": 0}]})
            step += 1
        actions.append({
            "step": total_plays,
            "action_items": [{"action_type": 5, "seat": 0,
                              "card_values": [win], "flag": 0}],
        })
        return {
            "banker": 0,
            "winner": 0,
            "target_hand": hand,
            "other_hands": other,
            "wall": wall,
            "win_wall_index": total_plays,
            "cai_context": cai_context,
            "actions": actions,
        }
    raise Blocked("无法生成十风 self case")


def _resolve_cai_hand(rs: dict, result: dict, natural: list[int], win: int,
                      piao_count: int, tiles: list[int], copies: int,
                      extra_exclude: set[int] | None = None) -> tuple[dict, list[int], int, int]:
    """为带财终局分配实体财神：真财神 X（翻财神）或 Table.cai（固定财神）。

    翻财神会把翻牌位的 X 移除，场上仅剩 copies-1 张；飘数用尽剩余 X 时，
    手牌保留的财神必须用替身 Table.cai。
    """
    temp = _full_pool(tiles, copies)
    for value in natural:
        temp[int(value)] -= 1
    if any(n < 0 for n in temp.values()):
        raise Blocked("目标手牌超过牌池")
    cai_context, _, _ = _cai_plan(rs, result, natural, temp, tiles,
                                  exclude_values=set(natural) | {win} | set(extra_exclude or set()),
                                  requested=result.get("cai"))
    actual = int(cai_context["actual_joker"])
    mode = str(cai_context["mode"])
    if mode == "flip":
        kept = T().cai if piao_count >= copies - 1 else actual
        x_used = 1 + piao_count + (1 if kept == actual else 0)
        if x_used > copies:
            raise Blocked("真财神实体牌不足：X=%s 需要 %d 张" % (actual, x_used))
    else:
        kept = T().cai
        # fixed：Table.cai = 实际财神，无翻走位；手牌 1 + 飘 N ≤ 副数
        if piao_count + 1 > copies:
            raise Blocked("固定财神实体牌不足：需要 %d 张" % (piao_count + 1))
    if kept in natural:
        raise Blocked("手牌财神与自然牌冲突：%s" % kept)
    context = dict(cai_context)
    context.update({
        "hand_uses_cai": True,
        "hand_joker": kept,
        "piao_joker": actual,
        "piao_count": piao_count,
    })
    return context, list(natural) + [kept], kept, actual


def _plan_self_cai_piao(rs: dict, fan_hand: dict, result: dict, rng: random.Random,
                        tiles: list[int], copies: int) -> dict:
    """财飘/双财飘/三财飘：赢家先连续打出 N 张真财神，再摸非财神胡张自摸。"""
    winner = int(result.get("winner", 0))
    banker = int(result.get("banker", winner))
    if winner != 0 or banker != 0:
        raise Blocked("cai_piao_only_supports_banker0")
    natural, cai_count, win, special = _target_hand(fan_hand)
    if cai_count != 1:
        raise Blocked("cai_piao_requires_one_hand_cai")
    piao = int(fan_hand.get("piao_count") or 0)
    if piao < 1:
        raise Blocked("cai_piao_requires_piao")
    cai_context, hand, kept, actual = _resolve_cai_hand(
        rs, result, natural, win, piao, tiles, copies)
    cai_excluded = {actual, T().cai} if str(cai_context["mode"]) == "flip" else {T().cai}
    seats = T().players
    win_index = piao * seats
    for _ in range(256):
        remaining = _full_pool(tiles, copies)
        for value, n in Counter(hand).items():
            remaining[int(value)] -= int(n)
        if any(n < 0 for n in remaining.values()):
            raise Blocked("目标手牌超过牌池")
        for _index in range(piao):
            _take(remaining, actual, 1, "飘财")
        _take(remaining, win, 1, "财飘胡张")
        if cai_context["mode"] == "flip":
            # 翻财神：翻走的 X 出池占翻牌位；fixed 无翻走位，财神全部在飘/手
            _take(remaining, actual, 1, "翻财神位")
        wall_fixed = {index * seats: actual for index in range(piao)}
        wall_fixed[win_index] = win
        if cai_context["mode"] == "flip":
            wall_fixed[T().flip_index] = actual
        exhausted = False
        hand_values = set(hand)
        for index in range(win_index):
            if index % seats == 0:
                continue
            # 弃牌 pick 排除庄0 手牌值与吃碰搭档值：手内对子命中开 PONG 窗
            # （018 实证 tmp_power=18），相邻搭档命中开 CHI 窗（003 flip 实证
            # askid24 power=10 mask=32 = 未应答吃窗）
            options = [v for v in tiles
                       if v not in cai_excluded and v != win and v not in hand_values
                       and not _claimable(hand, v)
                       and remaining[v] > 0]
            if not options:
                exhausted = True
                break
            value = options[rng.randrange(len(options))]
            wall_fixed[index] = value
            _take(remaining, value, 1, "财飘其他家出牌")
        if exhausted:
            continue
        # 孤张其他家：随机他家可能成听 → 摸牌即开自摸窗（003-005 实证 hu_mah 窗停摆）
        other = _build_isolated_hands(remaining, tiles, rng, T().sizes(),
                                      cai_excluded | {win}, win)
        if _same_run([wall_fixed[i] for i in range(win_index)], seats):
            continue
        wall = _fill_wall(remaining, tiles, wall_fixed, rng, consume_fixed=False)
        _check_wall(wall)
        actions = []
        step = 0
        for index in range(win_index):
            actions.append({"step": step,
                            "action_items": [{"action_type": 1, "seat": index % seats,
                                              "card_values": [wall_fixed[index]], "flag": 0}]})
            step += 1

        actions.append({
            "step": step,
            "action_items": [{"action_type": 5, "seat": 0,
                              "card_values": [win], "flag": 0}],
        })
        return {
            "banker": 0,
            "winner": 0,
            "target_hand": hand,
            "other_hands": other,
            "wall": wall,
            "win_wall_index": win_index,
            "cai_context": cai_context,
            "actions": actions,
        }
    raise Blocked("无法生成财飘 self case")


def _target_meld_structure(fan_hand: dict, allow_cai: bool = False) -> tuple[list[int], int, list[dict]]:
    final = fan_hand.get("final") or {}
    melds = [m for m in (final.get("melds") or []) if isinstance(m, dict)]
    if not melds:
        raise Blocked("no_melds")
    if final.get("cai") is not None and not allow_cai:
        raise Blocked("meld_with_cai_not_supported")
    closed = [int(v) for v in (final.get("concealed") or [])]
    win = int(final.get("win_tile"))
    if win not in closed:
        raise Blocked("win_tile 不在 concealed")
    pre = closed.copy()
    pre.remove(win)
    return pre, win, melds


def _meld_physical(meld: dict) -> list[int]:
    return [int(v) for v in (meld.get("tiles") or [])]


def _meld_common_result(hand: list[int], other: dict, wall: list[int],
                        win_index: int, kind: str, meld_plan: dict,
                        steps_text: list[str], actions: list[dict]) -> dict:
    return {
        "banker": 0,
        "winner": 0,
        "target_hand": hand,
        "other_hands": other,
        "wall": wall,
        "win_wall_index": win_index,
        "cai_context": {"mode": "fixed", "actual_joker": T().cai,
                        "substitute": None, "flip_tile": None,
                        "flip_index": None, "hand_uses_cai": False,
                        "cai_source": "rule"},
        "meld_plan": dict(meld_plan, kind=kind, initial_hand=hand),
        "steps_text": steps_text,
        "actions": actions,
    }


def _plan_meld_da_diao_che(rs: dict, fan_hand: dict, result: dict, rng: random.Random,
                           tiles: list[int], copies: int) -> dict:
    """大吊车：MAX_CHI_MELDS 次吃 + 单吊将。庄家 0 首巡出牌，之后每轮吃上家（末座）弃牌。"""
    if int(result.get("winner", 0)) != 0 or int(result.get("banker", 0)) != 0:
        raise Blocked("da_diao_che_only_supports_banker0")
    pre, win, melds = _target_meld_structure(fan_hand)
    if len(melds) != MAX_CHI_MELDS or any(str(m.get("type")) != "chi" for m in melds):
        raise Blocked("da_diao_che_requires_four_chow")
    if len(pre) != 1:
        raise Blocked("da_diao_che_pre_win 必须是单吊")
    for _ in range(256):
        remaining = _full_pool(tiles, copies)
        hand_tiles: list[int] = []
        claims: list[int] = []
        groups: list[list[int]] = []
        for meld in melds:
            group = _meld_physical(meld)
            if len(group) != 3:
                raise Blocked("吃副露不是 3 张：%s" % group)
            claims.append(group[-1])
            groups.append(group)
            hand_tiles.extend(group[:-1])
        for value in hand_tiles + pre:
            _take(remaining, value, 1, "大吊车初始手牌")
        base_hand = hand_tiles + pre
        cai_context, cai_excluded, _ = _cai_plan(
            rs, result, base_hand, remaining, tiles,
            exclude_values={win}, requested=result.get("cai"))
        actual = int(cai_context["actual_joker"])
        other = _build_isolated_hands(
            remaining, tiles, rng, T().sizes(),
            set(claims) | {win} | cai_excluded, win)
        # 孤张其他家各值≤1张 → 他家弃牌不开碰窗，safe_pool 无需排除 other_values
        safe_pool = [
            v for v in tiles
            if v not in set(base_hand) and v not in set(claims)
            and v != win and v not in cai_excluded
        ]
        if len(safe_pool) < MAX_CHI_MELDS + 1:
            continue
        fillers = _choose_values(remaining, safe_pool, MAX_CHI_MELDS, rng,
                                 exclude_win=win,
                                 exclude_values=set(base_hand) | set(claims))
        hand = sorted(base_hand + fillers)
        if len(hand) != T().hand:
            raise Blocked("大吊车初始手牌不是 %d：%s" % (T().hand, len(hand)))
        # 庄0 阶段听牌集：他家弃牌命中即开未应答 HU 窗（停摆实证 §step2）
        # concealed 轨迹 手牌→(吃-2)→(弃-1)→…→(吃-2)→(弃-1)=[pre]
        pre_chi_stages = [list(hand)]
        stage_h = list(hand)
        last = MAX_CHI_MELDS - 1
        for cycle in range(MAX_CHI_MELDS):
            for value in hand_tiles[2 * cycle:2 * cycle + 2]:
                stage_h.remove(value)
            if cycle < last:
                stage_h.remove(fillers[cycle])
                pre_chi_stages.append(list(stage_h))
        banker_waits: set[int] = set()
        for stage in pre_chi_stages:
            banker_waits |= _waits(stage, tiles)
        # 吃牌声明不得与同弃牌的 HU 窗并存（双窗应答歧义）
        if any(claims[cycle] in _waits(pre_chi_stages[cycle], tiles)
               for cycle in range(MAX_CHI_MELDS)):
            continue
        seats = T().players
        claim_at = [(k + 1) * (seats - 1) for k in range(MAX_CHI_MELDS)]
        win_at = claim_at[-1] + seats
        safe_at = [i for i in range(win_at) if i not in claim_at]
        wall_fixed: dict[int, int] = {at: claims[k] for k, at in enumerate(claim_at)}
        wall_fixed[win_at] = win
        wall_fixed[T().flip_index] = actual
        wall_safe = [v for v in safe_pool
                     if v not in set(fillers) and v not in banker_waits
                     and not any(_claimable(stage, v) for stage in pre_chi_stages)]
        if not wall_safe:
            continue
        for index in safe_at:
            wall_fixed[index] = wall_safe[rng.randrange(len(wall_safe))]
        for value in fillers:
            _take(remaining, value, 1, "大吊车填充牌")
        for value in claims + [win, actual]:
            _take(remaining, value, 1, "大吊车固定位")
        for index in safe_at:
            pool = [v for v in wall_safe if remaining[v] > 0]
            if not pool:
                break
            value = pool[rng.randrange(len(pool))]
            wall_fixed[index] = value
            _take(remaining, value, 1, "大吊车牌墙安全位")
        else:
            discard_values = [wall_fixed[i] for i in sorted(wall_fixed) if i != win_at] + fillers
            if any(C.is_winning_hand(other[seat] + [value])
                   for seat in T().others() for value in discard_values):
                continue
            wall = _fill_wall(remaining, tiles, wall_fixed, rng, consume_fixed=False)
            _check_wall(wall)
            actions: list[dict] = [
                {"step": seat,
                 "action_items": [{"action_type": 1, "seat": seat,
                                   "card_values": [wall[seat]], "flag": 0}]}
                for seat in range(seats)
            ]
            wall_index = seats
            for cycle in range(MAX_CHI_MELDS):
                actions.append({"step": len(actions),
                                "action_items": [{"action_type": 2, "seat": 0,
                                                  "card_values": sorted(groups[cycle]), "flag": 0}]})
                actions.append({"step": len(actions),
                                "action_items": [{"action_type": 1, "seat": 0,
                                                  "card_values": [fillers[cycle]], "flag": 0}]})
                if cycle < last:
                    for seat in T().others():
                        actions.append({"step": len(actions),
                                        "action_items": [{"action_type": 1, "seat": seat,
                                                          "card_values": [wall[wall_index]], "flag": 0}]})
                        wall_index += 1
            for seat in T().others():
                actions.append({"step": len(actions),
                                "action_items": [{"action_type": 1, "seat": seat,
                                                  "card_values": [wall[wall_index]], "flag": 0}]})
                wall_index += 1
            actions.append({"step": len(actions),
                            "action_items": [{"action_type": 5, "seat": 0,
                                              "card_values": [win], "flag": 0}]})
            plan_out = _meld_common_result(
                hand, other, wall, win_at, "da_diao_che",
                {"claims": claims, "fillers": fillers},
                ["庄家首巡出牌", "每轮吃上家弃牌并打安全牌", "摸胡张单吊自摸"],
                actions)
            plan_out["cai_context"] = cai_context
            return plan_out
    raise Blocked("无法生成大吊车 self case")


def _plan_meld_gang_shang_hua(rs: dict, fan_hand: dict, result: dict, rng: random.Random,
                              tiles: list[int], copies: int) -> dict:
    """杠上开花：庄家 0 手含 3 张明杠牌，上家打第 4 张，明杠后补牌自摸。"""
    seats = T().players
    concealed = T().hand - (KONG_SIZE - 1)
    if int(result.get("winner", 0)) != 0 or int(result.get("banker", 0)) != 0:
        raise Blocked("gang_shang_hua_only_supports_banker0")
    pre, win, melds = _target_meld_structure(fan_hand)
    if [str(m.get("type")) for m in melds] != ["ming_gang"]:
        raise Blocked("gang_shang_hua_requires_one_ming_gang")
    gang = _meld_physical(melds[0])
    if len(gang) != KONG_SIZE:
        raise Blocked("明杠不是 %d 张" % KONG_SIZE)
    gang_value = gang[0]
    if pre.count(win) != 1 or len(pre) != concealed:
        raise Blocked("杠上开花 concealed 结构不符：%s" % len(pre))
    for _ in range(256):
        remaining = _full_pool(tiles, copies)
        hand = list(pre) + [gang_value] * (KONG_SIZE - 1)
        for value in hand:
            _take(remaining, value, 1, "杠上开花初始手牌")
        cai_context, cai_excluded, _ = _cai_plan(
            rs, result, hand, remaining, tiles,
            exclude_values={win}, requested=result.get("cai"))
        actual = int(cai_context["actual_joker"])
        banned = set(hand) | {win, gang_value} | cai_excluded
        safe_pool = [v for v in tiles if v not in banned]
        if not safe_pool:
            raise Blocked("杠上开花无安全弃牌")
        wall_fixed = {i: safe_pool[rng.randrange(len(safe_pool))] for i in range(seats - 1)}
        wall_fixed.update({seats - 1: gang_value, seats: win, T().flip_index: actual})
        for value in wall_fixed.values():
            _take(remaining, value, 1, "杠上开花牌墙固定位")
        other = _build_hands(
            remaining, tiles, T().sizes(), rng, exclude_win=win,
            exclude_values=set(wall_fixed.values()) | {gang_value, win} | cai_excluded)
        discards = [wall_fixed[i] for i in range(seats - 1)] + [gang_value]
        if any(C.is_winning_hand(other[seat] + [value])
               for seat in T().others() for value in discards):
            continue
        if C.is_winning_hand(hand + [gang_value]):
            continue
        wall = _fill_wall(remaining, tiles, wall_fixed, rng, consume_fixed=False)
        _check_wall(wall)
        actions = _steps([(PLAY, i, [wall[i]]) for i in range(seats - 1)]
                         + [(PLAY, seats - 1, [gang_value]), (KONG, 0, [gang_value]),
                            (HU, 0, [win])])
        plan_out = _meld_common_result(
            hand, other, wall, seats, "gang_shang_hua",
            {"claim": gang_value, "gang": gang},
            ["庄家首巡出牌", "上家打明杠牌", "明杠后补牌自摸"],
            actions)
        plan_out["cai_context"] = cai_context
        return plan_out
    raise Blocked("无法生成杠上开花 self case")


def _plan_meld_hao_gang_kai(rs: dict, fan_hand: dict, result: dict, rng: random.Random,
                            tiles: list[int], copies: int) -> dict:
    """豪杠开：庄家起手 4 张暗杠，首巡暗杠后补牌，打掉原摸牌，再摸胡张自摸。"""
    if int(result.get("winner", 0)) != 0 or int(result.get("banker", 0)) != 0:
        raise Blocked("hao_gang_kai_only_supports_banker0")
    pre, win, melds = _target_meld_structure(fan_hand)
    if [str(m.get("type")) for m in melds] != ["an_gang"]:
        raise Blocked("hao_gang_kai_requires_one_an_gang")
    gang = _meld_physical(melds[0])
    if len(gang) != KONG_SIZE:
        raise Blocked("暗杠不是 %d 张" % KONG_SIZE)
    gang_value = gang[0]
    if pre.count(win) != 1 or len(pre) != T().hand - (KONG_SIZE - 1):
        raise Blocked("豪杠开 concealed 结构不符：%s" % len(pre))
    for _ in range(256):
        remaining = _full_pool(tiles, copies)
        hand = [v for v in (list(pre) + [gang_value] * KONG_SIZE) if v != win]
        for value in hand:
            _take(remaining, value, 1, "豪杠开初始手牌")
        cai_context, cai_excluded, _ = _cai_plan(
            rs, result, hand, remaining, tiles,
            exclude_values={win}, requested=result.get("cai"))
        actual = int(cai_context["actual_joker"])
        banned = set(hand) | {win, gang_value} | cai_excluded
        safe_pool = [v for v in tiles if v not in banned]
        if not safe_pool:
            raise Blocked("豪杠开无安全弃牌")
        wall_fixed = {0: win, T().flip_index: actual}
        for index in T().others():
            wall_fixed[index] = safe_pool[rng.randrange(len(safe_pool))]
        for value in wall_fixed.values():
            _take(remaining, value, 1, "豪杠开牌墙固定位")
        other = _build_hands(
            remaining, tiles, T().sizes(), rng, exclude_win=win,
            exclude_values=set(wall_fixed.values()) | {gang_value, win} | cai_excluded)
        hgk_discards = (gang_value,) + tuple(wall_fixed[i] for i in T().others())
        if any(C.is_winning_hand(other[seat] + [value])
               for seat in T().others() for value in hgk_discards) \
                or any(_claimable(other[seat], value)
                       for seat in T().others() for value in hgk_discards):
            continue
        wall = _fill_wall(remaining, tiles, wall_fixed, rng, consume_fixed=False)
        _check_wall(wall)
        # 引擎口径：暗杠后「补牌」直接自摸才判豪杠开（补牌从墙尾发，align 摆位）
        actions = [
            {"step": 0, "action_items": [{"action_type": 4, "seat": 0,
                                          "card_values": sorted(gang), "flag": 0}]},
            {"step": 1, "action_items": [{"action_type": 5, "seat": 0,
                                          "card_values": [win], "flag": 0}]},
        ]
        plan_out = _meld_common_result(
            hand, other, wall, 1, "hao_gang_kai",
            {"gang": gang},
            ["庄家首巡暗杠", "补牌直接自摸"],
            actions)
        plan_out["cai_context"] = cai_context
        return plan_out
    raise Blocked("无法生成豪杠开 self case")


def _plan_meld_piao_kong(rs: dict, fan_hand: dict, result: dict, rng: random.Random,
                         tiles: list[int], copies: int) -> dict:
    """杠飘/飘杠/豪杠飘/豪飘杠：一个杠 + 打出 1 张财神，再补牌自摸。"""
    if int(result.get("winner", 0)) != 0 or int(result.get("banker", 0)) != 0:
        raise Blocked("piao_kong_only_supports_banker0")
    pre_logical, win, melds = _target_meld_structure(fan_hand, allow_cai=True)
    if len(melds) != 1:
        raise Blocked("piao_kong_requires_one_gang")
    meld_type = str(melds[0].get("type"))
    if meld_type not in ("ming_gang", "an_gang"):
        raise Blocked("piao_kong_requires_ming_or_an_gang")
    gang = _meld_physical(melds[0])
    if len(gang) != KONG_SIZE:
        raise Blocked("杠牌不是 %d 张" % KONG_SIZE)
    gang_value = gang[0]
    piao = int(fan_hand.get("piao_count") or 0)
    if piao != 1:
        raise Blocked("piao_kong_requires_piao1")
    cai_count = sum(1 for value in pre_logical if value == -1)
    if cai_count != 1:
        raise Blocked("piao_kong_requires_one_hand_cai")
    natural_pre = [value for value in pre_logical if value != -1]
    cai_context, pre_phys, _kept, actual = _resolve_cai_hand(
        rs, result, natural_pre, win, piao, tiles, copies,
        extra_exclude={gang_value})
    cai_excluded = {actual, T().cai} if str(cai_context["mode"]) == "flip" else {T().cai}
    hand = [gang_value] * (KONG_SIZE - 1) + list(pre_phys)
    if len(hand) != T().hand:
        raise Blocked("杠飘初始手牌不是 %d：%s" % (T().hand, len(hand)))
    seats = T().players
    mid = list(range(1, seats - 1))
    piao_first = "先飘后杠" in [str(x) for x in (fan_hand.get("conditions") or [])]
    # 庄0 各阶段听牌集：他家弃牌命中听牌集即开未应答 HU 窗（停摆实证 §step2）
    # 阶段A=初始手牌；阶段B=明杠后 concealed（pre_phys）±补牌财神
    banker_waits = _waits(hand, tiles) | _waits(pre_phys, tiles)
    for _ in range(512):
        remaining = _full_pool(tiles, copies)
        for value in hand:
            _take(remaining, value, 1, "杠飘初始手牌")
        other = _build_isolated_hands(
            remaining, tiles, rng, T().sizes(),
            {gang_value, win} | cai_excluded, win)
        # 孤张其他家各值≤1张 → 他家弃牌不开碰窗，safe_pool 无需排除 other_values
        safe_pool = [
            v for v in tiles
            if v not in set(hand) and v != gang_value and v != win
            and v not in cai_excluded and v not in banker_waits
            and not _claimable(hand, v) and not _claimable(pre_phys, v)
        ]
        if len(safe_pool) < seats:
            continue
        wall_fixed: dict[int, int] = {T().flip_index: actual}
        actions: list[dict] = []
        discard_values: list[int] = [actual]

        picked: Counter = Counter()

        def pick_safe() -> int:
            pool = [v for v in safe_pool if remaining[v] - picked[v] > 0]
            if not pool:
                raise Blocked("杠飘安全弃牌不足")
            value = pool[rng.randrange(len(pool))]
            picked[value] += 1
            return value

        try:
            if meld_type == "ming_gang" and piao_first:
                # 飘杠：先打财神，再明杠上家弃牌，补牌自摸。
                wall_fixed[0] = actual
                for i in mid:
                    wall_fixed[i] = pick_safe()
                wall_fixed[seats - 1] = gang_value
                wall_fixed[seats] = win
                discard_values += [wall_fixed[i] for i in mid] + [gang_value]
                actions = _steps([(PLAY, 0, [actual])]
                                 + [(PLAY, i, [wall_fixed[i]]) for i in mid]
                                 + [(PLAY, seats - 1, [gang_value]), (KONG, 0, [gang_value]),
                                    (HU, 0, [win])])
                win_index = seats
            elif meld_type == "ming_gang":
                # 杠飘：明杠 → 补牌财神 → 打出 → 再摸胡张。
                # 翻财神口径（历史金标）：替身=实例化（绑定 X），不触发万能听窗
                # → 全程零权窗零应答（固定财神下此阶段会开未应答 HU 窗，见 019 实证）
                for i in range(seats - 1):
                    wall_fixed[i] = pick_safe()
                wall_fixed[seats - 1] = gang_value
                wall_fixed[seats] = actual
                second = list(range(seats + 1, 2 * seats))
                for i in second:
                    wall_fixed[i] = pick_safe()
                wall_fixed[2 * seats] = win
                discard_values += ([wall_fixed[i] for i in range(seats - 1)] + [gang_value]
                                   + [wall_fixed[i] for i in second])
                actions = _steps([(PLAY, i, [wall_fixed[i]]) for i in range(seats - 1)]
                                 + [(PLAY, seats - 1, [gang_value]), (KONG, 0, [gang_value]),
                                    (PLAY, 0, [actual])]
                                 + [(PLAY, i - seats, [wall_fixed[i]]) for i in second]
                                 + [(HU, 0, [win])])
                win_index = 2 * seats
            elif piao_first:
                # 豪飘杠：先打财神，他家出牌，再摸第 4 张暗杠，补牌自摸。
                wall_fixed[0] = actual
                for i in T().others():
                    wall_fixed[i] = pick_safe()
                wall_fixed[seats] = gang_value
                wall_fixed[seats + 1] = win
                discard_values += [wall_fixed[i] for i in T().others()]
                actions = _steps([(PLAY, 0, [actual])]
                                 + [(PLAY, i, [wall_fixed[i]]) for i in T().others()]
                                 + [(KONG, 0, [gang_value] * KONG_SIZE), (HU, 0, [win])])
                win_index = seats + 1
            else:
                # 豪杠飘：摸第 4 张暗杠 → 补牌财神 → 打出 → 再摸胡张。
                wall_fixed[0] = gang_value
                wall_fixed[1] = actual
                for i in T().others():
                    wall_fixed[i + 1] = pick_safe()
                wall_fixed[seats + 1] = win
                discard_values += [wall_fixed[i + 1] for i in T().others()]
                actions = _steps([(KONG, 0, [gang_value] * KONG_SIZE), (PLAY, 0, [actual])]
                                 + [(PLAY, i, [wall_fixed[i + 1]]) for i in T().others()]
                                 + [(HU, 0, [win])])
                win_index = seats + 1
        except Blocked:
            continue
        if any(C.is_winning_hand(other[seat] + [value])
               for seat in T().others() for value in discard_values):
            continue
        for value in wall_fixed.values():
            _take(remaining, value, 1, "杠飘固定位")
        wall = _fill_wall(remaining, tiles, wall_fixed, rng, consume_fixed=False)
        _check_wall(wall)
        kind = "piao_%s_%s" % ("first" if piao_first else "after", meld_type)
        plan_out = _meld_common_result(
            hand, other, wall, win_index, kind,
            {"gang": gang, "piao_first": piao_first},
            ["先飘后杠" if piao_first else "先杠后飘", "补牌自摸"],
            actions)
        plan_out["cai_context"] = cai_context
        return plan_out
    raise Blocked("无法生成杠飘 self case")


def _plan_meld_kong_chain(rs: dict, fan_hand: dict, result: dict, rng: random.Random,
                          tiles: list[int], copies: int) -> dict:
    """连杠：先碰齐补杠牌，再明杠上家弃牌，补牌成补杠链，最后补牌自摸。"""
    if int(result.get("winner", 0)) != 0 or int(result.get("banker", 0)) != 0:
        raise Blocked("kong_chain_only_supports_banker0")
    pre, win, melds = _target_meld_structure(fan_hand)
    types = [str(m.get("type")) for m in melds]
    if not types or types[0] != "ming_gang" or any(t != "bu_gang" for t in types[1:]):
        raise Blocked("kong_chain_requires_ming_then_bu_gang")
    bus = [_meld_physical(m)[0] for m in melds[1:]]
    if not 1 <= len(bus) <= 3:
        raise Blocked("连杠补杠数不支持：%s" % len(bus))
    ming = _meld_physical(melds[0])[0]
    base = [ming] * (KONG_SIZE - 1) + [value for value in bus for _ in range(2)] + list(pre)
    filler_count = T().hand - len(base)
    if filler_count < 0:
        raise Blocked("连杠初始手牌超过 %d：%s" % (T().hand, len(base)))
    rest = T().players - 1
    for _ in range(512):
        remaining = _full_pool(tiles, copies)
        for value in base:
            _take(remaining, value, 1, "连杠初始手牌")
        cai_context, cai_excluded, _ = _cai_plan(
            rs, result, base, remaining, tiles,
            exclude_values={win}, requested=result.get("cai"))
        actual = int(cai_context["actual_joker"])
        other = _build_isolated_hands(
            remaining, tiles, rng, T().sizes(),
            set(bus) | {ming, win} | cai_excluded, win)
        # 孤张其他家各值≤1张 → 他家弃牌不开碰窗，safe_pool 无需排除 other_values
        #（孤张已占 ~30 个牌值，再排除会使安全弃牌池枯竭）
        safe_pool = [
            v for v in tiles
            if v not in set(base) and v not in set(bus) and v != ming
            and v != win and v not in cai_excluded
        ]
        if len(safe_pool) < filler_count + 2:
            continue
        fillers = _choose_values(
            remaining, safe_pool, filler_count, rng, exclude_win=win,
            exclude_values=set(base) | set(bus) | {ming})
        hand = sorted(base + fillers)
        if len(hand) != T().hand:
            raise Blocked("连杠初始手牌不是 %d：%s" % (T().hand, len(hand)))
        # 庄0 阶段听牌集：他家弃牌命中即开未应答 HU 窗（停摆实证 §step2）
        # 碰 concealed -2/次（碰副露取手牌 2 张），弃填充 -1/次
        stage_h = Counter(hand)
        stage_hands = [sorted(stage_h.elements())]
        claim_stages: list[list[int]] = []
        for cycle, value in enumerate(bus):
            claim_stages.append(sorted(stage_h.elements()))
            stage_h[value] -= 2
            if cycle < len(fillers):
                stage_h[fillers[cycle]] -= 1
            stage_hands.append(sorted(stage_h.elements()))
        claim_stages.append(sorted(stage_h.elements()))
        banker_waits: set[int] = set()
        for stage in stage_hands:
            banker_waits |= _waits(stage, tiles)
        # 碰/杠声明不得与同弃牌 HU 窗并存（双窗应答歧义）
        if any(bus[cycle] in _waits(claim_stages[cycle], tiles)
               for cycle in range(len(bus))) \
                or ming in _waits(claim_stages[-1], tiles):
            continue
        wall_safe = [v for v in safe_pool
                     if v not in set(fillers) and v not in banker_waits
                     and not any(_claimable(stage, v) for stage in stage_hands)]
        play_values: list[int] = [0] * (1 + rest * len(bus) + rest)
        for index, value in enumerate(bus):
            play_values[rest + rest * index] = value
        play_values[-1] = ming
        replacement_start = len(play_values)
        wall_fixed: dict[int, int] = {}
        for value in fillers:
            _take(remaining, value, 1, "连杠填充牌")
        for value in bus + bus + [ming, win, actual]:
            _take(remaining, value, 1, "连杠固定位")
        safe_ok = True
        for index, value in enumerate(play_values):
            if value:
                wall_fixed[index] = value
                continue
            pool = [v for v in wall_safe if remaining[v] > 0]
            if not pool:
                safe_ok = False
                break
            chosen = pool[rng.randrange(len(pool))]
            wall_fixed[index] = chosen
            _take(remaining, chosen, 1, "连杠安全出牌")
        if not safe_ok:
            continue
        for index, value in enumerate(bus):
            wall_fixed[replacement_start + index] = value
        wall_fixed[replacement_start + len(bus)] = win
        wall_fixed[T().flip_index] = actual
        discard_values = play_values + fillers
        if any(C.is_winning_hand(other[seat] + [value])
               for seat in T().others() for value in discard_values):
            continue
        wall = _fill_wall(remaining, tiles, wall_fixed, rng, consume_fixed=False)
        _check_wall(wall)
        actions: list[dict] = [
            {"step": 0, "action_items": [{"action_type": 1, "seat": 0,
                                          "card_values": [wall[0]], "flag": 0}]},
        ]
        wall_index = 1
        for cycle, value in enumerate(bus):
            for seat in T().others():
                actions.append({"step": len(actions),
                                "action_items": [{"action_type": 1, "seat": seat,
                                                  "card_values": [wall[wall_index]], "flag": 0}]})
                wall_index += 1
            actions.append({"step": len(actions),
                            "action_items": [{"action_type": 3, "seat": 0,
                                              "card_values": [value], "flag": 0}]})
            actions.append({"step": len(actions),
                            "action_items": [{"action_type": 1, "seat": 0,
                                              "card_values": [fillers[cycle]], "flag": 0}]})
        for seat in T().others():
            actions.append({"step": len(actions),
                            "action_items": [{"action_type": 1, "seat": seat,
                                              "card_values": [wall[wall_index]], "flag": 0}]})
            wall_index += 1
        actions.append({"step": len(actions),
                        "action_items": [{"action_type": 4, "seat": 0,
                                          "card_values": [ming] * KONG_SIZE, "flag": 0}]})
        for value in bus:
            # 补杠：单张编码（引擎按已有碰副露升级，整杠张数会被当作暗杠而拒绝）
            actions.append({"step": len(actions),
                            "action_items": [{"action_type": 4, "seat": 0,
                                              "card_values": [value], "flag": 0}]})
        actions.append({"step": len(actions),
                        "action_items": [{"action_type": 5, "seat": 0,
                                          "card_values": [win], "flag": 0}]})
        plan_out = _meld_common_result(
            hand, other, wall, replacement_start + len(bus), "kong_chain",
            {"ming": ming, "bus": bus, "fillers": fillers,
             "replacements": list(bus)},
            ["先碰齐补杠牌", "上家打明杠牌后连杠补牌", "最后一补摸胡张自摸"],
            actions)
        plan_out["cai_context"] = cai_context
        return plan_out
    raise Blocked("无法生成连杠 self case")


def _plan_meld_an_gang_chain(rs: dict, fan_hand: dict, result: dict, rng: random.Random,
                             tiles: list[int], copies: int) -> dict:
    """豪杠开/豪杠爆：起手每种暗杠 3 张，首巡起连续摸第 4 张并暗杠，最后补牌自摸。"""
    if int(result.get("winner", 0)) != 0 or int(result.get("banker", 0)) != 0:
        raise Blocked("an_gang_chain_only_supports_banker0")
    pre_logical, win, melds = _target_meld_structure(fan_hand, allow_cai=True)
    if not melds or any(str(m.get("type")) != "an_gang" for m in melds):
        raise Blocked("an_gang_chain_requires_an_gangs")
    gang_values = [_meld_physical(m)[0] for m in melds]
    if len(gang_values) > (T().hand - 1) // 3 or len(set(gang_values)) != len(gang_values):
        raise Blocked("暗杠链结构不合法：%s" % gang_values)
    piao = int(fan_hand.get("piao_count") or 0)
    if piao:
        raise Blocked("an_gang_chain_piao_not_supported")
    cai_count = sum(1 for value in pre_logical if value == -1)
    if cai_count > 1:
        raise Blocked("an_gang_chain_multi_cai_not_supported")
    natural_pre = [value for value in pre_logical if value != -1]
    cai_context = None
    cai_excluded: set[int] = set()
    actual = T().cai
    if cai_count:
        cai_context, pre_phys, _kept, actual = _resolve_cai_hand(
            rs, result, natural_pre, win, 0, tiles, copies,
            extra_exclude=set(gang_values))
        cai_excluded = {actual, T().cai} if str(cai_context["mode"]) == "flip" else {T().cai}
    else:
        pre_phys = list(natural_pre)
    hand = list(pre_phys) + [value for value in gang_values for _ in range(KONG_SIZE - 1)]
    if len(hand) != T().hand:
        raise Blocked("暗杠链初始手牌不是 %d：%s" % (T().hand, len(hand)))
    for _ in range(256):
        remaining = _full_pool(tiles, copies)
        for value in hand:
            _take(remaining, value, 1, "暗杠链初始手牌")
        if not cai_count:
            cai_context, cai_excluded, _ = _cai_plan(
                rs, result, hand, remaining, tiles,
                exclude_values={win}, requested=result.get("cai"))
            actual = int(cai_context["actual_joker"])
        wall_fixed = {index: value for index, value in enumerate(gang_values)}
        wall_fixed[len(gang_values)] = win
        wall_fixed[T().flip_index] = actual
        for value in wall_fixed.values():
            _take(remaining, value, 1, "暗杠链补牌")
        other = _build_hands(
            remaining, tiles, T().sizes(), rng, exclude_win=win,
            exclude_values={win} | cai_excluded)
        wall = _fill_wall(remaining, tiles, wall_fixed, rng, consume_fixed=False)
        _check_wall(wall)
        actions = [
            {"step": index,
             "action_items": [{"action_type": 4, "seat": 0,
                               "card_values": [value] * KONG_SIZE, "flag": 0}]}
            for index, value in enumerate(gang_values)
        ]
        actions.append({"step": len(gang_values),
                        "action_items": [{"action_type": 5, "seat": 0,
                                          "card_values": [win], "flag": 0}]})
        plan_out = _meld_common_result(
            hand, other, wall, len(gang_values), "an_gang_chain",
            {"gangs": gang_values, "replacements": list(gang_values[1:])},
            ["连续暗杠（每次补牌）", "最后一补摸胡张自摸"],
            actions)
        plan_out["cai_context"] = cai_context
        return plan_out
    raise Blocked("无法生成暗杠链 self case")


def _plan_self_meld(rs: dict, fan_hand: dict, result: dict, rng: random.Random,
                    tiles: list[int], copies: int) -> dict:
    # 形状 → 策略由 rules.planner.meld_shape_map 决定（planner.py 已归一为策略名）
    strategy = {
        "da_diao_che": _plan_meld_da_diao_che,
        "piao_kong": _plan_meld_piao_kong,
        "gang_shang_hua": _plan_meld_gang_shang_hua,
        "kong_chain": _plan_meld_kong_chain,
        "hao_gang_kai": _plan_meld_hao_gang_kai,
        "an_gang_chain": _plan_meld_an_gang_chain,
    }.get(str(fan_hand.get("shape") or ""))
    if strategy is not None:
        return strategy(rs, fan_hand, result, rng, tiles, copies)
    melds = (fan_hand.get("final") or {}).get("melds") or []
    types = [str(m.get("type")) for m in melds]
    if len(types) == MAX_CHI_MELDS and all(t == "chi" for t in types):
        return _plan_meld_da_diao_che(rs, fan_hand, result, rng, tiles, copies)
    final = fan_hand.get("final") or {}
    if (int(fan_hand.get("piao_count") or 0) > 0 and final.get("cai") is not None
            and len(types) == 1 and types[0] in ("ming_gang", "an_gang")):
        return _plan_meld_piao_kong(rs, fan_hand, result, rng, tiles, copies)
    if types == ["ming_gang"]:
        return _plan_meld_gang_shang_hua(rs, fan_hand, result, rng, tiles, copies)
    if types and types[0] == "ming_gang" and any(t == "bu_gang" for t in types[1:]):
        return _plan_meld_kong_chain(rs, fan_hand, result, rng, tiles, copies)
    if types and all(t == "an_gang" for t in types):
        if len(types) > 1 or final.get("cai") is not None:
            return _plan_meld_an_gang_chain(rs, fan_hand, result, rng, tiles, copies)
        return _plan_meld_hao_gang_kai(rs, fan_hand, result, rng, tiles, copies)
    raise Blocked("unsupported_meld_shape:%s" % types)


def _claimable(hand: list[int], d: int) -> bool:
    """弃牌 d 是否会给该手牌开权窗：碰/杠(持≥2) 或 吃(持相邻两搭档)。"""
    cnt = Counter(int(v) for v in hand)
    if cnt.get(int(d), 0) >= 2:
        return True
    d = int(d)
    if C._is_suited(d):
        for a, b in ((d - 2, d - 1), (d - 1, d + 1), (d + 1, d + 2)):
            if a > 0 and cnt.get(a, 0) and cnt.get(b, 0) and C._is_suited(a):
                return True
    return False


def _plan_self(rs: dict, fan_hand: dict, result: dict, rng: random.Random,
               tiles: list[int], copies: int) -> dict:
    if (fan_hand.get("final") or {}).get("melds"):
        return _plan_self_meld(rs, fan_hand, result, rng, tiles, copies)
    history = _history_set(fan_hand)
    if "tian_hu" in history:
        return _plan_self_tian_hu(rs, fan_hand, result, rng, tiles, copies)
    if "di_hu" in history:
        return _plan_self_di_hu(rs, fan_hand, result, rng, tiles, copies)
    if "ten_wind" in history:
        return _plan_self_ten_wind(rs, fan_hand, result, rng, tiles, copies)
    natural, cai_count, win, special = _target_hand(fan_hand)
    if cai_count > 1:
        raise Blocked("unsupported_cai_count:%s" % cai_count)
    piao = int(fan_hand.get("piao_count") or 0)
    if cai_count and piao > 0:
        return _plan_self_cai_piao(rs, fan_hand, result, rng, tiles, copies)
    winner = int(result.get("winner", 0))
    banker = int(result.get("banker", winner))
    if winner != banker:
        raise Blocked("self_non_banker_not_supported")
    if winner != 0:
        raise Blocked("self_winner_must_be_banker_0_in_current_slice")
    hand = natural
    cai_excluded: set[int] = set()
    if cai_count:
        cai_context, hand, kept, actual = _resolve_cai_hand(
            rs, result, natural, win, 0, tiles, copies)
        cai_excluded = {actual, T().cai} if str(cai_context["mode"]) == "flip" else {T().cai}
    if not special and not cai_count and not C.is_winning_hand(hand + [win]):
        raise Blocked("target final 不是胡型")
    # 目标 14 张（庄家首摸）不能已经自摸成胡；否则会先触发天胡/胡权。
    for _ in range(128):
        remaining = _full_pool(tiles, copies)
        for value, n in Counter(hand).items():
            remaining[int(value)] -= int(n)
        if any(n < 0 for n in remaining.values()):
            raise Blocked("目标手牌超过牌池")
        if cai_count:
            cai = int(cai_context["actual_joker"])
        else:
            cai_context, cai_excluded, _ = _cai_plan(rs, result, hand, remaining, tiles,
                                                     exclude_values={win},
                                                     requested=result.get("cai"))
            cai = int(cai_context["actual_joker"]) if cai_context["mode"] == "flip" else T().cai
        seats = T().players
        wall_fixed = {}
        first_round = _candidate_wall(remaining, tiles, rng, seats, win,
                                      exclude_values=set(hand) | cai_excluded)
        for index, value in enumerate(first_round):
            wall_fixed[index] = value
            _take(remaining, value, 1, "牌墙固定位")
        wall_fixed[seats] = win
        _take(remaining, win, 1, "自摸胡张")
        wall_fixed[T().flip_index] = cai
        _take(remaining, cai, 1, "财神位")
        if not cai_count and C.is_winning_hand(hand + [wall_fixed[0]]):
            continue
        if cai_count:
            # 带财：孤张其他家从源头消除他家碰/吃/杠/胡窗（§权窗应答）
            other = _build_isolated_hands(remaining, tiles, rng, T().sizes(),
                                          cai_excluded, win)
        else:
            other = _build_hands(remaining, tiles, T().sizes(),
                                 rng, exclude_win=win,
                                 exclude_values=set(wall_fixed[i] for i in range(seats)) | cai_excluded)
        if any(C.is_winning_hand(other[s] + [wall_fixed[s]]) for s in T().others()):
            continue
        # 轮转弃牌不得为任何其他座位开出 吃/碰/胡 权窗（脚本不答窗，引擎停摆，实证 §M4）
        hands_map = {0: hand, **{s: other[s] for s in T().others()}}
        if any(C.is_winning_hand(hands_map[s] + [wall_fixed[i]])
               for i in range(seats) for s in range(seats) if s != i):
            continue
        if any(_claimable(hands_map[s], wall_fixed[i])
               for i in range(seats) for s in range(seats) if s != i):
            continue
        wall = _fill_wall(remaining, tiles, wall_fixed, rng, consume_fixed=False)
        _check_wall(wall)
        actions = _steps([(PLAY, i, [wall[i]]) for i in range(seats)] + [(HU, 0, [win])])
        if cai_count:
            # 带财：庄0 万能听 → 他家每张弃牌给庄0 开唯一 HU 窗；孤张其他家不开碰/吃/杠窗
            # → 确定性编排：弃牌后仅庄0 单条过应答（庄0 自弃无窗，不答）
            passes = []
            step = 0
            for i in range(seats):
                passes.append({"step": step, "action_items": [
                    {"action_type": 1, "seat": i, "card_values": [wall[i]], "flag": 0}]})
                step += 1
                if i != 0:
                    passes.append({"step": step, "action_items": [
                        {"action_type": 6, "seat": 0, "card_values": [], "flag": 0}]})
                    step += 1
            passes.append({"step": step, "action_items": [
                {"action_type": 5, "seat": 0, "card_values": [win], "flag": 0}]})
            actions = passes
        return {
            "banker": 0,
            "winner": winner,
            "target_hand": hand,
            "other_hands": other,
            "wall": wall,
            "win_wall_index": seats,
            "cai_context": cai_context,
            "actions": actions,
        }
    raise Blocked("无法生成无天胡/无先行自摸的 self case")


def _plan_discard(rs: dict, fan_hand: dict, result: dict, rng: random.Random,
                  tiles: list[int], copies: int) -> dict:
    winner = int(result.get("winner", 1))
    banker = int(result.get("banker", 0))
    payer = int(result.get("from_seat", banker))
    slices = (
        (winner == 1 and banker == 0 and payer == 0),
        (winner == 0 and banker == 0 and payer == 1),
    )
    if winner == banker and payer == winner:
        raise Blocked("discard_winner_banker_not_supported")
    if banker != 0 or not any(slices):
        raise Blocked("discard_only_supports_banker0_winner1_current_slice")
    hand, cai_count, win, special = _target_hand(fan_hand)
    if cai_count:
        raise Blocked("discard_with_cai_not_supported")
    # 目标 13 张 + 胡张必须成胡；点炮也按同一终局定义。
    if not special and not C.is_winning_hand(hand + [win]):
        raise Blocked("target final 不是胡型")
    for _ in range(128):
        remaining = _full_pool(tiles, copies)
        for value, n in Counter(hand).items():
            remaining[int(value)] -= int(n)
        if any(n < 0 for n in remaining.values()):
            raise Blocked("目标手牌超过牌池")
        cai_context, cai_excluded, _ = _cai_plan(rs, result, hand, remaining, tiles,
                                                 exclude_values={win},
                                                 requested=result.get("cai"))
        wall0 = _candidate_wall(remaining, tiles, rng, 1, win,
                                exclude_values=set(hand) | cai_excluded)[0]
        _take(remaining, wall0, 1, "牌墙固定位")
        if cai_context["mode"] == "flip":
            cai = int(cai_context["actual_joker"])
        else:
            cai = T().cai
        _take(remaining, cai, 1, "财神位")
        other = _build_hands(remaining, tiles, T().sizes(T().others(1)),
                             rng, include_win={0: win}, exclude_win=win,
                             exclude_values={wall0} | cai_excluded)
        # 庄家摸入 wall0 后不能已经成胡；其他座位也不能在庄家打胡张前成胡。
        if C.is_winning_hand(other[0] + [wall0]):
            continue
        if any(C.is_winning_hand(other[s]) for s in T().others(1) if s != 0):
            continue
        fixed = {0: wall0, T().flip_index: int(cai)}
        wall = _fill_wall(remaining, tiles, fixed, rng, consume_fixed=False)
        _check_wall(wall)
        return {
            "banker": 0,
            "winner": winner,
            "target_hand": hand,
            "other_hands": other,
            "wall": wall,
            "win_wall_index": None,
            "cai_context": cai_context,
            "actions": [
                {"step": 0, "action_items": [{"action_type": 1, "seat": 0, "card_values": [win], "flag": 0}]},
                {"step": 1, "action_items": [{"action_type": 5, "seat": 1, "card_values": [win], "flag": 0}]},
            ],
        }
    raise Blocked("无法生成无先行自摸的点炮 case")


def _plan_rob(rs: dict, fan_hand: dict, result: dict, rng: random.Random,
              tiles: list[int], copies: int) -> dict:
    """抢杠：庄0 持胡张×2，碰 C 打出的胡张后打安全牌；一轮后摸第 4 张补杠，闲1（听胡张）抢杠胡。

    闲1 静态听胡张，C 打胡张时闲1 的胡窗须显式「过」（与庄0 碰同组应答）。
    """
    winner = int(result.get("winner", 1))
    banker = int(result.get("banker", 0))
    payer = int(result.get("from_seat", banker))
    if winner != 1 or banker != 0 or payer != 0:
        raise Blocked("rob_only_supports_banker0_kong_winner1")
    if T().players != ROB_SEATS:
        raise Blocked("rob 编排需 %d 个不同角色座位，当前 %d 人" % (ROB_SEATS, T().players))
    hand, cai_count, win, special = _target_hand(fan_hand)
    if cai_count or special:
        raise Blocked("rob_with_cai_or_special_not_supported")
    if win in hand or not C.is_winning_hand(hand + [win]):
        raise Blocked("抢杠目标手牌须不含胡张且听胡张")
    waits = _waits(hand, tiles)
    for _ in range(256):
        remaining = _full_pool(tiles, copies)
        for value in hand:
            _take(remaining, value, 1, "抢杠赢家手牌")
        _take(remaining, win, KONG_SIZE, "抢杠胡张")
        cai_context, cai_excluded, _ = _cai_plan(rs, result, hand, remaining, tiles,
                                                 exclude_values={win},
                                                 requested=result.get("cai"))
        cai = int(cai_context["actual_joker"])
        _take(remaining, cai, 1, "财神位")
        banned = waits | cai_excluded | {win}
        other = _build_hands(remaining, tiles, {0: T().hand - 2, 2: T().hand, 3: T().hand}, rng,
                             exclude_win=win, exclude_values=banned)
        kong_hand = sorted(other[0] + [win, win])
        hands_map = {0: kong_hand, 1: hand, 2: other[2], 3: other[3]}
        if any(max(Counter(h).values()) >= KONG_SIZE for h in hands_map.values()) or \
                _claimable(hands_map[3], win):
            continue
        safe = [v for v in _available(remaining, tiles, win, banned)
                if not any(_claimable(h, v) or C.is_winning_hand(h + [v])
                           for h in hands_map.values())]
        filler_pool = [v for v in kong_hand if v != win and v not in banned
                       and not any(_claimable(hands_map[s], v) for s in T().others())]
        if len(safe) < 5 or not filler_pool:
            continue
        filler = filler_pool[rng.randrange(len(filler_pool))]
        draws = {0: safe[0], 1: safe[1], 3: safe[2], 4: safe[3], 5: safe[4]}
        if any(Counter(hands_map[s])[v] >= 3 for s, v in
               ((0, draws[0]), (1, draws[1]), (1, draws[3]), (2, draws[4]), (3, draws[5]))):
            continue
        if C.is_winning_hand(hands_map[2] + [win]) or any(
                C.is_winning_hand(hands_map[s] + [v]) for s, v in
                ((0, draws[0]), (1, draws[1]), (1, draws[3]), (2, draws[4]), (3, draws[5]))):
            continue
        after_peng = list(kong_hand)
        after_peng.remove(win)
        after_peng.remove(win)
        after_peng.remove(filler)
        if C.is_winning_hand(after_peng + [win]):
            continue
        wall_fixed = dict(draws)
        wall_fixed[2] = win
        wall_fixed[6] = win
        wall_fixed[T().flip_index] = cai
        for index, value in wall_fixed.items():
            if index in (2, 6, T().flip_index):
                continue
            _take(remaining, value, 1, "抢杠牌墙固定位")
        wall = _fill_wall(remaining, tiles, wall_fixed, rng, consume_fixed=False)
        _check_wall(wall)

        def act(seat: int, typ: int, value: int | None = None) -> dict:
            return {"action_type": typ, "seat": seat,
                    "card_values": [] if value is None else [int(value)], "flag": 0}

        groups = [
            [act(0, 1, draws[0])], [act(1, 1, draws[1])], [act(2, 1, win)],
            [act(1, 6), act(0, 3, win)], [act(0, 1, filler)],
            [act(1, 1, draws[3])], [act(2, 1, draws[4])], [act(3, 1, draws[5])],
            [act(0, 4, win)], [act(1, 5, win)],
        ]
        return {
            "banker": 0,
            "winner": winner,
            "target_hand": hand,
            "other_hands": {0: kong_hand, 2: other[2], 3: other[3]},
            "wall": wall,
            "win_wall_index": None,
            "cai_context": cai_context,
            "actions": [{"step": i, "action_items": g} for i, g in enumerate(groups)],
        }
    raise Blocked("无法生成抢杠 case")


def plan_for(fan_hand: dict, result: dict, seed: int = 0,
             tiles: list[int] | None = None, copies: int = 4) -> tuple[dict, str]:
    """make_plan 的核心裁剪：校验 + 规划，返回 (plan, hu)。case_obj/summary 由上层构造。"""
    tile_values = sorted(int(v) for v in (tiles or C.default_tiles()))
    status = str(fan_hand.get("status") or "ready")
    if status != "ready":
        raise Blocked("fan_hand_status:%s:%s" % (status, fan_hand.get("blocked_reason") or ""))
    if str(result.get("fan_hand_id")) != str(fan_hand.get("id")):
        raise Blocked("result.fan_hand_id 与 fan_hand 不一致")
    method = str(result.get("method") or "")
    if method not in ("self", "discard", "rob"):
        raise Blocked("unsupported_method:%s" % method)
    if method not in (fan_hand.get("methods") or []):
        raise Blocked("method 不在 fan_hand.methods")
    problems = C.result_problems(result, fan_hand)
    if problems:
        raise Blocked("result 校验失败：%s" % problems)
    rng = random.Random(seed)
    rs = dict(result.get("rules") or {})
    if method == "self":
        plan = _plan_self(rs, fan_hand, result, rng, tile_values, copies)
        hu = "zimo"
    elif method == "rob":
        plan = _plan_rob(rs, fan_hand, result, rng, tile_values, copies)
        hu = "qianggang"
    else:
        plan = _plan_discard(rs, fan_hand, result, rng, tile_values, copies)
        hu = "dianpao"
    plan["flip_index"] = T().flip_index
    return plan, hu
