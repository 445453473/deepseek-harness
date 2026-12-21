# -*- coding: utf-8 -*-
"""操作卡「非预期胡窗」检测：按 Action步骤 头行推演各家暗手，复用 fan 胡型判定。

- 他家打出 t：除头行已声明 `power` 含胡的座位外，任一家暗手 + t 成胡型 → 非预期点炮窗。
- 自家摸入：头行 `power` 不含胡而暗手成胡型 → 非预期自摸窗。
胡型取 game def `hu.forms`（缺省 standard）：`standard` 3N+2；`seven_pairs` 无副露七对；`lan` 星烂（无副露 14 张互不重复，
每门数牌只取 147 / 258 / 369 一组，字牌 ≥ LAN_MIN_HONOR 种）；`thirteen_orphans` 十三幺（13 种幺九字各一 + 一张重复）；
`yaojiu_pair` 全幺九字且至少一对（无副露）。`hu.form_rules` {胡型: 规则键} 声明开关：模块规则值为 0 时该胡型不认。
财神牌按百搭最多试 2 张，超过不判。
- 点炮口径：`hu.discard=false`（该玩法当前配置不可点炮）不查他家打出牌；`hu.joker_discard=false` 时打出的财神不可被胡。
"""
from __future__ import annotations

from collections import Counter
from itertools import product
from typing import Any

from features.fan import settlement as C

FORMS = ("standard",)
MAX_JOKERS = 2
LAN_MIN_HONOR = 5
SUITED = ("wan", "tiao", "tong")
HONORS = ("feng", "jian")


def _standard(cnt: Counter) -> bool:
    if sum(cnt.values()) % 3 != 2:
        return False
    for pair in sorted(v for v, n in cnt.items() if n >= 2):
        rest = cnt.copy()
        rest[pair] -= 2
        if C._can_meld(rest):
            return True
    return False


def tile_meta(catalog) -> dict[int, tuple[str, int]]:
    """牌值 → (花色, 点数)；特殊胡型（lan / 幺九类）按 format 牌表花色判定，不写死牌值。"""
    return {int(t.value): (str(t.suit), int(t.num)) for t in getattr(catalog, "tiles", None) or []}


def _lan(cnt: Counter, meta: dict[int, tuple[str, int]]) -> bool:
    if sum(cnt.values()) != 14 or any(n != 1 for n in cnt.values()):
        return False
    groups: dict[str, set[int]] = {}
    honors = 0
    for v in cnt:
        suit, num = meta.get(v, ("", 0))
        if suit in HONORS:
            honors += 1
        elif suit in SUITED:
            groups.setdefault(suit, set()).add(num % 3)
        else:
            return False
    return honors >= LAN_MIN_HONOR and all(len(g) == 1 for g in groups.values())


def _yaojiu(v: int, meta: dict[int, tuple[str, int]]) -> bool:
    suit, num = meta.get(v, ("", 0))
    return suit in HONORS or (suit in SUITED and num in (1, 9))


def _shape(cnt: Counter, melds: int, forms: tuple[str, ...],
           meta: dict[int, tuple[str, int]] | None = None) -> bool:
    if "standard" in forms and _standard(cnt):
        return True
    if melds:
        return False
    if "seven_pairs" in forms and C.is_seven_pairs(list(cnt.elements())):
        return True
    if not meta or sum(cnt.values()) != 14:
        return False
    if "lan" in forms and _lan(cnt, meta):
        return True
    all_yaojiu = all(_yaojiu(v, meta) for v in cnt if cnt[v] > 0)
    if "yaojiu_pair" in forms and all_yaojiu and any(n >= 2 for n in cnt.values()):
        return True
    if "thirteen_orphans" in forms and all_yaojiu:
        kinds = {v for v in meta if _yaojiu(v, meta)}
        return {v for v in cnt if cnt[v] > 0} == kinds and len(kinds) == 13
    return False


def is_win(tiles: list[int], melds: int, *, forms: tuple[str, ...] = FORMS,
           joker: int | None = None, pool: list[int] | None = None,
           meta: dict[int, tuple[str, int]] | None = None) -> bool:
    cnt = Counter(int(v) for v in tiles)
    n_joker = cnt.pop(joker, 0) if joker is not None else 0
    if not n_joker:
        return _shape(cnt, melds, forms, meta)
    if n_joker > MAX_JOKERS:
        return False
    for subs in product(sorted(set(pool or [])), repeat=n_joker):
        trial = cnt.copy()
        trial.update(subs)
        if _shape(trial, melds, forms, meta):
            return True
    return False


def _claim_removed(fields: dict[str, str], catalog, discard: int | None) -> list[int]:
    action = str(fields.get("action") or "")
    meld = str(fields.get("meld") or "")
    kong = str(fields.get("kong") or "")
    if action == "吃":
        tail = meld.split("-")
        if len(tail) != 3:
            return []
        suit = tail[-1][-1]
        vals = [catalog.value(x if not x.isdigit() else x + suit) for x in tail]
        if discard in vals:
            vals.remove(discard)
        return vals
    name = meld.split("×", 1)[0].strip()
    if not name:
        return []
    v = catalog.value(name)
    if action == "碰":
        return [v, v]
    if action == "杠":
        return {"暗杠": [v] * 4, "补杠": [v]}.get(kong, [v] * 3)
    return []


def _power_has_hu(fields: dict[str, str]) -> bool:
    raw = str(fields.get("power") or "")
    return "胡" in raw


def _explicit_no_hu(fields: dict[str, Any]) -> bool:
    if "hu" not in fields:
        return False
    raw = fields["hu"]
    return (not raw) if isinstance(raw, list) else str(raw).strip() in ("[]", "")


def unexpected_hu(parsed: Any, catalog, *, forms: tuple[str, ...] = FORMS,
                  joker: int | None = None, pool: list[int] | None = None,
                  discard_hu: bool = True, joker_discard_hu: bool = True) -> list[str]:
    """parsed = codec.ParsedCase；返回问题列表（空 = 无非预期胡窗）。"""
    seats = sorted(parsed.hands)
    hands = {s: Counter(parsed.hands[s]) for s in seats}
    melds = {s: 0 for s in seats}
    seat_of = {parsed.seats[s]: s for s in seats if s < len(parsed.seats)}
    if len(seat_of) != len(seats):
        return ["座位越界：初始手牌座位 %s 超出座位标签 %s" % (seats, "".join(parsed.seats))]
    heads: dict[tuple[int, int], dict[str, str]] = {}
    for line in parsed.steps:
        heads.setdefault((line.step, seat_of[line.seat]), {}).update(line.fields)
    problems: list[str] = []
    discard: int | None = None
    pool = list(pool or [])
    meta = tile_meta(catalog)

    def win(seat: int, extra: list[int]) -> bool:
        return is_win(list(hands[seat].elements()) + extra, melds[seat], forms=forms, joker=joker, pool=pool,
                      meta=meta)

    try:
        for line in parsed.steps:
            s = seat_of[line.seat]
            f = line.fields
            if str(f.get("action") or "") == "退出":
                break
            if f.get("action") in ("吃", "碰", "杠"):
                for v in _claim_removed(f, catalog, discard):
                    hands[s][v] -= 1
                melds[s] += 1
            take = f.get("take")
            if take:
                hands[s][catalog.value(take)] += 1
                # 卡面显式 `hu=[]` 即断言无自摸窗（规则挡住的成胡型，如过胡），不算非预期
                if not _power_has_hu(f) and not _explicit_no_hu(f) and win(s, []):
                    problems.append("非预期自摸窗：步 %d %s 摸 %s 后暗手成胡型" % (line.step, line.seat, take))
            play = f.get("play")
            if play and str(f.get("result") or "") != "fail":
                discard = catalog.value(play)
                hands[s][discard] -= 1
                if not discard_hu or (discard == joker and not joker_discard_hu):
                    continue
                for o in seats:
                    if o == s:
                        continue
                    nxt = heads.get((line.step + 1, o)) or {}
                    # 卡面显式 `hu=[]` 即断言无胡窗（规则挡住的成胡型），不算非预期
                    if _explicit_no_hu(nxt):
                        continue
                    if not _power_has_hu(nxt) and win(o, [discard]):
                        problems.append("非预期胡窗：步 %d %s 打 %s，%s 暗手 + %s 成胡型（可点炮）"
                                        % (line.step, line.seat, play, parsed.seats[o], play))
    except KeyError:
        return problems
    return problems


def _chi_possible(hand: Counter, value: int, catalog) -> bool:
    tile = next((t for t in catalog.tiles if t.value == value), None)
    num = getattr(tile, "num", None)
    if tile is None or not isinstance(num, int) or not num:
        return False
    by_num = {t.num: t.value for t in catalog.tiles if t.suit == tile.suit and isinstance(t.num, int)}
    if len(by_num) < 9:
        return False
    return any(hand[by_num.get(a, -1)] > 0 and hand[by_num.get(b, -1)] > 0
               for a, b in ((num - 2, num - 1), (num - 1, num + 1), (num + 1, num + 2)))


CLAIM_RANK = {"吃": 1, "碰": 2, "杠": 2, "胡": 3}


def _explicit_empty(fields: dict[str, Any], key: str) -> bool:
    return key in fields and str(fields[key]).strip() in ("[]", "")


def unexpected_claims(parsed: Any, catalog, *, chi: bool = True, kong: bool = True,
                      joker: int | None = None) -> list[str]:
    """非预期认领窗：他家打出 t 后，碰 / 杠（直杠）/ 吃（仅下家）按手牌成立、但该座位下一步无 `power` 行即报。

    下一步无行或含「退出」时不查（回放已收尾）；他家在下一步选了更高优先的认领（胡 > 碰/杠 > 吃）时，
    低优先的未声明窗不挡流程，不报；该座位写了 `power=[…]`（含规则挡住的 `power=[]`）或显式
    `peng=[]` / `gang=[]` / `chi=[]` 视为已声明。
    """
    seats = sorted(parsed.hands)
    hands = {s: Counter(parsed.hands[s]) for s in seats}
    seat_of = {parsed.seats[s]: s for s in seats if s < len(parsed.seats)}
    if len(seat_of) != len(seats):
        return []
    heads: dict[tuple[int, int], dict[str, str]] = {}
    exits: set[int] = set()
    for line in parsed.steps:
        heads.setdefault((line.step, seat_of[line.seat]), {}).update(line.fields)
        if str(line.fields.get("action") or "") == "退出":
            exits.add(line.step)
    problems: list[str] = []
    discard: int | None = None
    try:
        for line in parsed.steps:
            s = seat_of[line.seat]
            f = line.fields
            if str(f.get("action") or "") == "退出":
                break
            if f.get("action") in ("吃", "碰", "杠"):
                for v in _claim_removed(f, catalog, discard):
                    hands[s][v] -= 1
            take = f.get("take")
            if take:
                hands[s][catalog.value(take)] += 1
            play = f.get("play")
            if not play or str(f.get("result") or "") == "fail":
                continue
            discard = catalog.value(play)
            hands[s][discard] -= 1
            nxt_step = line.step + 1
            if (discard == joker or nxt_step in exits
                    or not any(k[0] == nxt_step for k in heads)):
                continue
            chosen = max((CLAIM_RANK.get(str(h.get("choose") or "").split(":", 1)[0].strip(), 0)
                          for k, h in heads.items() if k[0] == nxt_step), default=0)
            for o in seats:
                if o == s:
                    continue
                nxt = heads.get((nxt_step, o)) or {}
                if "power" in nxt:
                    continue
                own = CLAIM_RANK.get(str(nxt.get("choose") or "").split(":", 1)[0].strip(), 0)
                miss = []
                if hands[o][discard] >= 2 and not _explicit_empty(nxt, "peng"):
                    miss.append("碰")
                if kong and hands[o][discard] >= 3 and not _explicit_empty(nxt, "gang"):
                    miss.append("杠")
                if (chi and o == (s + 1) % len(seats) and not _explicit_empty(nxt, "chi")
                        and _chi_possible(hands[o], discard, catalog)):
                    miss.append("吃")
                miss = [m for m in miss if CLAIM_RANK[m] >= chosen or own >= chosen]
                if miss:
                    problems.append("非预期认领窗：步 %d %s 打 %s，%s 可%s 未在步 %d 声明 power"
                                    % (line.step, line.seat, play, parsed.seats[o], "/".join(miss), line.step + 1))
    except KeyError:
        return problems
    return problems


def enabled_forms(hu: dict[str, Any] | None, rule: dict[str, Any] | None = None) -> tuple[str, ...]:
    """`hu.forms` 去掉 `hu.form_rules` 里规则值为 0 的胡型（rule 缺省按 game def 声明全开）。"""
    hu = hu or {}
    gates = dict(hu.get("form_rules") or {})
    rule = rule or {}
    return tuple(f for f in (hu.get("forms") or FORMS)
                 if f not in gates or str(gates[f]) not in rule or int(rule.get(str(gates[f])) or 0))


def hu_options(hu: dict[str, Any] | None, rule: dict[str, Any] | None = None) -> dict[str, Any]:
    """game def / 规则包 `hu` 段 → unexpected_hu 关键字参数（缺省：标准型、可点炮、财神可被胡）。"""
    hu = hu or {}
    return {"forms": enabled_forms(hu, rule),
            "discard_hu": bool(hu.get("discard", True)),
            "joker_discard_hu": bool(hu.get("joker_discard", True))}
