import json
import importlib.util
import subprocess
import sys
from pathlib import Path

import yaml


SCRIPT = Path(__file__).with_name("prepare_unit_input.py")
MERGE_SPEC = importlib.util.spec_from_file_location("merge_unit_freshness", SCRIPT.with_name("merge_unit_routes.py"))
MERGE = importlib.util.module_from_spec(MERGE_SPEC)
MERGE_SPEC.loader.exec_module(MERGE)


HLD = ("## 需求承接\n| 原卡 ID | 承接端 | 协议处置 | 消息 | 依据 |\n| --- | --- | --- | --- | --- |\n"
       "| R-TEST-01 | both | 仅展示 | MsgTest | 已冻结 |\n"
       "## 协议冻结\n| 消息 | XYID | 方向 | 层 | 角色 | 字段 |\n| --- | --- | --- | --- | --- | --- |\n"
       "| MsgTest | 1001 | S→C | ② | state | value |\n")


def fixture_module(tmp_path):
    module = tmp_path / "module"
    spec = module / "brief"
    (spec / "stages" / "子目录").mkdir(parents=True)
    (spec / "source_manifest.json").write_text(json.dumps({
        "version": 2, "files": [{"path": "子目录/阶段.md"}]
    }), encoding="utf-8")
    stage = spec / "stages" / "子目录" / "阶段.md"
    stage.write_text("# ST-001 阶段\n#### R-TEST-01 判定\n- **条件**：\n  | 值 | 结果 |\n  | --- | --- |\n  | 甲 | 是 |\n- **服务端职责**：裁决\n", encoding="utf-8")
    arch = module / "contract" / "runtime"
    arch.mkdir(parents=True)
    hld = module / "contract/hld_proto.md"
    hld.write_text(HLD, encoding="utf-8")
    (module / "contract/hld_flow.md").write_text("# 流程\n", encoding="utf-8")
    (module / "contract/hld_config.md").write_text("# 配置\n", encoding="utf-8")
    (module / "contract/hld_fan.md").write_text("# 番型\n", encoding="utf-8")
    (module / "contract/hld_define.md").write_text("# 约定\n", encoding="utf-8")
    (arch / "baseline_manifest.yaml").write_text("version: 1\n", encoding="utf-8")
    return module, stage, hld


def run(module):
    return subprocess.run([sys.executable, str(SCRIPT), "--module-dir", str(module),
                           "--chunk-size", "1"], capture_output=True, text=True, encoding="utf-8")


def test_original_cards_and_binding_are_sliced_without_renumbering(tmp_path):
    module, _, _ = fixture_module(tmp_path)
    result = run(module)
    assert result.returncode == 0, result.stdout + result.stderr
    root = module / "blueprint" / "runtime" / "unit_input"
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    atom = json.loads((root / "chunk_01.json").read_text(encoding="utf-8"))["atoms"][0]
    assert manifest["version"] == 4
    assert atom["id"] == "R-TEST-01"
    assert atom["path"] == "子目录/阶段.md"
    assert atom["stage"] == "ST-001"
    assert "| 甲 | 是 |" in atom["text"]
    assert atom["registry"] == ["MsgTest"]
    assert atom["hld_duty"] == ["both"]
    assert atom["hld_disposition"] == ["仅展示"]
    assert atom["hld_evidence"] == ["已冻结"]
    assert run(module).returncode == 0


def test_missing_binding_fails_and_stale_input_rebuilds_without_keeping_routes(tmp_path):
    module, stage, bindings = fixture_module(tmp_path)
    bindings.unlink()
    assert run(module).returncode != 0
    assert not (module / "blueprint").exists()
    bindings.write_text(HLD, encoding="utf-8")
    assert run(module).returncode == 0
    chunk = module / "blueprint/runtime/unit_input/chunk_01.json"
    routes = module / "blueprint/runtime/unit_routes"
    routes.mkdir()
    (routes / "chunk_01.yaml").write_text("input_sha256: old\n", encoding="utf-8")
    stage.write_text(stage.read_text(encoding="utf-8").replace("裁决", "变更"), encoding="utf-8")
    result = run(module)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "rebuilt=1" in result.stdout
    assert "变更" in chunk.read_text(encoding="utf-8")
    assert not (routes / "chunk_01.yaml").exists()


def test_mismatched_arch_binding_fails(tmp_path):
    module, _, bindings = fixture_module(tmp_path)
    bindings.write_text(HLD.replace("R-TEST-01", "R-OTHER-01"), encoding="utf-8")
    result = run(module)
    assert result.returncode != 0
    assert "原卡" in result.stdout
    assert not (module / "blueprint").exists()


def test_route_requires_current_input_fingerprint(tmp_path):
    module, stage, _ = fixture_module(tmp_path)
    assert run(module).returncode == 0
    runtime = module / "blueprint/runtime"
    manifest = json.loads((runtime / "unit_input/manifest.json").read_text(encoding="utf-8"))
    routes = runtime / "unit_routes"
    routes.mkdir()
    path = routes / "chunk_01.yaml"
    path.write_text(yaml.safe_dump({"input_sha256": manifest["chunks"][0]["input_sha256"], "atoms": {"R-TEST-01": ["UNIT-S-PLAY"]}}), encoding="utf-8")
    assert MERGE.check_input_freshness(module, manifest, tmp_path) == []
    path.write_text("input_sha256: old\n", encoding="utf-8")
    assert "过期" in MERGE.check_input_freshness(module, manifest, tmp_path)[0]
    path.write_text(yaml.safe_dump({"input_sha256": manifest["chunks"][0]["input_sha256"], "atoms": {"R-TEST-01": ["UNIT-S-PLAY"]}}), encoding="utf-8")
    stage.write_text(stage.read_text(encoding="utf-8").replace("裁决", "变化"), encoding="utf-8")
    assert "变化" in MERGE.check_input_freshness(module, manifest, tmp_path)[0]


def test_hld_change_invalidates_existing_routes(tmp_path):
    module, _, hld = fixture_module(tmp_path)
    assert run(module).returncode == 0
    runtime = module / "blueprint/runtime"
    manifest = json.loads((runtime / "unit_input/manifest.json").read_text(encoding="utf-8"))
    routes = runtime / "unit_routes"
    routes.mkdir()
    (routes / "chunk_01.yaml").write_text(yaml.safe_dump({"input_sha256": manifest["chunks"][0]["input_sha256"], "atoms": {"R-TEST-01": ["UNIT-S-PLAY"]}}), encoding="utf-8")
    assert not MERGE.check_input_freshness(module, manifest, tmp_path)
    hld.write_text(HLD.replace("已冻结", "依据更新"), encoding="utf-8")
    assert MERGE.check_input_freshness(module, manifest, tmp_path)
    hld.write_text(HLD, encoding="utf-8")
    (module / "contract/hld_flow.md").write_text("# 流程更新\n", encoding="utf-8")
    assert MERGE.check_input_freshness(module, manifest, tmp_path)
    (module / "contract/hld_flow.md").write_text("# 流程\n", encoding="utf-8")
    (module / "contract/hld_config.md").write_text("# 配置更新\n", encoding="utf-8")
    assert MERGE.check_input_freshness(module, manifest, tmp_path)
    (module / "contract/hld_config.md").write_text("# 配置\n", encoding="utf-8")
    (module / "contract/hld_fan.md").write_text("# 番型更新\n", encoding="utf-8")
    assert MERGE.check_input_freshness(module, manifest, tmp_path)
    (module / "contract/hld_fan.md").write_text("# 番型\n", encoding="utf-8")
    (module / "contract/hld_define.md").write_text("# 约定更新\n", encoding="utf-8")
    assert MERGE.check_input_freshness(module, manifest, tmp_path)
    (module / "contract/hld_define.md").write_text("# 约定\n", encoding="utf-8")
    (module / "contract/runtime/baseline_manifest.yaml").write_text("version: 2\n", encoding="utf-8")
    assert MERGE.check_input_freshness(module, manifest, tmp_path)


def test_routed_card_replaces_stale_no_code_and_restores_messages():
    result = MERGE.apply_route({"no_code": "旧处置", "registry": [], "units": []},
                               ["UNIT-S-PLAY"], ["MsgTest"])
    assert result == {"registry": ["MsgTest"], "units": ["UNIT-S-PLAY"]}


def test_route_chunk_requires_nonempty_unique_decision_and_own_cards():
    expected = {"R-TEST-01"}
    assert MERGE.validate_route_chunk({"atoms": {"R-TEST-01": ["UNIT-S-PLAY"]}}, expected, "chunk_01") == []
    assert MERGE.validate_route_chunk({"no_code": {"R-TEST-01": "沿用基线"}}, expected, "chunk_01") == []
    assert MERGE.validate_route_chunk({"atoms": {"R-TEST-01": []}}, expected, "chunk_01")
    assert MERGE.validate_route_chunk({"atoms": {"R-OTHER-01": ["UNIT-S-PLAY"]}}, expected, "chunk_01")
    assert MERGE.validate_route_chunk({"atoms": {"R-TEST-01": ["UNIT-S-PLAY"]}, "no_code": {"R-TEST-01": "沿用"}}, expected, "chunk_01")


def test_multiple_cards_and_many_messages_keep_hld_provenance(tmp_path):
    module, stage, hld = fixture_module(tmp_path)
    stage.write_text(stage.read_text(encoding="utf-8") + "\n#### R-TEST-02 规则\n- **服务端职责**：处理\n", encoding="utf-8")
    hld.write_text(
        "| 原卡 ID | 承接端 | 协议处置 | 消息 | 依据 |\n| --- | --- | --- | --- | --- |\n"
        "| R-TEST-01,R-TEST-02 | both | 仅展示 | MsgA,MsgB | 共同承接 |\n\n"
        "| 消息 | XYID | 方向 | 层 | 角色 | 字段 |\n| --- | --- | --- | --- | --- | --- |\n"
        "| MsgA | 1 | S→C | ② | state | value |\n| MsgB | 2 | S→C | ② | state | value |\n", encoding="utf-8")
    assert run(module).returncode == 0
    root = module / "blueprint/runtime/unit_input"
    records = [json.loads((root / f"chunk_0{i}.json").read_text(encoding="utf-8"))["atoms"][0] for i in (1, 2)]
    assert {row["id"] for row in records} == {"R-TEST-01", "R-TEST-02"}
    assert all(row["registry"] == ["MsgA", "MsgB"] and row["hld_evidence"] == ["共同承接"] for row in records)
