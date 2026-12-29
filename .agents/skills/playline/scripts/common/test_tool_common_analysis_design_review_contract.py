# -*- coding: utf-8 -*-
"""blueprint 正式配置下的语义检查与显式阻断契约。"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml


HERE = Path(__file__).resolve().parent


def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, HERE / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ANALYSIS = load("design_review_analysis", "tool-common-analysis.py")
STAGE_RUN = load("design_review_stage_run", "tool-common-stage-run.py")
REAL_CONFIG = HERE / "analysis" / "stages.yaml"


@pytest.fixture(params=["game-mahjong", "game-zipai"])
def session(tmp_path, monkeypatch, request):
    # 使用实际配置的完整副本；所有身份、输入及报告均指向临时目录。
    config = tmp_path / "stages.yaml"
    config.write_bytes(REAL_CONFIG.read_bytes())
    module = tmp_path / "module"
    profile = yaml.safe_load((HERE.parents[1] / "profiles" / request.param / "profile.yaml").read_text(encoding="utf-8"))
    assert profile["common"]["profile"] == request.param
    assert profile["common"]["lanes"]["server"] is True
    module.mkdir()
    (module / "change.yaml").write_text(yaml.safe_dump({"project_profile": request.param}), encoding="utf-8")
    monkeypatch.setattr(ANALYSIS, "ROOT", tmp_path)
    monkeypatch.setattr(ANALYSIS, "CHANGE", tmp_path / "absent-change.yaml")
    monkeypatch.setattr(ANALYSIS, "SPCE", tmp_path / "absent-spce.json")
    cfg = yaml.safe_load(config.read_text(encoding="utf-8"))["stages"]["blueprint"]
    for raw in list(cfg.get("lookup_paths") or []) + list(cfg.get("context") or []):
        path = module / raw
        if raw == "brief/stages":
            path.mkdir(parents=True, exist_ok=True)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("依据\n", encoding="utf-8")
    subject = module / "blueprint/server/dd_sample.md"
    subject.parent.mkdir(parents=True, exist_ok=True)
    subject.write_text("依据\n", encoding="utf-8")
    start = module / "runtime/stage_runs/blueprint.start.json"
    start.parent.mkdir(parents=True)
    start.write_text(json.dumps({"run_id": "run-1", "lane": "server"}), encoding="utf-8")
    args = SimpleNamespace(stage="blueprint", module_dir=str(module), config=str(config),
                           layer_config="", code_root="", scope="full", gate=True,
                           allow_p0=False, strict_p0=False, shard="dd_sample", read_files=[])
    assert ANALYSIS.prepare(args) == 0
    runtime = module / "blueprint/runtime/analysis"
    units = yaml.safe_load((runtime / "units.yaml").read_text(encoding="utf-8"))
    unit = units["shards"][0]
    assert ANALYSIS.initial_snapshot(args) == 0
    snapshot = runtime / "shards/_initial/dd_sample.json"
    return SimpleNamespace(module=module, args=args, runtime=runtime, unit=unit, cfg=cfg,
                           subject=subject, snapshot=snapshot, profile=profile)


def publish(session, severity=None, unknowns=None):
    unit = session.unit
    findings = [] if severity is None else [{
        "kind": "design", "severity": severity, "evidence": str(session.subject) + ":1",
        "detail": "待核对的设计问题", "fixable": True, "suggest": "按依据核对",
    }]
    data = {"shard": unit["id"], "stage": "blueprint", "inputs_hash": unit["inputs_hash"],
            "checked": session.cfg["checklist"], "checked_files": [],
            "dependency_files": [str(session.subject)], "dependency_regions": [],
            "unknowns": unknowns or [], "findings": findings,
            "initial_snapshot_sha256": ANALYSIS.file_sha256(session.snapshot)}
    Path(unit["output"]).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return ANALYSIS.merge(session.args)


def result(session):
    return json.loads((session.runtime / "findings.json").read_text(encoding="utf-8"))


def check_report(session):
    return (session.runtime / "check.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("severity", [None, "P1", "P2"])
@pytest.mark.parametrize("manifest_exists", [False, True])
def test_p0_zero_does_not_require_full_report_signature(session, severity, manifest_exists):
    assert publish(session, severity) == 0
    manifest = session.module / "blueprint/runtime/run_manifest.yaml"
    if manifest_exists:
        manifest.write_text("meta:\n  run_id: run-1\n", encoding="utf-8")
    assert ANALYSIS.check(session.args) == 0, check_report(session)
    assert result(session)["summary"]["p0"] == 0


def test_needs_input_is_preserved_without_automatic_acceptance(session):
    unknown = {"item": "影响范围待核实", "disposition": "needs_input", "reason": "依据不足"}
    assert publish(session, unknowns=[unknown]) == 0
    assert ANALYSIS.check(session.args) != 0
    row = result(session)["unknowns"][0]
    assert row["disposition"] == "needs_input"
    assert row["reason"] == "依据不足"
    assert result(session)["summary"]["unknowns_open"] == 1
    assert "needs_input" in (session.runtime / "report.md").read_text(encoding="utf-8")
    assert "未经 Agent 判定" in check_report(session)
    assert "结果：失败" in check_report(session)
    assert "按待确认项放行" not in check_report(session)


def test_explicit_blocked_review_cannot_be_ignored(session):
    assert publish(session, "P1") == 0
    findings = session.runtime / "findings.json"
    review = {"run_id": "run-1", "findings_sha256": ANALYSIS.file_sha256(findings),
              "reviewer": "审阅者", "items": [{"ref": result(session)["findings"][0]["id"],
              "status": "blocked", "decision": "无法实现，等待依据", "evidence": str(session.subject) + ":1"}]}
    manifest = session.module / "blueprint/runtime/run_manifest.yaml"
    manifest.write_text(yaml.safe_dump({"semantic_review": review}, allow_unicode=True), encoding="utf-8")
    assert ANALYSIS.check(session.args) != 0


def test_partial_review_preserves_explicit_unknown_block(session):
    assert publish(session, "P1", [{"item": "缺实现依据", "disposition": "needs_input", "reason": "待核实"}]) == 0
    findings = session.runtime / "findings.json"
    review = {"run_id": "run-1", "findings_sha256": ANALYSIS.file_sha256(findings),
              "reviewer": "审阅者", "items": [{"ref": "unknown:0", "status": "blocked",
              "decision": "缺实现依据", "evidence": str(session.subject) + ":1"}]}
    (session.module / "blueprint/runtime/run_manifest.yaml").write_text(
        yaml.safe_dump({"semantic_review": review}, allow_unicode=True), encoding="utf-8")
    assert ANALYSIS.check(session.args) != 0
    assert "unknown:0" in check_report(session)


def test_stale_blocked_review_is_not_ignored(session):
    assert publish(session, "P1") == 0
    review = {"run_id": "run-1", "findings_sha256": "stale", "reviewer": "审阅者",
              "items": [{"ref": result(session)["findings"][0]["id"], "status": "blocked",
                         "decision": "缺依据", "evidence": str(session.subject) + ":1"}]}
    (session.module / "blueprint/runtime/run_manifest.yaml").write_text(
        yaml.safe_dump({"semantic_review": review}, allow_unicode=True), encoding="utf-8")
    assert ANALYSIS.check(session.args) != 0
    assert "不匹配" in check_report(session)
    assert "未放行" in check_report(session)


def test_partial_accepted_review_does_not_cover_unknown(session):
    assert publish(session, "P1", [{"item": "范围待核实", "disposition": "needs_input", "reason": "依据不足"}]) == 0
    findings = session.runtime / "findings.json"
    review = {"run_id": "run-1", "findings_sha256": ANALYSIS.file_sha256(findings),
              "reviewer": "审阅者", "items": [{"ref": result(session)["findings"][0]["id"],
              "status": "accepted", "decision": "已核实", "evidence": str(session.subject) + ":1"}]}
    (session.module / "blueprint/runtime/run_manifest.yaml").write_text(
        yaml.safe_dump({"semantic_review": review}, allow_unicode=True), encoding="utf-8")
    assert ANALYSIS.check(session.args) != 0, check_report(session)
    assert "未经 Agent 判定" in check_report(session)


def test_formal_gate_does_not_allow_p0_debug_override(session):
    assert publish(session, "P0") != 0
    findings = session.runtime / "findings.json"
    review = {"run_id": "run-1", "findings_sha256": ANALYSIS.file_sha256(findings),
              "reviewer": "审阅者", "items": [{"ref": result(session)["findings"][0]["id"],
              "status": "accepted", "decision": "已审阅", "evidence": str(session.subject) + ":1"}]}
    (session.module / "blueprint/runtime/run_manifest.yaml").write_text(
        yaml.safe_dump({"semantic_review": review}, allow_unicode=True), encoding="utf-8")
    session.args.allow_p0 = True
    assert ANALYSIS.check(session.args) != 0
    assert "P0" in check_report(session)


def test_explicit_blocker_prevents_stage_mark_even_if_analysis_passes(session, monkeypatch):
    unknown = {"item": "缺实现依据", "disposition": "needs_input", "reason": "需要上游裁定"}
    assert publish(session, unknowns=[unknown]) == 0
    blocker = session.module / "blueprint/runtime/blockers.md"
    blocker.write_text("- 缺实现依据\n  状态: blocked\n", encoding="utf-8")
    start = session.module / "runtime/stage_runs/blueprint.start.json"
    start.parent.mkdir(parents=True, exist_ok=True)
    start.write_text(json.dumps({"run_id": "run-1", "lane": "server"}), encoding="utf-8")
    monkeypatch.setattr(STAGE_RUN, "module_dir", lambda _: session.module)
    monkeypatch.setattr(STAGE_RUN, "profile_lanes", lambda: {"server": True, "client": False})
    monkeypatch.setattr(STAGE_RUN, "cross_step_evidence_issues", lambda *_: [])
    monkeypatch.setattr(STAGE_RUN.subprocess, "run", lambda *a, **k: SimpleNamespace(returncode=0, stdout="", stderr=""))
    monkeypatch.setattr(STAGE_RUN, "_record_perf", lambda *a, **k: None)
    args = SimpleNamespace(stage="blueprint", lane="server", module_dir=str(session.module),
                           module="", skip_analysis=False, allow_open_blockers=True)
    assert STAGE_RUN.mark(args) != 0
    assert not (start.parent / "blueprint.json").exists()


def test_p0_cannot_be_released_by_accepted_review(session):
    assert publish(session, "P0") != 0
    findings = session.runtime / "findings.json"
    run = session.module / "runtime/stage_runs/blueprint.start.json"
    run.parent.mkdir(parents=True, exist_ok=True)
    run.write_text(json.dumps({"run_id": "run-1"}), encoding="utf-8")
    review = {"run_id": "run-1", "findings_sha256": ANALYSIS.file_sha256(findings),
              "reviewer": "审阅者", "items": [{"ref": result(session)["findings"][0]["id"],
              "status": "accepted", "decision": "已审阅", "evidence": str(session.subject) + ":1"}]}
    manifest = session.module / "blueprint/runtime/run_manifest.yaml"
    manifest.write_text(yaml.safe_dump({"semantic_review": review}, allow_unicode=True), encoding="utf-8")
    assert ANALYSIS.check(session.args) != 0
    assert "P0" in check_report(session)


@pytest.mark.parametrize("source", ["shard", "report", "findings"])
def test_report_source_drift_still_blocks(session, source):
    assert publish(session, "P1") == 0
    findings = session.runtime / "findings.json"
    review = {"run_id": "run-1", "findings_sha256": ANALYSIS.file_sha256(findings),
              "reviewer": "审阅者", "items": [{"ref": result(session)["findings"][0]["id"],
              "status": "accepted", "decision": "已依据文件核对", "evidence": str(session.subject) + ":1"}]}
    manifest = session.module / "blueprint/runtime/run_manifest.yaml"
    manifest.write_text(yaml.safe_dump({"semantic_review": review}, allow_unicode=True), encoding="utf-8")
    assert ANALYSIS.check(session.args) == 0, check_report(session)
    if source == "shard":
        path = Path(session.unit["output"])
        data = json.loads(path.read_text(encoding="utf-8"))
        data["findings"][0]["detail"] = "来源发生变化"
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    elif source == "report":
        path = session.runtime / "report.md"
        path.write_text(path.read_text(encoding="utf-8") + "来源发生变化\n", encoding="utf-8")
    else:
        path = session.runtime / "findings.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["findings"][0]["detail"] = "报告发生变化"
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    assert ANALYSIS.check(session.args) != 0
    assert any(word in check_report(session) for word in ("不一致", "已变更"))


def unknown(text):
    return {"item": text, "disposition": "needs_input", "reason": "依据不足"}


def review_unknowns(session, indexes, status="accepted"):
    rows = result(session)["unknowns"]
    manifest = session.module / "blueprint/runtime/run_manifest.yaml"
    review = {"run_id": "run-1", "reviewer": "Agent", "unknown_items": [
        {"unknown": rows[i], "status": status, "decision": "核对后确认不影响实现",
         "evidence": [{"path": str(session.subject), "line": 1,
                       "sha256": ANALYSIS.file_sha256(session.subject)}]} for i in indexes]}
    manifest.write_text(yaml.safe_dump({"semantic_review": review}, allow_unicode=True), encoding="utf-8")
    return manifest


def test_unknown_agent_contract_and_mark(session, monkeypatch):
    assert publish(session, unknowns=[unknown("待核实")]) == 0
    assert ANALYSIS.check(session.args) != 0
    monkeypatch.setattr(STAGE_RUN, "module_dir", lambda _: session.module)
    monkeypatch.setattr(STAGE_RUN, "profile_lanes", lambda: session.profile["common"]["lanes"])
    monkeypatch.setattr(STAGE_RUN, "cross_step_evidence_issues", lambda *_: [])
    monkeypatch.setattr(STAGE_RUN, "snapshot", lambda *_: {"inputs": {}, "artifacts": {}})
    monkeypatch.setattr(STAGE_RUN, "_record_perf", lambda *a, **k: None)
    monkeypatch.setattr(STAGE_RUN.subprocess, "run", lambda *a, **k: SimpleNamespace(returncode=ANALYSIS.check(session.args), stdout="", stderr=""))
    mark = SimpleNamespace(stage="blueprint", lane="server", module_dir=str(session.module),
                           module="", skip_analysis=False, allow_open_blockers=False)
    assert STAGE_RUN.mark(mark) == 0
    marked = json.loads((session.module / "runtime/stage_runs/blueprint.json").read_text(encoding="utf-8"))
    assert "analysis_passed" not in marked
    review_unknowns(session, [0])
    assert ANALYSIS.check(session.args) == 0, check_report(session)
    assert STAGE_RUN.mark(mark) == 0
    review_unknowns(session, [0], "blocked")
    assert ANALYSIS.check(session.args) != 0
    assert STAGE_RUN.mark(mark) == 0


def test_remerge_reordering_and_single_change_preserve_only_matching_review(session):
    first, second, third = unknown("第一项"), unknown("第二项"), unknown("第三项")
    assert publish(session, unknowns=[first, second, third]) == 0
    review_unknowns(session, [0, 1, 2])
    assert ANALYSIS.check(session.args) == 0
    assert ANALYSIS.merge(session.args) == 0
    assert ANALYSIS.check(session.args) == 0
    assert ANALYSIS.select_targeted(session.args) == 0
    units = yaml.safe_load((session.runtime / "units.yaml").read_text(encoding="utf-8"))
    unit = units["shards"][0]
    plan_path = session.module / "plan.json"
    review_path = session.module / "review.json"
    subject = str(session.subject)
    plan = {"scope": "核对修复", "symbols": ["接口"], "repairs": [{"kind": "internal", "symbol": "接口",
            "source_kind": "baseline", "symbol_evidence": subject + ":1", "source_evidence": subject + ":1"}],
            "candidate_files": [subject], "finding_indexes": [], "unknown_indexes": [0, 1],
            "previous_sha256": ANALYSIS.file_sha256(Path(unit["previous_output"]))}
    plan_path.write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
    session.args.plan, session.args.review = str(plan_path), str(review_path)
    assert ANALYSIS.targeted_snapshot(session.args) == 0
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    review = {"plan_sha256": ANALYSIS.file_sha256(plan_path), "inputs_hash": plan["inputs_hash"],
              "finding_decisions": [], "unknown_decisions": [
                  {"index": 0, "status": "resolved", "evidence": subject + ":1"},
                  {"index": 1, "status": "updated", "evidence": subject + ":1", "item": unknown("变更项")} ]}
    review_path.write_text(json.dumps(review, ensure_ascii=False), encoding="utf-8")
    assert ANALYSIS.targeted(session.args) == 0
    assert ANALYSIS.merge(session.args) == 0
    assert ANALYSIS.check(session.args) != 0
    assert "变更项" in check_report(session)
    assert "第三项" not in check_report(session)
    manifest = session.module / "blueprint/runtime/run_manifest.yaml"
    doc = yaml.safe_load(manifest.read_text(encoding="utf-8"))
    saved = [doc["semantic_review"]["unknown_items"][2]]
    review_unknowns(session, [0])
    doc = yaml.safe_load(manifest.read_text(encoding="utf-8"))
    doc["semantic_review"]["unknown_items"].extend(saved)
    manifest.write_text(yaml.safe_dump(doc, allow_unicode=True), encoding="utf-8")
    assert ANALYSIS.check(session.args) == 0, check_report(session)


@pytest.mark.parametrize("drift", ["evidence", "run", "unknown", "missing_evidence", "duplicate"])
def test_unknown_review_drift_cannot_pass(session, drift):
    assert publish(session, unknowns=[unknown("待核实")]) == 0
    manifest = review_unknowns(session, [0])
    assert ANALYSIS.check(session.args) == 0
    doc = yaml.safe_load(manifest.read_text(encoding="utf-8"))
    if drift == "evidence":
        session.subject.write_text("变更后的依据\n", encoding="utf-8")
    elif drift == "run":
        doc["semantic_review"]["run_id"] = "其他运行"
    elif drift == "unknown":
        doc["semantic_review"]["unknown_items"][0]["unknown"]["reason"] = "其他原因"
    elif drift == "missing_evidence":
        doc["semantic_review"]["unknown_items"][0]["evidence"] = []
    else:
        doc["semantic_review"]["unknown_items"].append(doc["semantic_review"]["unknown_items"][0])
    manifest.write_text(yaml.safe_dump(doc, allow_unicode=True), encoding="utf-8")
    assert ANALYSIS.check(session.args) != 0


def test_legacy_unknown_review_cannot_authorize(session):
    assert publish(session, unknowns=[unknown("待核实")]) == 0
    findings = session.runtime / "findings.json"
    legacy = {"run_id": "run-1", "reviewer": "Agent", "findings_sha256": ANALYSIS.file_sha256(findings),
              "items": [{"ref": "unknown:0", "status": "accepted", "decision": "已核实", "evidence": str(session.subject) + ":1"}]}
    (session.module / "blueprint/runtime/run_manifest.yaml").write_text(yaml.safe_dump({"semantic_review": legacy}, allow_unicode=True), encoding="utf-8")
    assert ANALYSIS.check(session.args) != 0


def test_targeted_retained_unknown_requires_new_review(session):
    assert publish(session, unknowns=[unknown("待核实"), unknown("未受影响")]) == 0
    review_unknowns(session, [0, 1])
    assert ANALYSIS.check(session.args) == 0
    assert ANALYSIS.select_targeted(session.args) == 0
    unit = yaml.safe_load((session.runtime / "units.yaml").read_text(encoding="utf-8"))["shards"][0]
    subject = str(session.subject)
    plan_path, review_path = session.module / "plan.json", session.module / "review.json"
    plan = {"scope": "核对变更影响", "symbols": ["接口"], "repairs": [{"kind": "internal", "symbol": "接口",
            "source_kind": "baseline", "symbol_evidence": subject + ":1", "source_evidence": subject + ":1"}],
            "candidate_files": [subject], "finding_indexes": [], "unknown_indexes": [0],
            "previous_sha256": ANALYSIS.file_sha256(Path(unit["previous_output"]))}
    plan_path.write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
    session.args.plan, session.args.review = str(plan_path), str(review_path)
    assert ANALYSIS.targeted_snapshot(session.args) == 0
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    review = {"plan_sha256": ANALYSIS.file_sha256(plan_path), "inputs_hash": plan["inputs_hash"],
              "finding_decisions": [], "unknown_decisions": [{"index": 0, "status": "retained", "evidence": subject + ":1"}]}
    review_path.write_text(json.dumps(review, ensure_ascii=False), encoding="utf-8")
    assert ANALYSIS.targeted(session.args) == 0
    assert ANALYSIS.merge(session.args) == 0
    assert ANALYSIS.check(session.args) != 0
    assert "待核实" in check_report(session)
    assert "未受影响" not in check_report(session)


def test_review_evidence_only_drift_blocks(session):
    assert publish(session, unknowns=[unknown("待核实")]) == 0
    source = session.module / "source.md"
    source.write_text("独立裁定依据\n", encoding="utf-8")
    manifest = review_unknowns(session, [0])
    doc = yaml.safe_load(manifest.read_text(encoding="utf-8"))
    doc["semantic_review"]["unknown_items"][0]["evidence"] = [
        {"path": str(source), "line": 1, "sha256": ANALYSIS.file_sha256(source)}]
    manifest.write_text(yaml.safe_dump(doc, allow_unicode=True), encoding="utf-8")
    assert ANALYSIS.check(session.args) == 0
    source.write_text("独立依据已改变\n", encoding="utf-8")
    assert ANALYSIS.check(session.args) != 0
    assert "依据已变更" in check_report(session)


def test_p0_still_blocks_valid_unknown_review(session):
    assert publish(session, "P0", [unknown("待核实")]) != 0
    review_unknowns(session, [0])
    session.args.allow_p0 = True
    assert ANALYSIS.check(session.args) != 0
    assert "P0" in check_report(session)


@pytest.mark.parametrize("action", ["resolved", "updated"])
def test_targeted_cannot_close_unjudged_unknown(session, action, capsys):
    assert publish(session, unknowns=[unknown("待核实")]) == 0
    (session.module / "blueprint/runtime/run_manifest.yaml").write_text("semantic_review:\n  run_id: run-1\n  reviewer: Agent\n", encoding="utf-8")
    assert ANALYSIS.select_targeted(session.args) == 0
    unit = yaml.safe_load((session.runtime / "units.yaml").read_text(encoding="utf-8"))["shards"][0]
    subject = str(session.subject)
    plan_path, review_path = session.module / "plan.json", session.module / "review.json"
    plan = {"scope": "核对变更影响", "symbols": ["接口"], "repairs": [{"kind": "internal", "symbol": "接口",
            "source_kind": "baseline", "symbol_evidence": subject + ":1", "source_evidence": subject + ":1"}],
            "candidate_files": [subject], "finding_indexes": [], "unknown_indexes": [0],
            "previous_sha256": ANALYSIS.file_sha256(Path(unit["previous_output"]))}
    plan_path.write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
    session.args.plan, session.args.review = str(plan_path), str(review_path)
    assert ANALYSIS.targeted_snapshot(session.args) == 0
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    decision = {"index": 0, "status": action, "evidence": subject + ":1"}
    if action == "updated":
        decision["item"] = {"item": "待核实", "disposition": "accepted", "reason": "已核对"}
    review = {"plan_sha256": ANALYSIS.file_sha256(plan_path), "inputs_hash": plan["inputs_hash"],
              "finding_decisions": [], "unknown_decisions": [decision]}
    review_path.write_text(json.dumps(review, ensure_ascii=False), encoding="utf-8")
    assert ANALYSIS.targeted(session.args) != 0
    assert "关闭 unknown 前须完成逐项裁定" in capsys.readouterr().out


@pytest.mark.parametrize("action", ["resolved", "updated", "source_race"])
def test_targeted_closes_judged_unknown(session, action, monkeypatch):
    assert publish(session, unknowns=[unknown("待核实")]) == 0
    review_unknowns(session, [0])
    assert ANALYSIS.select_targeted(session.args) == 0
    unit = yaml.safe_load((session.runtime / "units.yaml").read_text(encoding="utf-8"))["shards"][0]
    subject = str(session.subject)
    plan_path, review_path = session.module / "plan.json", session.module / "review.json"
    plan = {"scope": "核对", "symbols": ["接口"], "repairs": [{"kind": "internal", "symbol": "接口", "source_kind": "baseline", "symbol_evidence": subject + ":1", "source_evidence": subject + ":1"}], "candidate_files": [subject], "finding_indexes": [], "unknown_indexes": [0], "previous_sha256": ANALYSIS.file_sha256(Path(unit["previous_output"]))}
    plan_path.write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
    session.args.plan, session.args.review = str(plan_path), str(review_path)
    assert ANALYSIS.targeted_snapshot(session.args) == 0
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    decision = {"index": 0, "status": action, "evidence": subject + ":1"}
    if action == "updated":
        decision["item"] = {"item": "待核实", "disposition": "accepted", "reason": "核对通过", "evidence": subject + ":1"}
    review = {"plan_sha256": ANALYSIS.file_sha256(plan_path), "inputs_hash": plan["inputs_hash"], "finding_decisions": [], "unknown_decisions": [decision]}
    review_path.write_text(json.dumps(review, ensure_ascii=False), encoding="utf-8")
    if action == "source_race":
        decision["status"] = "resolved"
        review_path.write_text(json.dumps(review, ensure_ascii=False), encoding="utf-8")
        link = ANALYSIS.os.link
        def changed(source, target):
            link(source, target)
            manifest = session.module / "blueprint/runtime/run_manifest.yaml"
            doc = yaml.safe_load(manifest.read_text(encoding="utf-8"))
            doc["semantic_review"]["unknown_items"][0]["status"] = "blocked"
            manifest.write_text(yaml.safe_dump(doc, allow_unicode=True), encoding="utf-8")
        monkeypatch.setattr(ANALYSIS.os, "link", changed)
        assert ANALYSIS.targeted(session.args) != 0
        assert not Path(unit["output"]).exists()
        return
    assert ANALYSIS.targeted(session.args) == 0
    assert ANALYSIS.merge(session.args) == 0
    assert ANALYSIS.check(session.args) == 0, check_report(session)


@pytest.mark.parametrize("legacy", [{"item": "口径未定", "reason": "依据不足"}, "口径未定"])
def test_legacy_unknown_missing_disposition_never_implicitly_accepted(session, legacy):
    assert publish(session, unknowns=[]) == 0
    path = Path(session.unit["output"])
    data = json.loads(path.read_text(encoding="utf-8"))
    data["unknowns"] = [legacy]
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    # 模拟旧工具合并结果；仅剥除旧工具尚未报告的严格格式错误。
    ANALYSIS.merge(session.args)
    findings = session.runtime / "findings.json"
    data = json.loads(findings.read_text(encoding="utf-8"))
    data["issues"] = [issue for issue in data["issues"] if "unknown 须含" not in issue and "结果快照" not in issue]
    findings.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    units_path = session.runtime / "units.yaml"
    units = yaml.safe_load(units_path.read_text(encoding="utf-8"))
    units["shards"][0]["result_sha256"] = ANALYSIS.file_sha256(path)
    units_path.write_text(yaml.safe_dump(units, allow_unicode=True, sort_keys=False), encoding="utf-8")
    data["output_sha256"]["units"] = ANALYSIS.file_sha256(units_path)
    data["merge_hash"] = ANALYSIS.compute_merge_hash(units["shards"], session.runtime / "shards")
    findings.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    assert ANALYSIS.check(session.args) != 0
    assert "unknown 须含" in check_report(session)


def test_legacy_accepted_finding_review_does_not_force_whole_report_resign(session):
    assert publish(session, "P1", [unknown("待核实")]) == 0
    manifest = review_unknowns(session, [0])
    doc = yaml.safe_load(manifest.read_text(encoding="utf-8"))
    doc["semantic_review"]["items"] = [{"ref": result(session)["findings"][0]["id"], "status": "accepted",
        "decision": "已核实", "evidence": str(session.subject) + ":1"}]
    doc["semantic_review"]["findings_sha256"] = ANALYSIS.file_sha256(session.runtime / "findings.json")
    archived = session.module / "old-findings.json"
    archived.write_bytes((session.runtime / "findings.json").read_bytes())
    doc["semantic_review"]["legacy_report"] = str(archived)
    manifest.write_text(yaml.safe_dump(doc, allow_unicode=True), encoding="utf-8")
    assert ANALYSIS.check(session.args) == 0
    assert ANALYSIS.select_targeted(session.args) == 0
    unit = yaml.safe_load((session.runtime / "units.yaml").read_text(encoding="utf-8"))["shards"][0]
    subject = str(session.subject)
    plan_path, review_path = session.module / "plan.json", session.module / "review.json"
    plan = {"scope": "核对待输入项", "symbols": ["接口"], "repairs": [{"kind": "internal", "symbol": "接口",
            "source_kind": "baseline", "symbol_evidence": subject + ":1", "source_evidence": subject + ":1"}],
            "candidate_files": [subject], "finding_indexes": [], "unknown_indexes": [0],
            "previous_sha256": ANALYSIS.file_sha256(Path(unit["previous_output"]))}
    plan_path.write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
    session.args.plan, session.args.review = str(plan_path), str(review_path)
    assert ANALYSIS.targeted_snapshot(session.args) == 0
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    review = {"plan_sha256": ANALYSIS.file_sha256(plan_path), "inputs_hash": plan["inputs_hash"],
              "finding_decisions": [], "unknown_decisions": [{"index": 0, "status": "retained", "evidence": subject + ":1"}]}
    review_path.write_text(json.dumps(review, ensure_ascii=False), encoding="utf-8")
    assert ANALYSIS.targeted(session.args) == 0
    assert ANALYSIS.merge(session.args) == 0
    # 只替换受影响项的裁定，旧 finding 审阅不应形成整包摘要死循环。
    doc["semantic_review"]["unknown_items"][0]["unknown"] = result(session)["unknowns"][0]
    manifest.write_text(yaml.safe_dump(doc, allow_unicode=True), encoding="utf-8")
    assert ANALYSIS.check(session.args) != 0
    item = doc["semantic_review"]["items"][0]
    item.update({"finding": result(session)["findings"][0], "rechecked_run_id": "run-1", "rechecked_by": "Agent"})
    manifest.write_text(yaml.safe_dump(doc, allow_unicode=True), encoding="utf-8")
    assert ANALYSIS.check(session.args) == 0, check_report(session)


def test_targeted_closure_rejects_forged_report_source(session):
    assert publish(session, unknowns=[unknown("甲项")]) == 0
    review_unknowns(session, [0])
    assert ANALYSIS.select_targeted(session.args) == 0
    unit = yaml.safe_load((session.runtime / "units.yaml").read_text(encoding="utf-8"))["shards"][0]
    subject = str(session.subject)
    plan_path, review_path = session.module / "plan.json", session.module / "review.json"
    plan = {"scope": "核对待输入项", "symbols": ["接口"], "repairs": [{"kind": "internal", "symbol": "接口",
            "source_kind": "baseline", "symbol_evidence": subject + ":1", "source_evidence": subject + ":1"}],
            "candidate_files": [subject], "finding_indexes": [], "unknown_indexes": [0],
            "previous_sha256": ANALYSIS.file_sha256(Path(unit["previous_output"]))}
    plan_path.write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
    session.args.plan, session.args.review = str(plan_path), str(review_path)
    assert ANALYSIS.targeted_snapshot(session.args) == 0
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    review_path.write_text(json.dumps({"plan_sha256": ANALYSIS.file_sha256(plan_path), "inputs_hash": plan["inputs_hash"],
        "finding_decisions": [], "unknown_decisions": [{"index": 0, "status": "resolved", "evidence": subject + ":1"}]}, ensure_ascii=False), encoding="utf-8")
    findings = session.runtime / "findings.json"
    payload = json.loads(findings.read_text(encoding="utf-8"))
    payload["unknowns"][0]["item"] = "伪造项"
    findings.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    assert ANALYSIS.targeted(session.args) != 0


@pytest.mark.parametrize("source", ["shard", "report", "findings"])
def test_unsigned_report_source_drift_still_blocks(session, source):
    assert publish(session, "P1") == 0
    assert ANALYSIS.check(session.args) == 0
    path = {"shard": Path(session.unit["output"]), "report": session.runtime / "report.md",
            "findings": session.runtime / "findings.json"}[source]
    if source == "report":
        path.write_text(path.read_text(encoding="utf-8") + "变更\n", encoding="utf-8")
    else:
        data = json.loads(path.read_text(encoding="utf-8"))
        data["findings"][0]["detail"] = "来源发生变化"
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    assert ANALYSIS.check(session.args) != 0
    assert any(word in check_report(session) for word in ("不一致", "已变更"))


def test_evidence_fragment_survives_move_but_not_change_or_duplicates(session):
    assert publish(session, unknowns=[unknown("待核实")]) == 0
    source = session.module / "source.md"
    source.write_text("开头\n确认的独特依据\n结尾\n", encoding="utf-8")
    manifest = review_unknowns(session, [0])
    doc = yaml.safe_load(manifest.read_text(encoding="utf-8"))
    doc["semantic_review"]["unknown_items"][0]["evidence"] = [{"path": str(source), "line": 2, "text": "确认的独特依据"}]
    manifest.write_text(yaml.safe_dump(doc, allow_unicode=True), encoding="utf-8")
    assert ANALYSIS.check(session.args) == 0, check_report(session)
    source.write_text("额外行\n开头\n确认的独特依据\n其他结尾\n", encoding="utf-8")
    assert ANALYSIS.check(session.args) == 0, check_report(session)
    source.write_text("确认的独特依据\n确认的独特依据\n", encoding="utf-8")
    assert ANALYSIS.check(session.args) != 0
    source.write_text("被修改的依据\n", encoding="utf-8")
    assert ANALYSIS.check(session.args) != 0


def test_mixed_legacy_finding_review_must_bind_actual_report_and_ref(session):
    assert publish(session, "P1", [unknown("待核实")]) == 0
    manifest = review_unknowns(session, [0])
    doc = yaml.safe_load(manifest.read_text(encoding="utf-8"))
    review = doc["semantic_review"]
    review["items"] = [{"ref": result(session)["findings"][0]["id"], "status": "accepted", "decision": "核实", "evidence": str(session.subject) + ":1"}]
    review["findings_sha256"] = "stale"
    manifest.write_text(yaml.safe_dump(doc, allow_unicode=True), encoding="utf-8")
    assert ANALYSIS.check(session.args) != 0
    review["findings_sha256"] = ANALYSIS.file_sha256(session.runtime / "findings.json")
    review["items"][0]["ref"] = "F-不存在"
    manifest.write_text(yaml.safe_dump(doc, allow_unicode=True), encoding="utf-8")
    assert ANALYSIS.check(session.args) != 0


def test_archived_finding_cannot_be_rebound_to_changed_fact(session):
    assert publish(session, "P1", [unknown("待核实")]) == 0
    manifest = review_unknowns(session, [0])
    old_path = session.module / "old-findings.json"
    old_path.write_bytes((session.runtime / "findings.json").read_bytes())
    doc = yaml.safe_load(manifest.read_text(encoding="utf-8"))
    doc["semantic_review"].update({"legacy_report": str(old_path), "findings_sha256": ANALYSIS.file_sha256(old_path),
        "items": [{"ref": result(session)["findings"][0]["id"], "status": "accepted", "decision": "已核实", "evidence": str(session.subject) + ":1"}]})
    manifest.write_text(yaml.safe_dump(doc, allow_unicode=True), encoding="utf-8")
    old = json.loads(old_path.read_text(encoding="utf-8"))
    old["findings"][0]["detail"] = "另一事实"
    old_path.write_text(json.dumps(old, ensure_ascii=False), encoding="utf-8")
    doc["semantic_review"]["findings_sha256"] = ANALYSIS.file_sha256(old_path)
    manifest.write_text(yaml.safe_dump(doc, allow_unicode=True), encoding="utf-8")
    assert ANALYSIS.check(session.args) != 0
    assert "重新核实" in check_report(session)


@pytest.mark.parametrize("disposition", ["accepted", "not_applicable"])
def test_first_analysis_closed_unknown_requires_source(session, disposition):
    assert publish(session, unknowns=[{"item": "待核实", "disposition": disposition, "reason": "确认"}]) != 0
    assert ANALYSIS.check(session.args) != 0


@pytest.mark.parametrize("disposition", ["accepted", "not_applicable"])
def test_first_analysis_closed_unknown_has_snapshot_source(session, disposition):
    row = {"item": "已确认", "disposition": disposition, "reason": "依据明确", "evidence": str(session.subject) + ":1"}
    assert publish(session, unknowns=[row]) == 0
    assert ANALYSIS.check(session.args) == 0, check_report(session)


def test_targeted_close_rejects_modified_findings_generation(session, capsys):
    assert publish(session, unknowns=[unknown("甲项")]) == 0
    review_unknowns(session, [0])
    assert ANALYSIS.select_targeted(session.args) == 0
    unit = yaml.safe_load((session.runtime / "units.yaml").read_text(encoding="utf-8"))["shards"][0]
    subject = str(session.subject)
    plan_path, review_path = session.module / "plan.json", session.module / "review.json"
    plan = {"scope": "核对", "symbols": ["接口"], "repairs": [{"kind": "internal", "symbol": "接口", "source_kind": "baseline", "symbol_evidence": subject + ":1", "source_evidence": subject + ":1"}], "candidate_files": [subject], "finding_indexes": [], "unknown_indexes": [0], "previous_sha256": ANALYSIS.file_sha256(Path(unit["previous_output"]))}
    plan_path.write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
    session.args.plan, session.args.review = str(plan_path), str(review_path)
    assert ANALYSIS.targeted_snapshot(session.args) == 0
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    review_path.write_text(json.dumps({"plan_sha256": ANALYSIS.file_sha256(plan_path), "inputs_hash": plan["inputs_hash"], "finding_decisions": [], "unknown_decisions": [{"index": 0, "status": "resolved", "evidence": subject + ":1"}]}, ensure_ascii=False), encoding="utf-8")
    findings = session.runtime / "findings.json"
    payload = json.loads(findings.read_text(encoding="utf-8"))
    payload["summary"]["unknowns_total"] = 987
    findings.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    assert ANALYSIS.targeted(session.args) != 0
    assert "报告" in capsys.readouterr().out


def test_targeted_rejects_preselection_changed_report_summary(session, capsys):
    assert publish(session, unknowns=[unknown("甲项")]) == 0
    review_unknowns(session, [0])
    findings = session.runtime / "findings.json"
    payload = json.loads(findings.read_text(encoding="utf-8"))
    payload["summary"]["unknowns_total"] = 987
    findings.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    assert ANALYSIS.select_targeted(session.args) != 0
    assert "报告" in capsys.readouterr().out


def test_targeted_rejects_preselection_changed_finding(session, capsys):
    assert publish(session, "P1", [unknown("甲项")]) == 0
    review_unknowns(session, [0])
    findings = session.runtime / "findings.json"
    payload = json.loads(findings.read_text(encoding="utf-8"))
    payload["findings"][0]["detail"] = "被改写的结论"
    findings.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    assert ANALYSIS.select_targeted(session.args) != 0
    assert "报告" in capsys.readouterr().out


def test_empty_legacy_items_do_not_block_new_contract(session):
    assert publish(session, unknowns=[unknown("待核实")]) == 0
    manifest = review_unknowns(session, [0])
    doc = yaml.safe_load(manifest.read_text(encoding="utf-8"))
    doc["semantic_review"]["items"] = []
    manifest.write_text(yaml.safe_dump(doc, allow_unicode=True), encoding="utf-8")
    assert ANALYSIS.check(session.args) == 0, check_report(session)


@pytest.fixture(params=["game-mahjong", "game-zipai"])
def isolated_cli(tmp_path, request):
    root = tmp_path / "repo"
    target = root / "scripts/common"
    target.mkdir(parents=True)
    for path in HERE.glob("*.py"):
        if not path.name.startswith("test_"):
            shutil.copy2(path, target / path.name)
    cfg = target / "analysis/stages.yaml"
    cfg.parent.mkdir()
    shutil.copy2(REAL_CONFIG, cfg)
    profile_path = HERE.parents[1] / "profiles" / request.param / "profile.yaml"
    profile = yaml.safe_load(profile_path.read_text(encoding="utf-8"))
    assert profile["common"]["profile"] == request.param
    module = root / "module"
    (module / "brief/stages").mkdir(parents=True)
    (module / "change.yaml").write_text(yaml.safe_dump({"project_profile": request.param}), encoding="utf-8")
    stage = yaml.safe_load(cfg.read_text(encoding="utf-8"))["stages"]["blueprint"]
    for raw in list(stage.get("lookup_paths") or []) + list(stage.get("context") or []):
        path = module / raw
        if raw == "brief/stages":
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("依据\n", encoding="utf-8")
    for name in ("dd_a", "dd_b"):
        path = module / "blueprint/server" / (name + ".md")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("依据\n", encoding="utf-8")
    start = module / "runtime/stage_runs/blueprint.start.json"
    start.parent.mkdir(parents=True)
    start.write_text(json.dumps({"run_id": "run-1", "lane": "server"}), encoding="utf-8")
    def cli(action, *extra):
        cmd = [sys.executable, "-B", str(target / "tool-common-analysis.py"), action, "--stage", "blueprint", "--module-dir", str(module), *extra]
        return subprocess.run(cmd, cwd=root, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8"}, capture_output=True, text=True, encoding="utf-8")
    return SimpleNamespace(root=root, module=module, stage=stage, cli=cli, runtime=module / "blueprint/runtime/analysis")


def cli_populate(case, rows_by_shard=None, reads_by_shard=None, severity="P1"):
    assert case.cli("prepare").returncode == 0
    units = yaml.safe_load((case.runtime / "units.yaml").read_text(encoding="utf-8"))
    for unit in units["shards"]:
        sid = unit["id"]
        extra = sum((["--read-file", str(path)] for path in (reads_by_shard or {}).get(sid, [])), [])
        snap = case.cli("initial-snapshot", "--shard", sid, *extra)
        assert snap.returncode == 0, snap.stdout + snap.stderr
        subject = str(case.module / "blueprint/server" / (sid + ".md"))
        rows = rows_by_shard.get(sid, []) if rows_by_shard is not None else ([unknown("待核实")] if sid == "dd_a" else [])
        findings = [{"kind": "design", "severity": severity, "evidence": subject + ":1", "detail": "独立事实", "fixable": True, "suggest": "核对"}] if sid == "dd_b" else []
        data = {"shard": sid, "stage": "blueprint", "inputs_hash": unit["inputs_hash"], "checked": case.stage["checklist"], "checked_files": [], "dependency_files": [subject], "dependency_regions": [], "unknowns": rows, "findings": findings,
                "initial_snapshot_sha256": ANALYSIS.file_sha256(case.runtime / "shards/_initial" / (sid + ".json"))}
        Path(unit["output"]).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    result = case.cli("merge")
    assert result.returncode == (1 if severity == "P0" else 0), result.stdout + result.stderr


def cli_review(case, *, legacy=False):
    findings = json.loads((case.runtime / "findings.json").read_text(encoding="utf-8"))
    evidence = case.module / "blueprint/server/dd_a.md"
    review = {"run_id": "run-1", "reviewer": "Agent", "unknown_items": [{"unknown": findings["unknowns"][0], "status": "accepted", "decision": "核对后无影响", "evidence": [{"path": str(evidence), "line": 1, "text": "依据"}]}]}
    if legacy:
        review.update({"findings_sha256": ANALYSIS.file_sha256(case.runtime / "findings.json"), "items": [{"ref": findings["findings"][0]["id"], "status": "accepted", "decision": "已核对", "evidence": str(evidence) + ":999"}]})
    path = case.module / "blueprint/runtime/run_manifest.yaml"
    path.write_text(yaml.safe_dump({"semantic_review": review}, allow_unicode=True), encoding="utf-8")
    return path


@pytest.mark.parametrize("kind", ["peer_shard", "peer_input", "peer_missing", "extra_shard", "added_subject", "unchanged"])
def test_cli_closing_refuses_changed_other_shard_or_input(isolated_cli, kind):
    case = isolated_cli
    cli_populate(case)
    cli_review(case)
    assert case.cli("select-targeted", "--shard", "dd_a").returncode == 0
    unit = next(x for x in yaml.safe_load((case.runtime / "units.yaml").read_text(encoding="utf-8"))["shards"] if x["id"] == "dd_a")
    subject = str(case.module / "blueprint/server/dd_a.md")
    plan_path, review_path = case.module / "plan.json", case.module / "review.json"
    plan = {"scope": "核对", "symbols": ["接口"], "repairs": [{"kind": "internal", "symbol": "接口", "source_kind": "baseline", "symbol_evidence": subject + ":1", "source_evidence": subject + ":1"}], "candidate_files": [subject], "finding_indexes": [], "unknown_indexes": [0], "previous_sha256": ANALYSIS.file_sha256(Path(unit["previous_output"]))}
    plan_path.write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
    assert case.cli("targeted-snapshot", "--shard", "dd_a", "--plan", str(plan_path)).returncode == 0
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    review_path.write_text(json.dumps({"plan_sha256": ANALYSIS.file_sha256(plan_path), "inputs_hash": plan["inputs_hash"], "finding_decisions": [], "unknown_decisions": [{"index": 0, "status": "resolved", "evidence": subject + ":1"}]}, ensure_ascii=False), encoding="utf-8")
    target = case.runtime / "shards/dd_b.json" if kind == "peer_shard" else case.module / "blueprint/server/dd_b.md"
    if kind == "peer_missing":
        target = case.runtime / "shards/dd_b.json"
        target.unlink()
    elif kind == "extra_shard":
        target = case.runtime / "shards/extra.json"
        target.write_text("{}", encoding="utf-8")
    elif kind == "added_subject":
        target = case.module / "blueprint/server/dd_c.md"
        target.write_text("依据\n", encoding="utf-8")
    elif kind != "unchanged":
        target.write_text(target.read_text(encoding="utf-8") + "变更\n", encoding="utf-8")
    saved = target.read_bytes() if target.exists() else None
    result = case.cli("targeted", "--shard", "dd_a", "--plan", str(plan_path), "--review", str(review_path))
    assert (result.returncode == 0) == (kind == "unchanged"), result.stdout + result.stderr
    assert (target.read_bytes() if target.exists() else None) == saved
    assert (case.runtime / "shards/dd_a.json").exists() == (kind == "unchanged")


def test_cli_legacy_reassessment_migrates_only_selected_item(isolated_cli):
    case = isolated_cli
    cli_populate(case)
    path = cli_review(case, legacy=True)
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    review = doc["semantic_review"]
    review["findings_sha256"] = "旧版本"
    item = review["items"][0]
    item.update({"finding": json.loads((case.runtime / "findings.json").read_text(encoding="utf-8"))["findings"][0],
                 "rechecked_run_id": "run-1", "rechecked_by": "Agent", "evidence": str(case.module / "blueprint/server/dd_b.md") + ":1"})
    path.write_text(yaml.safe_dump(doc, allow_unicode=True), encoding="utf-8")
    result = case.cli("check", "--gate")
    assert result.returncode == 0, result.stdout + result.stderr


def test_cli_legacy_finding_invalid_evidence_blocked(isolated_cli):
    case = isolated_cli
    cli_populate(case)
    cli_review(case, legacy=True)
    result = case.cli("check", "--gate")
    assert result.returncode != 0, result.stdout + result.stderr


def test_cli_legacy_forged_backup_requires_reassessment(isolated_cli):
    case = isolated_cli
    cli_populate(case)
    path = cli_review(case, legacy=True)
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    old = json.loads((case.runtime / "findings.json").read_text(encoding="utf-8"))
    old["unknowns"].append(unknown("伪造旧记录"))
    backup = case.module / "old.json"
    backup.write_text(json.dumps(old, ensure_ascii=False), encoding="utf-8")
    review = doc["semantic_review"]
    review["legacy_report"] = str(backup)
    review["findings_sha256"] = ANALYSIS.file_sha256(backup)
    review["items"][0]["evidence"] = str(case.module / "blueprint/server/dd_a.md") + ":1"
    path.write_text(yaml.safe_dump(doc, allow_unicode=True), encoding="utf-8")
    result = case.cli("check", "--gate")
    assert result.returncode != 0, result.stdout + result.stderr


def test_cli_initial_closed_evidence_drift_and_unrelated_lines(isolated_cli):
    case = isolated_cli
    source = case.module / "brief/stages/source.md"
    source.write_text("前文\n唯一依据\n后文\n", encoding="utf-8")
    row = {"item": "已核实", "disposition": "accepted", "reason": "依据明确", "evidence": str(source) + ":2", "evidence_text": "唯一依据"}
    cli_populate(case, {"dd_a": [row]}, {"dd_a": [source]})
    result = case.cli("check", "--gate")
    assert result.returncode == 0, result.stdout + result.stderr
    source.write_text("新增\n前文\n唯一依据\n别的后文\n", encoding="utf-8")
    result = case.cli("check", "--gate")
    assert result.returncode == 0, result.stdout + result.stderr
    source.write_text("新增\n前文\n变化的依据\n别的后文\n", encoding="utf-8")
    result = case.cli("check", "--gate")
    assert result.returncode != 0, result.stdout + result.stderr
    source.write_text("唯一依据\n唯一依据\n", encoding="utf-8")
    assert case.cli("check", "--gate").returncode != 0


@pytest.mark.parametrize("severity", ["P1", "P0"])
@pytest.mark.parametrize("tamper", [False, True])
def test_cli_two_selected_unknowns_close_without_losing_other_result(isolated_cli, severity, tamper):
    case = isolated_cli
    cli_populate(case, {"dd_a": [unknown("甲")], "dd_b": [unknown("乙")]}, severity=severity)
    findings = json.loads((case.runtime / "findings.json").read_text(encoding="utf-8"))
    evidence = str(case.module / "blueprint/server/dd_a.md")
    manifest = {"semantic_review": {"run_id": "run-1", "reviewer": "Agent", "unknown_items": [
        {"unknown": row, "status": "accepted", "decision": "核对不影响", "evidence": [{"path": evidence, "line": 1, "text": "依据"}]} for row in findings["unknowns"]]}}
    (case.module / "blueprint/runtime/run_manifest.yaml").write_text(yaml.safe_dump(manifest, allow_unicode=True), encoding="utf-8")
    for sid in ("dd_a", "dd_b"):
        result = case.cli("select-targeted", "--shard", sid)
        assert result.returncode == 0, result.stdout + result.stderr
    plans = []
    for sid in ("dd_a", "dd_b"):
        unit = next(x for x in yaml.safe_load((case.runtime / "units.yaml").read_text(encoding="utf-8"))["shards"] if x["id"] == sid)
        subject = str(case.module / "blueprint/server" / (sid + ".md"))
        plan_path, review_path = case.module / (sid + "-plan.json"), case.module / (sid + "-review.json")
        plan = {"scope": "核对", "symbols": ["接口"], "repairs": [{"kind": "internal", "symbol": "接口", "source_kind": "baseline", "symbol_evidence": subject + ":1", "source_evidence": subject + ":1"}], "candidate_files": [subject], "finding_indexes": [], "unknown_indexes": [0], "previous_sha256": ANALYSIS.file_sha256(Path(unit["previous_output"]))}
        plan_path.write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
        snap = case.cli("targeted-snapshot", "--shard", sid, "--plan", str(plan_path))
        assert snap.returncode == 0, snap.stdout + snap.stderr
        plan = json.loads(plan_path.read_text(encoding="utf-8"))
        review_path.write_text(json.dumps({"plan_sha256": ANALYSIS.file_sha256(plan_path), "inputs_hash": plan["inputs_hash"], "finding_decisions": [], "unknown_decisions": [{"index": 0, "status": "resolved", "evidence": subject + ":1"}]}, ensure_ascii=False), encoding="utf-8")
        plans.append((sid, plan_path, review_path))
    if tamper:
        units = yaml.safe_load((case.runtime / "units.yaml").read_text(encoding="utf-8"))
        peer = next(x for x in units["shards"] if x["id"] == "dd_b")
        old = Path(peer["previous_output"])
        old.write_text(old.read_text(encoding="utf-8") + "篡改", encoding="utf-8")
        result = case.cli("targeted", "--shard", "dd_a", "--plan", str(plans[0][1]), "--review", str(plans[0][2]))
        assert result.returncode != 0
        assert not (case.runtime / "shards/dd_a.json").exists()
        return
    for sid, plan_path, review_path in plans:
        result = case.cli("targeted", "--shard", sid, "--plan", str(plan_path), "--review", str(review_path))
        assert result.returncode == 0, result.stdout + result.stderr
    result = case.cli("merge")
    assert result.returncode == (1 if severity == "P0" else 0), result.stdout + result.stderr
    result = case.cli("check", "--gate")
    assert result.returncode == (1 if severity == "P0" else 0), result.stdout + result.stderr
    if severity == "P0":
        assert json.loads((case.runtime / "findings.json").read_text(encoding="utf-8"))["summary"]["p0"] == 1


def test_cli_cross_generation_unknown_old_ref_cannot_be_fabricated(isolated_cli):
    case = isolated_cli
    cli_populate(case)
    path = cli_review(case, legacy=True)
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    review = doc["semantic_review"]
    review["findings_sha256"] = "旧版本"
    review["items"][0].update({"ref": "F-不存在", "finding": json.loads((case.runtime / "findings.json").read_text(encoding="utf-8"))["findings"][0], "rechecked_run_id": "run-1", "rechecked_by": "Agent", "evidence": str(case.module / "blueprint/server/dd_b.md") + ":1"})
    path.write_text(yaml.safe_dump(doc, allow_unicode=True), encoding="utf-8")
    result = case.cli("check", "--gate")
    assert result.returncode != 0, result.stdout + result.stderr


@pytest.mark.parametrize("mode", ["success", "outside_snapshot", "archive", "missing_decision", "after_snapshot", "unreviewed_p0"])
def test_cli_mutual_selected_repairs_close_in_order(isolated_cli, mode):
    case = isolated_cli
    files = {sid: case.module / "blueprint/server" / (sid + ".md") for sid in ("dd_a", "dd_b")}
    # 两个分片显式登记对方依赖，第三片用于验证未选分片独立性。
    (case.module / "blueprint/server/dd_c.md").write_text("无关\n", encoding="utf-8")
    assert case.cli("prepare").returncode == 0
    units = yaml.safe_load((case.runtime / "units.yaml").read_text(encoding="utf-8"))
    for unit in units["shards"]:
        sid = unit["id"]
        subject = case.module / "blueprint/server" / (sid + ".md")
        deps = [subject] + ([files["dd_b" if sid == "dd_a" else "dd_a"]] if sid in files else [])
        extra = sum((["--read-file", str(p)] for p in deps), [])
        snap = case.cli("initial-snapshot", "--shard", sid, *extra)
        assert snap.returncode == 0, snap.stdout + snap.stderr
        findings = ([{"kind": "design", "severity": "P0", "evidence": str(subject) + ":1", "detail": "旧阻断", "fixable": True, "suggest": "修复"}] if sid == "dd_b" and mode == "unreviewed_p0" else [])
        data = {"shard": sid, "stage": "blueprint", "inputs_hash": unit["inputs_hash"], "checked": case.stage["checklist"], "checked_files": [], "dependency_files": list(map(str, deps)), "dependency_regions": [], "unknowns": [unknown(sid)] if sid in files else [], "findings": findings,
                "initial_snapshot_sha256": ANALYSIS.file_sha256(case.runtime / "shards/_initial" / (sid + ".json"))}
        Path(unit["output"]).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    merged = case.cli("merge")
    assert merged.returncode == (1 if mode == "unreviewed_p0" else 0), merged.stdout + merged.stderr
    report = json.loads((case.runtime / "findings.json").read_text(encoding="utf-8"))
    manifest = {"semantic_review": {"run_id": "run-1", "reviewer": "Agent", "unknown_items": [
        {"unknown": row, "status": "accepted", "decision": "核对不影响", "evidence": [{"path": str(files[row["shard"]]), "line": 1, "text": "依据"}]} for row in report["unknowns"]]}}
    (case.module / "blueprint/runtime/run_manifest.yaml").write_text(yaml.safe_dump(manifest, allow_unicode=True), encoding="utf-8")
    for sid in files:
        result = case.cli("select-targeted", "--shard", sid)
        assert result.returncode == 0, result.stdout + result.stderr
    for path in files.values():
        path.write_text("依据\n修复后\n", encoding="utf-8")
    plans = {}
    for sid, subject in files.items():
        units = yaml.safe_load((case.runtime / "units.yaml").read_text(encoding="utf-8"))
        unit = next(row for row in units["shards"] if row["id"] == sid)
        changes = ANALYSIS.changed_declared_dependencies(case.module, unit)
        candidates = [str(p) for p in files.values()]
        if mode == "outside_snapshot" and sid == "dd_a":
            candidates = [str(subject)]
        plan_path, review_path = case.module / (sid + "-mutual-plan.json"), case.module / (sid + "-mutual-review.json")
        plan = {"scope": "已核实双方接口与调用关系", "symbols": ["接口"], "repairs": [{"kind": "internal", "symbol": "接口", "source_kind": "baseline", "symbol_evidence": str(subject) + ":1", "source_evidence": str(subject) + ":1"}], "candidate_files": candidates, "finding_indexes": [], "unknown_indexes": [0], "previous_sha256": ANALYSIS.file_sha256(Path(unit["previous_output"]))}
        plan_path.write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
        snap = case.cli("targeted-snapshot", "--shard", sid, "--plan", str(plan_path))
        assert snap.returncode == 0, snap.stdout + snap.stderr
        plan = json.loads(plan_path.read_text(encoding="utf-8"))
        decisions = [{"file": path, **value, "status": "reviewed", "reason": "已核实接口影响", "evidence": str(subject) + ":1"} for path, value in changes.items()]
        if mode == "missing_decision" and sid == "dd_a":
            decisions.pop()
        review = {"plan_sha256": ANALYSIS.file_sha256(plan_path), "inputs_hash": plan["inputs_hash"], "finding_decisions": [], "unknown_decisions": [{"index": 0, "status": "resolved", "evidence": str(subject) + ":1"}], "dependency_change_decisions": decisions}
        review_path.write_text(json.dumps(review, ensure_ascii=False), encoding="utf-8")
        plans[sid] = (plan_path, review_path, unit)
    if mode == "archive":
        previous = Path(plans["dd_b"][2]["previous_output"])
        previous.write_text(previous.read_text(encoding="utf-8") + "篡改", encoding="utf-8")
    if mode == "after_snapshot":
        files["dd_b"].write_text("依据\n快照后变化\n", encoding="utf-8")
    for sid in files:
        plan_path, review_path, _ = plans[sid]
        result = case.cli("targeted", "--shard", sid, "--plan", str(plan_path), "--review", str(review_path))
        if mode in ("outside_snapshot", "archive", "missing_decision", "after_snapshot"):
            assert result.returncode != 0, result.stdout + result.stderr
            assert not (case.runtime / "shards/dd_a.json").exists()
            return
        assert result.returncode == 0, result.stdout + result.stderr
        assert case.cli("targeted", "--shard", sid, "--plan", str(plan_path), "--review", str(review_path)).returncode != 0
    result = case.cli("merge")
    assert result.returncode == (1 if mode == "unreviewed_p0" else 0), result.stdout + result.stderr
    report = json.loads((case.runtime / "findings.json").read_text(encoding="utf-8"))
    assert report["summary"]["p0"] == (1 if mode == "unreviewed_p0" else 0)
    assert case.cli("check", "--gate").returncode == (1 if mode == "unreviewed_p0" else 0)
