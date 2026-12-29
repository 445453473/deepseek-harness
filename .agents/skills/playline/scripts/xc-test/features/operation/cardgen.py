#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""operation KB data 卡生成：按分节标准渲染机读头行 + 标准状态行。

用法：
  xc-test kb --check|--write [--base <base>] [--feature operation]

- 机读字段逐字保留，只做结构位移：拆合并行（吃/杠执行与窗口）、合回拆分行。
- 状态行（cards/self_check/play_check）由手牌推演派生，默认值不写。
- 头行即断言（不设校验节）；无配置变更时省略 `## 配置变更`。
- --check 仅校验（差异/错误即 exit 1，不写文件）。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from core import markdown, paths
from features.operation import codec
from features.shared import kb_ctx
from features.shared import steps as fmt

LIST_KEYS = ("power", "chi", "peng", "gang", "hu")
TURN_ORDER = ("replace", "take", "power", "chi", "peng", "gang", "hu", "choose", "play")
EXEC_ORDER = ("action", "kong", "meld", "result", "play")
SECTION_RE = re.compile(r"^### 初始手牌\s*$", re.M)


@dataclass
class Node:
    seat: str
    fields: dict[str, Any] = field(default_factory=dict)
    step: int | None = None  # 卡面原步号（报错定位用；渲染后按序重排）

    def has(self, key: str) -> bool:
        return key in self.fields

    def list(self, key: str) -> list[str]:
        value = self.fields.get(key)
        if isinstance(value, list):
            return [str(x) for x in value]
        raw = str(value or "").strip()
        if raw.startswith("[") and raw.endswith("]"):
            raw = raw[1:-1]
        return [x.strip() for x in raw.split(",") if x.strip()]


def build_ctx(base: str, feature: str = "operation"):
    return kb_ctx.build_kb_ctx(base, feature)


def section_titles(ctx) -> dict[str, str]:
    """子节标题：优先 schema.data_subsections，兼容旧 data_sections 混写。"""
    schema = (ctx.rules or {}).get("schema") or {}
    sections = list(schema.get("data_subsections") or []) + list(schema.get("data_sections") or [])
    for required in ("初始手牌", "Action步骤"):
        if required not in sections:
            raise SystemExit("rules.schema 缺 %s（data_subsections / data_sections）" % required)
    return {"hands": "初始手牌", "steps": "Action步骤"}


def _to_node(line) -> Node:
    fields: dict[str, Any] = {}
    for key, value in line.fields.items():
        fields[key] = line.list(key) if key in LIST_KEYS else value
    if "action" in fields:
        # 执行行只保留动作/副露/结果/出牌；权限候选组属于窗口行
        for key in LIST_KEYS:
            fields.pop(key, None)
    return Node(line.seat, fields, line.step)


def _attach_check_fields(case) -> tuple[dict[tuple[int, str], str], dict[tuple[int, str], dict[str, Any]]]:
    """把断言行（codec.derive_checks）的 result/候选组挂到对应步骤行（按 build_expect 语义对齐）。

    - `action=吃/碰/杠` 的 result：挂到同 (步,座位) 的同名动作行；
    - 其余 `result=fail`：挂到该座位 `step <= 校验步` 的最近一次窗口行（last_power 语义）；
    - 普通出牌行的 `result=ok`（GANG-016）：挂到同 (步,座位) 的出牌行。
    """
    exact = {(line.step, line.seat): line for line in case.steps}
    results: dict[tuple[int, str], str] = {}
    extras: dict[tuple[int, str], dict[str, Any]] = {}
    for check in case.checks:
        key = (check.step, check.seat)
        line = exact.get(key)
        if line is not None and line is not check and "power" in check.fields:
            # 断言视图优先：仅窗口行覆盖权限集/候选/选择（执行行不携带候选组）
            for list_key in LIST_KEYS:
                if list_key in check.fields:
                    extras.setdefault(key, {})[list_key] = check.list(list_key)
            if "choose" in check.fields:
                extras.setdefault(key, {})["choose"] = check.fields["choose"]
    for check in case.checks:
        result = str(check.fields.get("result") or "")
        if not result:
            continue
        key = (check.step, check.seat)
        action = str(check.fields.get("action") or "")
        if action in ("吃", "碰", "杠"):
            line = exact.get(key)
            if line is not None and str(line.fields.get("action") or "") == action:
                results[key] = result
            continue
        if result == "fail":
            target = None
            for cand in case.steps:
                if cand.seat != check.seat or "power" not in cand.fields:
                    continue
                if cand.step <= check.step:
                    target = cand
            claimed = any(x.seat == check.seat and str(x.fields.get("action") or "") in ("吃", "碰", "杠")
                          and (target is None or x.step > target.step) and x.step < check.step
                          for x in case.steps)
            if "play" in check.fields and "power" not in check.fields and (target is None or claimed):
                # 吃/碰/杠后自回合裸打牌被拒：result 留在打牌行
                results[key] = result
            elif target is not None:
                results[(target.step, target.seat)] = result
            continue
        line = exact.get(key)
        if line is not None and "play" in line.fields:
            results[key] = result
    return results, extras


def _is_window_row(node: Node) -> bool:
    return ("power" in node.fields and "take" not in node.fields
            and "action" not in node.fields)


def _is_empty_window(node: Node) -> bool:
    if not _is_window_row(node):
        return False
    if any(key in node.fields for key in LIST_KEYS[1:]):
        return False  # 显式空候选（`power=[]; chi=[]`）= 无窗断言，保留
    power = node.list("power")
    choose = str(node.fields.get("choose") or "").strip()
    return not power and choose in ("", "none", "过")


def _split_node(node: Node) -> list[Node]:
    """合并行拆分：吃/碰执行+自回合窗口 → 两行；杠执行+补牌摸打 → 两行。"""
    fields = dict(node.fields)
    action = str(fields.get("action") or "")
    if action in ("吃", "碰") and "power" in fields:
        exec_fields = {k: fields[k] for k in ("action", "meld", "result") if k in fields}
        window_fields = {k: fields[k] for k in ("power", "chi", "peng", "gang", "hu", "choose")
                         if k in fields}
        return [Node(node.seat, exec_fields, node.step), Node(node.seat, window_fields, node.step)]
    if action == "杠" and ("take" in fields or "play" in fields):
        exec_fields = {k: fields[k] for k in ("action", "kong", "meld", "result") if k in fields}
        turn_fields = {k: fields[k] for k in ("replace", "take", "play") if k in fields}
        return [Node(node.seat, exec_fields, node.step), Node(node.seat, turn_fields, node.step)]
    if str(fields.get("choose") or "") == "出牌" and "play" not in fields:
        fields["choose"] = "出牌"
    return [Node(node.seat, fields, node.step)]


def build_groups(case, catalog, errors: list[str]) -> list[list[Node]]:
    results, extras = _attach_check_fields(case)
    groups: list[list[Node]] = []
    for step in sorted({x.step for x in case.steps}):
        bucket: list[Node] = []

        def flush() -> None:
            if bucket:
                groups.append(list(bucket))
                bucket.clear()

        for line in [x for x in case.steps if x.step == step]:
            node = _to_node(line)
            for key, value in (extras.get((line.step, line.seat)) or {}).items():
                node.fields[key] = value
            result = results.get((line.step, line.seat))
            if result and result != "ok":
                node.fields["result"] = result
            elif result == "ok" and "action" in node.fields:
                node.fields["result"] = "ok"
            if _is_empty_window(node):
                continue
            _norm_fields(node, catalog)
            if _is_window_row(node):
                bucket.append(node)
                continue
            flush()
            for part in _split_node(node):
                groups.append([part])
        flush()
    # 折叠「出牌」后的独立打牌行（GANG-016：窗口选择出牌 + 下一行裸打）
    idx = 0
    while idx < len(groups):
        group = groups[idx]
        tail = group[-1] if group else None
        if (tail is not None and str(tail.fields.get("choose") or "") == "出牌"
                and "play" not in tail.fields and idx + 1 < len(groups)):
            nxt = groups[idx + 1]
            if (len(nxt) == 1 and nxt[0].seat == tail.seat
                    and set(nxt[0].fields) <= {"play"}):
                tail.fields["play"] = nxt[0].fields["play"]
                groups.pop(idx + 1)
        idx += 1
    if not groups:
        errors.append("没有可渲染的步骤")
    return groups


def _meld_values(text: str, catalog) -> list[int]:
    """副露牌值：吃组 `<a>-<b>-<c><花色>` / 碰杠 `X×3`。"""
    raw = str(text or "").strip()
    if "-" in raw and "×" not in raw:
        parts = raw.split("-")
        tail = parts[-1]
        suit = "" if tail.isdigit() else tail[-1]
        try:
            return sorted(catalog.value(p if not p.isdigit() else p + suit) for p in parts)
        except KeyError:
            return []
    return fmt.expand_hand(raw, catalog)


def _remove(hand: list[int], value: int, errors: list[str], why: str) -> None:
    try:
        hand.remove(int(value))
    except ValueError:
        errors.append("%s：手牌缺 %s" % (why, value))


def _pong_values(melds: list[dict[str, Any]]) -> list[int]:
    return [m["value"] for m in melds if m.get("kind") == "peng"]


def _apply_claim(node: Node, hand: list[int], melds: list[dict[str, Any]],
                 last_discard: tuple[str, int] | None, catalog, errors: list[str],
                 flip_joker: int | None = None, substitute: int | None = None) -> None:
    action = str(node.fields.get("action") or "")
    meld_text = str(node.fields.get("meld") or "")
    if action not in ("吃", "碰", "杠", "胡"):
        return  # 打牌/退出等非副露动作不改变副露状态
    if action == "胡":
        return  # 胡牌终局：无副露/手牌位移
    if action in ("吃", "碰") and not meld_text:
        # 负向用例：假造声明（无副露），引擎拒绝，推演不改状态
        return
    values = _meld_values(meld_text, catalog)
    why = "%s %s %s" % (node.seat, action, meld_text)
    if not values:
        errors.append("%s：副露无法解析" % why)
        return
    if action == "吃":
        discard = last_discard[1] if last_discard else None
        need = list(values)
        if discard is not None and discard in need:
            need.remove(discard)
        elif discard is not None and discard == substitute:
            # 财神/替身顶位吃：弃牌不在顺子值内，手牌只扣真实存在的搭档
            need = [v for v in need if v in hand]
        for value in need:
            _remove(hand, value, errors, why)
        melds.append({"kind": "chi", "display": meld_text, "value": None})
    elif action == "碰":
        value = values[0]
        _remove(hand, value, errors, why)
        _remove(hand, value, errors, why)
        melds.append({"kind": "peng", "display": meld_text, "value": value})
    elif action == "杠":
        kong = str(node.fields.get("kong") or "")
        value = values[0]
        if kong == "补杠":
            _remove(hand, value, errors, why)
            upgraded = False
            for meld in melds:
                if meld.get("kind") == "peng" and meld.get("value") == value:
                    meld["kind"] = "gang"
                    meld["display"] = "%s×4（补杠）" % fmt.tile_name(value, catalog)
                    upgraded = True
                    break
            if not upgraded:
                errors.append("%s：补杠缺少自碰副露" % why)
        else:
            count = 3 if kong in fmt.MING_KONG else 4
            for _ in range(count):
                _remove(hand, value, errors, why)
            tag = kong or "杠"
            melds.append({"kind": "gang", "display": "%s×4（%s）" % (fmt.tile_name(value, catalog), tag),
                          "value": value})


def _next_claims(groups: list[list[Node]], idx: int, discarder: str,
                 seats: list[str]) -> list[tuple[str, list[str]]]:
    if idx + 1 >= len(groups):
        return []
    claims: list[tuple[str, list[str]]] = []
    for node in groups[idx + 1]:
        if not _is_window_row(node):
            continue
        ops = fmt.actionable_claims(node.list("power"))
        if ops:
            claims.append((node.seat, ops))
    base = seats.index(discarder)
    claims.sort(key=lambda item: (seats.index(item[0]) - base) % len(seats))
    return claims


CLAIM_KEYS = {"碰": "peng", "杠": "gang"}


def _window_support(node: Node, hand: list[int], catalog, claim_min: dict[str, int],
                    step: int) -> list[str]:
    """手牌支持窗口：真实权限内的 碰/杠 候选须有足够同张（财神不替代未声明牌面）。"""
    problems: list[str] = []
    power = node.list("power")
    for label, key in CLAIM_KEYS.items():
        need = int(claim_min.get(key) or 0)
        if label not in power or not need:
            continue
        for name in node.list(key):
            try:
                value = catalog.value(name)
            except KeyError:
                continue
            if hand.count(value) < need:
                problems.append("质量：%s 步%d %s=[%s] 手牌仅 %d 张（需 ≥%d）"
                                % (node.seat, step, key, name, hand.count(value), need))
    return problems


CLAIM_OPS = {"吃": "chi", "碰": "peng", "杠": "gang", "胡": "hu"}


def _no_window_row(line, op: str) -> bool:
    key = CLAIM_OPS.get(op, "")
    return ("power" in line.fields and "action" not in line.fields and key in line.fields
            and op not in line.list("power") and not line.list(key))


def quality_problems(src: str, parsed, rules: dict[str, Any]) -> list[str]:
    """卡级质量检查（data-schema --check 的一部分）：无窗断言、负向写法、验什么/动作一致。"""
    sem = parsed.meta
    point = str(getattr(parsed, "verify_text", "") or markdown.section_text(src, "验什么")
                or sem.get("验证点") or "")
    op = str(sem.get("动作") or "")
    assertion = markdown.section_text(src, "断言").strip()
    quality = (rules or {}).get("quality") or {}
    negative = str(sem.get("边界") or "") in set(quality.get("negative_boundaries") or [])
    steps = parsed.steps
    kongs = {str(x.fields.get("kong") or "") for x in steps}
    problems: list[str] = []
    if assertion == "no_window" and not any(_no_window_row(x, op) for x in steps):
        problems.append("质量：断言=no_window 须有一行 power 不含%s 且 %s=[]" % (op, CLAIM_OPS.get(op, "?")))
    if assertion == "reject" and not any(str(x.fields.get("result") or "") == "fail" for x in steps):
        problems.append("质量：断言=reject 但 Action步骤 无 result=fail")
    for kong in ("暗杠", "补杠"):
        if kong in point and kong not in kongs:
            problems.append("质量：验什么含「%s」但 Action步骤 无 kong=%s" % (kong, kong))
    draw_ids = {id(x) for x in codec.kong_draw_lines(parsed)}
    for line in steps:
        if "replace" not in line.fields:
            continue
        if id(line) not in draw_ids:
            problems.append("质量：%s 步%d replace 只写在杠后补牌步" % (line.seat, line.step))
        elif str(line.fields.get("take") or "") not in line.list("replace"):
            problems.append("质量：%s 步%d take 不在 replace 候选内" % (line.seat, line.step))
    for line in steps:
        if (str(line.fields.get("action") or "") in CLAIM_OPS
                and str(line.fields.get("result") or "") == "fail"):
            problems.append("质量：%s 步%d 负例写无窗断言 + 退出，不设 action 失败步" % (line.seat, line.step))
        if "power" in line.fields and not line.list("power"):
            listed = [k for k in LIST_KEYS[1:] if line.list(k)]
            if listed:
                problems.append("质量：%s 步%d power=[] 时 %s 须为空"
                                % (line.seat, line.step, "/".join(listed)))
        choose_op = str(line.fields.get("choose") or "").split(":", 1)[0].strip()
        if choose_op in CLAIM_OPS and "power" in line.fields and choose_op not in line.list("power"):
            problems.append("质量：%s 步%d choose=%s 不在 power 内；负例只断言无窗后退出，不尝试被禁操作"
                            % (line.seat, line.step, line.fields.get("choose")))
        elif negative and choose_op in CLAIM_OPS and str(line.fields.get("result") or "") == "fail":
            problems.append("质量：%s 步%d 抢权行不写 result=fail（负例写无窗断言）" % (line.seat, line.step))
    return problems


def hu_reach_problems(parsed, ctx) -> list[str]:
    """非预期胡窗（规则包声明 `hu` 时检查）：未声明胡的座位在打出牌 / 摸牌后成胡型即报错。"""
    hu = (ctx.rules or {}).get("hu")
    if not hu:
        return []
    from features.operation import reach
    name = str(parsed.meta.get("财神") or "").strip()
    joker = ctx.catalog.value(name) if name not in ("", "—") and ctx.catalog.has(name) else None
    pool = sorted({t.value for t in ctx.catalog.tiles})
    return reach.unexpected_hu(parsed, ctx.catalog, joker=joker, pool=pool, **reach.hu_options(hu))


def turn_options(game, parsed) -> dict[str, Any]:
    """自回合口径（能力）：self_turn.cancel 是否带「过」；kong.min_remain 余牌须大于该 rule 值才可杠。"""
    floor = None
    key = str(game.cap("kong.min_remain") or "")
    if key:
        rule = codec.case_rule(parsed, game)
        if key not in rule:
            raise codec.EncodeError("kong.min_remain=%s 不在模块规则键" % key)
        floor = int(rule[key])
    return {
        "cancel": game.cap("self_turn.cancel") is not False,
        "floor": floor,
        "remain": codec._wall_remaining(parsed) or int(getattr(game, "wall_size", 0) or 0),
    }


def render_groups(groups: list[list[Node]], hands: dict[str, list[int]],
                  catalog, flip_joker: int | None = None,
                  claim_min: dict[str, int] | None = None,
                  turn: dict[str, Any] | None = None,
                  substitute: int | None = None) -> tuple[str, list[str]]:
    errors: list[str] = []
    melds: dict[str, list[dict[str, Any]]] = {s: [] for s in hands}
    last_discard: tuple[str, int] | None = None
    lines: list[str] = []
    turn = turn or {}
    cancel = turn.get("cancel", True)
    floor = turn.get("floor")
    remain = int(turn.get("remain") or 0)
    for idx, group in enumerate(groups, 1):
        for node in group:
            seat = node.seat
            hand = hands[seat]
            fields = dict(node.fields)
            action = str(fields.get("action") or "")
            take = fields.get("take")
            play = fields.get("play")
            at = node.step if node.step is not None else idx
            if claim_min and _is_window_row(node) and last_discard and last_discard[0] != seat:
                errors.extend(_window_support(node, hand, catalog, claim_min, at))
            if take:
                hand.append(catalog.value(str(take)))
                remain -= 1
                if not cancel and "过" in node.list("power"):
                    errors.append("%s 步%d 自回合权限含「过」：能力 self_turn.cancel=false" % (seat, at))
            if action and action not in codec.EXIT_NAMES:
                _apply_claim(node, hand, melds[seat], last_discard, catalog, errors,
                             flip_joker=flip_joker, substitute=substitute)
                last_discard = None
            cards = list(hand)
            self_check = None
            if take or play:
                cand = fmt.kong_candidates(hand, _pong_values(melds[seat]), catalog)
                scan = sorted(set(cand["an"]) | set(cand["bu"]))
                if floor is not None and remain <= floor:
                    scan = []
                if "gang" in node.fields:
                    listed = sorted(catalog.value(str(x)) for x in node.list("gang"))
                    if listed != scan:
                        errors.append(
                            "%s 步%d 自身检测不一致：卡面 %s vs 手牌 %s"
                            % (seat, at,
                               [fmt.tile_name(v, catalog) for v in listed],
                               [fmt.tile_name(v, catalog) for v in scan]))
                elif scan and take and play:
                    # 自回合扫描确认有杠权限：必须显式处理权限选择（拒绝出牌）
                    node.fields["power"] = ["出牌", "杠", "过"] if cancel else ["出牌", "杠"]
                    node.fields["gang"] = [fmt.tile_name(v, catalog) for v in scan]
                    node.fields["choose"] = "出牌"
                self_check = fmt.self_check_options(kong_values=scan, catalog=catalog)
            play_check = None
            if play:
                value = catalog.value(str(play))
                _remove(hand, value, errors, "%s 步%d 打牌" % (seat, at))
                play_check = (value, _next_claims(groups, idx - 1, seat, list(hands)))
                last_discard = (seat, value)
            header = _header_text(node)
            block = ["%d %s: %s" % (idx, seat, header)]
            if action not in codec.EXIT_NAMES:
                block.extend(fmt.render_state_lines(
                    catalog=catalog, cards=cards,
                    melds=[m["display"] for m in melds[seat]],
                    self_check=self_check, play_check=play_check))
            lines.append("\n".join(block))
    return "\n".join(lines), errors


def _norm_token(text: Any, catalog) -> str:
    """牌名归一为统一展示口径（中文数字数牌 → `<n><花色>`）；吃组/×N 结构保持不变。"""
    raw = str(text or "").strip()
    if not raw or "-" in raw:
        return raw
    if "×" in raw:
        name, count = raw.split("×", 1)
        return "%s×%s" % (_norm_token(name, catalog), count)
    try:
        value = catalog.value(raw)
    except KeyError:
        return raw
    return fmt.tile_name(value, catalog)


def _norm_fields(node: Node, catalog) -> None:
    for key in ("take", "play", "meld"):
        if key in node.fields:
            node.fields[key] = _norm_token(node.fields[key], catalog)
    for key in LIST_KEYS:
        if key in node.fields:
            node.fields[key] = [_norm_token(x, catalog) for x in node.list(key)]
    if "replace" in node.fields:
        node.fields["replace"] = "[%s]" % ",".join(_norm_token(x, catalog) for x in node.list("replace"))
    choose = str(node.fields.get("choose") or "")
    if ":" in choose:
        op, target = choose.split(":", 1)
        node.fields["choose"] = "%s:%s" % (op.strip(), _norm_token(target, catalog))


def _header_text(node: Node) -> str:
    fields = node.fields
    order = EXEC_ORDER if "action" in fields else TURN_ORDER
    parts: list[str] = []
    for key in order:
        if key not in fields:
            continue
        if key in LIST_KEYS:
            values = node.list(key)
            parts.append("%s=[%s]" % (key, ",".join(values)))
            continue
        parts.append("%s=%s" % (key, fields[key]))
    for key in sorted(fields):
        if key in order:
            continue
        parts.append("%s=%s" % (key, fields[key]))
    return "; ".join(parts)


def replace_sections(text: str, hands_text: str, steps_text: str,
                     titles: dict[str, str] | None = None) -> str:
    match = SECTION_RE.search(text)
    if not match:
        raise SystemExit("卡片缺少 `### 初始手牌` 节")
    rest = text[match.end():]
    nxt = re.search(r"^## ", rest, re.M)
    end = match.end() + (nxt.start() if nxt else len(rest))
    titles = titles or {"hands": "初始手牌", "steps": "Action步骤"}
    body = ("### %s\n\n```text\n%s\n```\n\n"
            "### %s\n\n```text\n%s\n```\n\n"
            % (titles["hands"], hands_text, titles["steps"], steps_text))
    return text[:match.start()] + body + text[end:]


def apply_card(path: Path, ctx, check_only: bool, game=None) -> tuple[bool, list[str]]:
    """`game`：模块 GameCtx（自回合口径取其 game def）；缺省用 KB ctx。"""
    src = path.read_text()
    parsed = codec.parse_case_data(src, ctx.catalog, ctx.seats)
    errors: list[str] = []
    groups = build_groups(parsed, ctx.catalog, errors)
    seats = ctx.seats
    hands = {seats[i]: list(parsed.hands.get(i) or []) for i in range(ctx.players)}
    flip_joker = ctx.wildcard_tile_value if ctx.wildcard_type == "flip" else None
    quality = (ctx.rules or {}).get("quality") or {}
    steps_text, sim_errors = render_groups(groups, hands, ctx.catalog, flip_joker=flip_joker,
                                           claim_min=quality.get("claim_min_hand"),
                                           turn=turn_options(game or ctx, parsed),
                                           substitute=ctx.substitute_value)
    errors.extend(sim_errors)
    errors.extend(quality_problems(src, parsed, ctx.rules))
    errors.extend(hu_reach_problems(parsed, ctx))
    hands_text = fmt.format_initial_hands(
        {i: list(parsed.hands.get(i) or []) for i in range(ctx.players)}, ctx.catalog, seats)
    new_text = replace_sections(src, hands_text, steps_text, section_titles(ctx))
    new_text = fmt.normalize_config_section(new_text, (ctx.rules or {}).get("case_config"))
    changed = new_text.strip() != src.strip()
    if errors:
        return changed, errors
    if changed and not check_only:
        path.write_text(new_text)
    return changed, []


def _arg(argv: list[str], name: str, default: str) -> str:
    return argv[argv.index(name) + 1] if name in argv else default


def main(argv: list[str]) -> int:
    check_only = "--check" in argv
    only = _arg(argv, "--only", "")
    base = _arg(argv, "--base", "")
    if not base:
        print("cardgen: 缺 --base")
        return 2
    feature = _arg(argv, "--feature", "operation")
    ctx = build_ctx(base, feature)
    data_dir = paths.base_dir(base) / feature / "data"
    cards = sorted(data_dir.glob("*.md"))
    if only:
        cards = [c for c in cards if only in c.name]
    changed, failed = [], []
    for card in cards:
        try:
            diff, errors = apply_card(card, ctx, check_only)
            if errors:
                failed.append((card.name, errors[:3]))
            elif diff:
                changed.append(card.name)
        except SystemExit:
            raise
        except Exception as exc:  # noqa: BLE001
            failed.append((card.name, [str(exc)[:160]]))
    print("cards=%d changed=%d failed=%d%s" % (
        len(cards), len(changed), len(failed), "（check 模式）" if check_only else ""))
    for name, errs in failed:
        print("  FAIL", name)
        for err in errs:
            print("    -", err)
    if failed:
        return 2
    if check_only and changed:
        print("  待更新:", ", ".join(changed[:5]), "..." if len(changed) > 5 else "")
        return 1
    return 0
