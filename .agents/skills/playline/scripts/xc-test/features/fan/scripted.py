# -*- coding: utf-8 -*-
"""fan 脚本卡：番型 planner 不可编排时，`Action步骤` 头行由 Agent 写，状态行与操作卡同一推演渲染；
编码复用操作侧解析 / 墙序 / 动作 / 选补牌声明，expect 取 `期望结算`。

- 适用（数据决定）：用例模式无财神（planner 只编排 fixed / flip），或模块能力 `kong.draw.choose=true`（杠后选补牌）。
- 头行即编排：摸打、权窗应答、杠与 `replace=[候选]; take=<选中>` 补牌、`choose=胡:X` 自摸、抢杠 `action=胡`；
  出牌即胡型以末张 `play` 收尾。
- 不注入退出步（full 场景由胡牌自然结束）；断言 settlement_full。
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from core import markdown, registry
from features.fan import cardgen as fan_cardgen
from features.fan import codec as fan_codec
from features.operation import cardgen as op_cardgen
from features.operation import codec as op_codec
from features.shared import game_ctx as shared_ctx
from features.shared import steps as step_fmt

METHOD_CODES = {"self": "zi_mo", "discard": "dian_pao", "rob": "qiang_gang"}


def _sem(text: str) -> dict[str, str]:
    return markdown.kv_table(markdown.section_text(text, "语义定义"))


def for_card(game, text: str):
    """按卡「模式」取牌桌（无财神 → wildcard_type=none）。"""
    if game is None:
        return None
    return shared_ctx.for_mode(game, registry.mode_token(_sem(text).get("模式", "")))


def applies(game) -> bool:
    """`game` 须已按卡模式取过牌桌（for_card / for_mode）。"""
    if game is None:
        return False
    if str(getattr(game, "wildcard_type", "") or "") == "none":
        return True
    return bool(op_codec.gang_draw_spec(game))


SEGMENT_RE = re.compile(r"^\s*【([^】]+)】\s*$", re.M)


def segment_names(text: str) -> list[str]:
    """`Action步骤` 里的胡法分段标记（`【自摸】` / `【点炮】`，规划卡多胡法写法）。"""
    blocks = markdown.fenced_blocks(markdown.sub_section(text, "Action步骤"))
    return SEGMENT_RE.findall(blocks[0]) if blocks else []


def _split_segments(block: str) -> list[tuple[str, str]]:
    """代码块 → [(分段名, 正文)]；无标记行时为 [("", 全文)]。"""
    out: list[tuple[str, list[str]]] = []
    for line in block.splitlines():
        m = SEGMENT_RE.match(line)
        if m:
            out.append((m.group(1), []))
        elif out:
            out[-1][1].append(line)
        elif line.strip():
            out.append(("", [line]))
    return [(name, "\n".join(body).strip("\n")) for name, body in out]


def _replace_block(text: str, heading: str, body: str) -> str:
    """`### heading` 下首个 ```text 代码块正文替换为 body。"""
    pattern = re.compile(r"(^### %s\s*\n(?:(?!^### ).)*?```text\n)(.*?)(\n```)" % re.escape(heading), re.M | re.S)
    return pattern.sub(lambda m: m.group(1) + body + m.group(3), text, count=1)


def keep_hu_segments(text: str, allowed: list[str]) -> tuple[str, list[str]]:
    """出稿提示：多胡法分段由 Agent 裁剪；脚本不改正文（禁止自动删段/推期望）。

    分段标记可出现在 ## 验什么（旧卡也曾写在语义表验证点/场景流程）。
    """
    names = segment_names(text)
    if len(names) <= 1:
        return text, []
    keep = [n for n in names if fan_codec.METHOD_REV.get(n) in allowed]
    return text, ["多胡法分段 %s 与启用胡法 %s 匹配 %d 段；草稿不改正文，须由 Agent 按本卡「胡法」裁剪为单段"
                  % ("、".join("【%s】" % n for n in names), "、".join(allowed) or "—", len(keep))]


HEAD_RE = re.compile(r"^(\d+)( [A-Z]: )", re.M)


def dealer_kong_take(text: str, game) -> str:
    """出稿：规划卡「起手暗杠」首行只写 `action=杠`（庄家第 14 张隐含）；脚本卡须显式摸入 → 首行前补
    `take=X; power=[出牌,杠(,过)]; gang=[X]; choose=杠:X`，其后步号顺延（状态行由 render 重算）。"""
    blocks = markdown.fenced_blocks(markdown.sub_section(text, "Action步骤"))
    if not blocks or len(segment_names(text)) > 1:
        return text
    first = op_codec.parse_action_lines(blocks[0])
    if not first:
        return text
    line = first[0]
    meld = str(line.fields.get("meld") or "")
    if (line.fields.get("action") != "杠" or line.fields.get("take") or str(line.fields.get("kong") or "") != "暗杠"
            or "×4" not in meld):
        return text
    tile = meld.split("×")[0]
    hands = markdown.fenced_blocks(markdown.sub_section(text, "初始手牌"))
    try:
        held = op_codec.parse_hands(hands[0], game.catalog, game.seats).get(game.seats.index(line.seat)) or []
        value = game.catalog.value(tile)
    except Exception:  # noqa: BLE001
        return text
    if held.count(value) != 3:
        return text
    power = "出牌,杠,过" if game.cap("self_turn.cancel") is not False else "出牌,杠"
    body = HEAD_RE.sub(lambda m: "%d%s" % (int(m.group(1)) + 1, m.group(2)), blocks[0])
    head = "%d %s: take=%s; power=[%s]; gang=[%s]; choose=杠:%s" % (line.step, line.seat, tile, power, tile, tile)
    return _replace_block(text, "Action步骤", head + "\n" + body)


def draft_module_rules(text: str, game) -> tuple[str, list[str]]:
    """出稿只提示、不改稿：多胡法裁段与起手暗杠显式 take 由 Agent 完成。"""
    game = for_card(game, text)
    if not applies(game):
        return text, []
    allowed = fan_codec.enabled_methods(game, list(fan_codec.METHOD_REV.values()))
    _, notes = keep_hu_segments(text, allowed)
    notes = list(notes)
    # 检测起手暗杠缺 take，提示 Agent（不自动插入）
    if dealer_kong_take(text, game) != text:
        notes.append("起手暗杠须显式 take/power/choose；草稿不自动补步，由 Agent 改 scenario")
    return text, notes


def method_of(text: str) -> str:
    return fan_codec.METHOD_REV.get(str(_sem(text).get("胡法") or "").strip(), "self")


def apply_card(path: Path, game, check_only: bool) -> tuple[bool, list[str]]:
    """重渲染 `初始手牌` / `Action步骤` 两节（头行保留、状态行推演）；其余分节只规整 `配置变更`。"""
    src = path.read_text()
    game = for_card(game, src)
    segments = segment_names(src)
    if len(segments) > 1:
        return False, ["脚本卡 Action步骤 须单段编排：检测到分段 %s（多胡法知识库卡按步号合并会错位；"
                       "按本卡「胡法」只留一段，期望结算同步只留该胡法行）" % "、".join("【%s】" % s for s in segments)]
    parsed = op_codec.parse_case_data(src, game.catalog, game.seats)
    errors: list[str] = []
    groups = op_cardgen.build_groups(parsed, game.catalog, errors)
    seats = game.seats
    hands = {seats[i]: list(parsed.hands.get(i) or []) for i in range(game.players)}
    flip_joker = game.wildcard_tile_value if game.wildcard_type == "flip" else None
    quality = (game.rules or {}).get("quality") or {}
    steps_text, sim_errors = op_cardgen.render_groups(
        groups, hands, game.catalog, flip_joker=flip_joker, claim_min=quality.get("claim_min_hand"),
        turn=op_cardgen.turn_options(game, parsed), substitute=game.substitute_value)
    errors.extend(sim_errors)
    hands_text = step_fmt.format_initial_hands(
        {i: list(parsed.hands.get(i) or []) for i in range(game.players)}, game.catalog, seats)
    sections = ("### 初始手牌\n\n```text\n%s\n```\n\n"
                "### Action步骤\n\n```text\n%s\n```\n" % (hands_text, steps_text))
    base = fan_cardgen.strip_sections(src)
    pos = fan_cardgen.injection_point(base, game.players)
    head, tail = base[:pos].rstrip("\n") + "\n\n", base[pos:].lstrip("\n")
    new_text = head + sections + ("\n" + tail if tail else "")
    new_text = step_fmt.normalize_config_section(new_text, (game.rules or {}).get("case_config"))
    changed = new_text.strip() != src.strip()
    if errors:
        return changed, errors
    if changed and not check_only:
        path.write_text(new_text)
    return changed, []


def _is_hu_line(line) -> bool:
    return str(line.fields.get("choose") or "").startswith("胡") or line.fields.get("action") == "胡"


def win_from_steps(parsed) -> tuple[str, str, str] | None:
    """Action步骤 → (赢家座位, 胡张名, 口径)：胡行带 take 取 take（自摸）；`choose=胡:X` 取 X；
    无目标的胡行取其前最近的他家 play / 补杠张（点炮 / 抢杠）；无胡行取末张 play（出牌即胡）。"""
    steps = list(parsed.steps)
    idx = next((i for i in range(len(steps) - 1, -1, -1) if _is_hu_line(steps[i])), None)
    if idx is None:
        last = next((x for x in reversed(steps) if x.fields.get("play")), None)
        return (last.seat, str(last.fields["play"]), "出牌即胡末张 play") if last else None
    line = steps[idx]
    if line.fields.get("take"):
        return line.seat, str(line.fields["take"]), "胡行 take"
    choose = str(line.fields.get("choose") or "")
    if ":" in choose and choose.split(":", 1)[1].strip():
        return line.seat, choose.split(":", 1)[1].strip(), "胡行 choose"
    for prev in reversed(steps[:idx]):
        if prev.seat == line.seat:
            continue
        if prev.fields.get("play"):
            return line.seat, str(prev.fields["play"]), "被胡的打出张"
        if str(prev.fields.get("kong") or "") == "补杠" and "×" in str(prev.fields.get("meld") or ""):
            return line.seat, str(prev.fields["meld"]).split("×")[0], "被抢的补杠张"
    return None


def _tiles(text: str, catalog) -> list[int]:
    return shared_ctx.expand_tiles(re.sub(r"[+＋|｜/]", " ", str(text or "")), catalog)


def _names(values, catalog) -> str:
    return " ".join(step_fmt.tile_name(v, catalog) for v in sorted(values)) or "—"


def card_problems(text: str, game) -> list[str]:
    """脚本卡 `### 终局`（胡张/组成/副露）与 Action步骤机械对拍（防抄卡未改）。"""
    from collections import Counter
    game = for_card(game, text)
    try:
        parsed = op_codec.parse_case_data(text, game.catalog, game.seats)
        fc = fan_codec.parse_case_data(text, game.catalog, config_defaults=(game.rules or {}).get("case_config"))
    except Exception:  # noqa: BLE001
        return []
    cid = fc.case_id or _sem(text).get("用例ID", "")
    got = win_from_steps(parsed)
    if got is None:
        return []
    seat, win_name, how = got
    cat = game.catalog
    out: list[str] = []
    try:
        win = cat.value(win_name)
    except KeyError:
        return []
    # 终局写了胡张才对拍；省略则信步骤
    if fc.win_text and int(fc.win_value) != win:
        out.append("%s 胡张 %s 与 Action步骤不一致：%s 为 %s（自摸取胡行 take / 出牌即胡取末张 play / "
                   "点炮·抢杠取被胡张）" % (cid, _names([fc.win_value], cat), how, win_name))
    errors: list[str] = []
    hands = {game.seats[i]: list(parsed.hands.get(i) or []) for i in range(game.players)}
    op_cardgen.render_groups(op_cardgen.build_groups(parsed, cat, errors), hands, cat,
                             flip_joker=game.wildcard_tile_value if game.wildcard_type == "flip" else None,
                             turn=op_cardgen.turn_options(game, parsed), substitute=game.substitute_value)
    concealed = Counter(hands.get(seat) or [])
    comp = str(fc.comp_text or "").strip()
    hand = Counter(int(v) for v in fc.hand_values)
    # 胡牌组成：左侧 = 暗手；出牌即胡组成 = 弃牌序，不做暗手对拍
    if hand and not how.startswith("出牌即胡"):
        if hand not in (concealed, concealed + Counter([win]), concealed - Counter([win])):
            out.append("%s 终局组成暗手 %s 与 Action步骤推演 %s 终局暗手 %s 不一致"
                       % (cid, _names(hand.elements(), cat), seat, _names(concealed.elements(), cat)))
    if comp:
        parts = re.split(r"[|｜]", comp, maxsplit=1)
        left, right = parts[0], (parts[1] if len(parts) > 1 else "")
        left_tiles = _tiles(left, cat)
        if how.startswith("出牌即胡"):
            plays = [cat.value(str(x.fields["play"])) for x in parsed.steps if x.seat == seat and x.fields.get("play")]
            if left_tiles and plays[-len(left_tiles):] != left_tiles:
                out.append("%s 组成 %s 与 %s 末 %d 张打出顺序不一致" % (cid, comp, seat, len(left_tiles)))
        elif left_tiles and hand and Counter(left_tiles) != hand:
            out.append("%s 组成暗手部分 %s 与 组成展开 %s 不一致"
                       % (cid, _names(left_tiles, cat), _names(hand.elements(), cat)))
        meld_tiles = _tiles(fc.melds_text if fc.melds_text != "无" else "", cat)
        if right.strip() and Counter(_tiles(right, cat)) != Counter(meld_tiles):
            out.append("%s 组成副露部分 %s 与 终局副露 %s 不一致" % (cid, right.strip(), fc.melds_text))
    return out


def settlement_of(fc, method: str) -> dict[str, Any]:
    """期望结算行 → expect.settlement（番型 ID 与番型分按列表位置成对）。"""
    row = (fc.expected or {}).get(method)
    if row is None:
        raise fan_codec.EncodeError("%s 期望结算缺胡法行：%s" % (fc.case_id, fan_codec.METHOD_CN.get(method, method)))
    fan_ids = [int(v) for v in row["vector"]]
    points = [int(v) for v in (row.get("fan_points") or [])]
    if points and len(points) != len(fan_ids):
        raise fan_codec.EncodeError("%s 番型分与番型ID列表长度不一致" % fc.case_id)
    if method != "self" and row.get("from") is None:
        raise fan_codec.EncodeError("%s %s须写放铳座位" % (fc.case_id, fan_codec.METHOD_CN.get(method, method)))
    hu = {
        "seat": int(row["winner"]),
        "code": METHOD_CODES[method],
        "from_seat": -1 if method == "self" else int(row["from"]),
        "base_multi": int(row["point"]),
        "point": int(row["point"]),
        "win_card": int(fc.win_value),
        "fan_ids": fan_ids,
        "fan_codes": [str((fc.fan_names or {}).get(v, v)) for v in fan_ids],
        "fan_points": points,
        "buffs": [],
        "result": [],
    }
    net = row.get("net") or {}
    return {
        "success": True,
        "content": str(row.get("content") or ""),
        "end_type": 1,
        "hu_results": [hu],
        "win_results": [{"seat": int(s), "score": int(v)} for s, v in sorted(net.items())],
        "details": [],
    }


def encode_case(text: str, game, *, case_id: str, desc: str, base: str,
                assertion_profile: str = "settlement_full") -> tuple[dict[str, Any], dict[str, Any]]:
    game = for_card(game, text)
    method = method_of(text)
    if method not in fan_codec.enabled_methods(game, [method]):
        raise fan_codec.EncodeError("%s 胡法 %s 未启用（能力 hu.discard 或模块 scope.hu_methods）" % (case_id, method))
    fc = fan_codec.parse_case_data(text, game.catalog, config_defaults=(game.rules or {}).get("case_config"))
    fc.fan_names = dict((game.rules or {}).get("fan_names") or {})
    parsed = op_codec.parse_case_data(text, game.catalog, game.seats)
    if sum(int(v) for v in ((fc.expected.get(method) or {}).get("net") or {}).values()) != 0:
        raise fan_codec.EncodeError("%s 逐座位净分和不为 0" % case_id)
    joker = op_codec._case_joker(parsed, game)
    actions, _ = op_codec._build_actions(parsed, game, "full")
    wall = op_codec._build_wall(parsed, game)
    declarations: list[dict[str, Any]] = []
    if game.wildcard_type == "flip" and joker is not None:
        declarations.append({"kind": game.declaration_kind(), "cards": [int(joker)]})
    draw_declarations, gang_draws = op_codec.gang_draw_encode(parsed, game)
    declarations.extend(draw_declarations)
    banker = op_codec._first_actor(parsed)
    initial_data: dict[str, Any] = {
        "banker_seat": banker,
        "wall": wall,
        "player_hands": [{"seat": s, "cards": list(parsed.hands[s])} for s in range(game.players)],
        "banker_streak": 0,
        "declarations": declarations,
    }
    if joker is not None:
        initial_data["joker"] = joker
    scenario = {
        "schema_version": "xflow-test-scenario",
        "feature": "fan",
        "scenario_kind": "fan",
        "scenario_scope": "full",
        "assertion_profile": assertion_profile,
        "id": case_id,
        "desc": desc,
        "label": [
            "variant:%s-%s" % (game.game_id, game.variant.replace("_", "")),
            "banker:%d" % banker,
            "players:%d" % game.players,
            "fan:%d" % fc.fan_id,
            "case:%s" % method,
            "dim:%s" % fc.fan_name,
        ],
        "players": [{"seat": s, "role": "zhuang" if s == banker else "xian", "numid": s, "score": 0}
                    for s in range(game.players)],
        "rule": json.dumps(op_codec.case_rule(parsed, game), ensure_ascii=False, sort_keys=True,
                           separators=(",", ":")),
        "fan_rule": "",
        "initial_data": initial_data,
        "actions": actions,
        "source": {
            "generator": "xc-test",
            "case_id": case_id,
            "base": base,
            "mode": fc.mode,
            "format_commit": game.format_commit,
            "format_sha256": dict(game.format_sha256 or {}),
        },
    }
    expect: dict[str, Any] = {
        "schema_version": "xflow-test-expect",
        "assertion_profile": assertion_profile,
        "actions": [],
        "settlement": settlement_of(fc, method),
    }
    if fc.fan_id:
        expect["target_fan_ids"] = [int(fc.fan_id)]
    if gang_draws:
        expect["gang_draws"] = gang_draws
    unsupported = op_codec.gang_draw_unsupported(parsed, game)
    if unsupported:
        expect["unsupported"] = unsupported
    return scenario, expect
