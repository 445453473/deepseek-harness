# -*- coding: utf-8 -*-
"""P1 topo-run / P2 局部 refresh_stage：减少有序 live 编排空档与 stale status。"""
from __future__ import annotations

import pytest

from core import artifacts, paths
from core.pipeline import flow, gates, state as state_mod
from tests.test_pipeline_flow import M, module  # noqa: F401 — fixture


def test_refresh_stage_rewrites_check_and_status_data_ready(module, monkeypatch):
    """上游已绿但 check.json/status 仍 data_ready=fail 时，refresh_stage 就地重算并写回。"""
    from tests.test_pipeline_flow import test_fixture_layout_and_index_upsert
    test_fixture_layout_and_index_upsert(module, monkeypatch)

    sid = "OP-NJ-DRAW"
    check_path = paths.runtime_stage(M, sid, "check.json")
    artifacts.write_json(check_path, {
        "scope": sid,
        "gates": {
            "spec_ready": {"status": "pass", "items": []},
            "data_ready": {"status": "fail", "items": [
                {"id": "x", "rule": "upstream", "status": "fail", "detail": "stale"},
            ]},
        },
    })
    status = artifacts.read_json_or(paths.status_path(M), {}) or {}
    status.setdefault("stages", {}).setdefault(sid, {}).update({
        "design": "specified", "data_ready": "fail", "fixture_ready": "pending", "exec": "not_run",
    })
    artifacts.write_json(paths.status_path(M), status)

    out = flow.refresh_stage(M, sid)
    assert out["data_ready"] == "pass", out
    disk = artifacts.read_json(check_path)
    assert disk["gates"]["data_ready"]["status"] == "pass"
    st = (artifacts.read_json(paths.status_path(M)).get("stages") or {}).get(sid) or {}
    assert st.get("data_ready") == "pass", st


def test_fixtures_calls_refresh_when_data_ready_stale(module, monkeypatch):
    """fixtures 遇 stale data_ready=fail 时先 refresh；刷新后应能编码。"""
    from core.pipeline import data as data_mod
    from tests.test_pipeline_flow import test_fixture_layout_and_index_upsert
    test_fixture_layout_and_index_upsert(module, monkeypatch)

    sid = "OP-NJ-DRAW"
    artifacts.write_json(paths.runtime_stage(M, sid, "check.json"), {
        "scope": sid,
        "gates": {
            "spec_ready": {"status": "pass", "items": []},
            "data_ready": {"status": "fail", "items": []},
        },
    })
    status = artifacts.read_json_or(paths.status_path(M), {}) or {}
    status.setdefault("stages", {}).setdefault(sid, {}).update({
        "design": "specified", "data_ready": "fail", "fixture_ready": "pending",
    })
    artifacts.write_json(paths.status_path(M), status)

    hands = [{"seat": i, "cards": [1, 2, 3]} for i in range(4)]
    monkeypatch.setattr(data_mod, "encode", lambda m, b, c, n: (
        {"initial_data": {"player_hands": hands, "wall": [4, 5]}},
        {"assertion_profile": c["assertion_profile"],
         "actions": [{"step": 0, "action_items": [{"seat": 0, "power": [1]}]}]}))

    rep = flow.fixtures(M, sid)
    assert rep["OP-NJ-DRAW-FLOW-01"]["status"] == "generated"
    st = (artifacts.read_json(paths.status_path(M)).get("stages") or {}).get(sid) or {}
    assert st.get("data_ready") == "pass"
    assert st.get("fixture_ready") == "pass"


def test_topo_run_runs_runnable_stages_in_order(module, monkeypatch):
    """topo_run：fixture_ready 且依赖满足的阶按序 run；返回 ran 列表。"""
    from tests.test_pipeline_flow import test_fixture_layout_and_index_upsert
    test_fixture_layout_and_index_upsert(module, monkeypatch)

    # 造最小 status：DRAW fixture 绿、未跑
    status = {
        "schema_version": "xflow-test-status",
        "module": M,
        "gates": {},
        "verify_gates": {"data_ready": "pass", "fixture_ready": "pass"},
        "stages": {
            "OP-NJ-DRAW": {
                "design": "specified", "exec": "not_run",
                "spec_ready": "pass", "data_ready": "pass", "fixture_ready": "pass",
            },
        },
    }
    artifacts.write_json(paths.status_path(M), status)
    # order.yaml
    artifacts.write_yaml(paths.design_runtime(M, "5-plan", "order.yaml"), {
        "schema_version": "xflow-test-order",
        "order": [{"stage_id": "OP-NJ-DRAW", "requires": []}],
    })

    calls: list[str] = []

    def fake_run(module, sid, **kwargs):
        calls.append(sid)
        doc = state_mod.load(module)
        state_mod.record_case(doc, case_id="OP-NJ-DRAW-FLOW-01", stage_id=sid, ok=True,
                              so="s.so", formal=True, live_run=True, players=4)
        state_mod.settle_stage(doc, sid, ["OP-NJ-DRAW-FLOW-01"], [4])
        state_mod.save(module, doc)
        st = artifacts.read_json(paths.status_path(module))
        st["stages"][sid]["exec"] = "passed"
        artifacts.write_json(paths.status_path(module), st)
        return {"exec": "passed", "stage_id": sid}

    monkeypatch.setattr("core.pipeline.run.run", fake_run)
    out = flow.topo_run(M, max_iters=5)
    assert calls == ["OP-NJ-DRAW"], calls
    assert "OP-NJ-DRAW" in out["ran"]
    assert out["coverage"]["passed"] >= 1


def test_topo_run_reencodes_passed_stage_when_fixture_stale(module, monkeypatch):
    """exec 已 passed 但 fixture_ready 过期时，topo 仍编码并在夹具变化后重跑，不因旧 passed 停住。"""
    from tests.test_pipeline_flow import test_fixture_layout_and_index_upsert
    test_fixture_layout_and_index_upsert(module, monkeypatch)

    sid = "OP-NJ-DRAW"
    status = artifacts.read_json_or(paths.status_path(M), {}) or {}
    status.setdefault("stages", {}).setdefault(sid, {}).update({
        "design": "specified", "exec": "passed",
        "spec_ready": "pass", "data_ready": "pass", "fixture_ready": "fail",
    })
    artifacts.write_json(paths.status_path(M), status)
    artifacts.write_yaml(paths.design_runtime(M, "5-plan", "order.yaml"), {
        "schema_version": "xflow-test-order",
        "order": [{"stage_id": sid, "requires": []}],
    })
    doc = state_mod.load(M)
    state_mod.record_case(doc, case_id="OP-NJ-DRAW-FLOW-01", stage_id=sid, ok=True,
                          so="s.so", formal=True, live_run=True, players=4)
    state_mod.settle_stage(doc, sid, ["OP-NJ-DRAW-FLOW-01"], [4])
    state_mod.save(M, doc)

    encoded: list[str] = []
    ran: list[str] = []

    def fake_fixtures(module, stage_id):
        encoded.append(stage_id)
        st = artifacts.read_json(paths.status_path(module))
        st["stages"][stage_id]["fixture_ready"] = "pass"
        st["stages"][stage_id]["exec"] = "not_run"
        artifacts.write_json(paths.status_path(module), st)
        cur = state_mod.load(module)
        state_mod.invalidate_cases(module, stage_id, ["OP-NJ-DRAW-FLOW-01"],
                                   ["OP-NJ-DRAW-FLOW-01"], [4], "fixture stale")
        return {"OP-NJ-DRAW-FLOW-01": {"status": "generated"}}

    def fake_run(module, stage_id, **kwargs):
        ran.append(stage_id)
        cur = state_mod.load(module)
        state_mod.record_case(cur, case_id="OP-NJ-DRAW-FLOW-01", stage_id=stage_id, ok=True,
                              so="s.so", formal=True, live_run=True, players=4)
        state_mod.settle_stage(cur, stage_id, ["OP-NJ-DRAW-FLOW-01"], [4])
        state_mod.save(module, cur)
        st = artifacts.read_json(paths.status_path(module))
        st["stages"][stage_id]["exec"] = "passed"
        st["stages"][stage_id]["fixture_ready"] = "pass"
        artifacts.write_json(paths.status_path(module), st)
        return {"exec": "passed", "stage_id": stage_id}

    monkeypatch.setattr(flow, "fixtures", fake_fixtures)
    monkeypatch.setattr("core.pipeline.run.run", fake_run)
    out = flow.topo_run(M, max_iters=4)
    assert encoded == [sid], encoded
    assert ran == [sid], ran
    assert sid in out["fixtures"]
    assert sid in out["ran"]


def test_topo_run_unlocks_passed_stage_when_data_expired(module, monkeypatch):
    """exec 已 passed 但 data_ready 过期时，仍 render 并刷新，不因旧 passed 停住。"""
    from tests.test_pipeline_flow import test_fixture_layout_and_index_upsert
    test_fixture_layout_and_index_upsert(module, monkeypatch)

    sid = "OP-NJ-DRAW"
    status = artifacts.read_json_or(paths.status_path(M), {}) or {}
    status.setdefault("stages", {}).setdefault(sid, {}).update({
        "design": "specified", "exec": "passed",
        "spec_ready": "pass", "data_ready": "fail", "fixture_ready": "pending",
    })
    artifacts.write_json(paths.status_path(M), status)
    artifacts.write_yaml(paths.design_runtime(M, "5-plan", "order.yaml"), {
        "schema_version": "xflow-test-order",
        "order": [{"stage_id": sid, "requires": []}],
    })
    doc = state_mod.load(M)
    state_mod.record_case(doc, case_id="OP-NJ-DRAW-FLOW-01", stage_id=sid, ok=True,
                          so="s.so", formal=True, live_run=True, players=4)
    state_mod.settle_stage(doc, sid, ["OP-NJ-DRAW-FLOW-01"], [4])
    state_mod.save(M, doc)

    rendered: list[str] = []

    def fake_render(mod, cid):
        rendered.append(cid)
        return []

    def fake_refresh(mod, stage_id):
        st = artifacts.read_json(paths.status_path(mod))
        st["stages"][stage_id].update({"data_ready": "pass", "fixture_ready": "pass"})
        artifacts.write_json(paths.status_path(mod), st)
        return {"stage_id": stage_id, "data_ready": "pass", "fixture_ready": "pass"}

    monkeypatch.setattr(flow, "data_render", fake_render)
    monkeypatch.setattr(flow, "refresh_stage", fake_refresh)
    monkeypatch.setattr(flow, "_stage_fixture_stale", lambda *a, **k: False)
    out = flow.topo_run(M, max_iters=3)
    assert rendered == ["OP-NJ-DRAW-FLOW-01"], rendered
    assert sid in out["unlocked"]


def test_topo_run_reencodes_when_status_pass_but_fixture_inputs_stale(module, monkeypatch):
    """status 仍写 fixture_ready=pass 时，输入指纹过期也要重编码。"""
    from tests.test_pipeline_flow import test_fixture_layout_and_index_upsert
    test_fixture_layout_and_index_upsert(module, monkeypatch)

    sid = "OP-NJ-DRAW"
    status = artifacts.read_json_or(paths.status_path(M), {}) or {}
    status.setdefault("stages", {}).setdefault(sid, {}).update({
        "design": "specified", "exec": "passed",
        "spec_ready": "pass", "data_ready": "pass", "fixture_ready": "pass",
    })
    artifacts.write_json(paths.status_path(M), status)
    artifacts.write_yaml(paths.design_runtime(M, "5-plan", "order.yaml"), {
        "schema_version": "xflow-test-order",
        "order": [{"stage_id": sid, "requires": []}],
    })

    encoded: list[str] = []

    def fake_fixtures(mod, stage_id):
        encoded.append(stage_id)
        st = artifacts.read_json(paths.status_path(mod))
        st["stages"][stage_id]["fixture_ready"] = "pass"
        artifacts.write_json(paths.status_path(mod), st)
        return {"OP-NJ-DRAW-FLOW-01": {"status": "generated"}}

    monkeypatch.setattr(flow, "_stage_fixture_stale", lambda *a, **k: not encoded)
    monkeypatch.setattr(flow, "fixtures", fake_fixtures)
    monkeypatch.setattr("core.pipeline.run.run", lambda *a, **k: {"exec": "passed"})
    out = flow.topo_run(M, max_iters=3)
    assert encoded == [sid], encoded
    assert sid in out["fixtures"]


def test_topo_run_continues_after_one_stage_run_error(module, monkeypatch):
    """单阶 run 失败只记错误，同轮后续可跑阶段继续。"""
    from tests.test_pipeline_flow import test_fixture_layout_and_index_upsert
    test_fixture_layout_and_index_upsert(module, monkeypatch)

    status = {
        "schema_version": "xflow-test-status",
        "module": M,
        "gates": {},
        "verify_gates": {"data_ready": "pass", "fixture_ready": "pass"},
        "stages": {
            "OP-NJ-DRAW": {
                "design": "specified", "exec": "not_run",
                "spec_ready": "pass", "data_ready": "pass", "fixture_ready": "pass",
            },
            "OP-NJ-CHI": {
                "design": "specified", "exec": "not_run",
                "spec_ready": "pass", "data_ready": "pass", "fixture_ready": "pass",
            },
        },
    }
    artifacts.write_json(paths.status_path(M), status)
    artifacts.write_yaml(paths.design_runtime(M, "5-plan", "order.yaml"), {
        "schema_version": "xflow-test-order",
        "order": [
            {"stage_id": "OP-NJ-DRAW", "requires": []},
            {"stage_id": "OP-NJ-CHI", "requires": []},
        ],
    })
    calls: list[str] = []

    def fake_run(mod, sid, **kwargs):
        calls.append(sid)
        if sid == "OP-NJ-DRAW":
            raise RuntimeError("draw replay failed")
        doc = state_mod.load(mod)
        for cid in ("OP-NJ-CHI-POS-01", "OP-NJ-CHI-BND-01"):
            state_mod.record_case(doc, case_id=cid, stage_id=sid, ok=True,
                                  so="s.so", formal=True, live_run=True, players=4)
        state_mod.settle_stage(doc, sid, ["OP-NJ-CHI-POS-01", "OP-NJ-CHI-BND-01"], [4])
        state_mod.save(mod, doc)
        return {"exec": "passed", "stage_id": sid}

    monkeypatch.setattr(flow, "_stage_fixture_stale", lambda *a, **k: False)
    monkeypatch.setattr("core.pipeline.run.run", fake_run)
    out = flow.topo_run(M, max_iters=3)
    assert calls == ["OP-NJ-DRAW", "OP-NJ-CHI"], calls
    assert any(err.get("stage_id") == "OP-NJ-DRAW" and err.get("op") == "run" for err in out["errors"])
    assert "OP-NJ-CHI" in out["ran"]


def test_topo_run_drafts_missing_cases_when_stage_has_other_scenarios(module, monkeypatch):
    """同阶已有部分 scenario.md 时，缺稿用例仍要出稿（批次阶 exact 已复制、缺稿仍补）。"""
    sid = "KB-OP"

    class FakeCtx:
        state: dict = {"stages": {}, "cases": {}}

        def __init__(self, _m):
            pass

        def stage_exec(self, _sid):
            return "not_run"

        cases_by_id: dict = {}
        cases: list = []

        def stage(self, _sid):
            return {}

        def stage_cases(self, _sid):
            return [{"case_id": "NJ-A", "based_on": None}, {"case_id": "NJ-B-M01", "based_on": None}]

    have = {"NJ-A"}
    drafted: list[str] = []

    def fake_draft(_module, cid, **_kw):
        drafted.append(cid)
        have.add(cid)
        return []

    monkeypatch.setattr(flow.gates, "Ctx", FakeCtx)
    monkeypatch.setattr(flow, "_stage_has_scenario", lambda _m, _s, cid: cid in have)
    monkeypatch.setattr(flow, "_stage_fixture_stale", lambda *_a, **_k: False)
    monkeypatch.setattr(flow, "stalled", lambda *_a, **_k: {"human": {}, "ref": {}, "bad": {}})
    monkeypatch.setattr(flow, "data_draft", fake_draft)
    monkeypatch.setattr(flow, "data_render", lambda *_a, **_k: [])
    monkeypatch.setattr(flow, "_provisional_limits", lambda *_a, **_k: None)
    monkeypatch.setattr(flow, "refresh_stage", lambda *_a, **_k: {"data_ready": "fail"})
    artifacts.write_yaml(paths.design_runtime(M, "5-plan", "order.yaml"), {
        "schema_version": "xflow-test-order",
        "order": [{"stage_id": sid, "requires": []}],
    })
    artifacts.write_json(paths.status_path(M), {"stages": {sid: {"data_ready": "fail"}}})

    out = flow.topo_run(M, max_iters=2)
    assert drafted == ["NJ-B-M01"], drafted
    assert "NJ-B-M01" in out["drafted"]
