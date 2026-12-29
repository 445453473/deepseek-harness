#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fan-freeze 两族契约：同一校验逻辑按家族 yaml 前缀白名单走，麻将 kGftid / 字牌 kHyFan。"""

from __future__ import annotations

import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).with_name("tool-da-check-fan-freeze.py")
spec = importlib.util.spec_from_file_location("fan_freeze", SCRIPT)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

COLUMNS = ("番型名称", "枚举字段", "枚举值", "倍率", "落点")


def cfg(prefixes):
    return {
        "columns": COLUMNS,
        "prefixes": tuple(prefixes),
        "landing_markers": ("①", "②", "③"),
        "enum_contiguous": True,
    }


MAHJONG = [
    {"番型名称": "自摸", "枚举字段": "kGftidZimo", "枚举值": "1000", "倍率": "×2", "落点": "②"},
    {"番型名称": "杠上花", "枚举字段": "kFTGsh", "枚举值": "1001", "倍率": "×4", "落点": "③"},
]
ZIPAI = [
    {"番型名称": "自摸", "枚举字段": "kHyFanZiMo", "枚举值": "1", "倍率": "×2", "落点": "②"},
    {"番型名称": "海底胡", "枚举字段": "kHyFanHaiDiHu", "枚举值": "2", "倍率": "×4", "落点": "③"},
]


def test_mahjong_freeze_passes_with_its_prefixes():
    assert mod.validate_freeze_rows(MAHJONG, cfg(["kGftid", "kFT", "kMftid"])) == []


def test_zipai_freeze_passes_with_hyfan_prefix():
    assert mod.validate_freeze_rows(ZIPAI, cfg(["kHyFan"])) == []


def test_cross_family_prefix_is_rejected():
    errors = mod.validate_freeze_rows(MAHJONG, cfg(["kHyFan"]))
    assert any("枚举字段" in e for e in errors)
    errors = mod.validate_freeze_rows(ZIPAI, cfg(["kGftid", "kFT", "kMftid"]))
    assert any("枚举字段" in e for e in errors)
