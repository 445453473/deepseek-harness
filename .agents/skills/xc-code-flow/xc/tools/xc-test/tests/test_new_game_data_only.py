# -*- coding: utf-8 -*-
"""G4 新游戏只加数据：合成 3 人、红中癞子、不可点炮胡的游戏（tests/fixtures/games）
走 sources → data check → encode/fixture 质量，不改任何代码。"""
from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from core import artifacts, paths, registry, sources
from core.pipeline import data as data_mod

FIX = Path(__file__).resolve().parent / "fixtures" / "games"
M, BASE, JOKER = "90003", "90000", 81
CASE = {"stage_id": "OP-XX-CHI", "case_id": "OP-XX-CHI-POS-01", "dimension": "POS",
        "assertion_profile": "window", "source": "derived", "type": "OP"}


@pytest.fixture()
def game(tmp_path, monkeypatch):
    shutil.copytree(FIX / "assets", tmp_path / "assets")
    shutil.copytree(paths.KB_ROOT, tmp_path / "kb")
    shutil.copytree(FIX / "kb", tmp_path / "kb", dirs_exist_ok=True)
    for name, value in {"ROOT": tmp_path, "ASSETS": tmp_path / "assets", "KB_ROOT": tmp_path / "kb",
                        "LADDER_COMMON": tmp_path / "kb" / "_common" / "ladder",
                        "XTEMP": tmp_path / "xt", "CHANGE": tmp_path / "xt" / "change.yaml"}.items():
        monkeypatch.setattr(paths, name, value)
    artifacts.write_yaml(paths.module_dir(M) / "change.yaml", {
        "project_profile": "game-mahjong", "game_info": {"game_id": M, "play_mode_id": M},
        "project_info": {"baseline_game_id": BASE}})
    artifacts.write_yaml(paths.module_test_config(M), {
        "schema_version": "xflow-test-module", "module": M, "features": {"operation": True},
        "players": [3], registry.mode_axis(): ["fixed"]})
    model, problems = sources.load(M, with_format=False)
    fmt = paths.sources(M, "format")
    fmt.mkdir(parents=True, exist_ok=True)
    shutil.copy(paths.VENDORED_FORMAT / "mahjong" / "tiles.yaml", fmt / "tiles.yaml")
    data = paths.case_scenario(M, CASE["stage_id"], CASE["case_id"])
    data.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(FIX / "module" / (CASE["case_id"] + ".md"), data)
    return model, problems, data


def test_sources_accept_synthetic_game(game):
    model, problems, _ = game
    assert problems == []
    assert model.module.players == [3] and model.module.modes == ["fixed"]
    assert registry.capability_problems(model.assets["game_def"].get("capabilities")) == []


def test_game_ctx_reads_capabilities(game):
    _, ctx = data_mod._game(M, "OP")
    assert ctx.players == 3 and len(ctx.seats) == 3
    assert ctx.wildcard_tile_value == JOKER
    assert ctx.cap("hu.discard") is False
    from features.fan import codec as fan_codec
    assert fan_codec.enabled_methods(ctx, ["self", "discard"]) == ["self"]


def test_data_check_and_fixture(game):
    _, _, data = game
    changed, errors = data_mod.cardgen_apply(data, BASE, "OP", check_only=False, module=M)
    assert errors == [] and changed
    assert data_mod.check_data(M, BASE, CASE, [3]) == []
    scenario, expect = data_mod.encode(M, BASE, CASE, 3)
    assert data_mod.fixture_quality(scenario, expect, 3, "window") == []
    init = scenario["initial_data"]
    assert len(init["player_hands"]) == 3 and len(init["wall"]) == 136 - 3 * 13
    assert JOKER in init["player_hands"][2]["cards"]
    with pytest.raises(data_mod.DataError, match="无 4p 编码"):
        data_mod.encode(M, BASE, CASE, 4)


def test_fan_encode_on_synthetic_game():
    """L6：合成 3 人游戏 + 基座番型规则包 → 番型卡 3p 编码；点炮段被游戏能力 hu.discard=false 挡住。"""
    import json

    import yaml

    from adapters import feature_rules as fra
    from features.fan import codec as fan_codec
    from features.shared import game_ctx, kb_ctx
    gd = yaml.safe_load((FIX / "assets/games/3p/90003.yaml").read_text(encoding="utf-8"))
    rules = json.loads((FIX / "assets/rules/3p/90003.json").read_text(encoding="utf-8"))
    ctx = game_ctx.build_game_ctx({"status": "ok", "game_def": gd, "rules": rules}, {"commit": "t", "sha256": {}},
                                  kb_ctx.tiles_doc(), rules=fra.load("10001", "fan", "10001")["rules"])
    text = data_mod.load_kb_feature_text("10001", "fan", "NJ-FAN-PINGHU")
    fc = fan_codec.parse_case_data(text, ctx.catalog, config_defaults=(ctx.rules or {}).get("case_config"))
    scenario, expect = fan_codec.encode_case(fc, "self", ctx, case_id="NJ-FAN-PINGHU", desc="x", base="10001",
                                             format_sha256={})
    hands = scenario["initial_data"]["player_hands"]
    assert len(hands) == 3 and all(len(h["cards"]) >= 13 for h in hands)
    assert expect
    with pytest.raises(fan_codec.EncodeError, match="未启用"):
        fan_codec.encode_case(fc, "discard", ctx, case_id="NJ-FAN-PINGHU", desc="x", base="10001", format_sha256={})
