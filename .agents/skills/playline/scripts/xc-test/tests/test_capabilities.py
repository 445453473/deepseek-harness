# -*- coding: utf-8 -*-
"""能力注册表（整改设计 §3）：唯一注册、类型校验、游戏定义无未知键、每个能力有消费者。"""
from __future__ import annotations

from pathlib import Path

import pytest

from core import artifacts, paths, registry

TOOL = Path(__file__).resolve().parents[1]


def _game_defs() -> list[Path]:
    return sorted((TOOL / "assets" / "games").rglob("*.yaml"))


def test_registry_unique_and_typed():
    caps = registry.capabilities()
    assert caps, "未注册任何能力"
    for key, spec in caps.items():
        assert "." in key, key
        assert spec["type"] in registry.CAP_TYPES, key
        assert spec["consumers"], "能力 %s 未声明 consumers" % key


def test_duplicate_registration_rejected(monkeypatch):
    docs = registry._docs() + ({"_dir": "dup", "name": "dup", "type": None,
                                "capabilities": {"hu.forms": {"type": "list"}}},)
    monkeypatch.setattr(registry, "_docs", lambda: docs)
    registry.capabilities.cache_clear()
    try:
        with pytest.raises(registry.RegistryError, match="重复注册"):
            registry.capabilities()
    finally:
        monkeypatch.undo()
        registry.capabilities.cache_clear()


def test_unknown_and_invalid_capability():
    probs = registry.capability_problems({"nope": {"x": 1}, "hu": {"discard": "no"}})
    assert "unknown_capability: nope.x" in probs
    assert any(p.startswith("invalid_capability: hu.discard") for p in probs)
    with pytest.raises(registry.RegistryError, match="unknown_capability"):
        registry.capability({}, "nope.x")


@pytest.mark.parametrize("path", _game_defs(), ids=lambda p: p.stem)
def test_game_defs_only_registered_capabilities(path):
    doc = artifacts.read_yaml(path) or {}
    assert registry.capability_problems(doc.get("capabilities")) == []
    legacy = {"wildcard", "gang_draw", "gang_remain", "self_turn", "hu", "action_switches"} & set(doc)
    assert not legacy, "游戏定义顶层旧键须迁入 capabilities: %s" % sorted(legacy)


def test_kb_test_config_capabilities_valid():
    for cfg in sorted(paths.KB_ROOT.glob("*/test-config.yaml")):
        caps = (artifacts.read_yaml(cfg) or {}).get("capabilities")
        assert registry.capability_problems(caps) == [], cfg


def test_no_unconsumed_capability():
    """unconsumed_capability：注册的 consumers 文件存在且引用该能力键。"""
    problems = []
    for key, spec in registry.capabilities().items():
        hits = [c for c in spec["consumers"]
                if (TOOL / c).is_file() and '"%s"' % key in (TOOL / c).read_text(encoding="utf-8")]
        if not hits:
            problems.append("unconsumed_capability: %s（consumers=%s）" % (key, spec["consumers"]))
    assert not problems, problems


def test_game_ctx_cap_default_and_declared():
    from features.shared import game_ctx, kb_ctx
    tiles = kb_ctx.tiles_doc()
    doc = {"identity": {"game_id": "T", "players": 3}, "deal": {"hand": 13, "wall": 69},
           "tiles": {"pool": {"suits": ["wan", "tiao", "tong", "feng", "jian"]}},
           "capabilities": {"hu": {"discard": False}, "wildcard": {"type": "fixed", "tile": "红中"}}}
    ctx = game_ctx.build_game_ctx({"status": "ok", "game_def": doc, "rules": {}}, {}, tiles)
    assert ctx.cap("hu.discard") is False
    assert ctx.cap("hu.groups") is True
    assert ctx.seats == ["A", "B", "C"]
    assert ctx.wildcard_tile_value == ctx.catalog.value("红中")
    with pytest.raises(game_ctx.GameCtxError, match="declaration_kind"):
        ctx.declaration_kind()
    bad = {**doc, "capabilities": {"hu": {"bogus": 1}}}
    with pytest.raises(game_ctx.GameCtxError, match="unknown_capability"):
        game_ctx.build_game_ctx({"status": "ok", "game_def": bad, "rules": {}}, {}, tiles)


def test_fan_discard_disabled_by_capability():
    from features.fan import codec as fan_codec
    from features.shared import game_ctx, kb_ctx
    doc = {"identity": {"game_id": "T", "players": 4}, "deal": {"hand": 13, "wall": 84},
           "tiles": {"pool": {"suits": ["wan"]}}, "capabilities": {"hu": {"discard": False}}}
    ctx = game_ctx.build_game_ctx({"status": "ok", "game_def": doc, "rules": {}}, {}, kb_ctx.tiles_doc())
    assert fan_codec.enabled_methods(ctx, ["self", "discard"]) == ["self"]


def test_hu_discard_consumed_by_fan_and_operation():
    consumers = registry.capabilities()["hu.discard"]["consumers"]
    assert "features/fan/codec.py" in consumers and "features/operation/hooks.py" in consumers


def test_module_scope_filters_methods_independently_of_capability():
    import dataclasses
    from features.fan import codec as fan_codec
    from features.shared import game_ctx, kb_ctx
    doc = {"identity": {"game_id": "T", "players": 4}, "deal": {"hand": 13, "wall": 84},
           "tiles": {"pool": {"suits": ["wan"]}}, "capabilities": {"hu": {"discard": True}}}
    ctx = game_ctx.build_game_ctx({"status": "ok", "game_def": doc, "rules": {}}, {}, kb_ctx.tiles_doc())
    assert ctx.cap("hu.discard") is True
    assert fan_codec.enabled_methods(ctx, ["self", "discard", "rob"]) == ["self", "discard", "rob"]
    scoped = dataclasses.replace(ctx, scope={"hu_methods": ["self", "rob"]})
    assert fan_codec.enabled_methods(scoped, ["self", "discard", "rob"]) == ["self", "rob"]
    assert "hu_methods" in registry.test_scope_keys()
