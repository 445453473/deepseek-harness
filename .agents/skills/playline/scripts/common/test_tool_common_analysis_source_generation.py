# -*- coding: utf-8 -*-
"""land-source 源码变化的片级增量复核契约：只失效归属该源码的分片，其余 kept。"""
from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import yaml

_SPEC = importlib.util.spec_from_file_location(
    "analysis_source_generation", Path(__file__).with_name("tool-common-analysis.py"))
M = importlib.util.module_from_spec(_SPEC)
assert _SPEC and _SPEC.loader
_SPEC.loader.exec_module(M)

DD_REF = {"dd_alpha": "blueprint/server/dd_alpha.md#Alpha",
          "dd_beta": "blueprint/server/dd_beta.md#Beta"}
ASSIGN = {"dd_alpha": ["src/game_alpha/a.cpp"], "dd_beta": ["src/game_alpha/b.cpp"]}


def _setup(tmp_path, monkeypatch):
    monkeypatch.setattr(M, "ROOT", tmp_path)
    monkeypatch.setattr(M, "SPCE", tmp_path / "req/xc_spce_info.json")
    monkeypatch.setattr(M, "CHANGE", tmp_path / "missing-change.yaml")
    monkeypatch.setattr(M, "layout_path", lambda *a, **k: None)
    project = tmp_path / "module"
    server = project / "blueprint/server"
    server.mkdir(parents=True)
    (server / "dd_alpha.md").write_text("### Alpha\n", encoding="utf-8")
    (server / "dd_beta.md").write_text("### Beta\n", encoding="utf-8")
    (server / "units.yaml").write_text("units: []\n", encoding="utf-8")
    bindings = project / "blueprint/runtime/bindings.yaml"
    bindings.parent.mkdir(parents=True)
    bindings.write_text("bindings: {}\n", encoding="utf-8")
    code = tmp_path / "code"
    for name in ("a.cpp", "b.cpp"):
        path = code / "src/game_alpha" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("int %s = 1;\nint %s2 = 2;\n" % (name[0], name[0]), encoding="utf-8")
    (project / "change.yaml").write_text(yaml.safe_dump({
        "game_info": {"game_id": "123", "logic_series": "alpha", "logic_game": "example"}}), encoding="utf-8")
    args = SimpleNamespace(stage="land-source", module_dir=str(project), config=str(M.DEFAULT_CONFIG),
                           layer_config="", code_root=str(code), scope="full", gate=True,
                           allow_p0=False, strict_p0=True, shard="", analysis_dir="")
    return M, project, code, args


def _publish(project, args, findings_by_shard=None):
    assert M.prepare(args) == 0
    runtime = project / "land-source/runtime/analysis"
    units = yaml.safe_load((runtime / "units.yaml").read_text(encoding="utf-8"))
    (project / "land-source/runtime/source_slices.yaml").write_text(
        yaml.safe_dump({"slices": {sid: list(files) for sid, files in ASSIGN.items()}}), encoding="utf-8")
    for unit in units["shards"]:
        sid = unit["id"]
        result = {"shard": sid, "stage": "land-source", "inputs_hash": unit["inputs_hash"],
                  "checked": units["checklist"], "unknowns": [],
                  "findings": list((findings_by_shard or {}).get(sid, [])),
                  "checked_files": list(ASSIGN[sid]),
                  "source_map": [{"file": f, "status": "mapped", "dd_refs": [DD_REF[sid]]}
                                 for f in ASSIGN[sid]]}
        (runtime / "shards" / (sid + ".json")).write_text(
            json.dumps(result, ensure_ascii=False), encoding="utf-8")
    return runtime, units


def _units(runtime):
    return yaml.safe_load((runtime / "units.yaml").read_text(encoding="utf-8"))


def _by_id(units):
    return {row["id"]: row for row in units["shards"]}


def _targeted(project, args, sid, source, new_finding=True):
    """对单个分片做源码定点复核：源码作候选、真实行号。"""
    args.shard = sid
    assert M.select_targeted(args) == 0
    live = _by_id(_units(project / "land-source/runtime/analysis"))[sid]
    plan_path = project / ("plan-" + sid + ".json")
    review_path = project / ("review-" + sid + ".json")
    args.plan, args.review = str(plan_path), str(review_path)
    plan = {"scope": "核对源码变化", "symbols": ["接口"],
            "repairs": [{"requirement_id": "R-IF-01", "interface": "接口"}],
            "candidate_files": [live["shard_inputs"][0], str(source)],
            "finding_indexes": [], "unknown_indexes": [], "impact_confirmed": True,
            "previous_sha256": M.file_sha256(Path(live["previous_output"]))}
    plan_path.write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
    assert M.targeted_snapshot(args) == 0
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    review = {"plan_sha256": M.file_sha256(plan_path), "inputs_hash": plan["inputs_hash"],
              "finding_decisions": [], "unknown_decisions": [], "dependency_files": []}
    if new_finding:
        review["new_findings"] = [{"kind": "code", "severity": "P2", "atom_id": "",
                                   "detail": "源码核对无新增缺口", "evidence": str(source) + ":2"}]
    review_path.write_text(json.dumps(review, ensure_ascii=False), encoding="utf-8")
    assert M.targeted(args) == 0


def test_change_targets_only_owner_shard_and_targeted_leaves_other_shard(tmp_path, monkeypatch):
    module, project, code, args = _setup(tmp_path, monkeypatch)
    runtime, _ = _publish(project, args)
    assert M.merge(args) == 0
    assert M.check(args) == 0
    beta_before = (runtime / "shards" / "dd_beta.json").read_bytes()

    a_source = code / "src/game_alpha/a.cpp"
    a_source.write_text("int a = 99;\nint a2 = 2;\n", encoding="utf-8")
    assert M.prepare(args) == 0
    units = _by_id(_units(runtime))
    assert units["dd_alpha"]["source_review"] is True
    assert "dd_alpha" in _units(runtime)["stale"]
    assert units["dd_beta"]["source_review"] is False
    assert "dd_beta" in _units(runtime)["kept"]
    assert M.merge(args) != 0
    assert M.check(args) != 0

    _targeted(project, args, "dd_alpha", a_source)
    assert (runtime / "shards" / "dd_beta.json").read_bytes() == beta_before
    assert M.merge(args) == 0
    assert M.check(args) == 0


def test_source_unchanged_reprepare_keeps_both_shards(tmp_path, monkeypatch, capsys):
    module, project, code, args = _setup(tmp_path, monkeypatch)
    runtime, _ = _publish(project, args)
    assert M.merge(args) == 0
    assert M.check(args) == 0

    capsys.readouterr()
    assert M.prepare(args) == 0
    assert "SOURCE-REVIEW" not in capsys.readouterr().out
    units = _units(runtime)
    assert sorted(units["kept"]) == ["dd_alpha", "dd_beta"]
    assert units["stale"] == []
    assert M.merge(args) == 0
    assert M.check(args) == 0


def test_new_source_file_is_conservatively_reviewed(tmp_path, monkeypatch):
    module, project, code, args = _setup(tmp_path, monkeypatch)
    runtime, _ = _publish(project, args)
    assert M.merge(args) == 0
    assert M.check(args) == 0

    (code / "src/game_alpha/c.cpp").write_text("int c = 0;\n", encoding="utf-8")
    assert M.prepare(args) == 0
    units = _units(runtime)
    assert units["stale"] == ["dd_alpha", "dd_beta"]
    assert all(_by_id(units)[sid]["source_review"] is True for sid in ("dd_alpha", "dd_beta"))
    assert M.merge(args) != 0
    assert M.check(args) != 0


def test_deleted_source_file_targets_owner_and_still_fails(tmp_path, monkeypatch):
    module, project, code, args = _setup(tmp_path, monkeypatch)
    runtime, _ = _publish(project, args)
    assert M.merge(args) == 0
    assert M.check(args) == 0

    (code / "src/game_alpha/a.cpp").unlink()
    assert M.prepare(args) == 0
    units = _units(runtime)
    assert "dd_alpha" in units["stale"]
    assert _by_id(units)["dd_alpha"]["source_review"] is True
    assert "dd_beta" in units["kept"]
    assert M.merge(args) != 0
    assert M.check(args) != 0


def test_source_change_preserves_old_p0_after_targeted(tmp_path, monkeypatch):
    module, project, code, args = _setup(tmp_path, monkeypatch)
    p0 = [{"kind": "design", "severity": "P0", "detail": "旧P0", "fixable": True,
           "suggest": "修", "evidence": "blueprint/server/dd_alpha.md:1"}]
    runtime, _ = _publish(project, args, findings_by_shard={"dd_alpha": p0})
    assert M.merge(args) != 0  # P0 未清

    a_source = code / "src/game_alpha/a.cpp"
    a_source.write_text("int a = 99;\nint a2 = 2;\n", encoding="utf-8")
    assert M.prepare(args) == 0
    _targeted(project, args, "dd_alpha", a_source, new_finding=False)
    result = json.loads((runtime / "shards" / "dd_alpha.json").read_text(encoding="utf-8"))
    assert [f["detail"] for f in result["findings"]] == ["旧P0"]
    assert result["findings"][0]["severity"] == "P0"
    assert M.merge(args) != 0  # 未复核的旧 P0 仍在，仍阻断


def test_source_review_full_rewrite_rejected_until_targeted(tmp_path, monkeypatch):
    """P0 反例：仅源码变化 → source_review=True 且 previous_output 为空时，
    无 targeted_receipt 的整篇写入必须被 merge/full_rewrite_issue 拒绝，且不能刷新旧结果快照。"""
    module, project, code, args = _setup(tmp_path, monkeypatch)
    p0 = [{"kind": "design", "severity": "P0", "detail": "旧P0", "fixable": True,
           "suggest": "修", "evidence": "blueprint/server/dd_alpha.md:1"}]
    runtime, _ = _publish(project, args, findings_by_shard={"dd_alpha": p0})
    assert M.merge(args) != 0  # 旧 P0 未清
    shard_path = runtime / "shards" / "dd_alpha.json"
    old_bytes = shard_path.read_bytes()
    old_digest = hashlib.sha256(old_bytes).hexdigest()

    a_source = code / "src/game_alpha/a.cpp"
    a_source.write_text("int a = 99;\nint a2 = 2;\n", encoding="utf-8")
    assert M.prepare(args) == 0
    unit = _by_id(_units(runtime))["dd_alpha"]
    assert unit["source_review"] is True
    assert unit["previous_output"] == ""
    assert shard_path.is_file()
    assert unit["result_sha256"] == old_digest

    # 模拟“首次分析”误判后直接整篇写：无 targeted_receipt。
    data = json.loads(old_bytes)
    data["findings"] = data["findings"] + [{"kind": "code", "severity": "P2", "atom_id": "",
                                            "detail": "整篇重写", "evidence": str(a_source) + ":2"}]
    shard_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    # full_rewrite_issue 必须拦下，merge 拒绝且不把旧结果快照刷成整篇写入的哈希。
    assert M.full_rewrite_issue(unit, data, shard_path)
    assert M.merge(args) != 0
    assert _by_id(_units(runtime))["dd_alpha"]["result_sha256"] == old_digest

    # 被拒写入不生效：恢复旧结果后走正确的 select-targeted → targeted 闭环。
    shard_path.write_bytes(old_bytes)
    _targeted(project, args, "dd_alpha", a_source, new_finding=False)
    after = _by_id(_units(runtime))["dd_alpha"]
    assert after["source_review"] is False
    result = json.loads(shard_path.read_text(encoding="utf-8"))
    assert [f["detail"] for f in result["findings"]] == ["旧P0"]  # 旧 P0 保留
    assert M.full_rewrite_issue(after, result, shard_path) == ""  # 定点复核闭环不再拦源码变化
    assert M.merge(args) != 0  # 仍仅因未复核的旧 P0 阻断
    assert M.check(args) != 0


def test_change_two_shards_requires_both_reviews(tmp_path, monkeypatch):
    module, project, code, args = _setup(tmp_path, monkeypatch)
    runtime, _ = _publish(project, args)
    assert M.merge(args) == 0
    assert M.check(args) == 0

    a_source = code / "src/game_alpha/a.cpp"
    b_source = code / "src/game_alpha/b.cpp"
    a_source.write_text("int a = 99;\nint a2 = 2;\n", encoding="utf-8")
    b_source.write_text("int b = 99;\nint b2 = 2;\n", encoding="utf-8")
    assert M.prepare(args) == 0
    units = _units(runtime)
    assert sorted(units["stale"]) == ["dd_alpha", "dd_beta"]
    assert M.merge(args) != 0

    _targeted(project, args, "dd_alpha", a_source)
    assert M.merge(args) != 0  # B 未复核仍阻断
    _targeted(project, args, "dd_beta", b_source)
    assert M.merge(args) == 0
    assert M.check(args) == 0


def test_missing_stale_archive_accepts_registered_shard(tmp_path):
    current = tmp_path / "config.json"
    body = {"shard": "config", "findings": [{"detail": "保留"}],
            "targeted_receipt": {"previous_sha256": "abc"}}
    current.write_text(json.dumps(body, ensure_ascii=False), encoding="utf-8")
    digest = hashlib.sha256(current.read_bytes()).hexdigest()
    missing = tmp_path / "shards" / "_stale" / "config.json"
    unit = {"id": "config", "previous_output": str(missing), "result_sha256": digest,
            "dependency_scope": "declared"}
    assert M.full_rewrite_issue(unit, body, current) == ""
    assert M.retire_missing_stale_previous(str(missing), unit, current) == ""

    swapped = dict(unit, result_sha256="0" * 64)
    assert "无法确认" in M.full_rewrite_issue(swapped, body, current)
    assert M.retire_missing_stale_previous(str(missing), swapped, current) == str(missing)

    elsewhere = tmp_path / "other" / "config.json"
    kept = dict(unit, previous_output=str(elsewhere))
    assert "无法确认" in M.full_rewrite_issue(kept, body, current)
