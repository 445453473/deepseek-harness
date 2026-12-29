# -*- coding: utf-8 -*-
"""契约测试：代际提交记录、fail-closed 与按代恢复。"""
from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

SCRIPT = Path(__file__).resolve().parent / "tool-common-analysis.py"
SPEC = importlib.util.spec_from_file_location("tool_common_analysis_generation", SCRIPT)
M = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(M)

FOUR = ("units", "report", "fix_plan", "findings")


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    monkeypatch.setattr(M, "SPCE", tmp_path / "absent-spce.json")
    monkeypatch.setattr(M, "CHANGE", tmp_path / "absent-change.yaml")
    module = tmp_path / "module"
    stage = module / "contract"
    stage.mkdir(parents=True)
    modules = []
    for sid in ("a", "b"):
        (stage / (sid + ".md")).write_text("依据\n", encoding="utf-8")
        modules.append({"id": sid, "files": ["contract/" + sid + ".md"]})
    config = tmp_path / "config.yaml"
    config.write_text(yaml.safe_dump({"stages": {"contract": {
        "stage_dir": "contract", "shards": {"kind": "modules", "modules": modules},
        "checklist": ["核对"]}}}), encoding="utf-8")
    args = SimpleNamespace(stage="contract", module_dir=str(module), config=str(config),
                           layer_config="", code_root="", scope="full", gate=True,
                           allow_p0=False, strict_p0=False)
    assert M.prepare(args) == 0
    return SimpleNamespace(module=module, stage=stage, args=args,
                           analysis=stage / "runtime/analysis",
                           shards=stage / "runtime/analysis/shards")


def _files(ws):
    return {key: ws.analysis / name for key, name in
            (("units", "units.yaml"), ("report", "report.md"),
             ("fix_plan", "fix_plan.md"), ("findings", "findings.json"))}


def _write_shards(ws):
    units = yaml.safe_load((ws.analysis / "units.yaml").read_text(encoding="utf-8"))
    for unit in units["shards"]:
        payload = {"shard": unit["id"], "stage": "contract", "inputs_hash": unit["inputs_hash"],
                   "checked": ["核对"], "unknowns": [], "findings": []}
        (ws.shards / (unit["id"] + ".json")).write_text(
            json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def _merge(ws):
    return M.merge(ws.args)


def _generation(ws):
    return json.loads((ws.analysis / "generation.json").read_text(encoding="utf-8"))


def test_merge_writes_generation_and_check_passes(workspace):
    ws = workspace
    _write_shards(ws)
    assert _merge(ws) == 0
    gen = _generation(ws)
    assert gen["schema"] == 1
    assert gen["scope"] == "full"
    assert re.fullmatch(r"[0-9a-f]{16}", gen["run_id"])
    assert set(gen["files"]) == set(FOUR)
    cfg = M.load_stage("contract", Path(ws.args.config))
    assert gen["config_sha256"] == M.analysis_config_hash(cfg)
    files = _files(ws)
    for key, path in files.items():
        assert gen["files"][key] == M.file_sha256(path)
    assert gen["run_id"] == M.compute_generation_id(gen["scope"], gen["config_sha256"], gen["files"])
    snapshot = ws.analysis / "_generation" / gen["run_id"]
    assert snapshot.is_dir()
    assert {p.name for p in snapshot.iterdir()} == {p.name for p in files.values()}
    assert M.check(ws.args) == 0


def test_half_write_and_legacy_fail_closed(workspace):
    ws = workspace
    _write_shards(ws)
    assert _merge(ws) == 0
    files = _files(ws)

    # 四文件中任一被改：fail-closed，不复用旧结果。
    for key in ("report", "fix_plan"):
        path = files[key]
        original = path.read_bytes()
        path.write_bytes(original + b"\n")
        assert M.check(ws.args) != 0
        check = (ws.analysis / "check.md").read_text(encoding="utf-8")
        assert "摘要不一致" in check or "不一致" in check
        path.write_bytes(original)
    assert M.check(ws.args) == 0

    # 记录自身不匹配：run_id / 文件摘要被篡改。
    gen_path = ws.analysis / "generation.json"
    original_gen = gen_path.read_bytes()
    gen = json.loads(original_gen)
    gen["files"]["report"] = "0" * 64
    gen_path.write_text(json.dumps(gen, ensure_ascii=False), encoding="utf-8")
    assert M.check(ws.args) != 0
    gen = json.loads(original_gen)
    gen["run_id"] = "0" * 16
    gen_path.write_text(json.dumps(gen, ensure_ascii=False), encoding="utf-8")
    assert M.check(ws.args) != 0
    gen_path.write_bytes(original_gen)
    assert M.check(ws.args) == 0

    # 记录缺失（历史无 generation.json）：fail-closed 并提示重新 merge。
    gen_path.unlink()
    assert M.check(ws.args) != 0
    check = (ws.analysis / "check.md").read_text(encoding="utf-8")
    assert "重新 merge" in check or "迁移" in check

    # 旧 results 连 output_sha256 也没有：仍失败（保留既有 output_binding 纵深）。
    findings = files["findings"]
    data = json.loads(findings.read_text(encoding="utf-8"))
    data.pop("output_sha256", None)
    findings.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    assert M.check(ws.args) != 0


def test_prepare_invalidates_until_merge_recommits(workspace):
    ws = workspace
    _write_shards(ws)
    assert _merge(ws) == 0
    old = _generation(ws)
    assert (ws.analysis / "_generation" / old["run_id"]).is_dir()

    # 再次 prepare 会重写清单（改 units）：先失效当前代，check 必须失败。
    assert M.prepare(ws.args) == 0
    assert not (ws.analysis / "generation.json").exists()
    assert (ws.analysis / "generation.pending.json").exists()
    assert M.check(ws.args) != 0
    snapshot = ws.analysis / "_generation" / old["run_id"]
    assert {p.name for p in snapshot.iterdir()} == set(_files(ws)[key].name for key in FOUR)

    assert _merge(ws) == 0
    assert (ws.analysis / "generation.json").exists()
    assert not (ws.analysis / "generation.pending.json").exists()
    new = _generation(ws)
    assert new["run_id"] != old["run_id"]
    assert M.check(ws.args) == 0


def test_select_targeted_invalidates_generation(workspace):
    ws = workspace
    _write_shards(ws)
    assert _merge(ws) == 0
    assert M.check(ws.args) == 0
    gen = _generation(ws)
    snapshot = ws.analysis / "_generation" / gen["run_id"]
    assert {p.name for p in snapshot.iterdir()} == set(_files(ws)[key].name for key in FOUR)
    ws.args.shard = "a"
    assert M.select_targeted(ws.args) == 0
    assert not (ws.analysis / "generation.json").exists()
    assert (ws.analysis / "generation.pending.json").exists()
    assert M.check(ws.args) != 0


def test_merge_keeps_two_generation_snapshots(workspace):
    ws = workspace
    root = ws.analysis / "_generation"
    root.mkdir(parents=True, exist_ok=True)
    for name in ("aaaaaaaaaaaaaaaa", "bbbbbbbbbbbbbbbb", "cccccccccccccccc"):
        folder = root / name
        folder.mkdir()
        (folder / "units.yaml").write_text(name, encoding="utf-8")
    (ws.analysis / "generation.json").write_text(
        json.dumps({"run_id": "cccccccccccccccc"}), encoding="utf-8")
    M.prune_generation_snapshots({"analysis": ws.analysis}, {"cccccccccccccccc"})
    kept = {path.name for path in root.iterdir() if path.is_dir()}
    assert "cccccccccccccccc" in kept
    assert len(kept) <= 2
    assert "aaaaaaaaaaaaaaaa" not in kept


def test_recover_two_generations(workspace):
    ws = workspace
    _write_shards(ws)
    assert _merge(ws) == 0
    gen_a = _generation(ws)
    files = _files(ws)
    bytes_a = {key: path.read_bytes() for key, path in files.items()}
    snapshot_a = ws.analysis / "_generation" / gen_a["run_id"]
    assert {p.name for p in snapshot_a.iterdir()} == {p.name for p in files.values()}

    # 第二次 prepare 改清单后重新 merge，产出第二代 genB。
    assert M.prepare(ws.args) == 0
    assert _merge(ws) == 0
    gen_b = _generation(ws)
    assert gen_b["run_id"] != gen_a["run_id"]
    bytes_b = {key: path.read_bytes() for key, path in files.items()}
    snapshot_b = ws.analysis / "_generation" / gen_b["run_id"]
    assert snapshot_b.is_dir()
    assert bytes_b["units"] != bytes_a["units"]

    # 恢复到上一代 genA。
    ws.args.recover = gen_a["run_id"]
    assert M.merge(ws.args) == 0
    ws.args.recover = ""
    assert _generation(ws)["run_id"] == gen_a["run_id"]
    for key, path in files.items():
        assert path.read_bytes() == bytes_a[key]
    assert M.check(ws.args) == 0

    # 再恢复到 genB。
    ws.args.recover = gen_b["run_id"]
    assert M.merge(ws.args) == 0
    ws.args.recover = ""
    assert _generation(ws)["run_id"] == gen_b["run_id"]
    for key, path in files.items():
        assert path.read_bytes() == bytes_b[key]
    assert M.check(ws.args) == 0

    # 缺快照：报错不猜，当前代保持不变。
    ws.args.recover = "0" * 16
    assert M.merge(ws.args) == 1
    ws.args.recover = ""
    assert _generation(ws)["run_id"] == gen_b["run_id"]
    assert M.check(ws.args) == 0


def test_recover_verify_failure_rolls_back(workspace):
    ws = workspace
    _write_shards(ws)
    assert _merge(ws) == 0
    gen_a = _generation(ws)
    files = _files(ws)
    bytes_a = {key: path.read_bytes() for key, path in files.items()}

    assert M.prepare(ws.args) == 0
    assert _merge(ws) == 0
    gen_b = _generation(ws)
    assert gen_b["run_id"] != gen_a["run_id"]

    before = {key: path.read_bytes() for key, path in files.items()}
    gen_before = (ws.analysis / "generation.json").read_bytes()
    config = Path(ws.args.config)
    original_config = config.read_bytes()

    # 配置已变：恢复 genA 时 verify_generation 会因 findings 同代配置不一致而失败。
    data = yaml.safe_load(original_config)
    data["stages"]["contract"]["report_title"] = "变更后的标题"
    config.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    pre_rc = M.check(ws.args)
    assert pre_rc != 0

    ws.args.recover = gen_a["run_id"]
    assert M.merge(ws.args) != 0
    ws.args.recover = ""
    # 回滚：四文件与当前 generation.json 均保持恢复前状态，且不产生 pending。
    for key, path in files.items():
        assert path.read_bytes() == before[key]
    assert (ws.analysis / "generation.json").read_bytes() == gen_before
    assert not (ws.analysis / "generation.pending.json").exists()
    # check 与恢复前一致（不减分）。
    assert M.check(ws.args) == pre_rc

    # 恢复配置后可继续从备份重试：先 check 回到通过，再成功恢复 genA。
    config.write_bytes(original_config)
    assert M.check(ws.args) == 0
    ws.args.recover = gen_a["run_id"]
    assert M.merge(ws.args) == 0
    ws.args.recover = ""
    assert _generation(ws)["run_id"] == gen_a["run_id"]
    for key, path in files.items():
        assert path.read_bytes() == bytes_a[key]
    assert M.check(ws.args) == 0


def test_recover_rejects_snapshot_under_wrong_generation_id(workspace):
    ws = workspace
    _write_shards(ws)
    assert _merge(ws) == 0
    gen = _generation(ws)
    wrong = "0" * 16 if gen["run_id"] != "0" * 16 else "1" * 16
    source = ws.analysis / "_generation" / gen["run_id"]
    target = ws.analysis / "_generation" / wrong
    target.mkdir()
    for path in source.iterdir():
        (target / path.name).write_bytes(path.read_bytes())
    before = {key: path.read_bytes() for key, path in _files(ws).items()}
    record = (ws.analysis / "generation.json").read_bytes()
    ws.args.recover = wrong
    assert M.merge(ws.args) != 0
    assert {key: path.read_bytes() for key, path in _files(ws).items()} == before
    assert (ws.analysis / "generation.json").read_bytes() == record


def test_concurrent_external_change_before_record_is_detected(workspace, monkeypatch):
    ws = workspace
    _write_shards(ws)
    original = M.os.replace

    def tamper(source, destination):
        result = original(source, destination)
        if Path(destination).name == "findings.json":
            report = ws.analysis / "report.md"
            report.write_text(report.read_text(encoding="utf-8") + "外部篡改\n", encoding="utf-8")
        return result

    monkeypatch.setattr(M.os, "replace", tamper)
    assert M.merge(ws.args) != 0
    assert not (ws.analysis / "generation.json").exists()
    monkeypatch.setattr(M.os, "replace", original)
    assert M.check(ws.args) != 0


def test_incomplete_old_snapshot_blocks_prepare_without_changing_units(workspace):
    ws = workspace
    _write_shards(ws)
    assert _merge(ws) == 0
    gen = _generation(ws)
    snapshot = ws.analysis / "_generation" / gen["run_id"]
    (snapshot / "report.md").unlink()
    before = (ws.analysis / "units.yaml").read_bytes()
    assert M.prepare(ws.args) != 0
    assert (ws.analysis / "units.yaml").read_bytes() == before
    assert (ws.analysis / "generation.json").is_file()


@pytest.mark.parametrize("pending", [False, True])
def test_recover_blocks_if_current_snapshot_is_incomplete(workspace, pending):
    ws = workspace
    _write_shards(ws)
    assert _merge(ws) == 0
    old = _generation(ws)["run_id"]
    assert M.prepare(ws.args) == 0
    assert _merge(ws) == 0
    current = _generation(ws)["run_id"]
    if pending:
        ws.args.shard = "a"
        assert M.select_targeted(ws.args) == 0
    (ws.analysis / "_generation" / current / "report.md").unlink()
    before = {key: path.read_bytes() for key, path in _files(ws).items()}
    record = ws.analysis / ("generation.pending.json" if pending else "generation.json")
    before_record = record.read_bytes()
    ws.args.recover = old
    assert M.merge(ws.args) != 0
    assert {key: path.read_bytes() for key, path in _files(ws).items()} == before
    assert record.read_bytes() == before_record


def test_recover_blocks_on_snapshot_io_failure(workspace, monkeypatch):
    ws = workspace
    _write_shards(ws)
    assert _merge(ws) == 0
    old = _generation(ws)["run_id"]
    assert M.prepare(ws.args) == 0
    assert _merge(ws) == 0
    before = {key: path.read_bytes() for key, path in _files(ws).items()}
    before_record = (ws.analysis / "generation.json").read_bytes()
    monkeypatch.setattr(M, "snapshot_generation", lambda *args: (_ for _ in ()).throw(OSError("模拟备份失败")))
    ws.args.recover = old
    assert M.merge(ws.args) != 0
    assert {key: path.read_bytes() for key, path in _files(ws).items()} == before
    assert (ws.analysis / "generation.json").read_bytes() == before_record


def test_merge_preserves_pending_generation_when_snapshot_is_incomplete(workspace):
    ws = workspace
    _write_shards(ws)
    assert _merge(ws) == 0
    old = _generation(ws)["run_id"]
    assert M.prepare(ws.args) == 0
    (ws.analysis / "_generation" / old / "report.md").unlink()
    before = {key: path.read_bytes() for key, path in _files(ws).items()}
    pending = ws.analysis / "generation.pending.json"
    before_pending = pending.read_bytes()
    assert _merge(ws) != 0
    assert {key: path.read_bytes() for key, path in _files(ws).items()} == before
    assert pending.read_bytes() == before_pending
    assert not (ws.analysis / "generation.json").exists()


def test_merge_rejects_incomplete_new_generation_snapshot(workspace, monkeypatch):
    ws = workspace
    _write_shards(ws)
    original = M.snapshot_generation

    def incomplete(paths, run_id):
        snapshot = original(paths, run_id)
        (snapshot / "report.md").unlink()
        return snapshot

    monkeypatch.setattr(M, "snapshot_generation", incomplete)
    assert _merge(ws) != 0
    assert not (ws.analysis / "generation.json").exists()


def test_pending_snapshot_failure_blocks_further_targeted_selection(workspace):
    ws = workspace
    _write_shards(ws)
    assert _merge(ws) == 0
    old = _generation(ws)["run_id"]
    ws.args.shard = "a"
    assert M.select_targeted(ws.args) == 0
    (ws.analysis / "_generation" / old / "report.md").unlink()
    before = (ws.analysis / "units.yaml").read_bytes()
    result = (ws.shards / "b.json").read_bytes()
    ws.args.shard = "b"
    assert M.select_targeted(ws.args) != 0
    assert (ws.analysis / "units.yaml").read_bytes() == before
    assert (ws.shards / "b.json").read_bytes() == result


def test_recover_with_missing_pending_snapshot_does_not_create_one(workspace):
    ws = workspace
    _write_shards(ws)
    assert _merge(ws) == 0
    old = _generation(ws)["run_id"]
    assert M.prepare(ws.args) == 0
    assert _merge(ws) == 0
    current = _generation(ws)["run_id"]
    ws.args.shard = "a"
    assert M.select_targeted(ws.args) == 0
    snapshot = ws.analysis / "_generation" / current
    for entry in snapshot.iterdir():
        entry.unlink()
    snapshot.rmdir()
    before = {key: path.read_bytes() for key, path in _files(ws).items()}
    ws.args.recover = old
    assert M.merge(ws.args) != 0
    assert not snapshot.exists()
    assert {key: path.read_bytes() for key, path in _files(ws).items()} == before
