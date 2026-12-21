# -*- coding: utf-8 -*-
import json

import pytest

from adapters import format as format_adapter
from adapters import assets as assets_adapter
from adapters import arch as arch_adapter
from adapters import spec as spec_adapter
from core import module as module_adapter, paths


def test_resolve_base_uses_baseline_game_id():
    doc = {
        "game_info": {"game_id": "42332", "client_res_id": "42320"},
        "project_info": {"baseline_game_id": "10001"},
    }
    assert module_adapter.resolve_base(doc) == ("10001", "baseline_game_id")


def test_resolve_base_ignores_client_res_id():
    doc = {
        "game_info": {"game_id": "42355", "client_res_id": "42355"},
        "project_info": {"baseline_game_id": "10001"},
    }
    assert module_adapter.resolve_base(doc) == ("10001", "baseline_game_id")


def test_resolve_base_missing_raises():
    with pytest.raises(module_adapter.InputError):
        module_adapter.resolve_base({"game_info": {"client_res_id": "42355"}})


def test_resolve_base_rejects_test_config_override(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "XTEMP", tmp_path)
    cfg = paths.module_test_config("90100")
    cfg.parent.mkdir(parents=True)
    cfg.write_text("base: '42320'\n", encoding="utf-8")
    doc = {"project_info": {"baseline_game_id": "10001"}}
    with pytest.raises(module_adapter.InputError, match="baseline_game_id"):
        module_adapter.resolve_base(doc, module="90100")


def test_feature_rules_without_game_layer_use_common_not_other_base():
    from adapters import feature_rules
    assert feature_rules.rules_owner("99999", "fan") == "_common"
    assert feature_rules.rules_owner("10001", "operation") == "10001"
    pack = feature_rules.load("99999", "fan")
    assert pack["base"] == "99999"
    assert pack["extends_chain"] == ["_common"]


def test_kb_parse_only_matching_and_cross_base_as_candidates():
    from adapters import kb
    from tests.kb_env import LIVE_BASES
    want_fans = {"平胡", "四小鸡"}
    doc, cases, problems = kb.parse(
        "10001", ["operation", "fan"], modes=["fixed", "none"], players=[4],
        fan_names=want_fans)
    assert problems == []
    assert cases and all(c.base == "10001" and c.mode == "none" for c in cases)
    cands = doc["candidates"]
    # base-only（仅 10001）时无跨基座候选；有他游库时须为 candidate 且非本基座。
    if set(LIVE_BASES) == {"10001"}:
        assert cands == []
        return
    assert cands and all(c["base"] != "10001" and c["status"] == "candidate" for c in cands)
    assert {c["fan_name"] for c in cands if c["feature"] == "fan"} <= want_fans
    assert all(c["mode"] in ("fixed", "none") for c in cands)


def test_kb_parse_excludes_unmatched_base_cases():
    from adapters import kb
    doc, cases, _ = kb.parse("10001", ["operation"], modes=["fixed"], players=[4])
    assert cases == []
    assert doc["excluded"] and all("模式" in e["reason"] for e in doc["excluded"])


def test_players_validation():
    assert module_adapter._players({"players": [4]}, {}) == [4]
    assert module_adapter._players({}, {"players": [4, 3, 2]}) == [4, 3, 2]
    assert module_adapter._players({"players": [2]}, {}) == [2]  # 无规则包时不硬编码人数集合
    with pytest.raises(module_adapter.InputError):
        module_adapter._players({"players": [2]}, {}, {
            "operation": {"rules": {"constraints": {"allowed_players": [[4]]}}},
        })


def test_modes_filter_by_cai_shen():
    packs = {"operation": {"rules": {"mode_map": {"cai_shen_type": {
        "0": ["none", "fixed"], "1": ["flip"]}}}}}
    assert module_adapter._modes({"cai_shen_modes": ["none", "fixed", "flip"]}, {}, "0", packs) == ["none", "fixed"]
    assert module_adapter._modes({"cai_shen_modes": ["none", "fixed", "flip"]}, {}, "1", packs) == ["flip"]
    with pytest.raises(module_adapter.InputError):
        module_adapter._modes({"cai_shen_modes": ["fixed"]}, {}, "1", packs)
    with pytest.raises(module_adapter.InputError):
        module_adapter._modes({"modes": ["none"]}, {}, None, packs)


def test_test_config_rejects_modes_key(tmp_path):
    doc = {"features": {"operation": True}, "players": [4], "modes": ["none"]}
    with pytest.raises(module_adapter.InputError, match="cai_shen_modes"):
        module_adapter._validate_test_config("42332", doc, tmp_path / "test-config.yaml")


def test_redact_token():
    assert format_adapter._redact("https://user:secret@host", "secret").count("secret") == 0


def test_format_cache_manifest(tmp_path):
    root = tmp_path
    (root / "mahjong").mkdir()
    for rel in format_adapter.REQUIRED_FILES.values():
        (root / rel).write_text("x", encoding="utf-8")
    manifest = format_adapter.cache_manifest(root)
    assert manifest["files"]["proto"] == "mahjong/scenario.proto"
    assert set(manifest["sha256"]) == {"proto", "enums", "tiles"}


def test_so_debug_is_gate_eligible(tmp_path):
    so = tmp_path / "lib42332-debug-Logic.3.7.0.3.so"
    so.write_bytes(b"elf")
    record = assets_adapter._so_record(so, "local-dev")
    assert record["source"] == "local-dev"
    assert record["gate_eligible"] is True
    assert record["debug"] is True
    assert record["temp"] is False


def test_so_release_is_gate_eligible(tmp_path):
    so = tmp_path / "lib42332-Logic.3.7.0.3.so"
    so.write_bytes(b"elf")
    record = assets_adapter._so_record(so, "4code")
    assert record["source"] == "4code"
    assert record["gate_eligible"] is True
    assert record["debug"] is False


def test_kb_chinese_display_values_map_to_canonical():
    from adapters import kb
    from core import registry
    assert registry.mode_token("固定财神") == "fixed"
    assert registry.mode_token("翻财神") == "flip"
    assert registry.mode_token("无财神") == "none"
    assert kb.BOUNDARY_CN == {
        "正向": "positive", "负向": "negative", "边界": "boundary",
        "多候选": "multi", "多个": "multi",
    }


def _write_v5_spec(tmp_path, text: str | None = None) -> None:
    spec = tmp_path / "1-spec"
    stages = spec / "stages"
    stages.mkdir(parents=True)
    rel = "ST-007-吃碰杠胡.md"
    body = text or (
        "# ST-007 吃碰杠胡\n\n"
        "#### R-BLOCK-01 吃禁手\n\n"
        "- **差异**：修改\n"
        "- **触发**：吃牌裁决成立\n"
        "- **条件**：同一上家第 3 次吃牌\n"
        "- **结果**：禁打被吃中间张\n"
        "- **验收**：第 3 次吃中间张时禁打中间张\n"
        "- **职责域**：server\n"
    )
    (stages / rel).write_text(body, encoding="utf-8")
    manifest = {
        "version": 2,
        "source_dir": str(tmp_path),
        "files": [{"path": rel, "sha256": "test"}],
    }
    (spec / "source_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False), encoding="utf-8")


def test_spec_adapter_v5_cards(tmp_path, monkeypatch):
    _write_v5_spec(tmp_path)
    monkeypatch.setattr(paths, "module_dir", lambda module: tmp_path)
    doc = spec_adapter.parse("demo")
    assert doc["status"] == "ok"
    assert doc["source_format"] == "cards-v5"
    req = doc["requirements"][0]
    assert req["id"] == "R-BLOCK-01"
    assert req["name"] == "吃禁手"
    assert req["stage"] == "ST-007"
    assert req["stage_name"] == "吃碰杠胡"
    assert req["acceptance"] == "第 3 次吃中间张时禁打中间张"
    assert req["source"].startswith("1-spec/stages/ST-007-吃碰杠胡.md#L")
    assert req["change_kind"] == "adjust"
    files = spec_adapter.input_files("demo")
    assert {path.name for path in files} == {"source_manifest.json", "ST-007-吃碰杠胡.md"}


def test_spec_adapter_v5_manifest_error(tmp_path, monkeypatch):
    spec = tmp_path / "1-spec"
    spec.mkdir()
    (spec / "source_manifest.json").write_text(
        json.dumps({"version": 2, "files": []}), encoding="utf-8")
    monkeypatch.setattr(paths, "module_dir", lambda module: tmp_path)
    doc = spec_adapter.parse("demo")
    assert doc["status"] == "error"
    assert doc["requirements"] == []


def test_spec_adapter_requires_v5_manifest(tmp_path, monkeypatch):
    (tmp_path / "1-spec").mkdir()
    monkeypatch.setattr(paths, "module_dir", lambda module: tmp_path)
    doc = spec_adapter.parse("demo")
    assert doc["status"] == "absent"
    assert doc["requirements"] == []


def test_arch_filters_old_card_ids(tmp_path):
    path = tmp_path / "hld_fan.md"
    path.write_text(
        "| 原卡 ID | 番型名称 | 枚举字段 | 枚举值 | 倍率 | 落点 |\n"
        "| --- | --- | --- | --- | --- | --- |\n"
        "| `R-BLOCK-01`,`OLD-CARD-01`,`LEGACY-01` | 平胡 | kPingHu | 2401 | 1 | ① |\n",
        encoding="utf-8",
    )
    from features.fan import hooks as fan_hooks
    fans = fan_hooks.parse_arch_entries(tmp_path)
    assert fans[0].source_cards == ["R-BLOCK-01"]