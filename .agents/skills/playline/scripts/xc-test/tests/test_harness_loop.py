# -*- coding: utf-8 -*-
"""Harness 闭环：方法轮换、pending 不挡整轮、promote 上限、experience 回写、机械 method。"""
from __future__ import annotations

from pathlib import Path

import pytest

from core.pipeline import harness, state as state_mod


def test_pick_method_rotates_and_prefers_prior():
    prior = {"case_defect": ["safe-pad"]}
    assert harness.pick_method("case_defect", 0, prior) == "safe-pad"
    assert harness.pick_method("case_defect", 1, prior) == "limits-align"
    assert harness.pick_method("case_defect", 9, {}) == "narrow-scope"
    assert harness.pick_method("inherit_conflict", 0, {}) == "base-exclude"
    assert harness.pick_method("unknown_cls", 0, {}) is None


def test_append_experience_on_pass(tmp_path: Path):
    path = tmp_path / "experience.md"
    harness.append_experience(path, "C1", "case_defect", "safe-pad", 2)
    text = path.read_text(encoding="utf-8")
    assert "C1 class=case_defect method=safe-pad attempt=2 → passed" in text
    harness.append_experience(path, "C1", "case_defect", "safe-pad", 2)  # idempotent
    assert text.count("C1 class=") == path.read_text(encoding="utf-8").count("C1 class=")


def test_experience_lists_verified_methods_and_repairs(tmp_path, monkeypatch):
    monkeypatch.setattr(harness, "harness_dir", lambda module: tmp_path)
    fixed = tmp_path / "record.md"
    fixed.write_text(
        "# 6-fixed\n\n| CASE_ID | 阶段 | 分类 | 缺陷号 | 计 fix_attempt | 证据 | 处理 | 时间 |\n"
        "| --- | --- | --- | --- | --- | --- | --- | --- |\n"
        "| C1 | KB-OP | case_defect | — | 是 | log | 改出牌 | 2026-12-14T17:40:20+08:00 |\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(harness.paths, "fixed_record", lambda module: fixed)
    run_path = tmp_path / "run-result.json"
    run_path.write_text(
        '{"results":[{"case_id":"C1","result":"pass","at":"2026-12-15T09:13:28+08:00"}]}',
        encoding="utf-8",
    )
    monkeypatch.setattr(harness.paths, "run_result", lambda module: run_path)
    text = harness.render_experience(
        "99001",
        {"round": 1, "fix_limit": 10, "promote_cap": 20, "auto_kinds": {}, "fix_plan": [],
         "report_queue": [], "pending_human_stages": {}},
        ["- C1 class=case_defect method=safe-pad attempt=2 → passed"],
    )
    assert "已验证修复方法" in text
    assert "method=safe-pad" in text
    assert "6-fixed 已验证修复" in text
    assert "改出牌" in text
    assert "C1" in text
    assert "pass" in text
    assert "2026-12-15 09:13:28" in text
    polluted = (
        "- C1 class=case_defect method=safe-pad attempt=2 → passed\n"
        "方法命中：无。本模块还没有 `method=… → passed` 的自修成功行。\n"
    )
    assert harness._method_hit_lines(polluted) == [
        "- C1 class=case_defect method=safe-pad attempt=2 → passed"
    ]


def test_promote_cap_limits_auto_kinds():
    kinds = {f"C{i}": "confirm" for i in range(5)}
    capped, overflow = harness.cap_promote_kinds(kinds, cap=3)
    assert len(capped) == 3
    assert len(overflow) == 2
    assert all(o["action"] == "pending" and o["reason"] == "promote_cap" for o in overflow)


def test_method_is_mechanical_map():
    assert harness.method_action("kb-ref-resync") == "data_draft_force"
    assert harness.method_action("rerun-same") == "run_stage"
    assert harness.method_action("narrow-scope") == "needs_agent"
    assert harness.method_action("based-on-chain") == "diverge_cross_stage"
    for problems in (
        ["派生跨阶照抄：与上游相同"],
        ["用途未匹配：本阶用途没有对上的卡"],
        ["## 断言=window ≠ assertion_profile=no_window"],
        ["别的问题"],
    ):
        task = harness.not_run_data_attempt("C", "S", problems)
        assert task["executor"] == "needs_agent" and task["problems"] == problems
        assert task["mechanical"] == "needs_agent"
    assert harness.not_run_data_attempt("C", "S", []) is None
    assert harness.method_action("queue-report") == "queue"


def test_scenario_blocking_uses_enriched_profile(monkeypatch):
    """核对须带上断言档。裸用例会把正文断言对上空白档，误判成跨阶照抄。"""
    seen = {}

    class _Ctx:
        cases_by_id = {"C1": {"case_id": "C1", "stage_id": "S"}}
        base = "b"
        players = [4]

    monkeypatch.setattr(harness.gates, "Ctx", lambda module: _Ctx())
    monkeypatch.setattr(harness.flow, "_profile", lambda module, case: "window")

    def _check(module, base, case, players):
        seen["profile"] = case.get("assertion_profile")
        return []

    monkeypatch.setattr(harness.data_mod, "check_data", _check)
    assert harness.scenario_blocking("m", "C1") == []
    assert seen["profile"] == "window"
    assert harness.scenario_blocking("m", "missing") is None


def test_agent_tasks_keep_unsolved_gate():
    """机械改写没解开的数据闸留给驱动 agent，已解开的不进任务。"""
    tasks = harness.agent_tasks([
        {"ok": False, "executor": "needs_agent", "action": "diverge_cross_stage",
         "case_id": "C1", "stage_id": "S", "method": "based-on-chain",
         "problems": ["派生跨阶照抄"], "detail": "未改"},
        {"ok": True, "action": "diverge_cross_stage", "case_id": "C2"},
        {"ok": False, "action": "run_stage", "case_id": "C3"},
    ])
    assert [item["case_id"] for item in tasks] == ["C1"]
    assert "分析并改场景" in tasks[0]["next"]


def test_build_round_queues_pending_human(monkeypatch, tmp_path: Path):
    """达限阶入队列；未达限失败案给出 method；绿案进 kinds（受 cap）。"""
    module = "99001"
    monkeypatch.setattr(
        "core.pipeline.harness.paths.module_dir",
        lambda m: tmp_path / m,
    )

    class FakeCtx:
        module = "99001"
        state = {
            "stages": {
                "S-FAIL": {
                    "exec": "failed",
                    "fix_attempt": state_mod.FIX_LIMIT,
                    "pending_human": "修复 %d 次仍未通过" % state_mod.FIX_LIMIT,
                },
                "S-RETRY": {"exec": "failed", "fix_attempt": 1},
                "S-OK": {"exec": "passed"},
            },
            "cases": {
                "A": {"exec": "failed", "failure_class": "case_defect", "stage_id": "S-FAIL"},
                "B": {"exec": "failed", "failure_class": "case_defect", "stage_id": "S-RETRY"},
                "C": {"exec": "passed", "stage_id": "S-OK"},
            },
        }
        cases = [
            {"case_id": "A", "stage_id": "S-FAIL", "source": "base", "kb_match": "exact"},
            {"case_id": "B", "stage_id": "S-RETRY", "source": "base", "kb_match": "exact"},
            {"case_id": "C", "stage_id": "S-OK", "source": "base", "kb_match": "exact"},
        ]

        def stage_exec(self, sid):
            return state_mod.exec_of((self.state.get("stages") or {}).get(sid))

        def case_exec(self, cid):
            return state_mod.exec_of((self.state.get("cases") or {}).get(cid))

        def stage_cases(self, sid):
            return [c for c in self.cases if c["stage_id"] == sid]

        def based_on_chain(self, cid):
            return []

    monkeypatch.setattr(harness.gates, "Ctx", lambda m: FakeCtx())
    monkeypatch.setattr(
        harness.state_mod, "case_exec",
        lambda doc, cid: (doc.get("cases") or {}).get(cid, {}).get("exec") or "not_run",
    )
    monkeypatch.setattr(harness.ids, "KB_SOURCES", frozenset({"base", "derived"}))
    monkeypatch.setattr(
        harness.artifacts, "read_yaml_or",
        lambda *a, **k: {"order": [
            {"stage_id": "S-FAIL"}, {"stage_id": "S-RETRY"}, {"stage_id": "S-OK"},
        ]},
    )

    out = harness.build_round(module, round_n=1, promote_cap=10, prior_hits={})
    assert any(q["case_id"] == "A" and q["reason"] == "case_fix_cap" for q in out["report_queue"])
    assert any(f["case_id"] == "B" and f["method"] for f in out["fix_plan"])
    assert out["auto_kinds"].get("C") == "confirm"
    assert "S-FAIL" in out["pending_human_stages"]


def test_apply_method_dispatches(monkeypatch):
    calls = []

    def fake_draft(module, cid, *, force=False):
        calls.append(("draft", module, cid, force))
        return []

    def fake_run(module, stage_id, **kwargs):
        calls.append(("run", module, stage_id))
        return {"exec": "failed"}

    monkeypatch.setattr(harness.flow, "data_draft", fake_draft)
    monkeypatch.setattr(harness, "_run_stage", fake_run)

    r1 = harness.apply_method("99001", "C1", "S1", "kb-ref-resync")
    assert r1["action"] == "data_draft_force" and r1["ok"] is True
    r2 = harness.apply_method("99001", "C1", "S1", "rerun-same")
    assert r2["action"] == "run_stage" and ("run", "99001", "S1") in calls
    r3 = harness.apply_method("99001", "C1", "S1", "narrow-scope")
    assert r3["action"] == "needs_agent" and r3["ok"] is False


def test_blocked_scenario_is_recorded_not_rewritten(monkeypatch):
    calls = []

    def fake_draft(module, cid, *, force=False):
        calls.append(("draft", force))
        return []

    def fake_fixtures(module, stage_id):
        calls.append(("fixtures", stage_id))

    def fake_realign(module, cid):
        calls.append(("realign", cid))
        return False, []

    monkeypatch.setattr(harness.flow, "data_draft", fake_draft)
    monkeypatch.setattr(harness.flow, "fixtures", fake_fixtures)
    monkeypatch.setattr(harness.flow, "data_realign", fake_realign)
    monkeypatch.setattr(harness, "scenario_blocking", lambda module, case_id: ["rule-delta: 正文未过"])
    monkeypatch.setattr(harness, "_case_of", lambda module, case_id: {"case_id": case_id, "kb_match": "new"})

    out = harness.apply_method("99001", "C1", "S1", "encode-budget")
    assert out["executor"] == "needs_agent" and out["ok"] is False
    assert out["problems"] == ["rule-delta: 正文未过"]
    assert calls == []

    copied = harness.apply_method("99001", "C1", "S1", "based-on-chain")
    assert copied["executor"] == "needs_agent" and copied["ok"] is False
    assert calls == []


def test_resync_holds_scenario_that_already_passes(monkeypatch):
    calls = []
    monkeypatch.setattr(harness.flow, "data_draft", lambda *a, **k: calls.append("draft"))
    monkeypatch.setattr(harness, "scenario_blocking", lambda module, case_id: [])
    monkeypatch.setattr(harness, "_case_of", lambda module, case_id: {"case_id": case_id})
    monkeypatch.setattr(harness.state_mod, "case_exec", lambda state, case_id: "failed")
    out = harness.apply_method("99001", "C1", "S1", "kb-ref-resync")
    assert out["detail"] == "scenario_held"
    assert calls == []


def test_render_program_report_human_readable():
    report = {
        "module": "42355",
        "round": 2,
        "coverage": {"passed": 10, "failed": 2, "blocked": 0, "not_run": 1, "total": 13},
        "program_defects": [
            {"case_id": "C1", "stage_id": "S1", "failure_class": "server_defect",
             "defect_id": "BUG-1", "action": "handoff_program"},
        ],
        "fix_plan": [],
        "report_queue": [],
    }
    report["program_defects"][0]["suggested_methods"] = ["defect-id", "evidence-pack"]
    md = harness.render_program_report(report)
    assert "# 程序缺陷移交报告" in md
    assert "42355" in md and "BUG-1" in md and "C1" in md
    assert "fixcode" in md
    assert "结合游戏逻辑代码分析" in md
    assert "复验" in md
    assert "defect-id" in md and "建议方法" in md


def test_program_defects_handoff_not_self_fix(monkeypatch, tmp_path: Path):

    """程序类（SO）不进本管线改码；汇总移交 fixcode。用例类仍进 fix_plan。"""
    monkeypatch.setattr(
        "core.pipeline.harness.paths.module_dir",
        lambda m: tmp_path / m,
    )

    class FakeCtx:
        module = "99001"
        state = {
            "stages": {
                "S1": {"exec": "failed", "fix_attempt": 0},
                "S2": {"exec": "failed", "fix_attempt": 1},
            },
            "cases": {
                "PROG": {"exec": "failed", "failure_class": "server_defect",
                         "defect_id": "BUG-1", "stage_id": "S1"},
                "IMPL": {"exec": "failed", "failure_class": "implementation_defect",
                         "stage_id": "S1"},
                "CASE": {"exec": "failed", "failure_class": "case_defect", "stage_id": "S2"},
            },
        }
        cases = [
            {"case_id": "PROG", "stage_id": "S1", "source": "base", "kb_match": "exact"},
            {"case_id": "IMPL", "stage_id": "S1", "source": "base", "kb_match": "exact"},
            {"case_id": "CASE", "stage_id": "S2", "source": "base", "kb_match": "exact"},
        ]

        def stage_exec(self, sid):
            return state_mod.exec_of((self.state.get("stages") or {}).get(sid))

        def case_exec(self, cid):
            return state_mod.exec_of((self.state.get("cases") or {}).get(cid))

        def stage_cases(self, sid):
            return [c for c in self.cases if c["stage_id"] == sid]

        def based_on_chain(self, cid):
            return []

    monkeypatch.setattr(harness.gates, "Ctx", lambda m: FakeCtx())
    monkeypatch.setattr(
        harness.state_mod, "case_exec",
        lambda doc, cid: (doc.get("cases") or {}).get(cid, {}).get("exec") or "not_run",
    )
    monkeypatch.setattr(harness.ids, "KB_SOURCES", frozenset({"base"}))
    monkeypatch.setattr(
        harness.artifacts, "read_yaml_or",
        lambda *a, **k: {"order": [{"stage_id": "S1"}, {"stage_id": "S2"}]},
    )

    out = harness.build_round("99001", round_n=1, promote_cap=10, prior_hits={})
    assert {p["case_id"] for p in out["program_defects"]} == {"PROG", "IMPL"}
    assert all(p["action"] == "handoff_program" for p in out["program_defects"])
    assert out["handoff"] == "fixcode"
    assert all(f["case_id"] != "PROG" and f["case_id"] != "IMPL" for f in out["fix_plan"])
    assert any(f["case_id"] == "CASE" and f["action"] == "retry_with_method" for f in out["fix_plan"])
    assert harness.is_program_defect("server_defect")
    assert not harness.is_program_defect("case_defect")


def test_handed_off_syncs_with_program_defects(monkeypatch):
    """程序缺陷清空后撤 handed_off，否则后续用例缺陷被当自修耗尽。"""
    doc = {"stages": {"S1": {"handed_off": True}, "S2": {"handed_off": True}, "S3": {}}}
    monkeypatch.setattr(harness.state_mod, "load", lambda m: doc)
    monkeypatch.setattr(harness.state_mod, "save", lambda m, d: None)
    harness._mark_stages_handed_off("m", {
        "program_defects": [{"stage_id": "S3"}],
        "fix_plan": [],
    })
    assert not doc["stages"]["S1"].get("handed_off")
    assert not doc["stages"]["S2"].get("handed_off")
    assert doc["stages"]["S3"]["handed_off"] is True
    harness._mark_stages_handed_off("m", {"program_defects": [], "fix_plan": []})
    assert not doc["stages"]["S3"].get("handed_off")


def test_prepare_debug_so_checks_env_then_so_prep(monkeypatch):
    """回放前先 env 通道闸，再按 so_action 落地 2-so。"""
    calls = []

    class _Ctx:
        module_doc = {"target_game": "target"}

    monkeypatch.setattr(harness.gates, "Ctx", lambda module: _Ctx())
    from core.pipeline import env as env_mod
    from core.pipeline import so_prep

    def _prepare(module, game_id=None, **kwargs):
        calls.append(("prep", module, game_id, kwargs.get("publish")))
        return {"so_path": "2-so/lib.so"}

    monkeypatch.setattr(env_mod, "check", lambda module: calls.append(("env", module)) or {"status": "pass"})
    monkeypatch.setattr(so_prep, "prepare", _prepare)
    assert harness.prepare_debug_so("m") == "2-so/lib.so"
    assert calls == [("env", "m"), ("prep", "m", "target", False)]


def test_round_complete_requires_every_case_right_or_wrong():
    assert harness.round_complete({
        "coverage": {"passed": 1, "failed": 1, "blocked": 0, "not_run": 0, "total": 2},
    })
    assert not harness.round_complete({
        "coverage": {"passed": 1, "failed": 0, "blocked": 0, "not_run": 1, "total": 2},
    })
    assert not harness.round_complete({
        "coverage": {"passed": 1, "failed": 0, "blocked": 1, "not_run": 0, "total": 2},
    })
    assert not harness.round_complete({"coverage": {"total": 0}})


def test_drive_does_not_count_a_round_without_skill_so(monkeypatch, tmp_path):
    """缺 env / 2-so 时停住，不把空转记成一轮。"""
    monkeypatch.setattr(harness, "harness_dir", lambda module: tmp_path)
    monkeypatch.setattr(harness, "prerequisite_block", lambda module: "缺 2-so debug SO")
    monkeypatch.setattr(
        harness, "run_round",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("不应开跑")),
    )
    out = harness.drive("99001", max_rounds=3, check=False, topo=False)
    assert out["stopped"] == "prerequisite"
    assert out["rounds"] == 0
    assert out["round_complete"] is False
    assert out["reports"] == []
    assert "2-so" in out["prerequisite"]


def test_drive_records_after_skill_prerequisites(monkeypatch, tmp_path):
    """技能产物已在时才记账。advance 关闭时不查前置。"""
    order = []

    def fake_round(module, **kwargs):
        order.append("round")
        return {
            "coverage": {"passed": 1, "failed": 1, "blocked": 0, "not_run": 0, "total": 2},
            "auto_kinds": {},
            "applied_fixes": [],
            "promote_applied": [],
            "verify_gates": {"data_ready": "fail", "fixture_ready": "pass"},
        }

    monkeypatch.setattr(harness, "run_round", fake_round)
    monkeypatch.setattr(harness, "harness_dir", lambda module: tmp_path)
    monkeypatch.setattr(harness, "remember_passed", lambda module: 0)
    monkeypatch.setattr(harness, "prerequisite_block", lambda module: order.append("prerequisite") or "")
    from core.pipeline import advance as advance_mod

    def fake_advance(module, mode="advance"):
        order.append("advance")
        return {}

    monkeypatch.setattr(advance_mod, "advance", fake_advance)
    out = harness.drive("99001", max_rounds=1, check=False, topo=False)
    assert order[0] == "prerequisite"
    assert "round" in order
    assert out["rounds"] == 1
    assert out["round_complete"] is True
    assert out["done"] is False
    order.clear()
    skipped = harness.drive("99001", max_rounds=1, check=False, advance=False, topo=False)
    assert order == ["round"]
    assert skipped["round_complete"] is True


def test_drive_keeps_rounds_until_coverage_settles(monkeypatch, tmp_path):
    """一轮未跑完时继续下一轮；覆盖齐且闸门过后停止。"""
    rounds = []

    def fake_round(module, **kwargs):
        rounds.append(kwargs["round_n"])
        if len(rounds) < 3:
            return {
                "coverage": {"passed": len(rounds), "failed": 2 - len(rounds), "blocked": 0, "not_run": 0, "total": 2},
                "auto_kinds": {},
                "applied_fixes": [{"ok": True, "method": "safe-pad", "case_id": "B"}],
                "fix_plan": [{"case_id": "B", "method": "safe-pad", "fix_attempt": len(rounds)}],
                "promote_applied": [],
                "verify_gates": {"data_ready": "fail", "fixture_ready": "fail"},
            }
        return {
            "coverage": {"passed": 2, "failed": 0, "blocked": 0, "not_run": 0, "total": 2},
            "auto_kinds": {},
            "applied_fixes": [],
            "promote_applied": [],
            "verify_gates": {"data_ready": "pass", "fixture_ready": "pass"},
        }

    monkeypatch.setattr(harness, "run_round", fake_round)
    monkeypatch.setattr(harness, "harness_dir", lambda module: tmp_path)
    out = harness.drive("99001", max_rounds=5, check=False, advance=False, topo=False)
    assert rounds == [1, 2, 3]
    assert out["done"] is True
    assert out["rounds"] == 3


def test_drive_stops_when_a_round_makes_no_progress(monkeypatch, tmp_path):
    rounds = []

    def fake_round(module, **kwargs):
        rounds.append(kwargs["round_n"])
        return {
            "coverage": {"passed": 1, "failed": 1, "blocked": 0, "not_run": 0, "total": 2},
            "auto_kinds": {},
            "applied_fixes": [],
            "promote_applied": [],
            "verify_gates": {"data_ready": "fail", "fixture_ready": "pass"},
        }

    monkeypatch.setattr(harness, "run_round", fake_round)
    monkeypatch.setattr(harness, "harness_dir", lambda module: tmp_path)
    out = harness.drive("99001", max_rounds=4, check=False, advance=False, topo=False)
    assert rounds == [1, 2, 3]
    assert out["done"] is False
    assert out["stopped"] == "no_progress"


def test_drive_returns_semantic_task_to_agent(monkeypatch, tmp_path):
    """语义任务立即交回驱动 agent，不空转到人工定稿。"""
    rounds = []

    def fake_round(module, **kwargs):
        rounds.append(kwargs["round_n"])
        return {
            "coverage": {"passed": 0, "failed": 1, "blocked": 0, "not_run": 1, "total": 2},
            "auto_kinds": {},
            "applied_fixes": [{"ok": False, "executor": "needs_agent", "case_id": "B", "method": "scenario-delta"}],
            "promote_applied": [],
            "agent_tasks": [{"case_id": "B", "method": "scenario-delta"}],
            "report_queue": [{"case_id": "B", "reason": "method_needs_agent", "method": "scenario-delta"}],
            "verify_gates": {"data_ready": "pass", "fixture_ready": "pass"},
        }

    monkeypatch.setattr(harness, "run_round", fake_round)
    monkeypatch.setattr(harness, "harness_dir", lambda module: tmp_path)
    out = harness.drive("99001", max_rounds=4, check=False, advance=False, topo=False)
    assert rounds == [1]
    assert out["stopped"] == "needs_agent"
    assert out["done"] is False
    assert out["human_finalization"] == []
    saved = (tmp_path / "human-finalization.json").read_text(encoding="utf-8")
    assert "needs_agent" in saved
    assert '"case_id": "B"' not in saved


def test_drive_human_finalization_keeps_non_agent_after_no_progress(monkeypatch, tmp_path):
    """自修达限在无进展后留在未回写清单；语义任务不进这份清单。"""
    rounds = []

    def fake_round(module, **kwargs):
        rounds.append(kwargs["round_n"])
        return {
            "coverage": {"passed": 1, "failed": 1, "blocked": 0, "not_run": 0, "total": 2},
            "auto_kinds": {},
            "applied_fixes": [],
            "promote_applied": [],
            "report_queue": [{"case_id": "A", "reason": "case_fix_cap", "stage_id": "S"}],
            "verify_gates": {"data_ready": "pass", "fixture_ready": "pass"},
        }

    monkeypatch.setattr(harness, "run_round", fake_round)
    monkeypatch.setattr(harness, "harness_dir", lambda module: tmp_path)
    out = harness.drive("99001", max_rounds=4, check=False, advance=False, topo=False)
    assert rounds == [1, 2, 3]
    assert out["stopped"] == "no_progress"
    assert [item["case_id"] for item in out["human_finalization"]] == ["A"]
    explained = harness.explain_human_item("99001", {"case_id": "B", "reason": "method_needs_agent", "method": "scenario-delta"})
    assert "scenario-delta" in explained["why_not_auto"]
    md = (tmp_path / "human-finalization.md").read_text(encoding="utf-8")
    assert "A" in md
    assert "scenario-delta" not in md


def test_build_round_skips_applied_and_settles_reuse(monkeypatch, tmp_path: Path):
    """已回写的种类不再占名额；管线差分和派生复用不进人工定稿。"""
    module = "99001"
    monkeypatch.setattr("core.pipeline.harness.paths.module_dir", lambda m: tmp_path / m)
    promo = tmp_path / module / "replay-table/runtime/7-kb-evolve"
    promo.mkdir(parents=True)
    (promo / "promote.json").write_text(
        '{"items":[{"case_id":"APPLIED","status":"applied","kind":"confirm"}]}',
        encoding="utf-8",
    )
    decided = tmp_path / module / "replay-table/runtime/harness"
    decided.mkdir(parents=True)
    (decided / "reuse-decisions.json").write_text(
        '{"cases":{"OVERRIDDEN":{"kb_ref":"NJ-GANG-005"},"LOCAL":{"local":true}}}',
        encoding="utf-8",
    )

    class FakeCtx:
        module = "99001"
        state = {"stages": {"S-OK": {"exec": "passed"}}, "cases": {}}
        cases = [
            {"case_id": "APPLIED", "stage_id": "S-OK", "source": "base", "kb_match": "exact", "kb_ref": "K1"},
            {"case_id": "BODY", "stage_id": "S-OK", "source": "base", "kb_match": "exact",
             "kb_ref": "K3", "change": "—"},
            {"case_id": "DER_EXACT", "stage_id": "S-OK", "source": "derived", "kb_match": "exact", "kb_ref": "K4"},
            {"case_id": "DER_NEW_REF", "stage_id": "S-OK", "source": "derived", "kb_match": "new", "kb_ref": "K6"},
            {"case_id": "DER_NEW", "stage_id": "S-OK", "source": "derived", "kb_match": "new", "kb_ref": ""},
            {"case_id": "OVERRIDDEN", "stage_id": "S-OK", "source": "derived", "kb_match": "new", "kb_ref": ""},
            {"case_id": "LOCAL", "stage_id": "S-OK", "source": "derived", "kb_match": "new", "kb_ref": ""},
        ]

        def stage_exec(self, sid):
            return "passed"

        def case_exec(self, cid):
            return "passed"

        def stage_cases(self, sid):
            return list(self.cases)

        def based_on_chain(self, cid):
            return []

    for c in FakeCtx.cases:
        FakeCtx.state["cases"][c["case_id"]] = {"exec": "passed", "stage_id": "S-OK"}

    monkeypatch.setattr(harness.gates, "Ctx", lambda m: FakeCtx())
    monkeypatch.setattr(
        harness.state_mod, "case_exec",
        lambda doc, cid: (doc.get("cases") or {}).get(cid, {}).get("exec") or "not_run",
    )
    monkeypatch.setattr(harness.ids, "KB_SOURCES", frozenset({"base"}))
    monkeypatch.setattr(
        harness.artifacts, "read_yaml_or",
        lambda *a, **k: {"order": [{"stage_id": "S-OK"}]},
    )

    out = harness.build_round(module, round_n=1, promote_cap=10, prior_hits={})
    assert "APPLIED" not in out["auto_kinds"]
    assert out["auto_kinds"] == {"BODY": "confirm"}
    reasons = {q["case_id"]: q["reason"] for q in out["report_queue"]}
    assert reasons["DER_EXACT"] == "reuse_cited_card"
    assert reasons["DER_NEW_REF"] == "reuse_cited_card"
    assert reasons["DER_NEW"] == "needs_manual_or_add"
    assert reasons["OVERRIDDEN"] == "reuse_cited_card"
    assert reasons["LOCAL"] == "reuse_keep_local"
    assert harness._pipeline_only_change("kong.draw.from=tail（墙尾补张）")
    assert not harness._pipeline_only_change("牌面改成清一色")
    left = harness.human_finalization(out, module=module)
    assert [item["case_id"] for item in left] == ["DER_NEW"]
