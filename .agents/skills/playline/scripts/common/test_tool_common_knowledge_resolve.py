# -*- coding: utf-8 -*-
"""knowledge resolve / kb-sync 单元测试（合成知识库，不写真实仓库）。"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "client"))
import client_scope_lib as L  # noqa: E402


def _load(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, HERE / filename)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


R = _load("knowledge_resolve_test", "tool-common-knowledge-resolve.py")


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def _write_yaml(path: Path, data: dict) -> None:
    _write(path, yaml.safe_dump(data, allow_unicode=True, sort_keys=False))


def make_case(tmp_path: Path) -> Path:
    root = tmp_path
    client = root / "client"
    code = client / "assets/42320/script"
    _write(code / "Base.ts", "export class Base {\n    onA(): void {}\n}\n")
    _write(code / "NewCmd.ts", "export class NewCmd {\n    deal(): void {}\n}\n")
    mod = root / "run/42332"
    _write_yaml(mod / "change.yaml", {
        "project_profile": "test",
        "game_info": {
            "game_id": "42332", "client_res_id": "42320",
            "game_key": "testgame", "play_key": "TestPlay",
            "play_mode_id": "42332", "game_name": "Test",
        },
        "project_info": {
            "client_code_root": str(client),
            "knowledge_root_path": str(root / "knowledge"),
            "baseline_game_id": "42320",
            "baseline_client_ref": "BASE",
            "template_client_code": str(client / "assets/42320"),
        },
    })
    ident = L.identity(mod)
    baseline = L.build_index(
        [L.parse_ts((code / "Base.ts").read_text(encoding="utf-8"),
                    "assets/42320/script/Base.ts")],
        ident, {"mode": "git", "ref": "BASE", "prefix": "assets/42320"})
    L.write_json(mod / "blueprint/runtime/client_baseline_index.json", baseline)

    kb = root / "knowledge/frameworks/client/test"
    _write_yaml(kb / "frameworks.yaml", {
        "version": 1, "default_template_id": "10001",
        "templates": {
            "10001": {"template_id": "10001", "name": "base", "extends": None, "layer": "base"},
            "42320": {"template_id": "42320", "name": "base2", "extends": "10001", "layer": "base"},
        },
    })
    base = kb / "10001"
    for i in range(R.EXPECTED_DOMAINS):
        _write(base / ("d%02d.md" % i), "# D%02d\n" % i)
    _write_yaml(base / "kb.yaml", {
        "version": 1, "template_id": "10001", "extends": None,
        "overrides": [], "cards": [],
    })
    capabilities = [
        {"id": "CAP-BASE", "relation": "add", "parent": None,
         "name": "base", "local_card": "d00.md", "code_action": "no-change"},
        {"id": "CAP-FEATURE", "relation": "add", "parent": None,
         "name": "feature", "local_card": "d01.md", "code_action": "no-change"},
    ]
    capabilities += [
        {"id": "CAP-D%02d" % i, "relation": "add", "parent": None,
         "name": "d%02d" % i, "local_card": "d%02d.md" % i, "code_action": "no-change"}
        for i in range(2, R.EXPECTED_DOMAINS)
    ]
    _write_yaml(base / "capability.yaml", {
        "version": 1, "template_id": "10001", "capabilities": capabilities,
    })
    _write_yaml(kb / "42320/kb.yaml", {
        "version": 1, "template_id": "42320", "extends": "10001",
        "overrides": [], "cards": [],
    })
    _write(kb / "42332/client-delta.md", "# delta\n\n§1 test\n")
    _write_yaml(kb / "42332/kb.yaml", {
        "version": 1, "template_id": "42332", "extends": "42320",
        "overrides": [], "cards": ["client-delta.md"],
        "code_policy": {"generated_files": []},
    })
    _write_yaml(kb / "42332/capability.yaml", {
        "version": 1, "template_id": "42332", "extends": "42320",
        "capabilities": [
            {"id": "CAP-BASE", "relation": "override", "parent": "CAP-BASE",
             "name": "base override", "baseline_card": "d00.md",
             "local_card": "client-delta.md",
             "baseline_code": "assets/42320/script/Base.ts#Base",
             "delta_code": "assets/42320/script/Base.ts#Base",
             "guard": "GameID === 42332", "code_action": "edit"},
            {"id": "CAP-NEW", "relation": "extend", "parent": "CAP-FEATURE",
             "name": "new", "local_card": "client-delta.md",
             "delta_code": "assets/42320/script/NewCmd.ts#NewCmd",
             "guard": "GameID === 42332", "code_action": "create"},
        ],
    })
    return mod


def _kinds(gaps: list[dict]) -> set[str]:
    return {g["kind"] for g in gaps}


def test_code_heavy_card_is_reported_not_blocking(tmp_path):
    """代码块占比过高的卡只进 warnings，不产生 gap、不影响 --strict。"""
    mod = make_case(tmp_path)
    heavy = tmp_path / "knowledge/frameworks/client/test/10001/d00.md"
    _write(heavy, "# heavy\n\n```ts\n" + ("const value = 1;\n" * 300) + "```\n")
    result, gaps = R.resolve(mod, strict=False)
    warnings = result.get("warnings") or []
    assert any(w["kind"] == "kb_code_heavy" and w["path"].endswith("d00.md")
               for w in warnings), warnings
    assert not [g for g in gaps if g["kind"] == "kb_code_heavy"]


def test_normal_cards_have_no_code_warning(tmp_path):
    mod = make_case(tmp_path)
    result, _gaps = R.resolve(mod, strict=False)
    assert not [w for w in (result.get("warnings") or []) if w["kind"] == "kb_code_heavy"]


def test_expected_domains_can_come_from_kb_yaml(tmp_path):
    """基础层 kb.yaml 的 expected_domains 优先于代码常量。"""
    mod = make_case(tmp_path)
    path = tmp_path / "knowledge/frameworks/client/test/10001/kb.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    data["expected_domains"] = 99
    _write_yaml(path, data)
    result, gaps = R.resolve(mod, strict=False)
    assert result["summary"]["expected_domains"] == 99
    assert "domain_count_mismatch" in _kinds(gaps)


def test_domain_without_capability_detected(tmp_path):
    """基础卡没有能力登记 → domain_without_capability。"""
    mod = make_case(tmp_path)
    path = tmp_path / "knowledge/frameworks/client/test/10001/capability.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    data["capabilities"] = [c for c in data["capabilities"] if c["id"] != "CAP-D02"]
    _write_yaml(path, data)
    _result, gaps = R.resolve(mod, strict=False)
    assert "domain_without_capability" in _kinds(gaps)


def test_resolve_flat_layers_and_domains(tmp_path):
    mod = make_case(tmp_path)
    result, gaps = R.resolve(mod, strict=False)
    assert [layer["template_id"] for layer in reversed(result["layers"])] == ["10001", "42320", "42332"]
    assert result["summary"]["domains"] == R.EXPECTED_DOMAINS
    assert result["summary"]["delta_cards"] == 1
    assert not gaps
    caps = {c["id"]: c for c in result["capabilities"]}
    assert caps["CAP-BASE"]["owner_layer"] == "42332"
    assert caps["CAP-FEATURE"]["owner_layer"] == "10001"


def test_requirement_id_leak_detected(tmp_path):
    mod = make_case(tmp_path)
    _write(tmp_path / "knowledge/frameworks/client/test/42332/client-delta.md",
           "# delta\n\nAT-ST-001-001 新功能\n")
    _result, gaps = R.resolve(mod, strict=False)
    assert "kb_requirement_id_leak" in _kinds(gaps)


A = _load("client_action_test", HERE.parent / "client" / "tool-client-action.py")


def _snapshot_entry(path: Path) -> dict:
    import hashlib
    return {"sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "symbols": []}


def test_change_check_positive(tmp_path):
    mod = make_case(tmp_path)
    keep = tmp_path / "client/assets/42320/script/Keep.ts"
    _write(keep, "export class Keep {}\n")
    _write_yaml(mod / "blueprint/runtime/client_change_set.yaml", {
        "version": 1, "changes": [
            {"atom": "AT-ST-001-001", "action": "create",
             "change": "add", "target": "assets/42320/script/NewCmd.ts#NewCmd"},
            {"atom": "AT-ST-001-002", "action": "edit",
             "change": "override-baseline", "target": "assets/42320/script/Base.ts#Base"},
            {"atom": "", "action": "no-change",
             "change": "no-change-extension", "target": "assets/42320/script/Keep.ts#Keep"},
        ], "summary": {},
    })
    L.write_json(mod / "land-source/runtime/client_pre_code_snapshot.json", {
        "version": 1,
        "files": {"script/Keep.ts": _snapshot_entry(keep)},
    })
    assert A.change_check(mod) == []


def test_change_check_negative(tmp_path):
    mod = make_case(tmp_path)
    keep = tmp_path / "client/assets/42320/script/Keep.ts"
    _write(keep, "export class Keep {}\n")
    _write_yaml(mod / "blueprint/runtime/client_change_set.yaml", {
        "version": 1, "changes": [
            {"atom": "AT-ST-001-001", "action": "create",
             "change": "add", "target": "assets/42320/script/Missing.ts#Missing"},
            {"atom": "AT-ST-001-002", "action": "delete",
             "change": "delete", "target": "assets/42320/script/Base.ts#Base"},
            {"atom": "", "action": "no-change",
             "change": "no-change-extension", "target": "assets/42320/script/Keep.ts#Keep"},
        ], "summary": {},
    })
    L.write_json(mod / "land-source/runtime/client_pre_code_snapshot.json", {
        "version": 1,
        "files": {"script/Keep.ts": {"sha256": "old", "symbols": []}},
    })
    kinds = {g["kind"] for g in A.change_check(mod)}
    assert {"change_create_missing", "change_delete_not_done", "change_no_change_modified"} <= kinds
