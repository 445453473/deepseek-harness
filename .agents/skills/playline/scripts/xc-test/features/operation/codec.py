# -*- coding: utf-8 -*-
"""operation fixture 编码：KB data md → autogp scenario/expect。

编码契约与本地原型 48 条 golden fixture 对齐：
- scenario: id/desc/label/players/rule/fan_rule/initial_data/actions
- expect.actions[].action_items[]: seat/power/2/3/4/5/card_values/result
- power 枚举：2=吃 3=碰 4=杠 5=胡 6=过；action_type：1=出 2=吃 3=碰 4=杠 5=胡 6=过 100=退出
"""
from __future__ import annotations

import json
import re
import string
from collections import Counter
from dataclasses import dataclass, field
from typing import Any


from core import markdown
from features.shared.game_ctx import (GameCtx, GameCtxError, TileCatalog,
                                      build_game_ctx as shared_build_game_ctx,
                                      expand_tiles)

PLAY = 1
CHOW = 2
PUNG = 3
GANG = 4
HU = 5
CANCEL = 6
END_DRAW = 2  # scenario EndType.kEndDraw：流局
EXIT = 100
SEAT_RE = r"[A-Z]"
PLAYERS_HEADING = re.compile(r"^## (\d+) 人 *$", re.M)
OP_TYPE = {"出牌": PLAY, "吃": CHOW, "碰": PUNG, "杠": GANG, "胡": HU, "过": CANCEL}
ACTION_TYPE = {"吃": CHOW, "碰": PUNG, "杠": GANG, "胡": HU}
CASE_KIND = {"正确用例": "ok", "错误用例": "fail"}
EXIT_NAMES = ("退出",)
NUMBER_SUITS = ("wan", "tiao", "tong")
# 断言档 → 补轮前看步数；默认空 = 不自动补轮（步骤由 scenario 写满；显式 auto_pad=True 才启用）
PAD_LOOKBACKS = {"no_window": (0, 1), "window": (1,)}
PAD_LOOKBACKS_OFF: dict[str, tuple[int, ...]] = {}


class EncodeError(RuntimeError):
    pass


# 无牌桌上下文时（仅解析）的座位标签；编码一律用 ctx.seats（能力 seats.labels）
PARSE_SEATS = list(string.ascii_uppercase)


def seat_index(label: str, seats: list[str]) -> int:
    """座位标签 → 座位号；标签不在 seats（越界）即报错。"""
    if str(label) not in seats:
        raise EncodeError("座位 %s 越界（座位标签 %s）" % (label, "".join(seats)))
    return seats.index(str(label))


def seat_name(seat: int, seats: list[str]) -> str:
    if not 0 <= int(seat) < len(seats):
        raise EncodeError("座位号 %s 越界（座位标签 %s）" % (seat, "".join(seats)))
    return seats[int(seat)]


# ---------------------------------------------------------------- tile catalog
# Tile / TileCatalog / expand_tiles 已提取到 features.shared.game_ctx（fan 共用）。


# ---------------------------------------------------------------- DSL parsing

@dataclass
class ActionLine:
    step: int
    seat: str
    fields: dict[str, str]

    def list(self, key: str) -> list[str]:
        raw = str(self.fields.get(key) or "").strip()
        if not raw:
            return []
        if raw.startswith("[") and raw.endswith("]"):
            raw = raw[1:-1]
        return [x.strip() for x in raw.split(",") if x.strip()]


def _split_fields(body: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for part in body.split("; "):
        if "=" not in part:
            continue
        key, value = part.split("=", 1)
        out[key.strip()] = value.strip()
    return out


def parse_action_lines(text: str) -> list[ActionLine]:
    out: list[ActionLine] = []
    for raw in str(text or "").splitlines():
        line = raw.strip()
        m = re.match(r"^(\d+)\s+(%s):\s*(.*)$" % SEAT_RE, line)
        if not m:
            continue
        out.append(ActionLine(int(m.group(1)), m.group(2), _split_fields(m.group(3))))
    return out


# expand_tiles 已提取到 features.shared.game_ctx（fan 共用）。


def parse_hands(text: str, catalog: TileCatalog, seats: list[str] = PARSE_SEATS) -> dict[int, list[int]]:
    hands: dict[int, list[int]] = {}
    for raw in str(text or "").splitlines():
        m = re.match(r"^(%s)[：:]\s*(.*)$" % SEAT_RE, raw.strip())
        if not m:
            continue
        hands[seat_index(m.group(1), seats)] = expand_tiles(m.group(2), catalog)
    return hands


# ---------------------------------------------------------------- case data md

@dataclass
class ParsedCase:
    meta: dict[str, str] = field(default_factory=dict)
    section: dict[str, str] = field(default_factory=dict)
    hands: dict[int, list[int]] = field(default_factory=dict)
    steps: list[ActionLine] = field(default_factory=list)
    checks: list[ActionLine] = field(default_factory=list)
    config_changes: list[dict[str, str]] = field(default_factory=list)
    expect_text: str = ""
    verify_text: str = ""
    seats: list[str] = field(default_factory=lambda: list(PARSE_SEATS))


def derive_checks(steps: list[ActionLine]) -> list[ActionLine]:
    """断言行 = Action步骤 除退出外的头行（同步号、同座位、同字段）。"""
    return [ActionLine(x.step, x.seat, dict(x.fields)) for x in steps
            if str(x.fields.get("action") or "") not in EXIT_NAMES]


def parse_case_data(text: str, catalog: TileCatalog, seats: list[str] | None = None) -> ParsedCase:
    """解析固定分节的 KB data md：头行即场景与断言；`配置变更` 可省略。`seats` = ctx.seats（越界即报错）。"""
    parsed = ParsedCase(seats=list(seats or PARSE_SEATS))
    body = text
    # 去掉一级标题
    lines = body.splitlines()
    if lines and lines[0].startswith("# "):
        body = "\n".join(lines[1:])

    semantic = markdown.section_text(body, "语义定义")
    parsed.meta = markdown.kv_table(semantic)

    config = markdown.section_text(body, "配置变更")
    for table in markdown.parse_tables(config):
        for row in table:
            if str(row.get("配置项") or "").strip() not in ("", "—"):
                parsed.config_changes.append(dict(row))

    heading = PLAYERS_HEADING.search(body)
    four = markdown.section_text(body, "%s 人" % heading.group(1)) if heading else ""
    parsed.section = markdown.kv_table(four)

    def block(name: str) -> str:
        sub = markdown.sub_section(four, name)
        blocks = markdown.fenced_blocks(sub)
        return blocks[0] if blocks else ""

    hands_text = block("初始手牌")
    parsed.hands = parse_hands(hands_text, catalog, parsed.seats)
    parsed.steps = parse_action_lines(block("Action步骤"))
    if not parsed.steps:
        raise EncodeError("data 卡缺 Action步骤 代码块")
    for line in parsed.steps:
        seat_index(line.seat, parsed.seats)
    parsed.checks = derive_checks(parsed.steps)
    parsed.expect_text = markdown.section_text(body, "期望")
    parsed.verify_text = markdown.section_text(body, "验什么")
    return parsed


def _wall_remaining(case: ParsedCase) -> int | None:
    """「牌墙：余 N」→ 牌墙只构造 N 张（推演到末局的状态注入）。

    优先 ## 验什么 / ## 期望；兼容旧语义表「场景流程」。
    """
    chunks = [
        case.verify_text or "",
        case.expect_text or "",
        case.meta.get("场景流程") or "",
        case.meta.get("前置") or "",
    ]
    blob = "；".join(str(x) for x in chunks if x)
    m = re.search(r"牌墙[：:]\s*余\s*(\d+)", blob)
    return int(m.group(1)) if m else None


# ---------------------------------------------------------------- game def
# GameCtx 数据类与 game def 解析已提取到 features.shared.game_ctx（fan 共用）。


def build_game_ctx(assets_doc: dict[str, Any], format_doc: dict[str, Any],
                   tiles_doc: dict[str, Any], rules: dict[str, Any] | None = None) -> GameCtx:
    """共享实现包装：GameCtxError 统一转 EncodeError，保持原调用方语义。"""
    try:
        return shared_build_game_ctx(assets_doc, format_doc, tiles_doc, rules=rules)
    except GameCtxError as exc:
        raise EncodeError(str(exc)) from exc


# ---------------------------------------------------------------- encoding

def _tile(ctx: GameCtx, name: str) -> int:
    return ctx.catalog.value(str(name).strip())


def _chi_values(target: str, ctx: GameCtx) -> list[int]:
    parts = str(target or "").strip().split("-")
    if len(parts) != 3:
        return []
    tail = parts[-1]
    suit = "" if tail.isdigit() else tail[-1]
    try:
        return sorted(ctx.catalog.value(part if not part.isdigit() else part + suit) for part in parts)
    except KeyError:
        return []


def _chi_physical_values(target: str, ctx: GameCtx, joker: int | None) -> list[int]:
    """吃组物理值：翻财神下顺子含财神时，财神位替换为替身牌（ctx.substitute_value）。

    引擎 InitInstdChows 只注册含替身的顺子组（打出替身可按翻出的财神吃），
    含翻出牌本身的顺子组已被 InitJokerChows 删除，因此物理 card_values 必须写替身值。
    """
    values = _chi_values(target, ctx)
    if joker is not None and ctx.wildcard_type == "flip" and joker in values:
        values = [ctx.substitute_value if v == joker else v for v in values]
    return values


def _repeat(ctx: GameCtx, name: str, count: int) -> list[int]:
    return [_tile(ctx, name)] * count


def _choose_parts(choose: str) -> tuple[str, str]:
    text = str(choose or "").strip()
    if ":" in text:
        op, target = text.split(":", 1)
        return op.strip(), target.strip()
    return text, ""


def _case_joker(case: ParsedCase, ctx: GameCtx) -> int | None:
    if ctx.wildcard_type == "none":
        return None
    joker_field = str(((ctx.rules or {}).get("dsl") or {}).get("joker_field") or "财神")
    name = str(case.meta.get(joker_field) or ctx.wildcard_tile or "").strip()
    m = re.search(r"tile=([^;；,，]+)", name)
    if m:
        name = m.group(1).strip()
    if not name:
        raise EncodeError("财神用例缺少财神牌")
    value = _tile(ctx, name)
    if ctx.wildcard_type == "fixed":
        expected = ctx.wildcard_tile_value if ctx.wildcard_tile_value is not None else _tile(ctx, ctx.wildcard_tile)
        if value != expected:
            raise EncodeError("固定财神牌必须是 %s，实际 %s" % (ctx.wildcard_tile, name))
    return value


ACTOR_KEYS = ("take", "action", "choose", "power")


def _actor_line(case: ParsedCase) -> ActionLine | None:
    """起始行为座：首个出牌行；无出牌（自回合 no_window 等）取首个有 take / 非退出 action / choose / power 的行。"""
    line = next((x for x in case.steps if "play" in x.fields), None)
    if line:
        return line
    return next((x for x in case.steps
                 if any(k in x.fields for k in ACTOR_KEYS)
                 and str(x.fields.get("action") or "") not in EXIT_NAMES), None)


def first_actor_problem(case: ParsedCase) -> str:
    """无可识别起始行为座时的定位提示（空串 = 可识别）。"""
    if _actor_line(case):
        return ""
    rows = "；".join("步%d %s[%s]" % (x.step, x.seat, ",".join(x.fields) or "空") for x in case.steps[:3])
    return ("Action步骤无可识别的起始动作：须有出牌行（play=）或首个行为座写 %s 之一（非退出）；现有 %s"
            % (" / ".join(ACTOR_KEYS), rows or "无步骤"))


def _first_actor(case: ParsedCase) -> int:
    line = _actor_line(case)
    if line is None:
        raise EncodeError(first_actor_problem(case))
    return seat_index(line.seat, case.seats)


def kong_draw_lines(case: ParsedCase) -> list[ActionLine]:
    """杠后补牌步：`action=杠` 同行的 take，或其后同座位的首个 take 行。"""
    out: list[ActionLine] = []
    pending_kong_seat: str | None = None
    for line in case.steps:
        take = line.fields.get("take")
        action = line.fields.get("action")
        if take:
            if action == "杠" or (pending_kong_seat is not None and line.seat == pending_kong_seat):
                out.append(line)
                pending_kong_seat = None
        if action == "杠" and not take:
            pending_kong_seat = line.seat
    return out


def _line_emits(line: ActionLine) -> bool:
    """该头行是否下发动作（与 `_build_actions` 同口径）：出牌 / 认领选择 / 打牌选择 / 有认领权的过。"""
    if "play" in line.fields:
        return True
    if "power" not in line.fields:
        return False
    choose = line.fields.get("choose", "none")
    op, target = _choose_parts(choose)
    return (op in ACTION_TYPE or (op in ("打", "出牌") and bool(target))
            or (bool(set(line.list("power")) & set(ACTION_TYPE)) and choose in ("过", "none")))


def kong_exit_problems(case: ParsedCase) -> list[str]:
    """杠后补牌行不下发动作且其后只剩退出：退出紧跟杠下发，服务端尚未补牌，补牌 / 权限断言落空。"""
    out: list[str] = []
    for line in kong_draw_lines(case):
        if _line_emits(line):
            continue
        later = [x for x in case.steps if x.step > line.step]
        if later and all(str(x.fields.get("action") or "") in EXIT_NAMES for x in later):
            out.append("步%d %s 杠后补牌行无 play 且其后直接退出：编码器会在补牌前发出退出（服务端尚未进入补牌，"
                       "补牌 / 权限断言落空）。补牌后须先出牌（本行写 play=<牌>）再退出；"
                       "要断言补牌后的权限窗，权限含杠/胡时在该窗作出选择（choose=杠/胡/过），否则出牌后再退出"
                       % (line.step, line.seat))
    return out


def _kongs_needing_draw(case: ParsedCase) -> list[ActionLine]:
    """成立后应补牌的杠：其后、杠家补牌前出现 `action=胡` 或他家权窗 `choose=胡`（被抢）的不计。"""
    out: list[ActionLine] = []
    steps = case.steps
    for i, line in enumerate(steps):
        if str(line.fields.get("action") or "") != "杠":
            continue
        robbed = False
        for nxt in steps[i + 1:] if not line.fields.get("take") else []:
            if nxt.seat == line.seat and nxt.fields.get("take"):
                break
            if (str(nxt.fields.get("action") or "") == "胡"
                    or (nxt.seat != line.seat and _choose_parts(nxt.fields.get("choose") or "")[0] == "胡")):
                robbed = True
                break
        if not robbed:
            out.append(line)
    return out


def gang_draw_spec(ctx: GameCtx) -> dict[str, Any] | None:
    """能力 `kong.draw.choose=true`：杠后从墙尾候选中选一张补牌。"""
    gd = ctx.cap("kong.draw") or {}
    return gd if gd.get("choose") else None


def _gang_draw_ready(spec: dict[str, Any]) -> bool:
    trace = spec.get("trace") or {}
    offer, result = trace.get("offer") or {}, trace.get("result") or {}
    return (spec.get("declaration_kind") is not None
            and all(k in offer for k in ("msg_id", "seat", "cards"))
            and all(k in result for k in ("msg_id", "seat", "card")))


def gang_draw_layout(case: ParsedCase, ctx: GameCtx) -> tuple[list[int | None], list[dict[str, Any]]]:
    """选补牌墙尾布局（`replace=[候选]` 全写时）：(墙尾槽值, 补牌序列)。

    墙尾槽 i = wall[-1-i]；开局翻 `pool` 张为候选，每次杠选走一张后再翻 `refill` 张。
    候选未定的槽为 None（由补墙填充）。
    """
    spec = gang_draw_spec(ctx) or {}
    lines = kong_draw_lines(case)
    pair_rule = str(spec.get("pair_extra_rule") or "")
    if pair_rule and int((ctx.rule or {}).get(pair_rule) or 0):
        raise EncodeError("规则 %s 开启（同面加翻）时的候选推演未实现" % pair_rule)
    size, refill = int(spec.get("pool") or 2), int(spec.get("refill") or 1)
    slots: list[int | None] = []
    pool: list[int] = []

    def reveal(count: int) -> None:
        for _ in range(count):
            slots.append(None)
            pool.append(len(slots) - 1)

    reveal(size)
    draws: list[dict[str, Any]] = []
    for line in lines:
        where = "%d %s" % (line.step, line.seat)
        offer = [_tile(ctx, x) for x in line.list("replace")]
        pick = _tile(ctx, str(line.fields.get("take")))
        if len(offer) != len(pool):
            raise EncodeError("%s: replace 须 %d 张候选，实际 %d" % (where, len(pool), len(offer)))
        if pick not in offer:
            raise EncodeError("%s: take 不在 replace 候选内" % where)
        need = Counter(offer)
        for idx in pool:
            if slots[idx] is not None:
                need[slots[idx]] -= 1
        if any(n < 0 for n in need.values()):
            shown = [slots[i] for i in pool if slots[i] is not None]
            raise EncodeError("%s: replace 与已翻候选 %s 不符" % (where, shown))
        rest: list[int] = []
        for value in offer:
            if need[value] > 0:
                rest.append(value)
                need[value] -= 1
        for idx in pool:
            if slots[idx] is None:
                slots[idx] = rest.pop(0)
        pool.remove(next(i for i in pool if slots[i] == pick))
        reveal(refill)
        draws.append({"step": line.step, "seat": seat_index(line.seat, ctx.seats), "offer": sorted(offer), "pick": pick})
    return slots, draws


def gang_draw_offers(case: ParsedCase, ctx: GameCtx) -> dict[tuple[int, str], list[int]]:
    """选补牌游戏补全 `replace`：{(步, 座位): 候选}；已写全或无法推演时返回空。

    候选 = 当前已翻池；未定槽先放补牌张，其余放全局用量最少的牌（不越每面张数）。
    """
    spec = gang_draw_spec(ctx)
    lines = kong_draw_lines(case)
    if not spec or not lines or len(lines) != len(_kongs_needing_draw(case)):
        return {}
    if all(x.list("replace") for x in lines):
        return {}
    try:
        picks = [_tile(ctx, str(x.fields.get("take"))) for x in lines]
        takes = [_tile(ctx, str(x.fields["take"])) for x in case.steps if x.fields.get("take")]
    except (EncodeError, KeyError):
        return {}
    used = Counter(v for cards in case.hands.values() for v in cards)
    used.update(takes)
    order = list(ctx.pool or [])
    size, refill = int(spec.get("pool") or 2), int(spec.get("refill") or 1)
    pool: list[int | None] = [None] * size
    out: dict[tuple[int, str], list[int]] = {}
    for line, pick in zip(lines, picks):
        if pick not in pool:
            if None not in pool:
                return {}
            pool[pool.index(None)] = pick
        for i, value in enumerate(pool):
            if value is None:
                spare = [v for v in order if used[v] < ctx.catalog.copies]
                if not spare:
                    return {}
                filler = min(spare, key=lambda v: (used[v], order.index(v)))
                used[filler] += 1
                pool[i] = filler
        out[(line.step, line.seat)] = [v for v in pool if v is not None]
        pool.remove(pick)
        pool += [None] * refill
    return out


def _uses_gang_draw_layout(case: ParsedCase, ctx: GameCtx) -> bool:
    spec = gang_draw_spec(ctx)
    lines = kong_draw_lines(case)
    kongs = [x for x in case.steps if str(x.fields.get("action") or "") == "杠"]
    return bool(spec and kongs and _gang_draw_ready(spec) and len(lines) == len(_kongs_needing_draw(case))
                and all(x.list("replace") for x in lines))


def check_replace_usage(case: ParsedCase, ctx: GameCtx) -> None:
    """`replace` 只写在杠后补牌步，且仅用于 game def 声明选补牌的游戏。"""
    draw_ids = {id(x) for x in kong_draw_lines(case)}
    for line in case.steps:
        if "replace" not in line.fields:
            continue
        if id(line) not in draw_ids:
            raise EncodeError("%d %s: replace 只写在杠后补牌步" % (line.step, line.seat))
        if not gang_draw_spec(ctx):
            raise EncodeError("%d %s: replace 仅用于能力 kong.draw.choose=true 的游戏" % (line.step, line.seat))


def _draw_specs(case: ParsedCase, ctx: GameCtx) -> tuple[list[int | None], list[int | None]]:
    draw_ids = {id(x) for x in kong_draw_lines(case)}
    head: list[int | None] = []
    tail: list[int | None] = []
    for line in case.steps:
        take = line.fields.get("take")
        if take:
            (tail if id(line) in draw_ids else head).append(_tile(ctx, take))
    if _uses_gang_draw_layout(case, ctx):
        tail, _ = gang_draw_layout(case, ctx)
    return head, tail


def _build_wall(case: ParsedCase, ctx: GameCtx, extra_head: list[int] | None = None) -> list[int]:
    expected = list(range(ctx.players))
    if sorted(case.hands) != expected:
        raise EncodeError("座位不是 %d 家：%s" % (ctx.players, sorted(case.hands)))
    pool = set(ctx.pool)
    for seat, cards in case.hands.items():
        if len(cards) != ctx.hand_size:
            raise EncodeError("seat %d 初始手牌 %d 张，应为 %d" % (seat, len(cards), ctx.hand_size))
        outside = sorted(set(cards) - pool)
        if outside:
            raise EncodeError("seat %d 含牌池外牌张: %s" % (seat, outside))
    head, tail = _draw_specs(case, ctx)
    head = head + list(extra_head or [])
    known = [x for x in head + tail if x is not None]
    outside = sorted(set(known) - pool)
    if outside:
        raise EncodeError("摸牌/杠补牌含牌池外牌张: %s" % outside)
    counts = Counter(v for cards in case.hands.values() for v in cards)
    for value in known:
        counts[value] += 1
    over = {v: n for v, n in counts.items() if n > ctx.catalog.copies}
    if over:
        raise EncodeError("超过每面 %d 张: %s" % (ctx.catalog.copies, over))
    # 牌墙余数注入：场景流程声明「牌墙：余 N」（推演到末局）时，牌墙只构造 N 张；
    # 其余牌视为推演过程已摸打消耗（吃碰杠全部跳过），不进入本局 scenario。
    wall_size = _wall_remaining(case) or ctx.wall_size
    wall: list[int | None] = [None] * wall_size
    for i, value in enumerate(head):
        if i >= len(wall):
            raise EncodeError("摸牌槽超过牌墙长度")
        wall[i] = value
    if len(head) + len(tail) > len(wall):
        raise EncodeError("杠补牌槽冲突或超过牌墙长度")
    for i, value in enumerate(tail):
        wall[len(wall) - 1 - i] = value
    avail: list[int] = []
    for value in ctx.pool:
        avail.extend([value] * max(0, ctx.catalog.copies - counts.get(value, 0)))
    for i, value in enumerate(wall):
        if value is None:
            if not avail:
                raise EncodeError("牌墙无法补齐")
            wall[i] = avail.pop(0)
    physical = Counter([v for cards in case.hands.values() for v in cards] + list(wall))
    over = {v: n for v, n in physical.items() if n > ctx.catalog.copies}
    if over:
        raise EncodeError("手牌+牌墙超过每面 %d 张: %s" % (ctx.catalog.copies, over))
    result = [int(v) for v in wall]
    if ctx.wildcard_type == "flip":
        joker = _case_joker(case, ctx)
        index = ctx.wildcard_flip_index
        if index < len(head) or index >= len(result) - len(tail):
            raise EncodeError("翻财神位置与摸牌槽冲突: %s" % index)
        if result[index] != joker:
            swap = next((i for i, v in enumerate(result) if v == joker and i != index), None)
            if swap is None:
                # 翻牌确定性由 declarations(kind=joker_declaration_kind) 声明承载；
                # 四张财神全部在手/已弃时，翻牌槽不再强制物理占位（也不能因此
                # 换掉脚本摸牌槽里的实体财神）。
                if ctx.cap("wildcard.declaration_kind") is None:
                    raise EncodeError("翻财神牌不在牌墙中: %s" % joker)
            else:
                result[index], result[swap] = result[swap], result[index]
    elif ctx.wildcard_type == "fixed" and wall_size == ctx.wall_size:
        # 全量墙要求财神牌在场；注入短墙（推演末局）时财神可能已全部打完，不校验。
        joker = _case_joker(case, ctx)
        if joker not in result:
            held = sum(cards.count(joker) for cards in case.hands.values())
            # 四张都在起手时，全量墙里不会再出现财神牌；固定财神身份由牌面本身确定。
            if held < ctx.catalog.copies:
                raise EncodeError("固定财神牌不在牌墙中: %s" % joker)
    return result


def wall_problems(case: ParsedCase, ctx: GameCtx) -> list[str]:
    """编码前张数守恒预检：初始手牌 + 摸牌 + 杠补牌候选（`replace` 全部翻出张），每面 ≤ copies。"""
    try:
        head, tail = _draw_specs(case, ctx)
        if not _uses_gang_draw_layout(case, ctx):
            for line in kong_draw_lines(case):
                rest = [_tile(ctx, x) for x in line.list("replace")]
                if line.fields.get("take") and _tile(ctx, line.fields["take"]) in rest:
                    rest.remove(_tile(ctx, line.fields["take"]))
                tail = tail + rest
    except (EncodeError, KeyError):
        return []
    counts = Counter(v for cards in case.hands.values() for v in cards)
    counts.update(v for v in head + tail if v is not None)
    over = {v: n for v, n in counts.items() if n > ctx.catalog.copies}
    if not over:
        return []
    from features.shared.steps import tile_name
    names = ", ".join("%s×%d" % (tile_name(v, ctx.catalog), n) for v, n in sorted(over.items()))
    return ["手牌 + 摸牌 + 补牌候选超过每面 %d 张: %s" % (ctx.catalog.copies, names)]


def _claim_item(seat: str, op: str, target: str, last_discard: int | None,
                ctx: GameCtx, cache: dict[str, int],
                single_kong_values: set[str], joker: int | None = None) -> dict[str, Any]:
    if op not in ACTION_TYPE:
        raise EncodeError("未知操作: %s" % op)
    if op == "吃":
        values = _chi_physical_values(target, ctx, joker)
        if len(values) != 3:
            raise EncodeError("吃缺少完整顺子: %s" % target)
        if last_discard is not None and last_discard not in values:
            raise EncodeError("吃顺子不含弃牌: %s" % target)
    elif op in ("碰", "杠"):
        card = cache.get(target) if target else last_discard
        if card is None:
            raise EncodeError("%s 缺少可用的牌" % op)
        if op == "杠" and target in single_kong_values:
            values = [int(card)]
        else:
            values = [int(card)] * (3 if op == "碰" else 4)
    else:
        card = cache.get(target) if target else last_discard
        if card is None:
            raise EncodeError("胡缺少可用的牌")
        values = [int(card)]
    return {"action_type": ACTION_TYPE[op], "seat": seat_index(seat, ctx.seats), "card_values": values, "flag": 0}


def _single_kong_values(case: ParsedCase) -> set[str]:
    """暗杠/补杠牌面：引擎只按单张提交（card_values=[X]）。"""
    out: set[str] = set()
    for line in case.steps:
        if str(line.fields.get("kong") or "") not in ("暗杠", "补杠"):
            continue
        meld = str(line.fields.get("meld") or "")
        if meld:
            out.add(meld.split("×", 1)[0].strip())
    return out


def _build_actions(case: ParsedCase, ctx: GameCtx, scenario_scope: str = "partial") -> tuple[list[dict[str, Any]], dict[tuple[int, str], int]]:
    cache: dict[str, int] = {}
    for seat in case.hands:
        seat_name(seat, ctx.seats)
    for line in case.steps:
        seat_index(line.seat, ctx.seats)
    for line in case.steps:
        for key in ("play", "take"):
            name = line.fields.get(key)
            if name and ctx.catalog.has(name):
                cache[name] = _tile(ctx, name)
        _op, target = _choose_parts(line.fields.get("choose", ""))
        if target and target not in cache and ctx.catalog.has(target):
            cache[target] = _tile(ctx, target)

    # 翻财神替身上下文：吃组的物理值与替身打牌替换都依赖它。
    joker = _case_joker(case, ctx) if ctx.wildcard_type == "flip" else None

    single_kong_values = _single_kong_values(case)

    exit_line = next((x for x in case.steps if str(x.fields.get("action") or "") in EXIT_NAMES), None)
    fail_keys = {(x.step, x.seat) for x in case.checks if str(x.fields.get("result") or "") == "fail"}
    last_discard: int | None = None
    actions: list[dict[str, Any]] = []
    window_steps: dict[tuple[int, str], int] = {}
    stop = False

    for group_step in sorted({x.step for x in case.steps}):
        group = [x for x in case.steps if x.step == group_step]
        items: list[dict[str, Any]] = []
        window_step = len(actions)
        for line in group:
            if "power" in line.fields:
                window_steps[(line.step, line.seat)] = window_step
        for line in group:
            if "power" not in line.fields:
                continue
            choose = line.fields.get("choose", "none")
            op, target = _choose_parts(choose)
            if op in ACTION_TYPE:
                items.append(_claim_item(line.seat, op, target, last_discard, ctx, cache, single_kong_values, joker))
            elif op in ("打", "出牌") and target:
                # 自摸打牌请求：负例伪造打出非本次摸入牌时也要下发，由服务端拒绝。
                items.append({"action_type": PLAY, "seat": seat_index(line.seat, ctx.seats),
                              "card_values": [_tile(ctx, target)], "flag": 0})
            elif set(line.list("power")) & set(ACTION_TYPE) and choose in ("过", "none"):
                items.append({"action_type": CANCEL, "seat": seat_index(line.seat, ctx.seats), "card_values": [], "flag": 0})
        if items:
            items.sort(key=lambda x: 0 if x["action_type"] == CANCEL else 1)
            actions.append({"step": len(actions), "action_items": items})
        for line in group:
            if (line.step, line.seat) in fail_keys or line.fields.get("result") == "fail":
                # 失败步骤也要下发：优先用本步的 play；若同组 choose 已生成同一动作则不重复。
                play = line.fields.get("play")
                if play:
                    value = _tile(ctx, play)
                    last_items = actions[-1].get("action_items") if actions else []
                    last_item = last_items[-1] if last_items else {}
                    duplicate = (
                        int(last_item.get("seat", -1)) == seat_index(line.seat, ctx.seats)
                        and int(last_item.get("action_type") or 0) == PLAY
                        and [int(v) for v in (last_item.get("card_values") or [])] == [value]
                    )
                    if not duplicate:
                        actions.append({"step": len(actions), "action_items": [
                            {"action_type": PLAY, "seat": seat_index(line.seat, ctx.seats),
                             "card_values": [value], "flag": 0}
                        ]})
                        window_steps[(line.step, line.seat)] = len(actions) - 1
                stop = True
                break
            play = line.fields.get("play")
            if play:
                value = _tile(ctx, play)
                actions.append({"step": len(actions), "action_items": [
                    {"action_type": PLAY, "seat": seat_index(line.seat, ctx.seats), "card_values": [value], "flag": 0}
                ]})
                last_discard = value
        if stop:
            break
    last_type = 0
    if actions and actions[-1].get("action_items"):
        last_type = int(actions[-1]["action_items"][-1].get("action_type") or 0)
    if scenario_scope == "partial" and last_type != EXIT:
        seat = seat_index(exit_line.seat, ctx.seats) if exit_line is not None else 0
        actions.append({"step": len(actions), "action_items": [
            {"action_type": EXIT, "seat": seat, "card_values": [], "flag": 0}
        ]})
    return actions, window_steps


def _observable_draw(case: ParsedCase, ctx: GameCtx, actions: list[dict[str, Any]],
                     window_steps: dict[tuple[int, str], int], natural: int | None = None,
                     lookback: int = 0, extra: list[tuple[int, int]] | None = None) -> tuple[int, int] | None:
    """断言步距退出 lookback 步时（退出不进 trace），补一轮出牌人下家的真实摸切：返回 (摸打座位, 牌值)。
    extra：已补轮次的 (座位, 牌值)，计入持牌。

    优先摸牌墙下一张（natural）；不安全时另选：摸打者未持有、剩余张数够、非财神/替身，
    优先字牌与他家持有最少者，避免引出杠/胡/吃。
    """
    if not actions or int(actions[-1]["action_items"][-1].get("action_type") or 0) != EXIT:
        return None
    exit_index = len(actions) - 1
    if exit_index - lookback not in window_steps.values():
        return None
    discarder = next((int(item["seat"]) for action in reversed(actions[:-1])
                      for item in reversed(action["action_items"])
                      if int(item.get("action_type") or 0) == PLAY), None)
    if discarder is None:
        return None
    drawer = (discarder + 1) % ctx.players
    held: dict[int, Counter] = {seat: Counter(cards) for seat, cards in case.hands.items()}
    for line in case.steps:
        take = line.fields.get("take")
        if take and ctx.catalog.has(take):
            held.setdefault(seat_index(line.seat, ctx.seats), Counter())[_tile(ctx, take)] += 1
    for seat, value in extra or []:
        held.setdefault(seat, Counter())[value] += 1
    used = Counter()
    for counter in held.values():
        used.update(counter)
    excluded = {ctx.substitute_value} - {None}
    try:
        joker = _case_joker(case, ctx)
    except EncodeError:
        joker = None
    if joker is not None:
        excluded.add(joker)
    suits = {t.value: t.suit for t in ctx.catalog.tiles}
    nums = {t.value: (t.suit, t.num) for t in ctx.catalog.tiles}
    by_num = {(t.suit, t.num): t.value for t in ctx.catalog.tiles}

    def claimable(value: int) -> bool:
        """他家可碰/杠（持 ≥2 张），或下家可吃（同门相邻两张）。"""
        if any(seat != drawer and counter[value] >= 2 for seat, counter in held.items()):
            return True
        suit, num = nums.get(value, ("", 0))
        if suit not in NUMBER_SUITS:
            return False
        nxt = held.get((drawer + 1) % ctx.players, Counter())
        pairs = ((num - 2, num - 1), (num - 1, num + 1), (num + 1, num + 2))
        return any(nxt[by_num.get((suit, x), -1)] and nxt[by_num.get((suit, y), -1)] for x, y in pairs)

    if (natural is not None and natural not in excluded and not held.get(drawer, Counter())[natural]
            and not claimable(natural)):
        return drawer, natural
    candidates = [v for v in ctx.pool
                  if v not in excluded and used[v] < ctx.catalog.copies and not held.get(drawer, Counter())[v]]
    if not candidates:
        return None
    candidates = [v for v in candidates if not claimable(v)] or candidates

    def rank(value: int) -> tuple[int, int, int]:
        others = sum(1 for seat, counter in held.items() if seat != drawer and counter[value])
        return (0 if suits.get(value) not in NUMBER_SUITS else 1, others, value)

    return drawer, min(candidates, key=rank)


def _held_before(case: ParsedCase, ctx: GameCtx, actions: list[dict[str, Any]], seat: int, upto: int) -> Counter:
    """座位 seat 在 actions[upto] 之前的暗手（初始手牌 + 摸牌 − 出牌 − 副露用掉的手牌）。"""
    hand = Counter(case.hands.get(seat) or [])
    for line in case.steps:
        take = line.fields.get("take")
        if take and ctx.catalog.has(take) and seat_index(line.seat, ctx.seats) == seat:
            hand[_tile(ctx, take)] += 1
    last_discard = None
    for action in actions[:upto]:
        for item in action["action_items"]:
            typ, values = int(item.get("action_type") or 0), [int(v) for v in item.get("card_values") or []]
            if typ == PLAY:
                last_discard = values[0] if values else None
                if int(item["seat"]) == seat and values:
                    hand[values[0]] -= 1
            elif typ in (CHOW, PUNG, GANG) and int(item["seat"]) == seat:
                used = list(values)
                if last_discard in used and len(used) in (3, 4) and hand[last_discard] < used.count(last_discard):
                    used.remove(last_discard)
                for v in used:
                    hand[v] -= 1
    return +hand


def _reject_continuation(case: ParsedCase, ctx: GameCtx, actions: list[dict[str, Any]],
                         fail_index: int) -> dict[str, Any] | None:
    """被拒出牌后紧跟退出时，接一步同座位合法出牌（服务端确实拒绝时回放在拒绝处终止，不会执行到它）；
    逐座位下发权限的 SO 遇到紧随的退出会提前收尾，被拒动作送不到服务端。"""
    if fail_index + 1 >= len(actions):
        return None
    nxt = actions[fail_index + 1]["action_items"][-1]
    if int(nxt.get("action_type") or 0) != EXIT:
        return None
    item = actions[fail_index]["action_items"][-1]
    if int(item.get("action_type") or 0) != PLAY:
        return None
    seat, rejected = int(item["seat"]), [int(v) for v in item.get("card_values") or []]
    hand = _held_before(case, ctx, actions, seat, fail_index)
    suits = {t.value: t.suit for t in ctx.catalog.tiles}
    choices = sorted((v for v in hand if v not in rejected and v != ctx.substitute_value),
                     key=lambda v: (0 if suits.get(v) not in NUMBER_SUITS else 1, -hand[v], v))
    if not choices:
        return None
    return {"action_type": PLAY, "seat": seat, "card_values": [choices[0]], "flag": 0}


def _choose_obj(ctx: GameCtx, choose: str, fields: dict[str, Any], joker: int | None,
                single_kong_values: set[str] | None = None) -> dict[str, Any] | None:
    op, target = _choose_parts(choose)
    if not op or op == "none":
        return None
    if op == "出牌" and not target and fields.get("play"):
        card = _tile(ctx, str(fields["play"]))
        if joker is not None and card == joker:
            card = ctx.substitute_value
        return {"action_type": PLAY, "card_values": [card]}
    if op in ("打", "出牌"):
        return {"action_type": PLAY, "card_values": [_tile(ctx, target)]} if target else None
    typ = OP_TYPE.get(op)
    if typ is None:
        return None
    if not target:
        names = fields.get("chi" if op == "吃" else "peng" if op == "碰" else "gang" if op == "杠" else "hu") or []
        target = str(names[0]) if names else ""
    if op == "吃":
        cards = _chi_physical_values(target, ctx, joker)
    elif op == "碰":
        cards = _repeat(ctx, target, 3) if target else []
    elif op == "杠":
        count = 1 if target in (single_kong_values or set()) else 4
        cards = _repeat(ctx, target, count) if target else []
    elif op == "胡":
        cards = [_tile(ctx, target)] if target else []
    else:
        cards = []
    return {"action_type": typ, "card_values": cards}


def _candidate_fields(ctx: GameCtx, fields: dict[str, Any], choose: str,
                      joker: int | None = None) -> dict[str, list[list[int]]]:
    choose_op, choose_target = _choose_parts(choose)
    chi = [_chi_physical_values(x, ctx, joker) for x in (fields.get("chi") or [])]
    peng = [_repeat(ctx, x, 3) for x in (fields.get("peng") or [])]
    gang = [_repeat(ctx, x, 4) for x in (fields.get("gang") or [])]
    hu = [[_tile(ctx, x)] for x in (fields.get("hu") or [])]
    if choose_op == "吃" and choose_target and not chi:
        chi.append(_chi_physical_values(choose_target, ctx, joker))
    if choose_op == "碰" and choose_target and not peng:
        peng.append(_repeat(ctx, choose_target, 3))
    if choose_op == "杠" and choose_target and not gang:
        gang.append(_repeat(ctx, choose_target, 4))
    if choose_op == "胡" and choose_target and not hu:
        hu.append([_tile(ctx, choose_target)])
    return {"chi": chi, "peng": peng, "gang": gang, "hu": hu}


def _entry(ctx: GameCtx, step: int, seat: str, fields: dict[str, Any], choose: str,
           joker: int | None, single_kong_values: set[str] | None = None) -> dict[str, Any]:
    power = sorted({OP_TYPE[x] for x in (fields.get("power") or []) if x in OP_TYPE})
    candidates = _candidate_fields(ctx, fields, choose, joker)
    return {
        "step": int(step),
        "seat": seat_index(seat, ctx.seats),
        "power": power,
        "chi": candidates["chi"],
        "peng": candidates["peng"],
        "gang": candidates["gang"],
        "hu": candidates["hu"],
        "choose": _choose_obj(ctx, choose, fields, joker, single_kong_values),
    }


def _line_fields(line: ActionLine) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in line.fields.items():
        out[key] = line.list(key) if key in ("power", "chi", "peng", "gang", "hu") else value
    return out


def _action_item(entry: dict[str, Any], result: str) -> dict[str, Any]:
    item: dict[str, Any] = {"seat": int(entry["seat"]), "power": list(entry["power"])}
    # 候选牌组只随权限窗口出现：动作不在 power 里时不写入候选键，
    # 否则负向用例的假造 choose（吃/碰/杠）会把假候选带进 expect，与实际空候选必然不等。
    for typ, key in ((CHOW, "chi"), (PUNG, "peng"), (GANG, "gang"), (HU, "hu")):
        groups = entry.get(key) or []
        if groups and typ in entry["power"]:
            item[str(typ)] = groups
    choose = entry.get("choose") or {}
    item["card_values"] = [int(v) for v in (choose.get("card_values") or [])]
    item["result"] = result
    if entry.get("absent"):
        item["absent"] = list(entry["absent"])
    return item


def _absent_ops(fields: dict[str, Any]) -> list[int]:
    """无窗断言：显式写空候选（如 chi=[]）且不在 power 中的操作。"""
    power = set(fields.get("power") or [])
    return [typ for typ, key, name in ((CHOW, "chi", "吃"), (PUNG, "peng", "碰"), (GANG, "gang", "杠"), (HU, "hu", "胡"))
            if key in fields and not fields[key] and name not in power]


def _group_windows(entries: list[tuple[dict[str, Any], str]]) -> list[dict[str, Any]]:
    steps: dict[int, list[dict[str, Any]]] = {}
    for entry, result in entries:
        steps.setdefault(int(entry["step"]), []).append(_action_item(entry, result))
    out: list[dict[str, Any]] = []
    for step in sorted(steps):
        seen: dict[tuple[Any, ...], dict[str, Any]] = {}
        items: list[dict[str, Any]] = []
        for item in sorted(steps[step], key=lambda x: (x["seat"], 0 if x["result"] == "ok" else 1)):
            key = (
                item["seat"], tuple(item["power"]),
                tuple((name, tuple(tuple(g) for g in item[name])) for name in ("2", "3", "4", "5") if name in item),
                tuple(item["card_values"]),
            )
            if key in seen:
                if item["result"] == "fail":
                    seen[key]["result"] = "fail"
                continue
            seen[key] = item
            items.append(item)
        out.append({"step": step, "action_items": items})
    return out


SELF_TURN_POWER = ("出牌",)  # 自回合默认权限（同 data-schema `self_check` 缺省）


def build_expect(case: ParsedCase, ctx: GameCtx, window_steps: dict[tuple[int, str], int],
                 settlement: dict[str, Any] | None = None, no_window: bool = False) -> dict[str, Any]:
    entries: list[tuple[dict[str, Any], str]] = []
    last_power: dict[str, tuple[ActionLine, dict[str, Any]]] = {}
    joker = None
    if ctx.wildcard_type == "flip":
        try:
            joker = _case_joker(case, ctx)
        except EncodeError:
            joker = None
    single_kong_values = _single_kong_values(case)

    for line in case.checks:
        fields = _line_fields(line)
        if (str(fields.get("action") or "") in ACTION_TYPE and "power" not in fields
                and str(fields.get("result") or "") != "fail"):
            # 吃/碰/杠执行后进入自回合：此前的认领窗不再是后续裸打牌行的窗口
            last_power.pop(line.seat, None)
        if "power" in fields:
            last_power[line.seat] = (line, fields)
            step = window_steps.get((line.step, line.seat))
            if step is not None:
                # 即使 power=[] 也断言“该座位无任何操作窗口”，避免空 expect 导致空跑通过
                result = "fail" if str(fields.get("result") or "") == "fail" else "ok"
                entry = _entry(ctx, step, line.seat, fields, str(fields.get("choose") or "none"),
                               joker, single_kong_values)
                # 显式空候选（peng=[] 且权限里没有碰）就是「这个按钮不出现」。
                # 漏碰挡住时引擎不广播该座位，缺席与 absent 一起算通过，不能再报 seat_missing。
                absent = _absent_ops(fields)
                if absent or no_window:
                    entry["absent"] = absent
                entries.append((entry, result))
            continue
        if str(fields.get("result") or "") == "fail":
            prior_line, prior_fields = last_power.get(line.seat, (line, {}))
            step = window_steps.get((prior_line.step, line.seat))
            if step is None:
                step = window_steps.get((line.step, line.seat), line.step)
            merged = dict(prior_fields)
            if prior_line is line and fields.get("play"):
                merged.setdefault("power", list(SELF_TURN_POWER))
            for key in ("power", "chi", "peng", "gang", "hu"):
                if key not in merged and key in fields:
                    merged[key] = fields[key]
            choose = str(fields.get("choose") or prior_fields.get("choose") or "")
            if choose in ("", "none") and fields.get("play"):
                choose = "打:%s" % fields["play"]
            if not choose:
                choose = "none"
            entries.append((_entry(ctx, step, line.seat, merged, choose, joker, single_kong_values), "fail"))
    expect: dict[str, Any] = {"actions": _group_windows(entries)}
    if ctx.cap("hu.groups") is False:
        for step_doc in expect["actions"]:
            for item in step_doc.get("action_items") or []:
                item.pop(str(HU), None)
    if settlement is not None:
        expect["settlement"] = settlement
    return expect


def flow_expect(actions: list[dict[str, Any]], players: int) -> list[dict[str, Any]]:
    """无权窗用例（FLOW）断言摸打序列：每个出牌回合出牌者只有〔出牌〕且出牌成功，其余座位无任何权限。"""
    out: list[dict[str, Any]] = []
    for step, action in enumerate(actions):
        items = action.get("action_items") or []
        if len(items) != 1 or int(items[0].get("action_type") or 0) != PLAY:
            continue
        actor = int(items[0]["seat"])
        row = []
        for seat in range(players):
            if seat == actor:
                row.append({"seat": seat, "power": [PLAY],
                            "card_values": [int(v) for v in items[0].get("card_values") or []], "result": "ok"})
            else:
                row.append({"seat": seat, "power": [], "card_values": [], "result": "ok"})
        out.append({"step": step, "action_items": row})
    return out


SWITCH_TRUE = ("true", "是", "开", "开启", "1")
SWITCH_FALSE = ("false", "否", "关", "关闭", "0")


def _config_value(key: str, raw: str) -> int:
    text = str(raw or "").strip().lower()
    if text in SWITCH_TRUE:
        return 1
    if text in SWITCH_FALSE:
        return 0
    try:
        return int(text)
    except ValueError:
        raise EncodeError("配置变更 %s 选用值非法: %s" % (key, raw))


def case_rule(parsed: ParsedCase, ctx: GameCtx) -> dict[str, Any]:
    """模块规则（game def rule + 模式）← 规则包 case_config ← 卡内 `配置变更`；卡内键须是 rule 键。"""
    rule = dict(ctx.rule or {})
    for row in (ctx.rules or {}).get("case_config") or []:
        key = str(row.get("配置项") or "").strip()
        if key in rule and str(row.get("选用值") or "").strip() not in ("", "—"):
            rule[key] = _config_value(key, row.get("选用值"))
    for row in parsed.config_changes:
        key = str(row.get("配置项") or "").strip()
        key = key[4:] if key.startswith("CFG-") else key
        if key not in rule:
            raise EncodeError("配置变更 %s 不在模块规则键（game def rule）" % key)
        rule[key] = _config_value(key, row.get("选用值"))
    return rule


def gang_draw_unsupported(parsed: ParsedCase, ctx: GameCtx) -> list[dict[str, Any]]:
    """选补牌游戏的含杠用例：缺 game def 驱动/观测声明，或有杠步未写 `replace` → 断言不完整，不计 pass。"""
    gd = gang_draw_spec(ctx)
    if not gd:
        return []
    kongs = [x for x in parsed.steps if str(x.fields.get("action") or "") == "杠"]
    if not kongs:
        return []
    note = gd.get("note") or "候选选一"
    if not _gang_draw_ready(gd):
        return [{"kind": "gang_draw_choice",
                 "detail": "杠后选补牌（%s）：能力 kong.draw 缺 declaration_kind / trace，引擎无法驱动或观测" % note}]
    if not _uses_gang_draw_layout(parsed, ctx):
        return [{"kind": "gang_draw_choice",
                 "detail": "杠后选补牌（%s）：每个成立的杠须有补牌步且写 replace=[候选]，结果不计 pass" % note}]
    return []


def gang_draw_problems(parsed: ParsedCase, ctx: GameCtx) -> list[str]:
    """data `--check`：replace 用法、候选布局；选补牌游戏的杠须写全 replace（同座多次补牌异面 / 同面不拦）。"""
    try:
        gang_draw_encode(parsed, ctx)
    except (EncodeError, KeyError) as exc:
        return ["杠后补牌：%s" % exc]
    return ["杠后补牌：%s" % x["detail"] for x in gang_draw_unsupported(parsed, ctx)]


def gang_draw_encode(parsed: ParsedCase, ctx: GameCtx) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    """(选补牌声明, expect.gang_draws)；未启用布局时 ([], None)。"""
    check_replace_usage(parsed, ctx)
    if not _uses_gang_draw_layout(parsed, ctx):
        return [], None
    spec = gang_draw_spec(ctx) or {}
    _, draws = gang_draw_layout(parsed, ctx)
    picks: dict[int, list[int]] = {}
    for draw in draws:
        seq = picks.setdefault(draw["seat"], [])
        if draw["pick"] not in seq:
            seq.append(draw["pick"])
    kind = int(spec["declaration_kind"])
    declarations = [{"kind": kind, "seat": seat, "cards": seq} for seat, seq in sorted(picks.items())]
    trace = spec.get("trace") or {}
    expect = {"trace": {"offer": dict(trace.get("offer") or {}), "result": dict(trace.get("result") or {})},
              "draws": [{"seat": d["seat"], "offer": d["offer"], "pick": d["pick"]} for d in draws]}
    return declarations, expect


PERMISSION_SETTLEMENT = {
    "success": False,
    "content": "permission-only",
    "end_type": 0,
    "hu_results": [],
    "win_results": [],
    "details": [],
}


def _permission_settlement(ctx: GameCtx) -> dict[str, Any]:
    configured = ((ctx.rules or {}).get("assertion") or {}).get("permission_settlement")
    return dict(configured or PERMISSION_SETTLEMENT)


def encode_case(case_id: str, desc: str, op: str, mode: str, case_kind: str,
                parsed: ParsedCase, ctx: GameCtx, *, base: str,
                format_sha256: dict[str, str] | None = None,
                assertion_profile: str = "window", scenario_scope: str = "partial",
                auto_pad: bool = False) -> tuple[dict[str, Any], dict[str, Any]]:
    banker = _first_actor(parsed)
    joker = _case_joker(parsed, ctx)
    if ctx.wildcard_type == "flip" and joker == ctx.substitute_value:
        raise EncodeError("翻财神翻出替身牌：引擎拒绝该开局声明（declarations），该档留在模块知识库")
    actions, window_steps = _build_actions(parsed, ctx, scenario_scope)
    wall = _build_wall(parsed, ctx)
    # 补轮默认关：场景须写满步骤。auto_pad=True 时才按断言档插入末步后真实摸切。
    head_len, tail_len = (len(x) for x in _draw_specs(parsed, ctx))
    implicit = 0 if parsed.steps and parsed.steps[0].fields.get("take") else 1  # 庄家开局摸牌仍占 wall[0]
    asserted = window_steps or {(i, "flow"): i for i, a in enumerate(actions)
                                if len(a["action_items"]) == 1
                                and int(a["action_items"][0].get("action_type") or 0) == PLAY}
    pads: list[tuple[int, int]] = []
    pad_map = PAD_LOOKBACKS if auto_pad else PAD_LOOKBACKS_OFF
    for lookback in pad_map.get(assertion_profile, ()):
        slot = head_len + implicit + len(pads)
        natural = wall[slot] if slot < len(wall) - tail_len else None
        observable = _observable_draw(parsed, ctx, actions, asserted, natural, lookback, pads)
        if not observable:
            continue
        if observable[1] != natural:
            fixed = {ctx.wildcard_flip_index} if ctx.wildcard_type == "flip" else set()
            swap = next((i for i in range(slot + 1, len(wall) - tail_len)
                         if wall[i] == observable[1] and i not in fixed), None)
            if swap is None:
                wall = _build_wall(parsed, ctx, [None] * implicit + [v for _, v in pads] + [observable[1]])
            else:
                wall[slot], wall[swap] = wall[swap], wall[slot]
        pads.append(observable)
        seat, value = observable
        actions.insert(len(actions) - 1, {"step": len(actions) - 1, "action_items": [
            {"action_type": PLAY, "seat": seat, "card_values": [value], "flag": 0}]})
        actions[-1]["step"] = len(actions) - 1
    reject_spec = None
    if assertion_profile == "reject":
        fail_step = next((d for d in build_expect(parsed, ctx, window_steps).get("actions") or []
                          for it in d["action_items"] if str(it.get("result") or "") == "fail"), None)
        if fail_step is not None:
            index, item = int(fail_step["step"]), fail_step["action_items"][-1]
            follow = _reject_continuation(parsed, ctx, actions, index)
            if follow:
                actions.insert(index + 1, {"step": index + 1, "action_items": [follow]})
                for i, action in enumerate(actions):
                    action["step"] = i
            reject_spec = {"step": index, "seat": int(item["seat"]),
                           "card_values": [int(v) for v in item.get("card_values") or []],
                           "log": list(ctx.cap("reject.log") or [])}
    players = [
        {"seat": seat, "role": "zhuang" if seat == banker else "xian", "numid": seat, "score": 0}
        for seat in range(ctx.players)
    ]
    # 翻财神确定性：引擎经 declarations(kind=joker_declaration_kind) 读取翻出的财神牌；
    # initial_data.joker 仅作展示兼容（proto InitialData 无该字段，引擎不消费）。
    declarations: list[dict[str, Any]] = []
    if ctx.wildcard_type == "flip" and joker is not None:
        declarations.append({"kind": ctx.declaration_kind(), "cards": [int(joker)]})
    draw_declarations, gang_draws = gang_draw_encode(parsed, ctx)
    declarations.extend(draw_declarations)
    initial_data: dict[str, Any] = {
        "banker_seat": banker,
        "wall": wall,
        "player_hands": [{"seat": seat, "cards": list(parsed.hands[seat])} for seat in range(ctx.players)],
        "banker_streak": 0,
        "declarations": declarations,
    }
    if joker is not None:
        initial_data["joker"] = joker
    expect = build_expect(parsed, ctx, window_steps, settlement=_permission_settlement(ctx),
                          no_window=assertion_profile == "no_window")
    if not expect["actions"]:
        expect["actions"] = flow_expect(actions[:len(actions) - 1 - len(pads)], ctx.players)
    if gang_draws:
        expect["gang_draws"] = gang_draws
    unsupported = gang_draw_unsupported(parsed, ctx)
    if unsupported:
        expect["unsupported"] = unsupported
    # 期望声明流局 / 荒庄：结算断言 end_type=2（kEndDraw），由 comparator 比对实际结算。
    expect_text = parsed.expect_text or ""
    if "流局" in expect_text or "荒庄" in expect_text:
        # 荒庄由服务端终局；终局后再下发退出，结算会被空结算（endType=0）覆盖
        if actions and int(actions[-1]["action_items"][-1].get("action_type") or 0) == EXIT:
            actions.pop()
        settlement = dict(expect.get("settlement") or {})
        settlement["end_type"] = END_DRAW
        settlement["content"] = "draw"
        expect["settlement"] = settlement
    expect["schema_version"] = "xflow-test-expect"
    expect["assertion_profile"] = assertion_profile
    if reject_spec:
        expect["reject"] = reject_spec
    scenario = {
        "schema_version": "xflow-test-scenario",
        "feature": "operation",
        "scenario_kind": "operation",
        "scenario_scope": scenario_scope,
        "assertion_profile": assertion_profile,
        "id": case_id,
        "desc": desc,
        "label": [
            "variant:%s-%s" % (ctx.game_id, ctx.variant.replace("_", "")),
            "banker:%d" % banker,
            "players:%d" % ctx.players,
            "op:%s" % op,
            "case:%s" % case_kind,
            "dim:%s" % parsed.section.get("用例维度", ""),
        ],
        "players": players,
        "rule": json.dumps(case_rule(parsed, ctx), ensure_ascii=False, sort_keys=True, separators=(",", ":")),
        "fan_rule": "",
        "initial_data": initial_data,
        "actions": actions,
        "source": {
            "generator": "xc-test",
            "case_id": case_id,
            "base": base,
            "mode": mode,
            "format_commit": ctx.format_commit,
            "format_sha256": dict(format_sha256 or {}),
        },
    }
    return scenario, expect
