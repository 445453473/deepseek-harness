# -*- coding: utf-8 -*-
"""fan 插件钩子（框架层经 core.registry 调用，接口见 registry 文档）。"""
from __future__ import annotations

import re
from typing import Any

from core import markdown
from features.fan import cardgen, codec, scenario_settle

METHOD_FIELD = "胡法"


def split_scenario_settlement(text: str, case_id: str):
    return scenario_settle.split_scenario_settlement(text, case_id)


def merge_scenario_settlement(scenario: str, settlement: str) -> str:
    return scenario_settle.merge_scenario_settlement(scenario, settlement)


def empty_settlement(case_id: str) -> str:
    return scenario_settle.empty_settlement(case_id)


def rewrite_expected_points(text: str, mode: str | None) -> str:
    return scenario_settle.rewrite_expected_points(text, mode)


def scenario_bind_problems(text: str) -> list[str]:
    return scenario_settle.scenario_bind_problems(text)


def settlement_problems(text: str) -> list[str]:
    return scenario_settle.settlement_problems(text)


def bind_from_upstream(module: str, case: dict, settlement: str, scenario: str = "") -> str:
    return scenario_settle.bind_from_upstream(module, case, settlement, scenario)


def complete_fan_id(module: str, case: dict, scenario: str = "") -> str:
    return scenario_settle.complete_fan_id(module, case, scenario)


def promote_refuse_reason(body: str) -> str | None:
    return scenario_settle.promote_refuse_reason(body)


class HookError(RuntimeError):
    pass


def cardgen_main(argv: list[str]) -> int:
    return cardgen.main(argv)


def apply_card(path, ctx, check_only: bool, game=None) -> tuple[bool, list[str]]:
    """模块牌桌按卡模式可走脚本卡（scripted.applies）时渲染操作式状态行；否则 planner 渲染。"""
    from features.fan import scripted
    if scripted.applies(scripted.for_card(game, path.read_text())):
        return scripted.apply_card(path, game, check_only)
    return cardgen.apply_card(path, ctx, check_only), []


def draft_module_rules(text: str, game) -> tuple[str, list[str]]:
    """出稿机械改写（脚本卡）：按启用胡法只留匹配分段、起手暗杠补显式摸牌；返回 (文本, 待 Agent 处理提示)。"""
    from features.fan import scripted
    return scripted.draft_module_rules(text, game)


_HONORS = ("白板", "发", "中", "东", "南", "西", "北")
_SUITS = "万条筒"


def diverge_cross_stage(text: str, brief: dict[str, Any] | None = None, game=None) -> tuple[str, list[str]]:
    """派生番型稿不要留下和 based_on 逐字相同的 Action。

    认两类改什么：字牌收成 honor=some 时把一对数牌换成字牌；连杠次数变大时，
    在原明杠前补一副碰，再在第一次补牌上补杠，第二次补牌才胡。
    认不出的差别不改步骤。
    """
    brief = brief or {}
    changes = list(brief.get("changes") or [])
    notes: list[str] = []
    new = text
    if _wants_honor(changes) and not _opening_has_honor_pair(new):
        hon, swapped = _inject_honor_pair(new)
        if hon != new:
            new = hon
            notes.append("已按改什么把 %s 换成字牌对" % swapped)
    target = _kong_target(changes)
    if target and _kong_count(new) < target:
        raised = _raise_ming_kong(new, target)
        if raised != new:
            new = raised
            notes.append("已按连杠次数补到 %d 次杠后再胡" % target)
    label = _fan_label(str(brief.get("title") or ""))
    if notes and label:
        renamed = _set_fan_name(new, label)
        if renamed != new:
            new = renamed
            notes.append("番型名改为 %s" % label)
    return new, notes


def _wants_honor(changes: list[dict[str, Any]]) -> bool:
    for row in changes:
        blob = "%s %s" % (row.get("项") or "", row.get("本用例") or "")
        if "honor=some" in blob or "字牌" in blob or "字七对" in blob:
            return True
    return False


def _kong_target(changes: list[dict[str, Any]]) -> int:
    for row in changes:
        if "连杠" not in str(row.get("项") or ""):
            continue
        now = str(row.get("本用例") or "").strip()
        base = str(row.get("based_on") or "").strip()
        if now.isdigit() and (not base.isdigit() or int(now) > int(base)):
            return int(now)
    return 0


def _kong_count(text: str) -> int:
    return len(re.findall(r"kong=", _people(text) or text))


def _opening_has_honor_pair(text: str) -> bool:
    opening = _seat_line(text, "A")
    return any(opening.count(honor) >= 2 or ("%s×" % honor) in opening for honor in _HONORS)


def _fan_label(title: str) -> str:
    parts = title.split()
    label = parts[-1].split("-", 1)[0].strip() if len(parts) >= 2 else ""
    if label in ("", "正向", "负向", "边界") or re.fullmatch(r"[A-Z0-9-]+", label):
        return ""
    return label


def _set_fan_name(text: str, label: str) -> str:
    return re.sub(r"^(\|\s*番型名\s*\|)([^|\n]*)(\|)\s*$",
                  lambda m: "%s %s %s" % (m.group(1), label, m.group(3)),
                  text, count=1, flags=re.M)


def _people(text: str) -> str:
    match = re.search(r"^## \d+ 人\s*$", text, re.M)
    if not match:
        return ""
    rest = text[match.end():]
    nxt = re.search(r"^## ", rest, re.M)
    end = match.end() + nxt.start() if nxt else len(text)
    return text[match.start():end]


def _seat_line(text: str, seat: str) -> str:
    match = re.search(r"^%s：(.+)$" % seat, _people(text) or text, re.M)
    return match.group(1).strip() if match else ""


def _parse_tiles(expr: str) -> list[str]:
    out: list[str] = []
    for tok in expr.split():
        got = re.fullmatch(r"(.+?)×(\d+)", tok)
        out.extend([got.group(1)] * int(got.group(2)) if got else [tok])
    return out


def _format_tiles(tiles: list[str]) -> str:
    order: list[str] = []
    counts: dict[str, int] = {}
    for tile in tiles:
        if tile not in counts:
            order.append(tile)
            counts[tile] = 0
        counts[tile] += 1
    return " ".join(tile if counts[tile] == 1 else "%s×%d" % (tile, counts[tile]) for tile in order)


def _hu_tile(text: str) -> str:
    got = re.findall(r"hu=\[([^\]]+)\]", _people(text) or text)
    return got[-1].strip() if got else ""


def _inject_honor_pair(text: str) -> tuple[str, str]:
    """把 A 起手里一对非胡张的数牌换成尚未占用的字牌。只改 4 人段。"""
    people = _people(text)
    if not people:
        return text, ""
    opening = _parse_tiles(_seat_line(text, "A"))
    hu = _hu_tile(text)
    counts: dict[str, int] = {}
    for tile in opening:
        counts[tile] = counts.get(tile, 0) + 1
    victim = next((tile for tile, n in counts.items()
                   if n >= 2 and tile != hu and tile[-1:] in _SUITS), "")
    if not victim:
        return text, ""
    used = people
    honor = next((h for h in _HONORS if h not in used), "")
    if not honor:
        return text, ""
    swapped = _format_tiles([honor if tile == victim else tile for tile in opening])
    # 只换「对子」写法，避免把别家的单张同名牌改掉；起手整行以格式化结果为准。
    new_people = re.sub(r"^A：.+$", "A：" + swapped, people, count=1, flags=re.M)
    new_people = new_people.replace("%s×2" % victim, "%s×2" % honor)
    return text.replace(people, new_people, 1), victim


def _raise_ming_kong(text: str, target: int) -> str:
    """一次明杠后直接胡 → 先碰再明杠，补牌补杠，第二次补牌胡。只补到 2。"""
    if target != 2 or _kong_count(text) != 1 or "kong=明杠" not in text:
        return text
    people = _people(text)
    action = _fenced(people, "Action步骤")
    if not action:
        return text
    kong = re.search(r"meld=([^\s;×]+)×4", action)
    hu = _hu_tile(text)
    if not kong or not hu:
        return text
    kong_tile = kong.group(1)
    tiles = _parse_tiles(_seat_line(text, "A"))
    chow = _first_chow(tiles)
    if not chow or hu not in tiles or tiles.count(kong_tile) < 3:
        return text
    low, mid, high = chow
    if len({low, mid, high, hu, kong_tile}) < 5:
        return text
    updated = _rewrite_openings(text, people, hu, low, mid, high)
    new_action = _two_kong_action(action, kong_tile, hu, low, mid)
    updated = updated.replace(action, new_action, 1)
    ending = _ending(tiles, low, mid, high, hu, kong_tile)
    updated = _replace_fenced_section(updated, "终局", ending)
    return updated


def _first_chow(tiles: list[str]) -> tuple[str, str, str] | None:
    """拆一副顺子来给第二次杠腾胡张。有别的顺子时不拆 123：打出 1 时下家经常能胡。"""
    have = set(tiles)
    found: list[tuple[int, tuple[str, str, str]]] = []
    for suit in _SUITS:
        for n in range(1, 8):
            seq = tuple("%d%s" % (n + i, suit) for i in range(3))
            if all(tile in have for tile in seq):
                found.append((n, seq))
    usable = [item for item in found if item[0] > 1] or found
    if not usable:
        return None
    usable.sort(key=lambda item: item[0])
    return usable[0][1]


def _rewrite_openings(text: str, people: str, hu: str, low: str, mid: str, high: str) -> str:
    seats = {}
    for seat in "ABCD":
        line = _seat_line(text, seat)
        if line:
            seats[seat] = _parse_tiles(line)
    seats["A"] = [tile for tile in seats["A"] if tile != high]
    seats["A"].append(hu)
    _free_copy(seats, mid)
    new_people = people
    for seat, tiles in seats.items():
        new_people = re.sub(r"^%s：.+$" % seat, "%s：%s" % (seat, _format_tiles(tiles)),
                            new_people, count=1, flags=re.M)
    return text.replace(people, new_people, 1)


def _free_copy(seats: dict[str, list[str]], tile: str) -> None:
    """第二次补牌要再拿一张 mid；四家起手已经占满 4 张时，从非胡家让出一张。"""
    total = sum(held.count(tile) for held in seats.values())
    if total < 4:
        return
    for seat, held in seats.items():
        if seat == "A" or tile not in held:
            continue
        held.remove(tile)
        spare = next((h for h in ("7条", "2条", "白板")
                      if sum(v.count(h) for v in seats.values()) < 4), "")
        if spare:
            held.append(spare)
        return


def _two_kong_action(action: str, kong: str, hu: str, low: str, mid: str) -> str:
    lines = [ln for ln in action.splitlines() if ln.strip() and not ln.startswith(" ")]
    head = [ln for ln in lines if re.match(r"^1 \w+:", ln)]
    play = re.compile(r"(?<![A-Za-z_])play=%s(?:;|$)" % re.escape(kong))
    kong_at = next((i for i, ln in enumerate(lines) if play.search(ln)), -1)
    if kong_at < 0 or not head:
        return action
    tail = lines[kong_at:]
    # 去掉原来的补牌胡，改成补杠后再补一次才胡。
    tail = [ln for ln in tail if "hu=" not in ln and "replace=" not in ln]
    inserted = [
        "2 B: take=%s; play=%s" % (hu, hu),
        "    play_check=%s: A=[碰]" % hu,
        "3 A: power=[碰,过]; peng=[%s]; choose=碰:%s" % (hu, hu),
        "4 A: action=碰; meld=%s×3; result=ok; play=%s" % (hu, low),
        "5 B: take=南; play=南",
    ]
    rest = [ln for ln in lines[1:kong_at] if not ln.startswith("2 ")]
    steps = head + inserted + rest + tail + [
        "9 A: replace=[%s,2条]; take=%s; power=[出牌,杠]; gang=[%s]; choose=杠:%s" % (hu, hu, hu, hu),
        "    self_check=[出牌,杠:%s]" % hu,
        "10 A: action=杠; kong=补杠; meld=%s×4; result=ok" % hu,
        "11 A: replace=[2条,%s]; take=%s; power=[胡,出牌]; hu=[%s]; choose=胡:%s; result=ok" % (mid, mid, mid, mid),
    ]
    return _renumber(steps)


def _renumber(lines: list[str]) -> str:
    n = 0
    out: list[str] = []
    for ln in lines:
        got = re.match(r"^\d+ (\w+:.*)$", ln)
        if got:
            n += 1
            out.append("%d %s" % (n, got.group(1)))
        else:
            out.append(ln)
    return "\n".join(out)


def _ending(tiles: list[str], low: str, mid: str, high: str, hu: str, kong: str) -> str:
    final = [tile for tile in tiles if tile not in (low, high, hu) and tile != kong]
    final.append(mid)
    return "组成：胡牌 %s | %s×4 + %s×4\n副露：补杠 %s×4；明杠 %s×4\n胡张：%s" % (
        _format_tiles(final), hu, kong, hu, kong, mid)


def _fenced(text: str, heading: str) -> str:
    match = re.search(r"### %s\s*\n+```text\n(.*?)```" % re.escape(heading), text, re.S)
    return match.group(1).strip("\n") if match else ""


def _replace_fenced_section(text: str, heading: str, body: str) -> str:
    pattern = re.compile(r"(### %s\s*\n+)(.*?)(?=\n### |\n## |\Z)" % re.escape(heading), re.S)
    repl = "### %s\n\n%s\n" % (heading, body.strip())
    if pattern.search(text):
        return pattern.sub(lambda _m: repl, text, count=1)
    return text.rstrip() + "\n\n" + repl + "\n"


def parse_case(text: str, ctx) -> Any:
    return codec.parse_case_data(text, ctx.catalog, config_defaults=(ctx.rules or {}).get("case_config"))


def suite_method(suite_name: str) -> str:
    """套名称含胡法显示名 → 本套胡法（套名称来自阶梯清单 `## 0. 套`）；无则不限。"""
    return next((cn for cn in codec.METHOD_CN.values() if cn in str(suite_name or "")), "")


def structure_problems(text: str, sem: dict[str, str], suite_name: str) -> list[str]:
    """番型场景：胡法与本套一致。期望结算在 settlement.md，合并正文才校验行。"""
    problems: list[str] = []
    method = suite_method(suite_name)
    if sem.get(METHOD_FIELD) and method and sem.get(METHOD_FIELD) != method:
        problems.append("语义定义.%s=%s，本阶只写%s段" % (METHOD_FIELD, sem.get(METHOD_FIELD), method))
    settle = markdown.section_text(text, "期望结算")
    if not settle.strip():
        return problems
    rows = [r for t in markdown.parse_tables(settle) for r in t]
    if method and any(r.get(METHOD_FIELD) != method for r in rows):
        problems.append("期望结算只留%s行" % method)
    if not rows:
        problems.append("期望结算为空")
    return problems


def _desc_from_card(text: str, case_id: str) -> str:
    """encode desc：优先 ## 验什么首行，否则 case_id。"""
    from core import markdown
    body = markdown.section_text(text, "验什么").strip()
    if body:
        return body.splitlines()[0].strip() or case_id
    return case_id


def encode(text: str, sem: dict[str, str], case: dict[str, Any], rules: dict[str, Any],
           game, mode: str, base: str) -> tuple[dict[str, Any], dict[str, Any]]:
    from features.fan import scripted
    desc = _desc_from_card(text, case["case_id"])
    if scripted.applies(game):
        return scripted.encode_case(text, game, case_id=case["case_id"], desc=desc, base=base)
    fc = codec.parse_case_data(text, game.catalog, config_defaults=(game.rules or {}).get("case_config"))
    method = next((k for k, v in codec.METHOD_CN.items() if v == sem.get(METHOD_FIELD)), "self")
    if method not in fc.expected:
        raise HookError("期望结算缺%s行: %s" % (METHOD_FIELD, sem.get(METHOD_FIELD)))
    return codec.encode_case(fc, method, game, case_id=case["case_id"],
                             desc=desc, base=base, format_sha256=game.format_sha256)


def data_problems(text: str, sem: dict[str, str], kb_ctx, game_def: dict[str, Any], load_game) -> list[str]:
    """data `--check` 附加项：期望结算 point 口径（能力 settlement.point）；脚本卡另查牌数守恒、非预期认领窗、
    终局与步骤对拍、非预期胡窗 + 杠后选补牌。"""
    from features.fan import scripted
    from features.operation import codec as op_codec
    from features.operation import hooks as op_hooks
    out = point_problems(text, game_def)
    try:
        game = scripted.for_card(load_game(), text)
    except Exception:  # noqa: BLE001
        return out
    if not scripted.applies(game):
        return out
    start = op_hooks.start_problems(text, sem, game)
    if start:
        return out + start
    try:
        parsed = op_codec.parse_case_data(text, game.catalog, game.seats)
        wall = op_hooks.wall_conservation(parsed, game) + op_hooks.claim_problems(parsed, game)
    except Exception:  # noqa: BLE001
        wall = []
    return (out + wall + scripted.card_problems(text, game)
            + op_hooks.hu_reach_problems(text, sem, game, game_def, load_game)
            + op_hooks.gang_draw_problems(text, sem, game_def, load_game))


def point_problems(text: str, game_def: dict[str, Any]) -> list[str]:
    """期望结算每行 point 与番型分按 game def `settlement.point` 口径一致（番型分 `—` 跳过）。"""
    from core import registry
    from features.fan import settlement
    mode = registry.capability(game_def.get("capabilities"), "settlement.point")
    if not mode:
        return []
    out = []
    for table in markdown.parse_tables(markdown.section_text(text, "期望结算")):
        for row in table:
            raw = str(row.get("point") or "").strip()
            if raw in ("", "—"):
                continue
            try:
                pts = codec._points_parse(row.get("番型分"))
                point = int(raw)
            except ValueError:
                out.append("期望结算 %s 行 番型分/point 非整数" % (row.get(METHOD_FIELD) or "?"))
                continue
            out += ["期望结算 %s 行 %s" % (row.get(METHOD_FIELD) or "?", p)
                    for p in settlement.point_problems(point, pts, mode)]
    return out


def catalog() -> dict[str, Any]:
    """kb 公共目录：番型家族目录 + 组合校验 {docs, json, problems}。"""
    from features.fan import catalog as fan_catalog
    return fan_catalog.catalog()


def draft_enabled(module: str, base: str) -> bool:
    """test-config 草稿：基座有本插件规则包且 contract 番表可解析时默认启用。"""
    from adapters import feature_rules as feature_rules_adapter
    from core import paths
    try:
        feature_rules_adapter.load(base, "fan", module)
        return bool(parse_arch_entries(paths.module_dir(module) / "contract"))
    except (FileNotFoundError, ValueError, TypeError, AttributeError):
        return False


# ── contract（sources）────────────────────────────────────────────────────

ARCH_FILE = "hld_fan.md"
# 面板配置默认真源 hld_config.md；runtime/config_spec.yaml 仅可选 Agent 覆盖，不作硬依赖。
ARCH_REQUIRED = (ARCH_FILE, "hld_config.md")


def parse_arch_entries(arch_dir) -> list:
    """hld_fan.md 番型冻结表 → FanDef 列表（无枚举值的行跳过）。"""
    from adapters import arch as arch_adapter
    from core import artifacts
    from core.model import FanDef
    path = arch_dir / ARCH_FILE
    if not path.is_file():
        return []
    rows = markdown.first_table(artifacts.read_text(path), ["番型名称", "枚举值"])
    out = []
    for row in rows:
        enum = row.get("枚举值", "")
        if not enum or enum == "—":
            continue
        out.append(FanDef(
            id=enum,
            name=row.get("番型名称", ""),
            enum=row.get("枚举字段", ""),
            multiplier=row.get("倍率", ""),
            source_cards=arch_adapter._v5_cards((row.get("原卡 ID") or row.get("原子项 ID") or "").split(",")),
            multiplier_value=arch_adapter._multiplier_value(row.get("倍率", "")),
        ))
    return out


def arch_inputs(arch_dir) -> list:
    """本插件额外的 contract 输入（hld_config 为面板配置真源，§2.5 硬依赖）。"""
    return [arch_dir / "hld_config.md"]


def require_arch(module: str) -> None:
    """contract 硬依赖：缺失或番表为空即 fail-loud。"""
    from core import paths
    from core.module import InputError
    arch_dir = paths.module_dir(module) / "contract"
    missing = [name for name in ARCH_REQUIRED if not (arch_dir / name).is_file()]
    if missing:
        raise InputError("fan 已启用但 contract 依赖缺失（fail-loud，fan 不生成）: contract/%s" % ", ".join(missing))
    if not parse_arch_entries(arch_dir):
        raise InputError("fan 已启用但 hld_fan.md 未解析出番型行（需含 枚举值 且带 原子项 ID）")


def arch_doc_problems(arch_doc: dict[str, Any]) -> list[str]:
    if not (arch_doc.get("fans") or []):
        return ["fan 已启用但 1-sources/arch.yaml fans 为空（contract/hld_fan.md 缺失或为空）"]
    return []


NAME_FIELD = "番型名"


def kb_mismatch(case, names: set[str] | None) -> str:
    """知识库卡匹配：番型名须在 contract 番表（names=None 不校验）。"""
    if names is None:
        return ""
    name = str(case.extra.get(NAME_FIELD) or "").strip()
    return "" if name in names else "%s %r 不在 contract 番表" % (NAME_FIELD, name)


def kb_candidate_fields(case) -> dict[str, str]:
    return {"fan_name": str(case.extra.get(NAME_FIELD) or "")}


def assertions_module():
    from features.fan import assertions
    return assertions


# ── 门禁钩子（core.pipeline.gates 调用；_item 为门禁条目构造器） ──

NAME = "fan"


def req_row_items(r, _item):
    """番型行 家族/组合/关系/组合匹配/挂阶签名 的写法校验；取值由 Agent 按番型组合方案定。"""
    from core import fan_composition, registry
    from core.pipeline import ids, ladder_list
    if r["type"] != registry.feature_type()[NAME]:
        return []
    rid, out = r["req_id"], []
    v = fan_composition.vocab()
    if r["family"] and r["family"] not in v.family_ids:
        out.append(_item(rid, "family", "fail", "家族不在词表: %s" % r["family"]))
    probs: list[str] = []
    if r["composition"]:
        probs = fan_composition.form_problems(r["composition"], v)
        out += [_item(rid, "composition", "fail", p) for p in probs]
        judged = "" if probs else fan_composition.family_of(fan_composition.parse(r["composition"], v)[0], v)
        if judged and r["family"] and r["family"] != judged:
            out.append(_item(rid, "family", "fail", "家族须为判别最高优先家族 %s: %s" % (judged, r["family"])))
    elif r["status"] != "waived":
        out.append(_item(rid, "composition", "fail", "番型需求须写组合"))
    if r["relation"]:
        out += [_item(rid, "relation", "fail", p) for p in fan_composition.relation_problems(r["relation"], v)]
    if r["status"] != "waived" and r["match"] not in ids.KB_MATCH:
        out.append(_item(rid, "match", "fail", "组合匹配须为 exact|new: %s" % (r["match"] or "—")))
    if r["composition"] and not probs and r["status"] == "in" and r.get("stage_ids"):
        by_id = {s["id"]: s for s in ladder_list.build_ladder()["stages"]}
        covering: list[tuple[str, str]] = []
        hung_keys: set[str] = set()
        for sid, st in by_id.items():
            sig = st.get("signature") or {}
            comp = sig.get("composition") if isinstance(sig, dict) else ""
            if not comp or ids.stage_type(sid) != registry.feature_type()[NAME]:
                continue
            covering.append((sid, comp))
        for sid in r["stage_ids"]:
            st = by_id.get(sid) or {}
            sig = st.get("signature") or {}
            if isinstance(sig, dict) and sig.get("semantic_key"):
                hung_keys.add(str(sig["semantic_key"]))
            comp = sig.get("composition") if isinstance(sig, dict) else ""
            if not comp:
                continue
            for p in fan_composition.signature_fit_problems(
                    r["composition"], sid, comp, covering=covering, v=v):
                out.append(_item(rid, "stage_signature", "fail", p))
        if r.get("relation"):
            for p in fan_composition.stage_relation_key_problems(hung_keys, r["relation"]):
                out.append(_item(rid, "relation_stage", "fail", p))
    return out


def req_gate_items(ctx, _item):
    """3-req「组合匹配」须等于 fan-match 建议；不采纳须在「来源」写理由。"""
    from core.pipeline import fan_match, ids
    typ = fan_match.fan_type()
    rows = [r for r in ctx.reqs
            if r["type"] == typ and r["status"] == "in" and r.get("composition") and r.get("match")]
    if not rows:
        return []
    try:
        doc = fan_match.compute(ctx.module)
    except (FileNotFoundError, ValueError) as e:
        return [_item("3-req", "fan_match", "fail", "fan-match 无法计算: %s" % e)]
    out = []
    reason = fan_match.stale(ctx.module, doc)
    if reason:
        out.append(_item("3-req", "fan_match", "warn", reason))
    match = fan_match.by_req(doc)
    for r in rows:
        m = match.get(r["req_id"])
        if not m or m.get("suggestion") is None:
            continue
        if r["match"] == m["suggestion"]:
            continue
        if ids.is_empty(r.get("source")):
            out.append(_item(r["req_id"], "fan_match", "fail",
                             "组合匹配 %s ≠ fan-match 建议 %s（不采纳须在来源写理由）"
                             % (r["match"] or "—", m["suggestion"])))
    return out


def upstream_items(ctx, listed, _item):
    """3-req 上游清单须覆盖 hld_fan 全部番型（1-sources/arch.yaml fans）。"""
    from core import artifacts, paths
    from core.pipeline import ids
    out = []
    arch = artifacts.read_yaml_or(paths.sources(ctx.module, "arch.yaml"), None) or {}
    fans = {ids.UPSTREAM_FAN_PREFIX + str(f.get("id")): f.get("name", "") for f in arch.get("fans") or []}
    if not fans:
        out.append(_item("3-req", "upstream", "fail", "1-sources/arch.yaml 无番型（先跑 sources）"))
    for uid in sorted(set(fans) - set(listed)):
        out.append(_item(uid, "upstream_list", "fail", "上游清单缺 hld_fan 番型 %s（%s）" % (uid, fans[uid])))
    for uid in sorted(u for u in listed if u.startswith(ids.UPSTREAM_FAN_PREFIX) and u not in fans):
        out.append(_item(uid, "upstream_list", "fail", "hld_fan 无此番型: %s" % uid))
    return out


def case_items(ctx, _item):
    """番型用例「知识库匹配 / 组合差异」须等于 fan-match 建议；不采纳须在「依据」写理由。"""
    from core.pipeline import fan_match, ids
    typ = fan_match.fan_type()
    out = [_item(c["case_id"], "comp_diff", "fail", "组合差异只填番型行")
           for c in ctx.all_cases if c["type"] != typ and not ids.is_empty(c["comp_diff"])]
    fans = [c for c in ctx.all_cases if c["type"] == typ and c["case_status"] == "in"]
    if not fans:
        return out
    try:
        doc = fan_match.compute(ctx.module)
    except (FileNotFoundError, ValueError) as e:
        return out + [_item("4-case", "fan_match", "fail", "fan-match 无法计算: %s" % e)]
    reason = fan_match.stale(ctx.module, doc)
    if reason:
        out.append(_item("4-case", "fan_match", "warn", reason))
    match = fan_match.by_req(doc)
    for c in fans:
        m = match.get(c["req_id"])
        if not m:
            continue
        bad = []
        if c["kb_match"] != m["suggestion"]:
            bad.append("知识库匹配 %s ≠ fan-match 建议 %s" % (c["kb_match"] or "—", m["suggestion"]))
        have = "" if ids.is_empty(c["comp_diff"]) else c["comp_diff"]
        want = "" if ids.is_empty(m["diff_text"]) else m["diff_text"]
        if have != want:
            bad.append("组合差异须为 fan-match 差异 `%s`" % (want or "—"))
        if bad and not c["basis"]:
            out.append(_item(c["case_id"], "fan_match", "fail", "；".join(bad) + "（不采纳须在依据写理由）"))
    return out
