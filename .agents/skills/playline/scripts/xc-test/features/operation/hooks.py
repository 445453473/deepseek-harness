# -*- coding: utf-8 -*-
"""operation 插件钩子（框架层经 core.registry 调用，接口见 registry 文档）。"""
from __future__ import annotations

import re
from typing import Any, Callable

from core import registry
from features.operation import cardgen, codec, reach
from features.shared import game_ctx

REJECT_PROFILES = ("no_window", "reject")
_POWER_OVER_RE = re.compile(r"power=\[([^\]]*)\]")


_CHOOSE_GUO_RE = re.compile(r"choose=过(?=;|\s|$)")
_NO_WINDOW_MARK = re.compile(
    r"(?i)assertion_profile\s*\|\s*no_window\b|\b断言\s*=\s*no_window\b|无胡窗"
)
_HU_TOKENS = frozenset({"胡", "自摸"})


def _self_turn_line(line: str) -> bool:
    """自己摸打的那一行才受「自己回合不能过」约束。别人打出后的认领窗可以过。"""
    if "take=" in line:
        return True
    m = _POWER_OVER_RE.search(line)
    if not m:
        return False
    return "出牌" in {p.strip() for p in m.group(1).split(",")}


def _strip_self_turn_pass(text: str) -> tuple[str, bool]:
    def _strip_guo(m: re.Match[str]) -> str:
        parts = [p.strip() for p in m.group(1).split(",") if p.strip() and p.strip() != "过"]
        return "power=[%s]" % ",".join(parts)

    def _fix_choose_guo(line: str) -> str:
        if "choose=过" not in line:
            return line
        m = _POWER_OVER_RE.search(line)
        powers = [p.strip() for p in m.group(1).split(",") if p.strip()] if m else []
        pick = next((p for p in powers if p != "过"), None)
        if pick:
            return _CHOOSE_GUO_RE.sub("choose=%s" % pick, line)
        return _CHOOSE_GUO_RE.sub("", line).replace(";;", ";").replace("; ;", ";")

    changed = False
    out = []
    for line in text.splitlines(keepends=True):
        if not _self_turn_line(line):
            out.append(line)
            continue
        new = _fix_choose_guo(_POWER_OVER_RE.sub(_strip_guo, line))
        changed = changed or new != line
        out.append(new)
    return "".join(out), changed


_WALL_REMAIN_RE = re.compile(r"牌墙[：:]\s*余\s*(\d+)")
_KONG_ACT_RE = re.compile(r"choose=杠|action=杠|kong=")
_STEP_RE = re.compile(r"^(\d+)\s+(\S+)\s*[:：]\s*(.*)$")
_CHOSEN_CHI_RE = re.compile(r"(?:choose=吃:|meld=)([^\s;]+)")
_PLAY_RE = re.compile(r"play=([^\s;]+)")
_TILE_RE = re.compile(r"[1-9][万筒条]|[东南西北中发白](?:板)?")


def _drop_draw_expect(text: str) -> str:
    """余牌被抬高后，期望里的流局/荒庄不再成立。"""
    parts = re.split(r"(?m)^(## .+)$", text)
    out = [parts[0]]
    i = 1
    while i < len(parts):
        header, body = parts[i], parts[i + 1] if i + 1 < len(parts) else ""
        if header.strip() == "## 期望":
            body = "".join(ln for ln in body.splitlines(keepends=True)
                           if "流局" not in ln and "荒庄" not in ln)
        out.extend((header, body))
        i += 2
    return "".join(out)


def _section_body(text: str, name: str) -> re.Match[str] | None:
    return re.search(r"(?ms)^## %s[^\n]*\n(.*?)(?=^## |\Z)" % re.escape(name), text)


def _encoded_wall(text: str) -> tuple[int, int, int] | None:
    """编码实际采用的「牌墙：余 N」：先验什么，再期望。都没有时才用文里第一次出现。"""
    for name in ("验什么", "期望"):
        sec = _section_body(text, name)
        if not sec:
            continue
        found = _WALL_REMAIN_RE.search(sec.group(1))
        if found:
            base = sec.start(1)
            return base + found.start(), base + found.end(), int(found.group(1))
    found = _WALL_REMAIN_RE.search(text)
    if not found:
        return None
    return found.start(), found.end(), int(found.group(1))


def lift_short_kong_wall(text: str, game) -> tuple[str, list[str]]:
    """余牌不超过杠门槛时，出稿把编码采用的牌墙抬到「摸一张后仍可杠」。负向用例不写杠，不动。"""
    key = str(game.cap("kong.min_remain") or "")
    rule = getattr(game, "rule", None) or {}
    if not key or key not in rule or not _KONG_ACT_RE.search(text):
        return text, []
    span = _encoded_wall(text)
    if not span:
        return text, []
    start, end, remain = span
    floor = int(rule[key])
    need = floor + 2
    if remain >= need:
        return text, []
    text = text[:start] + ("牌墙：余 %d" % need) + text[end:]
    text = _drop_draw_expect(text)
    return text, ["余牌 %d 不超过杠门槛 %d，出稿改为余 %d（摸一张后仍可杠）" % (remain, floor, need)]


def _tiles_of(spec: str) -> set[str]:
    return set(_TILE_RE.findall(spec))


def _alt_tile(lines: list[str], banned: set[str]) -> str:
    suits = {t[-1] for t in banned}
    found: list[str] = []
    for raw in lines:
        found.extend(t for t in _TILE_RE.findall(raw) if t not in banned)
    for tile in found:
        if tile[-1] not in suits:
            return tile
    return found[0] if found else ""


def fix_chow_discard(text: str) -> tuple[str, list[str]]:
    """吃进去之后不能打出吃进的那张（再摸一张也不行）。认领窗选过的不算吃进。"""
    forbidden: dict[str, set[str]] = {}
    notes: list[str] = []
    lines = text.splitlines(keepends=True)
    out = []
    for raw in lines:
        body = raw.strip()
        m = _STEP_RE.match(body)
        if not m:
            out.append(raw)
            continue
        seat, rest = m.group(2), m.group(3)
        play = _PLAY_RE.search(rest)
        banned = forbidden.get(seat) or set()
        if play and play.group(1) in banned:
            alt = _alt_tile(lines, banned)
            if alt:
                rest = rest.replace("play=%s" % play.group(1), "play=%s" % alt, 1)
                nl = "\n" if raw.endswith("\n") else ""
                raw = body[:len(body) - len(m.group(3))] + rest + nl
                notes.append("吃进的牌不能马上打出，已改打其他牌")
                forbidden.pop(seat, None)
        elif play and seat in forbidden:
            forbidden.pop(seat, None)
        if re.search(r"choose=吃|action=吃", rest) and "choose=过" not in rest:
            for spec in _CHOSEN_CHI_RE.findall(rest):
                forbidden.setdefault(seat, set()).update(_tiles_of(spec))
        out.append(raw)
    return "".join(out), notes


def rule_delta_problems(text: str, game) -> list[str]:
    """出稿会改的规则差别若还留在正文里，数据闸先报，不等夹具或实跑。"""
    if game is None:
        return []
    problems: list[str] = []
    if game.cap("self_turn.cancel") is False:
        for raw in text.splitlines():
            if not _self_turn_line(raw):
                continue
            powers = _POWER_OVER_RE.search(raw)
            names = [p.strip() for p in powers.group(1).split(",")] if powers else []
            if "过" in names or "choose=过" in raw:
                problems.append("rule-delta: 自己回合不给过，摸打行仍写了过")
                break
    key = str(game.cap("kong.min_remain") or "")
    rule = getattr(game, "rule", None) or {}
    if key and key in rule and _KONG_ACT_RE.search(text):
        span = _encoded_wall(text)
        if span:
            floor = int(rule[key])
            need = floor + 2
            if span[2] < need:
                problems.append("rule-delta: 余牌 %d 不超过杠门槛 %d，验什么或期望里的牌墙须至少余 %d" % (span[2], floor, need))
    return problems


def chow_discard_problems(text: str) -> list[str]:
    """吃进的牌又被打出：数据闸直接说明，不等引擎拒牌。"""
    forbidden: dict[str, set[str]] = {}
    problems = []
    for raw in text.splitlines():
        m = _STEP_RE.match(raw.strip())
        if not m:
            continue
        seat, rest = m.group(2), m.group(3)
        play = _PLAY_RE.search(rest)
        if play and play.group(1) in (forbidden.get(seat) or ()):
            problems.append("rule-delta: 吃进的牌不能马上打出：%s 打了 %s" % (seat, play.group(1)))
        elif play and seat in forbidden:
            forbidden.pop(seat, None)
        if re.search(r"choose=吃|action=吃", rest) and "choose=过" not in rest:
            for spec in _CHOSEN_CHI_RE.findall(rest):
                forbidden.setdefault(seat, set()).update(_tiles_of(spec))
    return problems


def draft_module_rules(text: str, game) -> tuple[str, list[str]]:
    """能力驱动出稿改写（非盲 accept delta）：

    - self_turn.cancel=false：只去掉自己摸打行里的「过」。别人打出后的认领窗仍可过。
    - scenario 标明 no_window / 无胡窗：去掉 power 里的胡/自摸
    - kong.min_remain：要杠但余牌不超过门槛时，把牌墙抬到摸一张后仍可杠
    - 吃进的牌不能在再次摸牌前打出
    """
    notes: list[str] = []
    if game is None:
        return text, notes
    if game.cap("self_turn.cancel") is False:
        text, changed = _strip_self_turn_pass(text)
        if changed:
            notes.append("自己回合不给过（self_turn.cancel=false），已从摸打行去掉")

    if _NO_WINDOW_MARK.search(text):
        def _strip_hu(m: re.Match[str]) -> str:
            parts = [p.strip() for p in m.group(1).split(",")
                     if p.strip() and p.strip() not in _HU_TOKENS]
            return "power=[%s]" % ",".join(parts)

        new_text, n = _POWER_OVER_RE.subn(_strip_hu, text)
        if n and new_text != text:
            text = new_text
            notes.append("无权限窗（无胡窗）：已去掉 power 中的胡/自摸")
    lifted, lift_notes = lift_short_kong_wall(text, game)
    text, notes = lifted, notes + lift_notes
    fixed, chow_notes = fix_chow_discard(text)
    text, notes = fixed, notes + chow_notes
    new_text = fill_gang_draw_replace(text, game)
    if new_text != text:
        text = new_text
        notes.append("kong.draw.choose=true：杠后补牌步已补写 replace=[候选]")
    return text, notes


_STEP_HEAD_RE = re.compile(r"^(\s*)(\d+)\s+([^\s:：]+)\s*([:：])\s*(.*)$")


def fill_gang_draw_replace(text: str, game) -> str:
    """选补牌游戏：未写 `replace` 的杠后补牌步补写候选（补牌张 + 用量最少的陪翻张）。"""
    from features.shared.steps import tile_name
    if game is None or not codec.gang_draw_spec(game):
        return text
    try:
        parsed = codec.parse_case_data(text, game.catalog, game.seats)
    except Exception:  # noqa: BLE001
        return text
    offers = codec.gang_draw_offers(parsed, game)
    if not offers:
        return text
    out = []
    for raw in text.splitlines(keepends=True):
        m = _STEP_HEAD_RE.match(raw.rstrip("\r\n"))
        key = (int(m.group(2)), m.group(3)) if m else None
        if key in offers and "take=" in raw and "replace=" not in raw:
            names = ",".join(tile_name(v, game.catalog) for v in offers[key])
            raw = raw.replace("take=", "replace=[%s]; take=" % names, 1)
        out.append(raw)
    return "".join(out)


def cardgen_main(argv: list[str]) -> int:
    return cardgen.main(argv)


def apply_card(path, ctx, check_only: bool, game=None) -> tuple[bool, list[str]]:
    return cardgen.apply_card(path, ctx, check_only, game=game)


def parse_case(text: str, ctx) -> Any:
    return codec.parse_case_data(text, ctx.catalog, ctx.seats)


def encode(text: str, sem: dict[str, str], case: dict[str, Any], rules: dict[str, Any],
           game, mode: str, base: str) -> tuple[dict[str, Any], dict[str, Any]]:
    from core import markdown
    parsed = codec.parse_case_data(text, game.catalog, game.seats)
    actions = rules.get("actions") or {}
    op = next((k for k, v in actions.items() if (v or {}).get("label") == sem.get("动作")), "")
    kind = "错误用例" if case.get("assertion_profile") in REJECT_PROFILES else "正确用例"
    verify = markdown.section_text(text, "验什么").strip()
    desc = (verify.splitlines()[0].strip() if verify else "") or case["case_id"]
    return codec.encode_case(case["case_id"], desc, op, mode, kind,
                             parsed, game, base=base, format_sha256=game.format_sha256,
                             assertion_profile=case.get("assertion_profile") or "window")


def data_problems(text: str, sem: dict[str, str], kb_ctx, game_def: dict[str, Any],
                  load_game: Callable[[], Any]) -> list[str]:
    """data `--check` 附加项：起始行为座 + 非预期胡窗 + 杠后选补牌 + 牌数守恒 / 非预期认领窗（后两项需模块 game def）。"""
    start = start_problems(text, sem, kb_ctx)
    if start:
        return start
    try:
        game = game_ctx.for_mode(load_game(), registry.mode_token(sem.get("模式", "")))
    except Exception:  # noqa: BLE001
        game = None
    return (hu_reach_problems(text, sem, kb_ctx, game_def, load_game)
            + gang_draw_problems(text, sem, game_def, load_game)
            + module_problems(text, sem, game_def, load_game)
            + chow_discard_problems(text)
            + rule_delta_problems(text, game))


def start_problems(text: str, sem: dict[str, str], kb_ctx) -> list[str]:
    """编码前置（data 校验即报，不等到 fixtures / 实跑）：起始行为座可识别；杠后补牌不被退出抢先。"""
    try:
        parsed = codec.parse_case_data(text, kb_ctx.catalog, kb_ctx.seats)
    except Exception:  # noqa: BLE001
        return []
    cid = sem.get("用例ID") or ""
    prob = codec.first_actor_problem(parsed)
    if prob:
        return ["%s %s" % (cid, prob)]
    return ["%s %s" % (cid, p) for p in codec.kong_exit_problems(parsed)]


def module_problems(text: str, sem: dict[str, str], game_def: dict[str, Any], load_game) -> list[str]:
    """按模块牌桌编码预检：每面张数守恒（手牌 + 摸牌 + 补牌候选）、他家吃 / 碰 / 杠认领窗须声明。"""
    if not game_def:
        return []
    try:
        game = game_ctx.for_mode(load_game(), registry.mode_token(sem.get("模式", "")))
        parsed = codec.parse_case_data(text, game.catalog, game.seats)
    except Exception:  # noqa: BLE001
        return []
    return wall_conservation(parsed, game) + claim_problems(parsed, game)


def claim_problems(parsed, game) -> list[str]:
    """他家吃 / 碰 / 杠认领窗须声明：规则关吃、余牌不足禁杠时不报。操作卡与脚本番型卡共用。"""
    switch = str((game.cap("action.switches") or {}).get("chi") or "")
    try:
        rule = codec.case_rule(parsed, game)
        joker = codec._case_joker(parsed, game)
    except codec.EncodeError:
        rule, joker = dict(game.rule or {}), None
    chi = bool(int(rule.get(switch, 1) or 0)) if switch else True
    kong = not (game.cap("kong.min_remain") and codec._wall_remaining(parsed))
    return reach.unexpected_claims(parsed, game.catalog, chi=chi, kong=kong, joker=joker)


def wall_conservation(parsed, game) -> list[str]:
    """每面张数守恒（初始手牌 + 摸牌 + 补牌候选 ≤ 每面张数）：操作卡与脚本番型卡共用。"""
    return ["牌数守恒：%s" % p for p in codec.wall_problems(parsed, game)]


def gang_draw_problems(text: str, sem: dict[str, str], game_def: dict[str, Any], load_game) -> list[str]:
    """能力 `kong.draw`：replace 用法 / 候选布局 / 选补牌游戏须写全 replace。"""
    choose = bool((registry.capability(game_def.get("capabilities"), "kong.draw") or {}).get("choose"))
    if "replace=" not in text and not (choose and "action=杠" in text):
        return []
    try:
        game = load_game()
    except Exception as exc:  # noqa: BLE001
        return ["杠后补牌检查无法加载模块 game def: %s" % exc]
    game = game_ctx.for_mode(game, registry.mode_token(sem.get("模式", "")))
    return codec.gang_draw_problems(codec.parse_case_data(text, game.catalog, game.seats), game)


HU_REACH_KEYS = ("hu.forms", "hu.form_rules", "hu.discard")


def hu_reach_problems(text: str, sem: dict[str, str], kb_ctx, game_def: dict[str, Any],
                      load_game: Callable[[], Any] | None = None) -> list[str]:
    """非预期胡窗（各家对每张打出牌 / 自摸的胡型可达性）：胡型取模块能力 `hu.*`（`hu.form_rules` 按模块规则值
    开关），未声明回落规则包 `hu`。"""
    try:
        parsed = codec.parse_case_data(text, kb_ctx.catalog, kb_ctx.seats)
    except Exception as exc:  # noqa: BLE001
        return ["胡窗检查无法解析 scenario.md: %s" % str(exc)[:120]]
    caps = game_def.get("capabilities")
    declared = registry.flatten_capabilities(caps)
    hu = {k.split(".", 1)[1]: v for k, v in declared.items() if k in HU_REACH_KEYS}
    rule = None
    if hu.get("form_rules") and load_game is not None:
        try:
            game = game_ctx.for_mode(load_game(), registry.mode_token(sem.get("模式", "")))
            rule = codec.case_rule(codec.parse_case_data(text, game.catalog, game.seats), game)
        except Exception:  # noqa: BLE001
            rule = None
    opts = reach.hu_options(hu or (kb_ctx.rules or {}).get("hu") or {}, rule)
    suits = list(((game_def.get("tiles") or {}).get("pool") or {}).get("suits") or [])
    pool = kb_ctx.catalog.pool_values(suits) if suits else sorted({t.value for t in kb_ctx.catalog.tiles})
    joker = None
    if registry.mode_token(sem.get("模式", "")) != "none":
        name = str(sem.get("财神") or registry.capability(caps, "wildcard.tile") or "").strip()
        joker = kb_ctx.catalog.value(name) if name and kb_ctx.catalog.has(name) else None
    return reach.unexpected_hu(parsed, kb_ctx.catalog, joker=joker, pool=pool, **opts)


INERT_FIELDS = ("窗口断言",)


def inert_fields(text: str) -> list[str]:
    """`## <N> 人` 表里不参与编码 / 断言的说明性字段（有值即返回字段名）：窗口断言只取 Action步骤 的
    `power` 与显式空列表（expect power / 候选组 / absent），该表的 bit 摘要不进 expect。"""
    from core import markdown
    out = []
    for m in codec.PLAYERS_HEADING.finditer(text):
        body = markdown.section_text(text, m.group(0)[3:].strip())
        for table in markdown.parse_tables(body):
            for row in table:
                key, value = str(row.get("项") or "").strip(), str(row.get("值") or "").strip()
                if key in INERT_FIELDS and value not in ("", "—") and key not in out:
                    out.append(key)
    return out


def failure_hint(log_text: str | None, capabilities: dict[str, Any] | None) -> str:
    """回放未收尾：按能力 `power.log` 解码日志末轮各座位挂起权限（同座位再次下发即新一轮）。"""
    import re
    spec = registry.capability(capabilities, "power.log") or {}
    if not log_text or not spec.get("pattern"):
        return ""
    bits = {int(k): str(v) for k, v in (spec.get("bits") or {}).items()}
    block: dict[int, int] = {}
    for m in re.finditer(str(spec["pattern"]), log_text):
        seat, power = int(m.group("seat")), int(m.group("power"))
        if seat in block:
            block = {}
        block[seat] = power
    parts = []
    for seat, power in sorted(block.items()):
        names = [name for bit, name in sorted(bits.items()) if power & bit]
        rest = power & ~sum(bits)
        names += ["0x%x" % rest] if rest else []
        label = codec.PARSE_SEATS[seat] if seat < len(codec.PARSE_SEATS) else str(seat)
        parts.append("%s=[%s](%d)" % (label, ",".join(names), power))
    return "末轮权限 " + " ".join(parts) if parts else ""


_FIELD_ORDER = ("take", "play", "power", "chi", "peng", "gang", "hu", "choose",
                "action", "kong", "meld", "result")
_TILE_TOKEN = r"[1-9][万条筒]|[东南西北中发白]"


def _fence(text: str, heading: str) -> str:
    idx = text.find(heading)
    if idx < 0:
        return ""
    start = text.find("```", idx)
    if start < 0:
        return ""
    start = text.find("\n", start)
    end = text.find("```", start + 1) if start >= 0 else -1
    if start < 0 or end < 0:
        return ""
    return text[start + 1:end]


def _replace_fence(text: str, heading: str, body: str) -> str:
    idx = text.find(heading)
    if idx < 0:
        return text
    start = text.find("```", idx)
    if start < 0:
        return text
    start = text.find("\n", start)
    end = text.find("```", start + 1) if start >= 0 else -1
    if start < 0 or end < 0:
        return text
    return text[:start + 1] + body.rstrip("\n") + "\n" + text[end:]


def _hand_counts(text: str) -> dict[str, dict[str, int]]:
    out: dict[str, dict[str, int]] = {}
    token = re.compile(r"(%s)(?:×(\d+))?" % _TILE_TOKEN)
    for raw in _fence(text, "### 初始手牌").splitlines():
        m = re.match(r"^([A-D])[：:]\s*(.*)$", raw.strip())
        if not m:
            continue
        counts: dict[str, int] = {}
        for name, num in token.findall(m.group(2)):
            counts[name] = counts.get(name, 0) + int(num or 1)
        out[m.group(1)] = counts
    return out


def _action_steps(text: str) -> list[tuple[str, str]]:
    steps: list[tuple[str, str]] = []
    for raw in _fence(text, "### Action步骤").splitlines():
        m = re.match(r"^(\d+)\s+([A-D])\s*[:：]\s*(.*)$", raw.strip())
        if m:
            steps.append((m.group(2), m.group(3).strip()))
    return steps


def _fields(header: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for part in header.split(";"):
        part = part.strip()
        if "=" not in part:
            continue
        key, value = part.split("=", 1)
        out[key.strip()] = value.strip()
    return out


def _join(fields: dict[str, str]) -> str:
    keys = [key for key in _FIELD_ORDER if key in fields]
    keys += [key for key in fields if key not in keys]
    return "; ".join("%s=%s" % (key, fields[key]) for key in keys)


def _list_body(value: str) -> list[str]:
    raw = str(value or "").strip()
    if raw.startswith("[") and raw.endswith("]"):
        raw = raw[1:-1]
    return [item.strip() for item in raw.split(",") if item.strip()]


def _claim_tiles(fields: dict[str, str]) -> list[str]:
    if "action" in fields:
        return []
    for key in ("peng", "chi"):
        tiles = _list_body(fields.get(key) or "")
        if tiles:
            return tiles
    return []


def _is_claim_header(header: str) -> bool:
    return "power=" in header and "action=" not in header and "take=" not in header


def _render_steps(steps: list[tuple[str, str]]) -> str:
    """连续的认领窗共用一步，这样下家和其他能碰的座位出现在同一步。"""
    lines = []
    number = 0
    previous = False
    for seat, header in steps:
        window = _is_claim_header(header)
        if not (window and previous):
            number += 1
        previous = window
        lines.append("%d %s: %s" % (number, seat, header))
    return "\n".join(lines)


def _write_steps(text: str, steps: list[tuple[str, str]]) -> str:
    return _replace_fence(text, "### Action步骤", _render_steps(steps))


def _supply(hands: dict[str, dict[str, int]]) -> dict[str, int]:
    total: dict[str, int] = {}
    for hand in hands.values():
        for name, count in hand.items():
            total[name] = total.get(name, 0) + count
    return {name: 4 - count for name, count in total.items()}


def _fresh(counts: dict[str, dict[str, int]], supply: dict[str, int], seat: str,
           avoid: set[str]) -> str:
    names = sorted({name for hand in counts.values() for name in hand})
    for name in names:
        if name in avoid or counts.get(seat, {}).get(name, 0) != 0:
            continue
        if supply.get(name, 0) <= 0:
            continue
        return name
    return ""


def _take(counts: dict[str, dict[str, int]], supply: dict[str, int], seat: str, tile: str) -> None:
    counts.setdefault(seat, {})[tile] = counts.get(seat, {}).get(tile, 0) + 1
    supply[tile] = supply.get(tile, 4) - 1


def _drop(counts: dict[str, dict[str, int]], seat: str, tile: str, n: int = 1) -> None:
    hand = counts.setdefault(seat, {})
    hand[tile] = hand.get(tile, 0) - n


def _holder(counts: dict[str, dict[str, int]], tile: str, skip: str) -> str:
    for seat in sorted(counts):
        if seat != skip and counts.get(seat, {}).get(tile, 0) >= 1:
            return seat
    return ""


def _suit(tile: str) -> str:
    return tile[-1:] if tile else ""


def _next_seat(counts: dict[str, dict[str, int]], seat: str) -> str:
    order = sorted(counts)
    if seat not in order:
        return ""
    return order[(order.index(seat) + 1) % len(order)]


def _can_chi(hand: dict[str, int], tile: str) -> bool:
    matched = re.fullmatch(r"([1-9])([万条筒])", tile or "")
    if not matched:
        return False
    num, suit = int(matched.group(1)), matched.group(2)

    def has(rank: int) -> bool:
        return 1 <= rank <= 9 and hand.get("%d%s" % (rank, suit), 0) > 0

    return ((num >= 3 and has(num - 2) and has(num - 1))
            or (1 < num < 9 and has(num - 1) and has(num + 1))
            or (num <= 7 and has(num + 1) and has(num + 2)))


def _others_can_claim(counts: dict[str, dict[str, int]], seat: str, tile: str) -> bool:
    """别人拿得走这张（有对子可碰，或下一家搭得上吃）时，这张不能当收尾打牌。"""
    for other, hand in counts.items():
        if other != seat and hand.get(tile, 0) >= 2:
            return True
    nxt = _next_seat(counts, seat)
    return bool(nxt) and _can_chi(counts.get(nxt) or {}, tile)


def _spare(counts: dict[str, dict[str, int]], seat: str, keep: set[str],
           banned: str = "") -> str:
    """优先打别人吃碰不走的张，并先拆掉和后续保留张不同花色的对子。"""
    hand = counts.get(seat) or {}
    skip = set(keep)
    if banned:
        skip.add(banned)
    names = sorted(name for name, count in hand.items() if count >= 1 and name not in skip)
    safe = [name for name in names if not _others_can_claim(counts, seat, name)]
    pool = safe or names
    keep_suits = {_suit(name) for name in keep}
    isolated = [name for name in pool if hand.get(name, 0) >= 2 and _suit(name) not in keep_suits]
    if isolated:
        return isolated[0]
    pairs = [name for name in pool if hand.get(name, 0) >= 2]
    if pairs:
        return pairs[0]
    return pool[0] if pool else ""


def _bare(seat: str) -> list[tuple[str, str]]:
    return [
        (seat, "power=[过]; peng=[]; chi=[]; choose=过"),
        (seat, "action=退出"),
    ]


def _pass_window(seat: str, ops: list[str]) -> tuple[str, str]:
    fields = {"power": "[%s]" % ",".join(ops + ["过"]), "choose": "过"}
    if "碰" in ops:
        fields["peng"] = "[]"
    if "吃" in ops:
        fields["chi"] = "[]"
    return seat, _join(fields)


def _prev_seat(counts: dict[str, dict[str, int]], seat: str) -> str:
    order = sorted(counts)
    if seat not in order:
        return ""
    return order[(order.index(seat) - 1) % len(order)]


def _until(order: list[str], start: str, stop: str) -> list[str]:
    out: list[str] = []
    index = order.index(start)
    guard = 0
    while order[index] != stop and guard < len(order):
        out.append(order[index])
        index = (index + 1) % len(order)
        guard += 1
    return out


def _draw_play(counts: dict[str, dict[str, int]], supply: dict[str, int],
               seat: str, play: str, avoid: set[str]) -> str:
    """摸一张再打出 play。手里没有 play 时，摸到的就是打出的这张。"""
    if not play:
        return ""
    if counts.get(seat, {}).get(play, 0) < 1:
        if play in avoid or supply.get(play, 0) < 1:
            return ""
        _take(counts, supply, seat, play)
        _drop(counts, seat, play)
        return "take=%s; play=%s" % (play, play)
    fresh = _fresh(counts, supply, seat, set(avoid) | {play})
    if not fresh:
        return ""
    _take(counts, supply, seat, fresh)
    _drop(counts, seat, play)
    return "take=%s; play=%s" % (fresh, play)


def _pass_rows(counts: dict[str, dict[str, int]], discarder: str, tile: str,
               claimant: str, blocked: bool) -> list[tuple[str, str]]:
    """打出后的认领窗。blocked 时原座位的碰被漏碰挡住，窗口里不再写碰。"""
    order = sorted(counts)
    start = order.index(discarder)
    found = []
    for offset in range(1, len(order)):
        other = order[(start + offset) % len(order)]
        peng = counts.get(other, {}).get(tile, 0) >= 2
        chi = other == _next_seat(counts, discarder) and _can_chi(counts.get(other) or {}, tile)
        if blocked and other == claimant:
            peng = False
        if peng or chi or (blocked and other == claimant):
            found.append((0 if peng else 1, other, peng, chi))
    rows: list[tuple[str, str]] = []
    for _rank, other, peng, chi in sorted(found):
        if other == claimant and not blocked and peng:
            ops = ["碰"] + (["吃"] if chi else [])
            fields = {"power": "[%s]" % ",".join(ops + ["过"]), "peng": "[%s]" % tile, "choose": "过"}
            if chi:
                fields["chi"] = "[]"
            rows.append((other, _join(fields)))
            continue
        if blocked and other == claimant:
            ops = ["吃"] if chi else []
            fields = {"power": "[%s]" % ",".join(ops + ["过"]), "peng": "[]", "chi": "[]", "choose": "过"}
            rows.append((other, _join(fields)))
            continue
        ops = []
        if peng:
            ops.append("碰")
        if chi:
            ops.append("吃")
        if ops:
            rows.append(_pass_window(other, ops))
    return rows


def _pass_then_reoffer(text: str, game=None) -> tuple[str, list[str]]:
    """先放过可碰的牌，再由另一家打出同一张。过牌的人中间不能摸牌，摸牌会清掉漏碰。"""
    claimant = ""
    tile = ""
    for seat, header in _action_steps(text):
        pengs = _list_body(_fields(header).get("peng") or "")
        if pengs:
            claimant, tile = seat, pengs[0]
            break
    hands = _hand_counts(text)
    if not claimant or not tile or not hands:
        return text, []
    if hands.get(claimant, {}).get(tile, 0) < 2:
        return text, ["漏碰的牌面不够，未改步骤"]
    reoffer = _holder(hands, tile, claimant)
    discarder = _prev_seat(hands, reoffer) if reoffer else ""
    if not reoffer or not discarder or discarder == claimant:
        return text, ["同面再出排不出下一家，未改步骤"]
    counts = {name: dict(hand) for name, hand in hands.items()}
    supply = _supply(hands)
    order = sorted(counts)
    built: list[tuple[str, str]] = []
    for seat in _until(order, order[0], discarder):
        play = _spare(counts, seat, set(), tile if seat in (claimant, reoffer) else "")
        header = _draw_play(counts, supply, seat, play, {tile})
        if not header:
            return text, ["同面再出排不出安全摸打，未改步骤"]
        built.append((seat, header))
    header = _draw_play(counts, supply, discarder, tile, set())
    if not header:
        return text, ["同面再出没有可摸的余张，未改步骤"]
    built.append((discarder, header))
    built.extend(_pass_rows(counts, discarder, tile, claimant, False))
    if counts.get(reoffer, {}).get(tile, 0) < 1:
        return text, ["同面再出没有持有这张的座位，未改步骤"]
    header = _draw_play(counts, supply, reoffer, tile, set())
    if not header:
        return text, ["同面再出排不出安全摸打，未改步骤"]
    built.append((reoffer, header))
    built.extend(_pass_rows(counts, reoffer, tile, claimant, True))
    built.append((claimant, "action=退出"))
    new = _write_steps(text, built)
    problems = _shape_problems(new, game) if game is not None else []
    same = _fence(new, "### Action步骤").strip() == _fence(text, "### Action步骤").strip()
    if same and not problems:
        return text, []
    return new, ["同面再出改为另一家打出，过牌的人中间不摸牌，原座位不再给碰，本步退出"] + problems


def _two_then_bare(text: str, game=None) -> tuple[str, list[str]]:
    """连续碰两次后，第三次出牌窗口去掉吃和碰，然后退出。"""
    steps = _action_steps(text)
    claimant = ""
    tile1 = ""
    for seat, header in steps:
        tiles = _claim_tiles(_fields(header))
        if tiles:
            claimant, tile1 = seat, tiles[0]
            break
    hands = _hand_counts(text)
    if not claimant or not tile1 or hands.get(claimant, {}).get(tile1, 0) < 2:
        return text, ["连续碰两次的牌面不够，未改步骤"]
    extras = []
    for name, count in sorted(hands.get(claimant, {}).items()):
        if name == tile1 or count < 2:
            continue
        if _holder(hands, name, claimant):
            extras.append(name)
    if len(extras) < 2:
        return text, ["连续碰两次的牌面不够，未改步骤"]
    note = ["连续碰两次后，第三次窗口去掉吃和碰，本步退出"]
    fallback = ""
    for tile2 in extras:
        for tile3 in extras:
            if tile2 == tile3:
                continue
            built = _build_two(hands, claimant, tile1, tile2, tile3)
            if not built:
                continue
            new = _write_steps(text, built)
            if game is not None and _shape_problems(new, game):
                fallback = fallback or new
                continue
            if _action_steps(new) == steps:
                return text, []
            return new, note
    if fallback and _action_steps(fallback) != steps:
        return fallback, note
    return text, ["连续碰两次的牌面不够，未改步骤"]


def _build_two(hands: dict[str, dict[str, int]], claimant: str, tile1: str,
               tile2: str, tile3: str) -> list[tuple[str, str]] | None:
    counts = {seat: dict(hand) for seat, hand in hands.items()}
    supply = _supply(hands)
    built: list[tuple[str, str]] = []

    def discard(seat: str, tile: str) -> bool:
        fresh = _fresh(counts, supply, seat, {tile})
        if not fresh or counts.get(seat, {}).get(tile, 0) < 1:
            return False
        _take(counts, supply, seat, fresh)
        _drop(counts, seat, tile)
        built.append((seat, "take=%s; play=%s" % (fresh, tile)))
        return True

    def claim(tile: str, keep: set[str]) -> bool:
        play = _spare(counts, claimant, set(keep), tile)
        if not play or counts.get(claimant, {}).get(tile, 0) < 2:
            return False
        built.append((claimant, "power=[碰,过]; peng=[%s]; choose=碰:%s" % (tile, tile)))
        _drop(counts, claimant, tile, 2)
        _drop(counts, claimant, play)
        built.append((claimant, "action=碰; meld=%s×3; result=ok; play=%s" % (tile, play)))
        return True

    opener = _holder(counts, tile1, claimant)
    if not opener or not discard(opener, tile1) or not claim(tile1, {tile2, tile3}):
        return None
    second = _holder(counts, tile2, claimant)
    if not second or not discard(second, tile2) or not claim(tile2, {tile3}):
        return None
    third = _holder(counts, tile3, claimant)
    if not third or not discard(third, tile3):
        return None
    built.extend(_bare(claimant))
    return built


def _shape_problems(text: str, game) -> list[str]:
    """重写后马上排除会点炮、或别人吃碰却没写窗口的步骤。"""
    try:
        parsed = codec.parse_case_data(text, game.catalog, game.seats)
        return list(cardgen.hu_reach_problems(parsed, game) or []) + list(
            reach.unexpected_claims(parsed, game.catalog) or [])
    except Exception:  # noqa: BLE001
        return ["步骤无法解析"]


def diverge_cross_stage(text: str, brief: dict[str, Any] | None = None, game=None) -> tuple[str, list[str]]:
    """设计面写明与上游不同的动作时，不要把上游 Action步骤原样留下。

    认两类：漏过后再打同一张不再给碰；连续吃或碰两次后第三次窗口去掉吃和碰。
    认不出的差别不改步骤。
    """
    brief = brief or {}
    blob = "%s %s" % (brief.get("now") or "", brief.get("must") or "")
    if "第三次" in blob and ("吃" in blob or "碰" in blob):
        return _two_then_bare(text, game)
    if "漏过" in blob and "碰" in blob:
        return _pass_then_reoffer(text, game)
    return text, []


def catalog() -> dict[str, Any]:
    """kb 公共目录：吃碰杠去重清单 {docs, json, problems}。"""
    from features.operation import catalog as op_catalog
    return op_catalog.catalog()


def assertions_module():
    from features.operation import assertions
    return assertions


def expect_extensions(expect, result, messages):
    """expect.gang_draws（杠后选补牌）附加断言。"""
    from features.operation import assertions
    return assertions.with_gang_draws(expect, result, messages)
