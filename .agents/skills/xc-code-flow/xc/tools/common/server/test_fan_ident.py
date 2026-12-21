# -*- coding: utf-8 -*-
"""番型 ident 家族配置 loader 契约：两族同逻辑、缺配置 fail-closed。"""
import json

import pytest

from server import fan_ident

YAML = """version: 1
fan_ident_prefixes: %s
fan_freeze_columns: [番型名称, 枚举字段, 枚举值, 倍率, 落点]
fan_freeze_landing_markers: ["①", "②", "③"]
fan_freeze_enum_contiguous: true
"""


def make_repo(root, profile, yaml_text=None):
    doc = root / "doc"
    doc.mkdir(parents=True)
    (doc / "xc_spce_info.json").write_text(
        json.dumps({"project_profile": profile}), encoding="utf-8")
    prof = root / "xc/profiles" / profile
    prof.mkdir(parents=True)
    (prof / "profile.yaml").write_text(
        "common:\n  knowledge_root: xc/knowledge\n", encoding="utf-8")
    if yaml_text is not None:
        base = root / "xc/knowledge/frameworks/server" / profile / "base/algo"
        base.mkdir(parents=True)
        (base / "ref-fan-ident.yaml").write_text(yaml_text, encoding="utf-8")
    fan_ident.clear_cache()
    return root


def test_mahjong_family_prefixes(tmp_path):
    root = make_repo(tmp_path, "game-mahjong", YAML % "[kGftid, kFT, kMftid]")
    cfg = fan_ident.config(root=root)
    assert set(cfg["prefixes"]) == {"kGftid", "kFT", "kMftid"}
    idents = fan_ident.ident_regex(root=root).findall(
        "SetFanMult(kGftidZimo, 2) kHTake kFTX kMftidY kHyFanZ")
    assert idents == ["kGftidZimo", "kFTX", "kMftidY"]


def test_zipai_family_prefixes(tmp_path):
    root = make_repo(tmp_path, "game-zipai", YAML % "[kHyFan]")
    cfg = fan_ident.config(root=root)
    assert set(cfg["prefixes"]) == {"kHyFan"}
    idents = fan_ident.ident_regex(root=root).findall(
        "SetFanMult(kGftidZimo, 2) kHyFanZiMo kHyFanHaiDiHu")
    assert idents == ["kHyFanZiMo", "kHyFanHaiDiHu"]
    assert fan_ident.fan_stem("kHyFanZiMo", root=root) == "ZiMo"


def test_missing_yaml_fails_closed(tmp_path):
    root = make_repo(tmp_path, "game-zipai", None)
    with pytest.raises(fan_ident.FanIdentConfigError):
        fan_ident.config(root=root)


def test_missing_key_fails_closed(tmp_path):
    root = make_repo(tmp_path, "game-zipai", "version: 1\nfan_freeze_columns: [番型名称]\n")
    with pytest.raises(fan_ident.FanIdentConfigError):
        fan_ident.config(root=root)


def test_missing_profile_fails_closed(tmp_path):
    (tmp_path / "doc").mkdir(parents=True)
    (tmp_path / "doc/xc_spce_info.json").write_text("{}", encoding="utf-8")
    fan_ident.clear_cache()
    with pytest.raises(fan_ident.FanIdentConfigError):
        fan_ident.config(root=tmp_path)
