# -*- coding: utf-8 -*-
"""详设首次分析及定点复核的隔离契约。"""
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
import yaml

_SPEC = importlib.util.spec_from_file_location("analysis_targeted_lifecycle", Path(__file__).with_name("tool-common-analysis.py"))
M = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(M)


@pytest.fixture
def run(tmp_path, monkeypatch):
    monkeypatch.setattr(M, "SPCE", tmp_path / "absent-spce.json")
    monkeypatch.setattr(M, "CHANGE", tmp_path / "absent-change.yaml")
    module = tmp_path / "module"
    server = module / "3-design/server"
    server.mkdir(parents=True)
    for name in ("a", "b"):
        (server / ("dd_" + name + ".md")).write_text("原问题\n保留依据\n", encoding="utf-8")
    config = tmp_path / "config.yaml"
    config.write_text(yaml.safe_dump({"stages": {"3-design": {
        "stage_dir": "3-design", "shards": {"kind": "files", "source": "3-design/server", "glob": "dd_*.md"},
        "track_all_inputs": True, "dependency_scope": "declared", "checklist": ["检查"]
    }}}), encoding="utf-8")
    args = SimpleNamespace(stage="3-design", module_dir=str(module), config=str(config), layer_config="",
                           code_root="", scope="full", gate=True, allow_p0=False, shard="dd_a")
    assert M.prepare(args) == 0
    analysis = module / "3-design/runtime/analysis"
    return SimpleNamespace(module=module, server=server, args=args, analysis=analysis,
                           units=analysis / "units.yaml", shards=analysis / "shards")


def load_units(run):
    return yaml.safe_load(run.units.read_text(encoding="utf-8"))


def populate(run, p0=False, snapshot=True, read_files=()):
    for unit in load_units(run)["shards"]:
        subject = unit["shard_inputs"][0]
        snap = run.shards / "_initial" / (unit["id"] + ".json")
        if snapshot and not snap.is_file():
            run.args.shard = unit["id"]
            run.args.read_files = [str(p) for p in run.server.glob("dd_*.md")] + [str(p) for p in read_files]
            stages = run.module / "1-spec/stages"
            if stages.is_dir():
                run.args.read_files.append(str(stages))
            assert M.initial_snapshot(run.args) == 0
        finding = lambda severity, line, detail: {"kind": "design", "severity": severity,
            "evidence": subject + ":" + str(line), "detail": detail, "fixable": True, "suggest": "修复"}
        data = {"shard": unit["id"], "stage": "3-design", "inputs_hash": unit["inputs_hash"],
                "checked": ["检查"], "checked_files": [], "dependency_files": [subject],
                "dependency_regions": [], "unknowns": [{"item": "待核实", "disposition": "accepted", "reason": "已有依据", "evidence": subject + ":2"}],
                "findings": [finding("P0" if p0 else "P1", 1, "原问题"), finding("P1", 2, "保留问题")]}
        if snapshot:
            data["initial_snapshot_sha256"] = M.file_sha256(snap)
        Path(unit["output"]).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    run.args.shard = "dd_a"


def plan_review(run, shard):
    run.args.shard = shard
    unit = next(u for u in load_units(run)["shards"] if u["id"] == shard)
    subject = unit["shard_inputs"][0]
    plan_path = run.module / (shard + "-plan.json")
    review_path = run.module / (shard + "-review.json")
    run.args.plan, run.args.review = str(plan_path), str(review_path)
    plan = {"scope": "原问题", "symbols": ["接口"], "repairs": [{"requirement_id": "R-IF-01", "interface": "接口"}],
            "candidate_files": [subject], "finding_indexes": [0], "unknown_indexes": [],
            "previous_sha256": M.file_sha256(Path(unit["previous_output"]))}
    plan_path.write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
    assert M.targeted_snapshot(run.args) == 0
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    review = {"plan_sha256": M.file_sha256(plan_path), "inputs_hash": plan["inputs_hash"],
              "finding_decisions": [{"index": 0, "status": "resolved", "evidence": subject + ":1", "reason": "核对接口修复后的行为"}],
              "unknown_decisions": [], "dependency_change_decisions": [
                  {"file": path, **change, "status": "reviewed", "evidence": subject + ":1", "reason": "核对修复后的影响"}
                  for path, change in M.changed_declared_dependencies(run.module, unit).items()]}
    review_path.write_text(json.dumps(review, ensure_ascii=False), encoding="utf-8")
    return subject


@pytest.mark.parametrize("p0", [False, True])
def test_first_merge_then_targeted_preserves_unselected_and_p0_gate(run, p0):
    populate(run, p0)
    assert M.merge(run.args) == int(p0)
    if p0:
        assert M.check(run.args) != 0
    for shard in ("dd_a", "dd_b"):
        (run.server / (shard + ".md")).write_text("已修复\n保留依据\n", encoding="utf-8")
        run.args.shard = shard
        assert M.select_targeted(run.args) == 0
    for shard in ("dd_a", "dd_b"):
        plan_review(run, shard)
        assert M.targeted(run.args) == 0
        result = json.loads((run.shards / (shard + ".json")).read_text(encoding="utf-8"))
        assert [f["detail"] for f in result["findings"]] == ["保留问题"]
        assert result["unknowns"][0]["item"] == "待核实"
        assert M.targeted(run.args) != 0
    assert M.merge(run.args) == 0
    assert M.check(run.args) == 0


def test_partial_merge_must_not_trust_missing_or_invalid_shard(run):
    populate(run)
    (run.shards / "dd_b.json").unlink()
    assert M.merge(run.args) != 0
    run.args.shard = "dd_b"
    assert M.select_targeted(run.args) != 0
    (run.shards / "dd_b.json").write_text("{}", encoding="utf-8")
    assert M.select_targeted(run.args) != 0


def test_existing_archive_is_preserved_and_new_copy_is_exclusive(run):
    populate(run)
    assert M.merge(run.args) == 0
    assert M.prepare(run.args) == 0
    old = run.shards / "dd_a.json"
    old_bytes = old.read_bytes()
    archive = run.shards / "_stale/dd_a.json"
    archive.parent.mkdir()
    archive.write_text("用户文件", encoding="utf-8")
    assert M.select_targeted(run.args) == 0
    unit = next(u for u in load_units(run)["shards"] if u["id"] == "dd_a")
    assert Path(unit["previous_output"]) != archive
    assert Path(unit["previous_output"]).read_bytes() == old_bytes
    assert archive.read_text(encoding="utf-8") == "用户文件"


def test_unbound_directory_candidate_fails_even_when_unchanged(run):
    source = run.module / "1-spec/stages/unused.md"
    source.parent.mkdir(parents=True)
    source.write_text("候选\n", encoding="utf-8")
    populate(run)
    output = run.shards / "dd_a.json"
    data = json.loads(output.read_text(encoding="utf-8"))
    data["checked_files"] = [str(source)]
    output.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    assert M.merge(run.args) != 0


def test_changed_input_and_missing_history_block_targeted(run):
    populate(run)
    assert M.merge(run.args) == 0
    assert M.select_targeted(run.args) == 0
    subject = plan_review(run, "dd_a")
    Path(subject).write_text("复核后输入改变\n保留依据\n", encoding="utf-8")
    assert M.targeted(run.args) != 0
    assert not (run.shards / "dd_a.json").exists()
    unit = load_units(run)["shards"][0]
    Path(unit["previous_output"]).unlink()
    assert M.targeted(run.args) != 0


def test_selection_write_failure_preserves_original_and_archive(run):
    populate(run)
    assert M.merge(run.args) == 0
    original = run.shards / "dd_a.json"
    before = original.read_bytes()
    with patch.object(M, "archive_stale_shard", side_effect=OSError("模拟失败")):
        assert M.select_targeted(run.args) != 0
    assert original.read_bytes() == before


def test_selection_manifest_failure_preserves_original(run, monkeypatch):
    populate(run)
    assert M.merge(run.args) == 0
    assert M.prepare(run.args) == 0
    original = run.shards / "dd_a.json"
    before = original.read_bytes()
    replace = M.os.replace

    def fail_units(src, dst):
        if Path(dst) == run.units:
            raise OSError("模拟清单写入失败")
        return replace(src, dst)

    monkeypatch.setattr(M.os, "replace", fail_units)
    assert M.select_targeted(run.args) != 0
    assert original.read_bytes() == before


def test_failed_targeted_commit_preserves_concurrent_user_output(run, monkeypatch):
    populate(run)
    assert M.merge(run.args) == 0
    assert M.prepare(run.args) == 0
    assert M.select_targeted(run.args) == 0
    plan_review(run, "dd_a")
    output = run.shards / "dd_a.json"
    replace = M.os.replace

    def fail_commit(src, dst):
        if Path(dst) == run.units:
            output.write_text("用户并发内容", encoding="utf-8")
            raise OSError("模拟清单提交失败")
        return replace(src, dst)

    monkeypatch.setattr(M.os, "replace", fail_commit)
    assert M.targeted(run.args) != 0
    assert output.read_text(encoding="utf-8") == "用户并发内容"


def test_single_first_shard_can_be_selected_after_merge(run):
    (run.server / "dd_b.md").unlink()
    assert M.prepare(run.args) == 0
    populate(run)
    assert M.merge(run.args) == 0
    (run.server / "dd_a.md").write_text("已修复\n保留依据\n", encoding="utf-8")
    assert M.select_targeted(run.args) == 0


def test_changed_shard_after_merge_cannot_be_accepted_as_old_evidence(run):
    populate(run, p0=True)
    assert M.merge(run.args) != 0
    assert M.prepare(run.args) == 0
    output = run.shards / "dd_a.json"
    changed = json.loads(output.read_text(encoding="utf-8"))
    changed["findings"] = []
    output.write_text(json.dumps(changed, ensure_ascii=False), encoding="utf-8")
    before = output.read_bytes()
    assert M.select_targeted(run.args) != 0
    assert output.read_bytes() == before


def test_unreviewed_p0_and_unknown_remain_and_block(run):
    populate(run, p0=True)
    assert M.merge(run.args) != 0
    assert M.select_targeted(run.args) == 0
    subject = plan_review(run, "dd_a")
    plan = json.loads(Path(run.args.plan).read_text(encoding="utf-8"))
    plan["finding_indexes"] = [1]
    Path(run.args.plan).write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
    review = {"plan_sha256": M.file_sha256(Path(run.args.plan)), "inputs_hash": plan["inputs_hash"],
              "finding_decisions": [{"index": 1, "status": "resolved", "evidence": subject + ":2", "reason": "核对该位置后的结果"}],
              "unknown_decisions": []}
    Path(run.args.review).write_text(json.dumps(review, ensure_ascii=False), encoding="utf-8")
    assert M.targeted(run.args) == 0
    result = json.loads((run.shards / "dd_a.json").read_text(encoding="utf-8"))
    assert result["findings"][0]["severity"] == "P0"
    assert result["unknowns"][0]["item"] == "待核实"
    assert M.merge(run.args) != 0
    assert M.check(run.args) != 0


def test_missing_old_evidence_snapshot_after_edit_blocks(run):
    populate(run)
    output = run.shards / "dd_a.json"
    before = output.read_bytes()
    (run.server / "dd_a.md").write_text("已修复\n保留依据\n", encoding="utf-8")
    assert M.select_targeted(run.args) != 0
    assert output.read_bytes() == before


def test_forged_receipt_cannot_erase_previous_p0(run):
    populate(run, p0=True)
    assert M.merge(run.args) != 0
    assert M.select_targeted(run.args) == 0
    unit = next(u for u in load_units(run)["shards"] if u["id"] == "dd_a")
    old = json.loads(Path(unit["previous_output"]).read_text(encoding="utf-8"))
    old["findings"] = []
    old["targeted_receipt"] = {"previous_sha256": M.file_sha256(Path(unit["previous_output"])), "plan_sha256": "假回执"}
    output = run.shards / "dd_a.json"
    output.write_text(json.dumps(old, ensure_ascii=False), encoding="utf-8")
    run.args.shard = "dd_a"
    assert M.check_shards(run.args) != 0
    assert M.merge(run.args) != 0
    assert M.merge(run.args) != 0
    assert M.check(run.args) != 0
    assert Path(unit["previous_output"]).is_file()


def test_complete_first_result_can_be_selected_before_merge(run):
    populate(run)
    old = (run.shards / "dd_a.json").read_bytes()
    assert M.select_targeted(run.args) == 0
    unit = next(u for u in load_units(run)["shards"] if u["id"] == "dd_a")
    assert Path(unit["previous_output"]).read_bytes() == old
    subject = plan_review(run, "dd_a")
    assert M.targeted(run.args) == 0
    assert Path(subject).read_text(encoding="utf-8") == "原问题\n保留依据\n"
    assert M.merge(run.args) == 0
    assert M.check(run.args) == 0


def test_modified_merged_result_cannot_be_rebound_by_merge(run):
    (run.server / "dd_b.md").unlink()
    assert M.prepare(run.args) == 0
    populate(run, p0=True)
    assert M.merge(run.args) != 0
    output = run.shards / "dd_a.json"
    data = json.loads(output.read_text(encoding="utf-8"))
    data["findings"] = []
    output.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    before = output.read_bytes()
    assert M.merge(run.args) != 0
    assert M.merge(run.args) != 0
    assert M.check(run.args) != 0
    assert M.select_targeted(run.args) != 0
    assert output.read_bytes() == before


def test_prepare_archive_commit_failure_preserves_original(run, monkeypatch):
    populate(run)
    assert M.merge(run.args) == 0
    output = run.shards / "dd_a.json"
    before = output.read_bytes()
    manifest = run.units.read_bytes()
    (run.server / "dd_a.md").write_text("已修复\n保留依据\n", encoding="utf-8")
    replace = M.os.replace
    def fail_manifest(src, dst):
        if Path(dst) == run.units:
            raise OSError("模拟提交失败")
        return replace(src, dst)
    monkeypatch.setattr(M.os, "replace", fail_manifest)
    assert M.prepare(run.args) != 0
    assert output.read_bytes() == before
    assert run.units.read_bytes() == manifest


def test_external_conflict_during_selection_is_visible_and_preserved(run, monkeypatch):
    populate(run)
    assert M.merge(run.args) == 0
    output = run.shards / "dd_a.json"
    archive = M.archive_stale_shard
    def interrupt(path, shards):
        result = archive(path, shards)
        output.write_text("外部编辑", encoding="utf-8")
        return result
    monkeypatch.setattr(M, "archive_stale_shard", interrupt)
    manifest = run.units.read_bytes()
    assert M.select_targeted(run.args) != 0
    assert output.read_text(encoding="utf-8") == "外部编辑"
    assert run.units.read_bytes() == manifest


def test_unlocatable_first_result_cannot_be_selected(run):
    populate(run)
    output = run.shards / "dd_a.json"
    data = json.loads(output.read_text(encoding="utf-8"))
    data["findings"][0]["evidence"] = str(run.server / "不存在.md") + ":1"
    output.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    before = output.read_bytes()
    assert M.select_targeted(run.args) != 0
    assert output.read_bytes() == before


def test_prepare_does_not_promote_unbound_changed_result(run):
    populate(run, p0=True)
    output = run.shards / "dd_a.json"
    before = output.read_bytes()
    manifest = run.units.read_bytes()
    (run.server / "dd_a.md").write_text("已修改\n保留依据\n", encoding="utf-8")
    assert M.prepare(run.args) != 0
    assert output.read_bytes() == before
    assert run.units.read_bytes() == manifest


def test_cross_dependency_change_blocks_merge_and_remains_visible(run):
    populate(run)
    output = run.shards / "dd_a.json"
    data = json.loads(output.read_text(encoding="utf-8"))
    peer = str(run.server / "dd_b.md")
    data["dependency_files"].append(peer)
    data["findings"].append({"kind": "design", "severity": "P1", "evidence": peer + ":2", "detail": "跨片依据", "fixable": True, "suggest": "核对"})
    output.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    assert M.merge(run.args) == 0
    before = next(u for u in load_units(run)["shards"] if u["id"] == "dd_a")["dependency_file_hashes"]
    Path(peer).write_text("变更后\n保留依据\n", encoding="utf-8")
    assert M.merge(run.args) != 0
    unit = next(u for u in load_units(run)["shards"] if u["id"] == "dd_a")
    assert unit["dependency_file_hashes"] == before
    assert peer in unit["dependency_changes"]


def test_review_evidence_must_be_in_snapshot(run):
    populate(run)
    assert M.merge(run.args) == 0
    assert M.select_targeted(run.args) == 0
    plan_review(run, "dd_a")
    review = json.loads(Path(run.args.review).read_text(encoding="utf-8"))
    review["finding_decisions"][0]["evidence"] = str(run.server / "dd_b.md") + ":1"
    review["finding_decisions"][0]["reason"] = "另一处文档说明修改后的行为"
    Path(run.args.review).write_text(json.dumps(review, ensure_ascii=False), encoding="utf-8")
    assert M.targeted(run.args) != 0
    assert not (run.shards / "dd_a.json").exists()


def test_legacy_p0_review_accepts_role_card_evidence(run):
    populate(run, p0=True)
    assert M.merge(run.args) != 0
    assert M.select_targeted(run.args) == 0
    plan_review(run, "dd_a")
    review = json.loads(Path(run.args.review).read_text(encoding="utf-8"))
    del review["finding_decisions"][0]["reason"]
    Path(run.args.review).write_text(json.dumps(review, ensure_ascii=False), encoding="utf-8")
    assert M.targeted(run.args) == 0
    result = json.loads((run.shards / "dd_a.json").read_text(encoding="utf-8"))
    assert result["findings"][0]["detail"] == "保留问题"
    assert result["unknowns"][0]["item"] == "待核实"


def test_previous_change_during_commit_blocks(run, monkeypatch):
    populate(run)
    assert M.merge(run.args) == 0
    assert M.select_targeted(run.args) == 0
    plan_review(run, "dd_a")
    review = json.loads(Path(run.args.review).read_text(encoding="utf-8"))
    review["finding_decisions"][0]["reason"] = "核对修复后的接口行为"
    Path(run.args.review).write_text(json.dumps(review, ensure_ascii=False), encoding="utf-8")
    unit = next(u for u in load_units(run)["shards"] if u["id"] == "dd_a")
    previous = Path(unit["previous_output"])
    link = M.os.link
    def interrupt(src, dst):
        link(src, dst)
        previous.write_text("外部修改旧结果", encoding="utf-8")
    monkeypatch.setattr(M.os, "link", interrupt)
    assert M.targeted(run.args) != 0
    assert previous.read_text(encoding="utf-8") == "外部修改旧结果"


@pytest.mark.parametrize("explicit", [False, True])
def test_unaffected_dependency_requires_agent_receipt_and_rechecks(run, explicit):
    source = run.module / "1-spec/stages/source.md"
    source.parent.mkdir(parents=True)
    source.write_text("旧依据\n", encoding="utf-8")
    populate(run, read_files=[source])
    output = run.shards / "dd_a.json"
    data = json.loads(output.read_text(encoding="utf-8"))
    data["dependency_files"].append(str(source))
    output.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    assert M.merge(run.args) == 0
    source.write_text("新依据\n", encoding="utf-8")
    assert M.merge(run.args) != 0
    assert M.check(run.args) != 0
    assert M.select_targeted(run.args) == 0
    unit = next(u for u in load_units(run)["shards"] if u["id"] == "dd_a")
    changes = M.changed_declared_dependencies(run.module, unit)
    plan = {"scope": "核对依赖影响", "symbols": ["接口"],
            "repairs": [{"requirement_id": "R-IF-01", "interface": "接口"}],
            "candidate_files": [unit["shard_inputs"][0], str(source)], "finding_indexes": [],
            "unknown_indexes": [], "impact_confirmed": True,
            "previous_sha256": M.file_sha256(Path(unit["previous_output"]))}
    run.args.plan = str(run.module / "dependency-plan.json")
    run.args.review = str(run.module / "dependency-review.json")
    Path(run.args.plan).write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
    assert M.targeted_snapshot(run.args) == 0
    plan = json.loads(Path(run.args.plan).read_text(encoding="utf-8"))
    review = {"plan_sha256": M.file_sha256(Path(run.args.plan)), "inputs_hash": plan["inputs_hash"],
              "finding_decisions": [], "unknown_decisions": []}
    if not explicit:
        Path(run.args.review).write_text(json.dumps(review, ensure_ascii=False), encoding="utf-8")
        assert M.targeted(run.args) != 0
        assert not output.exists()
    review["dependency_change_decisions"] = [
        {"file": path, **change, "status": "unaffected", "evidence": str(source) + ":1", "scope": "本片接口",
         "reason": "该依据变更不影响本片接口的现有约定"} for path, change in changes.items()]
    Path(run.args.review).write_text(json.dumps(review, ensure_ascii=False), encoding="utf-8")
    assert M.targeted(run.args) == 0
    result = json.loads(output.read_text(encoding="utf-8"))
    assert result["findings"] == data["findings"]
    assert result["unknowns"] == data["unknowns"]
    assert result["targeted_receipt"]["dependency_changes"] == changes
    assert result["targeted_receipt"]["dependency_change_decisions"] == review.get("dependency_change_decisions", [])
    assert M.merge(run.args) == 0
    assert M.check(run.args) == 0


def test_changed_dependency_must_be_in_review_snapshot(run):
    source = run.module / "1-spec/stages/source.md"
    source.parent.mkdir(parents=True)
    source.write_text("旧依据\n", encoding="utf-8")
    populate(run, read_files=[source])
    output = run.shards / "dd_a.json"
    data = json.loads(output.read_text(encoding="utf-8"))
    data["dependency_files"].append(str(source))
    output.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    assert M.merge(run.args) == 0
    source.write_text("新依据\n", encoding="utf-8")
    assert M.select_targeted(run.args) == 0
    subject = plan_review(run, "dd_a")
    review = json.loads(Path(run.args.review).read_text(encoding="utf-8"))
    review["dependency_change_decisions"][0]["evidence"] = subject + ":1"
    Path(run.args.review).write_text(json.dumps(review, ensure_ascii=False), encoding="utf-8")
    assert M.targeted(run.args) != 0


def test_selection_detects_cooperating_manifest_edit_before_commit(run, monkeypatch):
    populate(run)
    assert M.merge(run.args) == 0
    archive = M.archive_stale_shard
    user_content = b"external: user edit\n"
    def interrupt(path, shards):
        result = archive(path, shards)
        run.units.write_bytes(user_content)
        return result
    monkeypatch.setattr(M, "archive_stale_shard", interrupt)
    assert M.select_targeted(run.args) != 0
    assert run.units.read_bytes() == user_content
    assert (run.shards / "dd_a.json").is_file()


@pytest.mark.parametrize("mode", ["missing", "empty", "partial"])
def test_multiple_changed_dependencies_require_every_decision(run, mode):
    root = run.module / "1-spec/stages"
    root.mkdir(parents=True)
    files = [root / "first.md", root / "second.md"]
    for path in files:
        path.write_text("原依据\n", encoding="utf-8")
    populate(run, p0=True, read_files=files)
    output = run.shards / "dd_a.json"
    old = json.loads(output.read_text(encoding="utf-8"))
    old["dependency_files"].extend(map(str, files))
    output.write_text(json.dumps(old, ensure_ascii=False), encoding="utf-8")
    assert M.merge(run.args) != 0
    for path in files:
        path.write_text("新依据\n", encoding="utf-8")
    assert M.select_targeted(run.args) == 0
    unit = next(u for u in load_units(run)["shards"] if u["id"] == "dd_a")
    changes = M.changed_declared_dependencies(run.module, unit)
    assert len(changes) == 2
    plan = {"scope": "核对两个依据", "symbols": ["接口"], "repairs": [{"requirement_id": "R-IF-01", "interface": "接口"}],
            "candidate_files": [unit["shard_inputs"][0], *map(str, files)], "finding_indexes": [0], "unknown_indexes": [],
            "previous_sha256": M.file_sha256(Path(unit["previous_output"]))}
    run.args.plan = str(run.module / "multi-plan.json")
    run.args.review = str(run.module / "multi-review.json")
    Path(run.args.plan).write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
    assert M.targeted_snapshot(run.args) == 0
    plan = json.loads(Path(run.args.plan).read_text(encoding="utf-8"))
    review = {"plan_sha256": M.file_sha256(Path(run.args.plan)), "inputs_hash": plan["inputs_hash"],
              "finding_decisions": [{"index": 0, "status": "resolved", "evidence": unit["shard_inputs"][0] + ":1"}],
              "unknown_decisions": []}
    if mode != "missing":
        review["dependency_change_decisions"] = []
    if mode == "partial":
        name, change = next(iter(changes.items()))
        review["dependency_change_decisions"] = [{"file": name, **change, "status": "unaffected", "scope": "接口", "reason": "核对影响", "evidence": name + ":1"}]
    Path(run.args.review).write_text(json.dumps(review, ensure_ascii=False), encoding="utf-8")
    protected = [run.units, Path(unit["previous_output"]), Path(run.args.plan), Path(run.args.review)]
    before = {path: path.read_bytes() for path in protected}
    assert M.targeted(run.args) != 0
    assert {path: path.read_bytes() for path in protected} == before
    assert not output.exists()
    assert M.merge(run.args) != 0
    assert M.merge(run.args) != 0
    unit_after = next(u for u in load_units(run)["shards"] if u["id"] == "dd_a")
    assert M.changed_declared_dependencies(run.module, unit_after) == changes


def test_all_explicit_peers_remain_dependencies_even_without_citations(run):
    populate(run)
    output = run.shards / "dd_a.json"
    data = json.loads(output.read_text(encoding="utf-8"))
    data["dependency_files"] = [str(run.server / "dd_a.md"), str(run.server / "dd_b.md")]
    output.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    got = M.shard_dependencies(run.module, output, [data["dependency_files"][0]], peer_files=data["dependency_files"])
    assert {Path(x).resolve() for x in got} == {Path(x).resolve() for x in data["dependency_files"]}


@pytest.mark.parametrize("entry", ["merge", "select"])
def test_first_result_without_read_snapshot_cannot_accept_changed_dependency(run, entry):
    source = run.module / "1-spec/stages/first.md"
    source.parent.mkdir(parents=True)
    source.write_text("读取前\n", encoding="utf-8")
    populate(run, snapshot=False)
    output = run.shards / "dd_a.json"
    data = json.loads(output.read_text(encoding="utf-8"))
    data["dependency_files"].append(str(source))
    output.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    source.write_text("分析后已变更\n", encoding="utf-8")
    assert (M.merge(run.args) if entry == "merge" else M.select_targeted(run.args)) != 0
    assert output.is_file()
    unit = next(u for u in load_units(run)["shards"] if u["id"] == "dd_a")
    assert not unit.get("dependency_changes_known")


def test_first_read_snapshot_rejects_dependency_change_and_allows_p0_cycle(run):
    source = run.module / "1-spec/stages/first.md"
    source.parent.mkdir(parents=True)
    source.write_text("读取前\n", encoding="utf-8")
    run.args.shard = "dd_a"
    run.args.read_files = [str(run.server / "dd_a.md"), str(source)]
    assert M.initial_snapshot(run.args) == 0
    populate(run, p0=True, snapshot=False)
    output = run.shards / "dd_a.json"
    data = json.loads(output.read_text(encoding="utf-8"))
    data["dependency_files"].append(str(source))
    data["initial_snapshot_sha256"] = M.file_sha256(run.shards / "_initial/dd_a.json")
    output.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    source.write_text("读取后变化\n", encoding="utf-8")
    assert M.merge(run.args) != 0
    assert M.select_targeted(run.args) != 0
    assert output.is_file()


def test_first_snapshot_p0_complete_cycle(run):
    for shard in ("dd_a", "dd_b"):
        run.args.shard = shard
        run.args.read_files = []
        assert M.initial_snapshot(run.args) == 0
    populate(run, p0=True)
    for shard in ("dd_a", "dd_b"):
        path = run.shards / (shard + ".json")
        data = json.loads(path.read_text(encoding="utf-8"))
        data["initial_snapshot_sha256"] = M.file_sha256(run.shards / "_initial" / (shard + ".json"))
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    assert M.merge(run.args) != 0
    assert M.check(run.args) != 0
    for shard in ("dd_a", "dd_b"):
        (run.server / (shard + ".md")).write_text("已修复\n保留依据\n", encoding="utf-8")
        run.args.shard = shard
        assert M.select_targeted(run.args) == 0
        plan_review(run, shard)
        assert M.targeted(run.args) == 0
        result = json.loads((run.shards / (shard + ".json")).read_text(encoding="utf-8"))
        assert result["findings"][0]["detail"] == "保留问题"
        assert result["unknowns"][0]["item"] == "待核实"
    assert M.merge(run.args) == 0
    assert M.check(run.args) == 0


def test_newly_discovered_dependency_snapshot_before_read_is_usable(run):
    source = run.module / "1-spec/stages/first.md"
    source.parent.mkdir(parents=True)
    source.write_text("依据\n", encoding="utf-8")
    run.args.shard = "dd_a"
    run.args.read_files = [str(source)]
    assert M.initial_snapshot(run.args) == 0
    populate(run, p0=True)
    path = run.shards / "dd_a.json"
    result = json.loads(path.read_text(encoding="utf-8"))
    result["dependency_files"].append(str(source))
    path.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    assert M.merge(run.args) != 0
    units = load_units(run)
    unit = next(row for row in units["shards"] if row["id"] == "dd_a")
    assert unit["dependency_changes_known"]
    assert str(source.resolve()) in unit["dependency_file_hashes"]
    assert M.select_targeted(run.args) == 0


def test_initial_snapshot_rejects_unlisted_dependency_even_without_drift(run):
    source = run.module / "1-spec/stages/extra.md"
    source.parent.mkdir(parents=True)
    source.write_text("依据\n", encoding="utf-8")
    run.args.shard = "dd_a"
    run.args.read_files = []
    assert M.initial_snapshot(run.args) == 0
    populate(run)
    path = run.shards / "dd_a.json"
    result = json.loads(path.read_text(encoding="utf-8"))
    result["dependency_files"].append(str(source))
    path.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    assert M.merge(run.args) != 0
    assert M.select_targeted(run.args) != 0


@pytest.mark.parametrize("outside", [False, True, "bad_line"])
def test_directory_snapshot_covers_new_finding_evidence(run, outside):
    sources = run.module / "1-spec/stages"
    sources.mkdir(parents=True)
    source = sources / "one.md"
    source.write_text("需求依据\n", encoding="utf-8")
    other = run.server / "dd_b.md"
    populate(run)
    assert M.merge(run.args) == 0
    assert M.select_targeted(run.args) == 0
    plan_review(run, "dd_a")
    plan = json.loads(Path(run.args.plan).read_text(encoding="utf-8"))
    plan["candidate_files"].append(str(sources))
    Path(run.args.plan).write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
    assert M.targeted_snapshot(run.args) == 0
    plan = json.loads(Path(run.args.plan).read_text(encoding="utf-8"))
    review = json.loads(Path(run.args.review).read_text(encoding="utf-8"))
    review["plan_sha256"] = M.file_sha256(Path(run.args.plan))
    review["inputs_hash"] = plan["inputs_hash"]
    review["finding_decisions"][0]["evidence"] = str(source) + ":1"
    review["new_findings"] = [{"kind": "design", "severity": "P1", "detail": "新增事实", "evidence": str(other if outside is True else source) + (":99" if outside == "bad_line" else ":1")}]
    Path(run.args.review).write_text(json.dumps(review, ensure_ascii=False), encoding="utf-8")
    assert M.targeted(run.args) == int(bool(outside))
    if not outside:
        result = json.loads((run.shards / "dd_a.json").read_text(encoding="utf-8"))
        assert result["findings"][-1]["detail"] == "新增事实"


@pytest.mark.parametrize("missing", ["scope", "reason", "evidence"])
def test_unaffected_requires_each_explanation_field(run, missing):
    source = run.module / "1-spec/stages/one.md"
    source.parent.mkdir(parents=True)
    source.write_text("旧\n", encoding="utf-8")
    populate(run, read_files=[source])
    output = run.shards / "dd_a.json"
    data = json.loads(output.read_text(encoding="utf-8"))
    data["dependency_files"].append(str(source))
    output.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    assert M.merge(run.args) == 0
    source.write_text("新\n", encoding="utf-8")
    assert M.select_targeted(run.args) == 0
    unit = next(u for u in load_units(run)["shards"] if u["id"] == "dd_a")
    run.args.plan = str(run.module / "impact-plan.json")
    run.args.review = str(run.module / "impact-review.json")
    plan = {"scope": "核对调用", "symbols": ["接口"], "repairs": [{"requirement_id": "R-IF-01", "interface": "接口"}],
            "candidate_files": [unit["shard_inputs"][0], str(source)], "finding_indexes": [], "unknown_indexes": [],
            "impact_confirmed": True, "previous_sha256": M.file_sha256(Path(unit["previous_output"]))}
    Path(run.args.plan).write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
    assert M.targeted_snapshot(run.args) == 0
    plan = json.loads(Path(run.args.plan).read_text(encoding="utf-8"))
    changes = M.changed_declared_dependencies(run.module, unit)
    path, change = next(iter(changes.items()))
    decision = {"file": path, **change, "status": "unaffected", "scope": "接口", "reason": "核对调用", "evidence": path + ":1"}
    del decision[missing]
    review = {"plan_sha256": M.file_sha256(Path(run.args.plan)), "inputs_hash": plan["inputs_hash"],
              "finding_decisions": [], "unknown_decisions": [], "dependency_change_decisions": [decision]}
    Path(run.args.review).write_text(json.dumps(review, ensure_ascii=False), encoding="utf-8")
    assert M.targeted(run.args) != 0
    assert not output.exists()


@pytest.mark.parametrize("changed", [False, True])
def test_initial_directory_tracks_only_actual_read_file(run, changed):
    stages = run.module / "1-spec/stages"
    stages.mkdir(parents=True)
    used, unused = stages / "used.md", stages / "unused.md"
    used.write_text("有效依据\n", encoding="utf-8")
    unused.write_text("无关依据\n", encoding="utf-8")
    populate(run, read_files=[used])
    output = run.shards / "dd_a.json"
    data = json.loads(output.read_text(encoding="utf-8"))
    data["checked_files"] = [str(used)]
    data["dependency_files"].append(str(used))
    output.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    (used if changed else unused).write_text("变化后\n", encoding="utf-8")
    assert M.merge(run.args) == int(changed)


def test_initial_snapshot_can_append_new_file_before_read(run):
    source = run.module / "1-spec/stages/added.md"
    source.parent.mkdir(parents=True)
    source.write_text("新增依据\n", encoding="utf-8")
    run.args.shard = "dd_a"
    run.args.read_files = []
    assert M.initial_snapshot(run.args) == 0
    original = run.shards / "_initial/dd_a.json"
    old_bytes = original.read_bytes()
    run.args.read_files = [str(source)]
    assert M.initial_snapshot(run.args) == 0
    assert original.read_bytes() == old_bytes
    populate(run)
    output = run.shards / "dd_a.json"
    data = json.loads(output.read_text(encoding="utf-8"))
    data["checked_files"] = [str(source)]
    data["dependency_files"].append(str(source))
    data["initial_snapshot_sha256"] = M.file_sha256(original)
    data["initial_snapshot_additions"] = [p.name[len("dd_a."):-len(".json")] for p in original.parent.glob("dd_a.*.json")]
    output.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    assert M.merge(run.args) == 0


@pytest.mark.parametrize("kind", ["checked_missing", "checked_not_list", "finding_line", "finding_missing"])
def test_first_result_rejects_bad_read_and_evidence(run, kind):
    populate(run)
    output = run.shards / "dd_a.json"
    data = json.loads(output.read_text(encoding="utf-8"))
    if kind == "checked_missing":
        data["checked_files"] = [str(run.server / "不存在.md")]
    elif kind == "checked_not_list":
        data["checked_files"] = "无效"
    elif kind == "finding_line":
        data["findings"][0]["evidence"] = data["dependency_files"][0] + ":999"
    else:
        data["findings"][0]["evidence"] = str(run.server / "不存在.md") + ":1"
    output.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    assert M.merge(run.args) != 0
    assert M.select_targeted(run.args) != 0
    assert output.is_file()


def test_append_does_not_rebind_previously_registered_file(run):
    source = run.module / "1-spec/stages/added.md"
    source.parent.mkdir(parents=True)
    source.write_text("首次\n", encoding="utf-8")
    run.args.shard = "dd_a"
    run.args.read_files = []
    assert M.initial_snapshot(run.args) == 0
    run.args.read_files = [str(source)]
    assert M.initial_snapshot(run.args) == 0
    snapshots = {p: p.read_bytes() for p in (run.shards / "_initial").glob("dd_a*.json")}
    source.write_text("已改变\n", encoding="utf-8")
    assert M.initial_snapshot(run.args) != 0
    assert {p: p.read_bytes() for p in snapshots} == snapshots


def test_deleted_read_file_blocks_first_result(run):
    source = run.module / "1-spec/stages/used.md"
    source.parent.mkdir(parents=True)
    source.write_text("依据\n", encoding="utf-8")
    populate(run)
    output = run.shards / "dd_a.json"
    data = json.loads(output.read_text(encoding="utf-8"))
    data["checked_files"] = [str(source)]
    output.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    source.unlink()
    assert M.merge(run.args) != 0
    assert M.select_targeted(run.args) != 0


def test_changed_directory_candidate_can_be_bound_before_first_read(run):
    source = run.module / "1-spec/stages/candidate.md"
    source.parent.mkdir(parents=True)
    source.write_text("候选旧版本\n", encoding="utf-8")
    run.args.shard = "dd_a"
    run.args.read_files = [str(source.parent)]
    assert M.initial_snapshot(run.args) == 0
    base = run.shards / "_initial/dd_a.json"
    old = base.read_bytes()
    source.write_text("首次读取的新版本\n", encoding="utf-8")
    run.args.read_files = [str(source)]
    assert M.initial_snapshot(run.args) == 0
    additions = list(base.parent.glob("dd_a.*.json"))
    assert len(additions) == 1
    assert M.initial_snapshot(run.args) == 0
    assert list(base.parent.glob("dd_a.*.json")) == additions
    assert base.read_bytes() == old
    populate(run)
    output = run.shards / "dd_a.json"
    result = json.loads(output.read_text(encoding="utf-8"))
    result["checked_files"] = [str(source)]
    result["dependency_files"].append(str(source))
    result["initial_snapshot_additions"] = [M.file_sha256(additions[0])]
    output.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    assert M.merge(run.args) == 0


def test_directory_candidate_changed_without_explicit_receipt_blocks(run):
    source = run.module / "1-spec/stages/candidate.md"
    source.parent.mkdir(parents=True)
    source.write_text("旧版本\n", encoding="utf-8")
    run.args.shard = "dd_a"
    run.args.read_files = [str(source.parent)]
    assert M.initial_snapshot(run.args) == 0
    source.write_text("新版本\n", encoding="utf-8")
    populate(run)
    output = run.shards / "dd_a.json"
    result = json.loads(output.read_text(encoding="utf-8"))
    result["checked_files"] = [str(source)]
    output.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    assert M.merge(run.args) != 0
    assert output.is_file()


def test_explicit_file_first_read_cannot_be_rebound_after_change(run):
    source = run.module / "1-spec/stages/explicit.md"
    source.parent.mkdir(parents=True)
    source.write_text("原版本\n", encoding="utf-8")
    run.args.shard = "dd_a"
    run.args.read_files = [str(source)]
    assert M.initial_snapshot(run.args) == 0
    before = {p: p.read_bytes() for p in (run.shards / "_initial").glob("dd_a*.json")}
    source.write_text("变化\n", encoding="utf-8")
    assert M.initial_snapshot(run.args) != 0
    assert {p: p.read_bytes() for p in before} == before


def test_candidate_receipts_bind_exact_version_and_detect_conflicts(run):
    source = run.module / "1-spec/stages/candidate.md"
    source.parent.mkdir(parents=True)
    source.write_text("初始\n", encoding="utf-8")
    run.args.shard = "dd_a"
    run.args.read_files = [str(source.parent)]
    assert M.initial_snapshot(run.args) == 0
    run.args.read_files = [str(source)]
    assert M.initial_snapshot(run.args) == 0
    addition = next((run.shards / "_initial").glob("dd_a.*.json"))
    digest = M.file_sha256(addition)
    original = addition.read_bytes()
    source.write_text("读取后变化\n", encoding="utf-8")
    assert M.initial_snapshot(run.args) != 0
    assert addition.read_bytes() == original
    populate(run)
    output = run.shards / "dd_a.json"
    result = json.loads(output.read_text(encoding="utf-8"))
    result["checked_files"] = [str(source)]
    result["initial_snapshot_additions"] = [digest]
    output.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    assert M.merge(run.args) != 0
    assert addition.read_bytes() == original


@pytest.mark.parametrize("action", ["check_shards", "merge", "select_targeted", "check"])
@pytest.mark.parametrize("target", ["base", "addition"])
def test_committed_initial_receipts_remain_validated(run, action, target):
    source = run.module / "1-spec/stages/candidate.md"
    source.parent.mkdir(parents=True)
    source.write_text("依据\n", encoding="utf-8")
    run.args.shard = "dd_a"
    run.args.read_files = [str(source.parent)]
    assert M.initial_snapshot(run.args) == 0
    run.args.read_files = [str(source)]
    assert M.initial_snapshot(run.args) == 0
    folder = run.shards / "_initial"
    extra = next(folder.glob("dd_a.*.json"))
    populate(run)
    output = run.shards / "dd_a.json"
    result = json.loads(output.read_text(encoding="utf-8"))
    result["checked_files"] = [str(source)]
    result["dependency_files"].append(str(source))
    result["initial_snapshot_additions"] = [M.file_sha256(extra)]
    output.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    assert M.merge(run.args) == 0
    assert M.check(run.args) == 0
    path = folder / "dd_a.json" if target == "base" else extra
    path.write_text("篡改回执", encoding="utf-8")
    before = output.read_bytes()
    assert getattr(M, action)(run.args) != 0
    assert output.read_bytes() == before


def test_business_change_after_committed_receipt_allows_targeted(run):
    populate(run, p0=True)
    assert M.merge(run.args) != 0
    subject = run.server / "dd_a.md"
    subject.write_text("问题已修复\n保留依据\n", encoding="utf-8")
    assert M.select_targeted(run.args) == 0
    plan_review(run, "dd_a")
    assert M.targeted(run.args) == 0
    result = json.loads((run.shards / "dd_a.json").read_text(encoding="utf-8"))
    assert result["findings"][0]["detail"] == "保留问题"
    assert result["unknowns"][0]["item"] == "待核实"
    assert M.check_shards(run.args) == 0


def test_initial_receipt_corruption_after_targeted_remains_visible(run):
    populate(run)
    assert M.merge(run.args) == 0
    (run.server / "dd_a.md").write_text("已修复\n保留依据\n", encoding="utf-8")
    assert M.select_targeted(run.args) == 0
    plan_review(run, "dd_a")
    assert M.targeted(run.args) == 0
    assert M.merge(run.args) == 0
    (run.shards / "_initial/dd_a.json").write_text("损坏", encoding="utf-8")
    assert M.check_shards(run.args) != 0
    assert M.merge(run.args) != 0
    assert M.select_targeted(run.args) != 0
