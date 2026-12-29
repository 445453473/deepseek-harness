# -*- coding: utf-8 -*-
r"""统一 Action 步骤格式：机读头行 + 标准状态行（operation 与 fan 共用，单一实现）。

格式契约（KB data-schema）：
- 机读头行（唯一事件真值）：`^(\d+) (<座位标签>):\s*(.*)$`，字段 `; ` 分隔 `key=value`（英文键）。
- 标准状态行（4 空格缩进、逐字段换行，纯派生展示）：
  `cards=…[｜副露：…];` / `self_check=…;` / `play_check=…`
  - `cards`：决策点暗手（副露内嵌在同一值尾部）；
  - `self_check`：自回合可选动作清单（`[胡,出牌]` / `[出牌,杠:<牌>]`）；默认 `[出牌]` 不写；
  - `play_check`：弃牌检测（`<牌>: B=[吃,碰,杠]`，只列有权限座位）；无人可操作不写。
- 手牌：万→条→筒→字升序；同牌 `×N` 精简。
- 空值不列：无权限座位不写应答行；出牌后暗手 = `cards` 减 `play`，不写。

牌名口径（统一）：数牌 `<n><花色>`；字牌取 tiles.yaml id（id `白` 取 cn 全名，与历史卡面一致）。
"""
from __future__ import annotations

import re
from collections import Counter
from typing import Any, Iterable

MACHINE_RE = re.compile(r"^(\d+)\s+([A-Z]):\s*(.*)$")
STATE_PREFIX = "cards="
INDENT = "    "
KONG_SIZE = 4
MING_KONG = ("明杠", "直杠")  # 接他家弃牌的杠：两名同义
CLAIM_OPS = ("吃", "碰", "杠", "胡")
_CLAIM_ORDER = {op: i for i, op in enumerate(CLAIM_OPS)}


def _tile_map(catalog: Any) -> dict[int, Any]:
    return {int(t.value): t for t in catalog.tiles}


def tile_name(value: int, catalog: Any) -> str:
    """牌值 → 统一展示名：数牌 `<n><花色>`，字牌取 tiles.yaml id（花色名取 tiles.yaml cn_suit）。"""
    tile = _tile_map(catalog).get(int(value))
    if tile is None:
        return str(value)
    suffix = (getattr(catalog, "suit_cn", {}) or {}).get(tile.suit)
    if suffix:
        return "%d%s" % (int(tile.num), suffix)
    return tile.cn if tile.id == "白" else str(tile.id)


def sort_values(values: Iterable[int]) -> list[int]:
    """按牌值升序（万→条→筒→字，由 tiles.yaml 的编码顺序决定）。"""
    return sorted(int(v) for v in values)


def format_hand(values: Iterable[int], catalog: Any) -> str:
    """手牌渲染：升序 + 同牌 `×N`（`<牌> <牌>×2 …`）。"""
    counts = Counter(sort_values(values))
    parts: list[str] = []
    for value in sorted(counts):
        name = tile_name(value, catalog)
        n = counts[value]
        parts.append(name if n == 1 else "%s×%d" % (name, n))
    return " ".join(parts)


def expand_hand(text: str, catalog: Any) -> list[int]:
    """展示文本 → 牌值列表（支持 `×N` 与紧凑连牌）。"""
    from features.shared.game_ctx import expand_tiles

    return expand_tiles(text, catalog)


def format_meld(kind: str, tile: str, kong: str | None = None) -> str:
    """副露展示：吃 `<a>-<b>-<c><花色>`；碰 `<牌>×3`；杠 `<牌>×4（暗杠）`。"""
    if kind == "吃":
        return str(tile)
    if kind == "碰":
        return "%s×3" % tile
    if kind == "杠":
        return "%s×4（%s）" % (tile, kong or "杠")
    return str(tile)


def kong_candidates(hand: Iterable[int], pong_values: Iterable[int],
                    catalog: Any) -> dict[str, list[int]]:
    """自身检测：暗杠（手牌四张）与补杠（手牌命中自碰副露）。"""
    counts = Counter(sort_values(hand))
    an = sorted(v for v, n in counts.items() if n >= KONG_SIZE)
    hand_set = set(counts)
    bu = sorted(v for v in set(int(x) for x in pong_values) if v in hand_set)
    return {"an": an, "bu": bu}


def self_check_options(*, hu: bool = False, play: bool = True,
                       kong_values: Iterable[int] | None = None,
                       catalog: Any) -> list[str]:
    """自身检测选项：`胡` / `出牌` / `杠:X[,Y]`（自回合可选动作清单）。"""
    options: list[str] = []
    if hu:
        options.append("胡")
    if play:
        options.append("出牌")
    values = [int(v) for v in (kong_values or [])]
    if values:
        options.append("杠:" + ",".join(tile_name(v, catalog) for v in values))
    return options


def self_check_value(options: Iterable[str]) -> str:
    """自身检测取值：`[出牌]` / `[胡,出牌]` / `[出牌,杠:<牌>]`。"""
    return "[%s]" % ",".join(str(x) for x in options)


def _chi_sets(discard: int, hand: Iterable[int], catalog: Any) -> list[list[int]]:
    """吃窗检测（仅下家）：返回可组成的顺子（含弃牌，升序）。字牌不可吃。"""
    tiles = _tile_map(catalog)
    tile = tiles.get(int(discard))
    if tile is None or tile.suit not in (getattr(catalog, "suit_cn", {}) or {}):
        return []
    base = int(discard) - int(tile.num) + 1  # 该花色 1 的牌值
    num = int(tile.num)
    have = set(int(v) for v in hand)
    out: list[list[int]] = []
    for start in (num - 2, num - 1, num):
        if start < 1 or start + 2 > 9:
            continue
        run = [base + start - 1, base + start, base + start + 1]
        if int(discard) not in run:
            continue
        others = [v for v in run if v != int(discard)]
        if all(v in have for v in others):
            out.append(run)
    return out


def claim_scan(hands: dict[str, list[int]], discarder: str, discard: int,
               catalog: Any) -> list[tuple[str, list[str]]]:
    """弃牌后各座位可执行动作（吃仅下家，碰/杠任意家）；只返回有权限的座位。

    座位顺序 = 弃牌者下家起顺时针（`hands` 按座位序给出）；用于 `play_check` 展示与格式校验。
    """
    seats = list(hands)
    start = seats.index(discarder)
    ordered = [seats[(start + i) % len(seats)] for i in range(1, len(seats))]
    counts = {seat: Counter(int(v) for v in (hands.get(seat) or [])) for seat in ordered}
    out: list[tuple[str, list[str]]] = []
    for offset, seat in enumerate(ordered):
        ops: list[str] = []
        hand = hands.get(seat) or []
        if offset == 0 and _chi_sets(discard, hand, catalog):
            ops.append("吃")
        if counts[seat].get(int(discard), 0) >= 2:
            ops.append("碰")
        if counts[seat].get(int(discard), 0) >= 3:
            ops.append("杠")
        if ops:
            out.append((seat, ops))
    return out


def chi_candidates(discard: int, hand: Iterable[int], catalog: Any) -> list[list[int]]:
    """吃候选项（仅下家语义由调用方保证）：返回可组成顺子的牌值组（含弃牌，升序）。"""
    return _chi_sets(int(discard), hand, catalog)


def actionable_claims(powers: Iterable[str]) -> list[str]:
    """窗口权限 → 可动作清单（剔除非动作项如「过」「出牌」）。"""
    return sorted({p for p in powers if p in CLAIM_OPS}, key=lambda p: _CLAIM_ORDER[p])


def play_check_value(tile: int, claims: list[tuple[str, list[str]]], catalog: Any) -> str:
    """弃牌检测取值：`<牌>: none` / `<牌>: B=[吃,碰,杠]`。"""
    head = tile_name(tile, catalog)
    if not claims:
        return "%s: none" % head
    body = " ".join("%s=[%s]" % (seat, ",".join(ops)) for seat, ops in claims)
    return "%s: %s" % (head, body)


STATE_KEYS = ("cards", "self_check", "play_check")
STATE_KEY_RE = re.compile(r"^(cards|self_check|play_check)=")
DEFAULT_SELF_CHECK = ["出牌"]
MELD_SUFFIX = "｜副露："


def render_state_lines(*, catalog: Any, cards: Iterable[int] | None = None,
                       melds: list[str] | None = None,
                       self_check: list[str] | None = None,
                       play_check: tuple[int, list[tuple[str, list[str]]]] | None = None) -> list[str]:
    """标准状态行（逐字段换行）：副露内嵌在 cards 值中（`｜副露：…`）；默认值不写。"""
    suffix = (MELD_SUFFIX + " ".join(m for m in melds if m)) if melds else ""
    parts: list[str] = []
    if cards is not None:
        parts.append("cards=" + format_hand(cards, catalog) + suffix)
    if self_check is not None and list(self_check) != DEFAULT_SELF_CHECK:
        parts.append("self_check=" + self_check_value(self_check))
    if play_check is not None and play_check[1]:
        tile, claims = play_check
        parts.append("play_check=" + play_check_value(tile, claims, catalog))
    return [INDENT + part + (";" if i < len(parts) - 1 else "")
            for i, part in enumerate(parts)]


def render_step(seq: int, seat: str, fields: str, *, catalog: Any,
                cards: Iterable[int] | None = None, melds: list[str] | None = None,
                self_check: list[str] | None = None,
                play_check: tuple[int, list[tuple[str, list[str]]]] | None = None) -> str:
    """渲染单步：机读头行 + 标准状态行（逐字段换行；无状态字段时只输出头行）。"""
    lines = ["%d %s: %s" % (int(seq), seat, fields)]
    lines.extend(render_state_lines(catalog=catalog, cards=cards, melds=melds,
                                    self_check=self_check, play_check=play_check))
    return "\n".join(lines)


def format_initial_hands(hands: dict[int, list[int]], catalog: Any,
                         seats: list[str]) -> str:
    """初始手牌块：`<座位>：<手牌>`（逐家一行，升序 + ×N）。"""
    return "\n".join("%s：%s" % (seats[seat], format_hand(hands[seat], catalog))
                     for seat in sorted(hands))


def iterate_machine_lines(block: str) -> list[tuple[int, str, str]]:
    """遍历机读头行：[(step, seat, fields_body)]；状态行天然被忽略。"""
    out: list[tuple[int, str, str]] = []
    for raw in str(block or "").splitlines():
        m = MACHINE_RE.match(raw.strip())
        if m:
            out.append((int(m.group(1)), m.group(2), m.group(3)))
    return out


def validate_block(block: str) -> list[str]:
    """格式守门：头行可解析 + 状态行 4 空格缩进且以标准字段名开头。"""
    problems: list[str] = []
    for raw in str(block or "").splitlines():
        if not raw.strip():
            continue
        if MACHINE_RE.match(raw.strip()):
            continue
        stripped = raw.strip()
        if raw.startswith(INDENT) and STATE_KEY_RE.match(stripped) and "=" in stripped:
            continue
        problems.append("无法识别的行（既非头行也非状态行）: %s" % stripped)
    return problems


def parse_machine_fields(body: str) -> dict[str, str]:
    """头行字段解析（`; ` 分隔 key=value）。"""
    out: dict[str, str] = {}
    for part in str(body or "").split("; "):
        if "=" not in part:
            continue
        key, value = part.split("=", 1)
        out[key.strip()] = value.strip()
    return out


def fenced_block(text: str, heading: str) -> str:
    """取 `### <heading>` 下的第一个 text 代码块。"""
    match = re.search(r"### %s\s*\n\n```text\n(.*?)\n```" % re.escape(heading),
                      str(text or ""), re.S)
    return match.group(1) if match else ""


def validate_card(text: str, *, required_sections: list[str], seats: list[str],
                  hand_size: int) -> list[str]:
    """KB data 卡格式守门：分节顺序/初始手牌张数/头行状态行语法；不设校验节。"""
    problems: list[str] = []
    headings = re.findall(r"^### (.+?)\s*$", str(text or ""), re.M)
    position = -1
    for section in required_sections:
        if section not in headings:
            problems.append("缺分节: %s" % section)
            continue
        index = headings.index(section)
        if index < position:
            problems.append("分节顺序错误: %s" % section)
        position = max(position, index)
    hands_block = fenced_block(text, "初始手牌")
    for seat in seats:
        match = re.search(r"^%s[：:]\s*(.+)$" % re.escape(seat), hands_block, re.M)
        if not match:
            problems.append("初始手牌缺座位 %s" % seat)
            continue
        count = 0
        for token in match.group(1).split():
            if "×" in token:
                num = token.split("×", 1)[1]
                count += int(num) if num.isdigit() else 1
            else:
                count += 1
        if count != hand_size:
            problems.append("初始手牌 %s 张数 %d，应为 %d" % (seat, count, hand_size))
    steps_block = fenced_block(text, "Action步骤")
    if not steps_block:
        problems.append("缺 Action步骤 代码块")
    else:
        problems.extend(validate_block(steps_block))
    if "### Action校验步骤" in str(text):
        problems.append("不设 Action校验步骤 分节（头行即断言）")
    return problems


CONFIG_COLUMNS = ("配置项", "默认值", "选用值", "变更原因", "影响", "验证点")


def normalize_config_section(text: str, common: list[dict] | None = None) -> str:
    """`## 配置变更` 只留与通用配置（规则包 `case_config`）不同的行；无行则删整节。"""
    match = re.search(r"^## 配置变更[ \t]*\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    if not match:
        return text
    from core import markdown
    same = {(str(r.get("配置项")), str(r.get("选用值"))) for r in (common or [])}
    rows = [r for t in markdown.parse_tables(match.group(1)) for r in t
            if str(r.get("配置项") or "").strip() not in ("", "—")
            and (str(r.get("配置项")).strip(), str(r.get("选用值") or "").strip()) not in same]
    if not rows:
        return text[:match.start()] + text[match.end():]
    table = ["| %s |" % " | ".join(CONFIG_COLUMNS), "| %s |" % " | ".join("---" for _ in CONFIG_COLUMNS)]
    table += ["| %s |" % " | ".join(str(r.get(c) or "—").strip() for c in CONFIG_COLUMNS) for r in rows]
    return text[:match.start()] + "## 配置变更\n\n" + "\n".join(table) + "\n\n" + text[match.end():]
