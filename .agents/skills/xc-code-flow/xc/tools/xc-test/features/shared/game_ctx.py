# -*- coding: utf-8 -*-
"""共享 game ctx：牌表 / GameCtx / game def 解析（operation 与 fan 共用，设计 §6.2）。

从 features/operation/codec.py 提取；行为保持一致，operation 侧改为导入复用。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any


class GameCtxError(ValueError):
    """game def / 牌表装配失败（调用方按需转成各自的 EncodeError）。"""


# ---------------------------------------------------------------- tile catalog

@dataclass(frozen=True)
class Tile:
    id: str
    cn: str
    suit: str
    num: int
    value: int


class TileCatalog:
    def __init__(self, doc: dict[str, Any]):
        self.tiles = [
            Tile(str(t["id"]), str(t["cn"]), str(t["suit"]), int(t["num"]), int(t["value"]))
            for t in (doc.get("tiles") or [])
        ]
        self.copies = int(doc.get("copies_per_tile") or 4)
        self.suit_cn: dict[str, str] = {"wan": "万", "tiao": "条", "tong": "筒"}
        for cn, suit in (doc.get("cn_suit") or {}).items():
            if suit in ("wan", "tiao", "tong"):
                self.suit_cn[str(suit)] = str(cn)
        self._by_name: dict[str, int] = {}
        for tile in self.tiles:
            self._by_name[tile.id] = tile.value
            self._by_name[tile.cn] = tile.value
            if tile.suit in ("wan", "tiao", "tong"):
                self._by_name["%d%s" % (tile.num, tile.cn[-1])] = tile.value

    def value(self, name: str) -> int:
        key = str(name).strip()
        if key in self._by_name:
            return self._by_name[key]
        if key in ("按场景", "未知"):
            raise KeyError(
                "牌名「%s」是 planned case 缺 joker 字段的占位值：请在 scenario.md 补 joker（财神牌名）" % name)
        raise KeyError("未知牌名: %s" % name)

    def has(self, name: str) -> bool:
        try:
            self.value(name)
            return True
        except KeyError:
            return False

    def pool_values(self, suits: list[str]) -> list[int]:
        return sorted({t.value for t in self.tiles if t.suit in suits})

    def by_value(self, value: int) -> Tile | None:
        return next((t for t in self.tiles if t.value == int(value)), None)

    def suited_values(self) -> list[int]:
        return sorted(t.value for t in self.tiles if t.suit in ("wan", "tiao", "tong"))

    def honor_values(self) -> list[int]:
        return sorted(t.value for t in self.tiles if t.suit in ("feng", "jian"))


def seat_labels(players: int, declared: list[str] | None = None) -> list[str]:
    """座位标签：游戏定义 `seats.labels`；未声明按人数取 A 起连续字母。"""
    if declared:
        labels = [str(x) for x in declared]
        if len(labels) != int(players):
            raise GameCtxError("seats.labels 数量 %d ≠ identity.players %d" % (len(labels), players))
        return labels
    return [chr(ord("A") + i) for i in range(int(players))]


def tile_namer(catalog):
    """统一展示格式（operation data 卡口径）：数牌 `<n>万`，字牌取 tiles.yaml 牌名。"""
    tiles = {int(t.value): t for t in catalog.tiles}
    suffix = {"wan": "万", "tiao": "条", "tong": "筒"}

    def name(value) -> str:
        tile = tiles.get(int(value))
        if tile is None:
            return str(value)
        if tile.suit in suffix:
            return "%d%s" % (tile.num, suffix[tile.suit])
        return str(tile.cn)

    return name


def expand_tiles(text: str, catalog: TileCatalog) -> list[int]:
    """牌名序列展开：`<数字串><花色> <牌名>×N` → 牌值列表；未知 token 跳过（operation 原语义）。

    支持紧凑连牌写法（数字串逐位展开）与 `<牌名>×N` 重复写法。
    """
    import re as _re

    out: list[int] = []
    for token in str(text).replace("，", " ").split():
        if token in ("+", "/", "或", "其余", ""):
            continue
        if token.startswith("其余"):
            continue
        count = 1
        base = token
        if "×" in token:
            base, num = token.split("×", 1)
            m = _re.match(r"(\d+)", num)
            count = int(m.group(1)) if m else 1
        base = base.strip()
        if not base:
            continue
        run = _re.match(r"^(\d+)([万条筒])$", base)
        if run:
            digits, unit = run.group(1), run.group(2)
            for digit in digits:
                try:
                    out.extend([catalog.value("%s%s" % (digit, unit))] * count)
                except KeyError:
                    continue
            continue
        try:
            out.extend([catalog.value(base)] * count)
        except KeyError:
            continue
    return out


# ---------------------------------------------------------------- game def

@dataclass
class GameCtx:
    game_id: str
    players: int
    variant: str
    wall_size: int
    hand_size: int
    pool: list[int]
    copies: int
    rule: dict[str, Any]
    wildcard_type: str
    wildcard_tile: str
    wildcard_tile_value: int | None
    wildcard_flip_index: int
    format_commit: str
    format_sha256: dict[str, str]
    catalog: TileCatalog
    rules: dict[str, Any] | None = None
    wildcard_mode_config: dict[str, Any] | None = None
    game_def: dict[str, Any] | None = None
    scope: dict[str, Any] | None = None

    def cap(self, key: str) -> Any:
        """能力取值：游戏定义 `capabilities` 声明 > 插件注册缺省；未注册键 fail-loud。"""
        from core import registry

        return registry.capability((self.game_def or {}).get("capabilities"), key)

    @property
    def seats(self) -> list[str]:
        return seat_labels(self.players, self.cap("seats.labels"))

    def seat_index(self, label: str) -> int:
        return self.seats.index(str(label))

    @property
    def substitute_value(self) -> int | None:
        """翻财神替身牌值：`wildcard.substitute`，缺省同 `wildcard.tile`。"""
        name = self.cap("wildcard.substitute") or self.wildcard_tile
        if name and self.catalog.has(str(name)):
            return self.catalog.value(str(name))
        return self.wildcard_tile_value

    def declaration_kind(self) -> int:
        kind = self.cap("wildcard.declaration_kind")
        if kind is None:
            raise GameCtxError("翻财神缺能力 wildcard.declaration_kind（开局声明码无缺省）")
        return int(kind)


def for_mode(ctx: GameCtx, mode: str) -> GameCtx:
    """按用例模式取牌桌：none 无癞子；game def wildcard.config 声明的模式值写入 rule。"""
    from dataclasses import replace

    cfg = ctx.wildcard_mode_config or {}
    rule = dict(ctx.rule or {})
    values = cfg.get("modes") or {}
    if cfg.get("key") and mode in values:
        rule[str(cfg["key"])] = values[mode]
    wildcard_type = "none" if mode == "none" else ctx.wildcard_type
    if wildcard_type == "none" and mode == "flip":
        wildcard_type = "flip"
    if rule == ctx.rule and wildcard_type == ctx.wildcard_type:
        return ctx
    return replace(ctx, rule=rule, wildcard_type=wildcard_type)


def build_game_ctx(assets_doc: dict[str, Any], format_doc: dict[str, Any],
                   tiles_doc: dict[str, Any], rules: dict[str, Any] | None = None) -> GameCtx:
    if assets_doc.get("status") != "ok":
        raise GameCtxError("assets 不可用: %s" % assets_doc.get("reason", ""))
    doc = assets_doc.get("game_def") or {}
    identity = doc.get("identity") or {}
    deal = doc.get("deal") or {}
    pool_cfg = (doc.get("tiles") or {}).get("pool") or {}
    from core import registry

    caps = doc.get("capabilities")
    problems = registry.capability_problems(caps)
    if problems:
        raise GameCtxError("游戏定义能力非法: %s" % "; ".join(problems))
    wildcard = {"type": registry.capability(caps, "wildcard.type"),
                "tile": registry.capability(caps, "wildcard.tile"),
                "flip_index": registry.capability(caps, "wildcard.flip_index"),
                "config": registry.capability(caps, "wildcard.config")}
    catalog = TileCatalog(tiles_doc)
    copies = int(pool_cfg.get("copies_per_tile") or 0)
    if copies:
        catalog.copies = copies
    pool = catalog.pool_values(list(pool_cfg.get("suits") or []))
    total = int(pool_cfg.get("total") or 0)
    if total and len(pool) * catalog.copies != total:
        raise GameCtxError("牌张总数不一致：total=%s 实际=%s" % (total, len(pool) * catalog.copies))
    for key, value in (("identity.players", identity.get("players")),
                       ("deal.wall", deal.get("wall")), ("deal.hand", deal.get("hand"))):
        if value is None:
            raise GameCtxError("游戏定义缺 %s" % key)
    wall_size = int(deal["wall"])
    tile_name = str(wildcard.get("tile") or "")
    if tile_name and not catalog.has(tile_name):
        raise GameCtxError("wildcard.tile 不在 tiles.yaml: %s" % tile_name)
    return GameCtx(
        game_id=str(identity.get("game_id") or ""),
        players=int(identity["players"]),
        variant=str(identity.get("variant") or ""),
        wall_size=wall_size,
        hand_size=int(deal["hand"]),
        pool=pool,
        copies=catalog.copies,
        rule=dict(assets_doc.get("rules") or {}),
        wildcard_type=str(wildcard.get("type") or "none"),
        wildcard_tile=tile_name,
        wildcard_tile_value=catalog.value(tile_name) if tile_name else None,
        wildcard_flip_index=(int(wildcard["flip_index"]) if wildcard.get("flip_index") is not None
                             else wall_size - 2),
        format_commit=str(format_doc.get("commit") or ""),
        format_sha256=dict(format_doc.get("sha256") or {}),
        catalog=catalog,
        rules=dict(rules or {}),
        wildcard_mode_config=dict(wildcard.get("config") or {}),
        game_def=dict(doc),
    )
