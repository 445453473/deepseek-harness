# -*- coding: utf-8 -*-
"""KB 卡生成上下文：只依赖 tiles.yaml + 合并规则 + 基座 test-config，不读模块 assets/runtime。

牌桌能力（财神牌 / 声明码 / 庄家倍率等）取基座 test-config `capabilities`（键见插件注册表）；
人数取 test-config `players` 首项；规则基线取 test-config `rule.<feature>`（可缺省）。
"""
from __future__ import annotations

from typing import Any

from adapters import feature_rules
from core import artifacts, paths
from features.shared import game_ctx

DEFAULT_SUITS = ["wan", "tiao", "tong", "feng", "jian"]
STANDARD_HAND = 13


def tiles_doc() -> dict[str, Any]:
    return artifacts.read_yaml(paths.TOOL_ROOT / "vendor" / "game_format" / "mahjong" / "tiles.yaml")


def base_config(base: str) -> dict[str, Any]:
    path = paths.base_test_config(base)
    if not path.is_file():
        raise game_ctx.GameCtxError("基座 test-config 缺失: %s" % path)
    return dict(artifacts.read_yaml(path) or {})


def build_kb_ctx(base: str, feature: str) -> game_ctx.GameCtx:
    rules = feature_rules.load(base, feature)["rules"]
    cfg = base_config(base)
    players = [int(x) for x in (cfg.get("players") or [])]
    if not players:
        raise game_ctx.GameCtxError("基座 %s test-config 缺 players" % base)
    tiles = tiles_doc()
    copies = int(tiles.get("copies_per_tile") or 4)
    pool = game_ctx.TileCatalog(tiles).pool_values(DEFAULT_SUITS)
    game_def = {
        "identity": {"game_id": str(base), "name": "kb", "players": players[0],
                     "variant": str(cfg.get("variant") or "")},
        "tiles": {"pool": {"suits": list(DEFAULT_SUITS), "copies_per_tile": copies}},
        "deal": {"hand": STANDARD_HAND, "banker_seat": 0,
                 "wall": len(pool) * copies - players[0] * STANDARD_HAND},
        "capabilities": dict(cfg.get("capabilities") or {}),
    }
    rule = dict(((cfg.get("rule") or {}).get(feature)) or {})
    assets = {"status": "ok", "game_def": game_def, "rules": rule}
    return game_ctx.build_game_ctx(assets, {"commit": "kb", "sha256": {}},
                                   tiles, rules=rules)
