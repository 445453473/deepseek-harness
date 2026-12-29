# -*- coding: utf-8 -*-
"""`cli.py` 编排：六闸落盘、只读渲染、草稿、data / limits / fixture、record / promote。

CLI 只写 runtime 机读、`order.md` / `PLAN.md` 渲染与首次草稿；人读规格归 Agent。
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from core import artifacts, kbmd, markdown, paths, registry, type_plugins
from core.pipeline import data as data_mod
from core.pipeline import docs, gates, ids, ladder_list, state as state_mod, wave as wave_mod


class FlowError(RuntimeError):
    pass


# 外环硬接：program-defects 未清时 check 必须把下一跳钉在环上（禁止 handoff 假停）
OUTER_NEXT_STEP = (
    "[outer] fixcode → env → so-prep --rebuild → run --rerun（复用 fixtures；相关 defect case）→ fixed"
)


def _program_defects_pending(module: str) -> bool:
    path = paths.module_dir(module) / "replay-table/runtime/harness/program-defects.json"
    doc = artifacts.read_json_or(path, {}) or {}
    return bool(doc.get("items"))


def _handed_off_still_failed(
    state_stages: dict[str, Any] | None,
    stages_status: dict[str, Any] | None,
) -> bool:
    for sid, srow in (state_stages or {}).items():
        if not isinstance(srow, dict) or not srow.get("handed_off"):
            continue
        st = (stages_status or {}).get(sid) or {}
        if st.get("exec") == "failed":
            return True
    return False


def _outer_ring_needed(
    module: str,
    *,
    state_stages: dict[str, Any] | None = None,
    stages_status: dict[str, Any] | None = None,
) -> bool:
    """缺陷未清或 handed_off 仍 failed → 整轮未完成，须出 [outer]。"""
    if _program_defects_pending(module):
        return True
    return _handed_off_still_failed(state_stages, stages_status)


def _write_check(path, doc: dict[str, Any]) -> None:
    artifacts.write_json(path, doc)


# ── 设计闸 + 验证 data/fixture 就绪 ───────────────────────────────────────

def check(module: str) -> dict[str, Any]:
    ctx = gates.Ctx(module)
    out: dict[str, Any] = {"schema_version": "xflow-test-status", "module": str(module), "gates": {}, "stages": {}}

    common_check, req_check = gates.gate_req(ctx)
    artifacts.write_yaml(paths.design_runtime(module, "2-common", "index.yaml"),
                         {"schema_version": "xflow-test-common", "rows": ctx.common["rows"]})
    _write_check(paths.layer_check(module, "2-common"), common_check)
    artifacts.write_yaml(paths.design_runtime(module, "3-req", "index.yaml"),
                         {"schema_version": "xflow-test-req", "requirements": ctx.reqs})
    _write_check(paths.layer_check(module, "3-req"), req_check)

    case_check = gates.gate_case(ctx)
    if req_check["status"] != "pass":
        case_check["items"].insert(0, gates._item("3-req", "upstream", "fail", "req_ready 未通过"))
        case_check["status"] = "fail"
    artifacts.write_yaml(paths.design_runtime(module, "4-case", "index.yaml"),
                         {"schema_version": "xflow-test-cases", "cases": ctx.cases})
    artifacts.write_yaml(paths.design_runtime(module, "4-case", "relations.yaml"), gates.relations_doc(ctx))

    order, plan_items = gates.order_doc(ctx)
    module_fail, blocked = gates.case_blocked(ctx, case_check) if case_check["status"] == "fail" else (False, {})
    in_order = {r["stage_id"] for r in order["order"]}
    blocked = {s: why for s, why in sorted(blocked.items()) if s in in_order}
    case_check["blocked_stages"] = blocked
    _write_check(paths.layer_check(module, "4-case"), case_check)
    if module_fail:
        plan_items.insert(0, gates._item("4-case", "upstream", "fail", "case_ready 未通过"))
    elif blocked:
        plan_items = [i for i in plan_items if i["id"] not in blocked]
        plan_items += [gates._item(s, "case_blocked", "warn", why) for s, why in blocked.items()]
        for r in order["order"]:
            if r["stage_id"] in blocked:
                r["blocked"] = blocked[r["stage_id"]]
    plan_check = gates._check("plan_ready", "5-plan", plan_items,
                              [paths.sources(module, "ladder.yaml"), *paths.case_table_paths(module)])
    artifacts.write_yaml(paths.design_runtime(module, "5-plan", "order.yaml"), order)
    lanes_doc = {"schema_version": "xflow-test-lanes", "lanes": list(order.get("lanes") or [])}
    artifacts.write_yaml(paths.design_runtime(module, "5-plan", "lanes.yaml"), lanes_doc)
    artifacts.write_json(paths.plan_lock_path(module), {
        "schema_version": "xflow-test-plan-lock",
        "plan_sha256": artifacts.sha256_file(paths.design_runtime(module, "5-plan", "order.yaml")),
        "lanes_sha256": artifacts.sha256_file(paths.design_runtime(module, "5-plan", "lanes.yaml")),
    })
    _write_check(paths.layer_check(module, "5-plan"), plan_check)
    out["gates"].update({"req_ready": req_check["status"], "case_ready": case_check["status"],
                         "plan_ready": plan_check["status"]})

    waived = waived_stages(order)
    stages = [r["stage_id"] for r in order["order"] if r["stage_id"] not in waived]
    if stages and plan_check["status"] == "pass":
        _prune_runtime_stages(module, stages)
        moved = state_mod.archive_orphans(module, {c["case_id"] for c in ctx.all_cases}, set(ctx.by_id))
        if moved["cases"] or moved["stages"]:
            ctx = gates.Ctx(module)
    flags: dict[str, dict[str, Any]] = {}
    for sid in stages:
        spec, stage_doc, case_docs = gates.gate_spec(ctx, sid)
        if plan_check["status"] != "pass":
            spec["items"].insert(0, gates._item("5-plan", "upstream", "fail", "plan_ready 未通过"))
            spec["status"] = "fail"
        elif sid in blocked:
            spec["items"].insert(0, gates._item(sid, "case_blocked", "fail", blocked[sid]))
            spec["status"] = "fail"
        if stage_doc:
            artifacts.write_yaml(paths.runtime_stage(module, sid, "stage.yaml"), stage_doc)
        for cid, doc in case_docs.items():
            artifacts.write_yaml(paths.runtime_case(module, sid, cid, "case.yaml"), doc)
        data_problems = {}
        if ids.is_batch(sid):
            artifacts.write_text(paths.stage_index(module, sid), render_batch_index(ctx, order, sid))
        for c in ctx.stage_cases(sid):
            c = {**c, "assertion_profile": case_profile(module, c, case_docs.get(c["case_id"]))}
            probs = data_mod.check_data(module, ctx.base, c, ctx.players) if spec["status"] == "pass" else ["spec_ready 未通过"]
            if not probs:
                try:
                    doc = data_mod.parse_data(module, ctx.base, c, ctx.players)
                    artifacts.write_yaml(paths.data_runtime(module, sid, c["case_id"], "data.yaml"), doc)
                except Exception as exc:  # noqa: BLE001
                    probs = ["codec 解析失败: %s" % str(exc)[:200]]
            data_problems[c["case_id"]] = probs
        stage_check, f = gates.gate_stage(ctx, sid, case_docs, spec["status"], data_problems)
        _write_check(paths.runtime_stage(module, sid, "check.json"),
                     {"scope": sid, "gates": {"spec_ready": spec, "data_ready": stage_check}})
        flags[sid] = {"spec": spec["status"], "stage": stage_check["status"], **f}

    fx_check, ready = gates.gate_fixtures(ctx, [s for s in stages if flags[s]["stage"] == "pass"])
    _write_check(paths.fixtures_runtime(module, "check.json"), fx_check)
    for sid in stages:
        f = flags[sid]
        out["stages"][sid] = {
            "design": gates.design_state(f["spec"]),
            "exec": ctx.stage_exec(sid), "spec_ready": f["spec"], "data_ready": f["stage"],
            "fixture_ready": "pass" if ready.get(sid) else ("fail" if f["stage"] == "pass" else "pending"),
            "data_ok": bool(f.get("designed") and f["stage"] == "pass"),
            "check": str(paths.runtime_stage(module, sid, "check.json").relative_to(paths.module_dir(module)))}
        if sid in blocked:
            out["stages"][sid]["blocked"] = blocked[sid]
    for sid in sorted(waived):
        out["stages"][sid] = {"design": "waived", "exec": "waived", "spec_ready": "waived",
                              "data_ready": "waived", "fixture_ready": "waived", "data_ok": False, "check": None}

    def _all(key: str) -> str:
        vals = [out["stages"][s][key] for s in stages]
        return "pass" if vals and all(v == "pass" for v in vals) else ("fail" if "fail" in vals else "pending")
    out["gates"]["spec_ready"] = _all("spec_ready")
    layout = gates.design_layout_problems(module)
    out["layout_problems"] = layout
    verify_layout = gates.verify_layout_problems(module)
    out["verify_layout_problems"] = verify_layout
    if layout:
        layout_check = gates._check(
            "spec_ready", "layout",
            [gates._item("blueprint/test", "layout", "fail", msg) for msg in layout],
            [paths.design_dir(module)])
        _write_check(paths.design_runtime(module, "layout-check.json"), layout_check)
        out["gates"]["spec_ready"] = "fail"
        out["checks_layout"] = str(paths.design_runtime(module, "layout-check.json")
                                   .relative_to(paths.module_dir(module)))
    out["verify_gates"] = {
        "data_ready": _all("data_ready"),
        "fixture_ready": "fail" if fx_check["status"] == "fail" else _all("fixture_ready"),
    }
    if verify_layout:
        out["verify_gates"]["data_ready"] = "fail"
    # 调度：只认 requires / 本阶基座分段。依赖未满足的不跑；其余继续。
    # next_steps：wave_pool 的 [repair]/[execute]（跨线同波）；order 位次与 OP/FAN 不挡旁路。
    next_steps: list[str] = []
    schedule: dict[str, Any] = {
        "runnable_now": [],
        "ready_stages": [],
        "ready_repair": [],
        "ready_execute": [],
        "wave_pool": [],
        "failed_exhausted": [],
        "need_fixtures": [],
        "need_data": [],
        "blocked": [],
        "failed_fix": [],
    }
    if common_check["status"] != "pass":
        if any("ladder.yaml 缺失" in str(i.get("detail") or "")
               for i in common_check.get("items") or []):
            next_steps.append("sources → check")
        else:
            next_steps.append("修 2-common → check")
    elif out["gates"].get("req_ready") != "pass":
        next_steps.append("修 3-req → check")
    elif out["gates"].get("case_ready") != "pass":
        fails = [i for i in case_check.get("items") or [] if i.get("status") == "fail"]
        if any("用例表缺失" in str(i.get("detail") or "") for i in fails):
            next_steps.append("cases scaffold --module %s → 裁定 excluded / exact|new → check" % module)
        elif any(i.get("rule") == "quality_exact_conflict" for i in fails):
            next_steps.append("修 4-case（quality_exact_conflict：assets 冲突须改 new）→ check")
        else:
            next_steps.append("修 4-case → check")
    elif out["gates"].get("plan_ready") != "pass":
        next_steps.append("修 plan_ready → check")
    else:
        failed = [s for s in stages if out["stages"][s].get("exec") == "failed"]
        # 用例级：fixture 过且 (not_run 整阶 | failed 但仍有 case not_run) → 可派 run
        runnable = []
        for s in stages:
            st = out["stages"][s]
            if st.get("fixture_ready") != "pass" or pending_requires(ctx, order, s):
                continue
            exec_ = st.get("exec")
            if exec_ == "not_run" or (exec_ == "failed" and _stage_has_case_not_run(ctx, s)):
                runnable.append(s)
        need_fx = [s for s in stages
                   if out["stages"][s]["data_ready"] == "pass"
                   and out["stages"][s]["fixture_ready"] != "pass"
                   and not pending_requires(ctx, order, s)]
        need_data = [s for s in stages
                     if out["stages"][s]["design"] == "specified" and out["stages"][s]["data_ready"] != "pass"]
        need_draft, need_limits, need_schema = [], [], []
        missing_cases, limit_cases = [], []
        for sid in need_data:
            check = artifacts.read_json_or(paths.runtime_stage(module, sid, "check.json"), {}) or {}
            items = ((check.get("gates") or {}).get("data_ready") or {}).get("items") or []
            failed_items = [item for item in items if item.get("status") == "fail"]
            details = [str(item.get("detail") or "") for item in failed_items]
            kind = classify_data_failures(details)
            if kind == "draft":
                need_draft.append(sid)
                missing_cases.extend((sid, str(item.get("id"))) for item in failed_items
                                     if item.get("id") and "scenario.md 缺失" in str(item.get("detail") or ""))
            elif kind == "limits":
                need_limits.append(sid)
                limit_cases.extend((sid, str(item.get("id"))) for item in failed_items if item.get("id"))
            else:
                need_schema.append(sid)
        ready_data = [sid for sid in need_data if not pending_requires(ctx, order, sid)]
        blocked_rows = []
        for sid in stages:
            if out["stages"][sid].get("exec") == "passed":
                continue
            pending = pending_requires(ctx, order, sid)
            if pending:
                blocked_rows.append({"stage_id": sid, "pending": pending})
        lanes = list(order.get("lanes") or [])
        if not lanes:
            lanes = list((artifacts.read_yaml_or(
                paths.design_runtime(module, "5-plan", "lanes.yaml"), None) or {}).get("lanes") or [])
        state_doc = artifacts.read_json_or(paths.state_path(module), {}) or {}
        gap_stages = {r["stage_id"] for r in (order.get("order") or [])
                      if r.get("gap") and not r.get("batch")}
        wave_stuck = _wave_stuck_stages(module)
        pool = wave_mod.build_pool(
            lanes=lanes, by_id=ctx.by_id, stages_status=out["stages"],
            state_stages=state_doc.get("stages") or {}, waived=set(waived),
            runnable=runnable, need_fx=need_fx, need_data=ready_data,
            need_draft=need_draft, need_limits=need_limits,
            gap_stages=gap_stages, terminal=wave_stuck,
        )
        batch_nr = {bid for bid in ids.BATCH_IDS.values() if _stage_has_case_not_run(ctx, bid)}
        pool = wave_mod.include_batches(
            pool, batch_ids=list(ids.BATCH_IDS.values()),
            stages_status=out["stages"], state_stages=state_doc.get("stages") or {},
            runnable=runnable, need_fx=need_fx, need_data=ready_data,
            need_draft=need_draft, need_limits=need_limits,
            stages_with_not_run=batch_nr,
        )
        ready_repair = list(pool["ready_repair"])
        ready_execute = list(pool["ready_execute"])
        wave_pool = list(pool["wave_pool"])
        failed_exhausted = list(pool["failed_exhausted"])
        head_set = set(pool.get("heads") or [])
        schedule = {
            "runnable_now": list(runnable),
            "ready_stages": list(pool["ready_stages"]),
            "ready_repair": ready_repair,
            "ready_execute": ready_execute,
            "wave_pool": wave_pool,
            "failed_exhausted": failed_exhausted,
            "need_fixtures": [s for s in need_fx if s in head_set],
            "need_data": [s for s in ready_data if s in head_set],
            "blocked": blocked_rows,
            "failed_fix": list(failed),
        }
        # next_steps：repair 与 execute 并列提示（跨线可并行）；禁止把 failed 写成开工
        if ready_repair or ready_execute:
            needs_run = any(
                w.get("action") == "run" or w.get("kind") == "repair" for w in wave_pool
            )
            if needs_run and not _env_recorded_pass(module):
                next_steps.append("env --module %s" % module)
            if needs_run and paths.authority_debug_so(module) is None:
                next_steps.append("so-prep --module %s" % module)
        for w in wave_pool[:12]:
            sid = w["stage_id"]
            if w["kind"] == "repair":
                next_steps.append(
                    "[repair] diagnose/fix --module %s --stage %s → record → run --rerun（fix_attempt=%s）"
                    % (module, sid, w.get("fix_attempt", 0)))
            elif w["action"] == "run":
                next_steps.append("[execute] run --module %s --stage %s" % (module, sid))
            elif w["action"] == "fixtures":
                next_steps.append("[execute] fixtures --module %s --stage %s" % (module, sid))
            elif w["action"] == "data_draft":
                for stage, cid in missing_cases:
                    if stage == sid:
                        next_steps.append("[execute] data --module %s --case %s --draft" % (module, cid))
                        break
            elif w["action"] == "limits":
                for stage, cid in limit_cases:
                    if stage == sid:
                        next_steps.append("[execute] limits --module %s --case %s --results <json>"
                                          % (module, cid))
                        break
            else:
                next_steps.append("[execute] 修 data schema 后 check：%s" % sid)
        if len(wave_pool) > 12:
            next_steps.append("本波其余并行：%s" % "、".join(
                "%s:%s" % (w["kind"], w["stage_id"]) for w in wave_pool[12:20]))
        ready_n = len(ready_repair) + len(ready_execute)
        if ready_n > len(wave_pool):
            next_steps.append("池外候补 %d（max_pool=%d；下波再派）"
                              % (ready_n - len(wave_pool), wave_mod.DEFAULT_MAX_POOL))
        if failed_exhausted:
            next_steps.append("自修耗尽跳过：%s" % "、".join(failed_exhausted[:6]))
        if blocked_rows and not wave_pool:
            sample = blocked_rows[:4]
            next_steps.append("依赖未满足未跑：%s" % "；".join(
                "%s←%s" % (b["stage_id"], "、".join(b["pending"][:4])) for b in sample))
        if not next_steps:
            if out["gates"].get("spec_ready") != "pass":
                if layout:
                    next_steps.append("修 spec_ready 布局问题 → check")
                else:
                    todo = [s for s in stages if out["stages"][s]["design"] != "specified"]
                    if todo:
                        next_steps.append("draft --module %s → 补 6-stages 规格 → check" % module)
                    else:
                        next_steps.append("修 spec_ready（6-stages 规格）→ check")
            else:
                next_steps.append("波次空：无线头可 execute/repair；或仅剩支链/扩 new")
    state_for_outer = artifacts.read_json_or(paths.state_path(module), {}) or {}
    if _outer_ring_needed(
        module,
        state_stages=state_for_outer.get("stages") or {},
        stages_status=out.get("stages") or {},
    ):
        if not next_steps or not str(next_steps[0]).startswith("[outer]"):
            next_steps.insert(0, OUTER_NEXT_STEP)
    if verify_layout:
        next_steps.insert(0, "迁走验证面旧目录：见 verify_layout_problems")
    out["census"] = _case_census(ctx, stages)
    out["schedule"] = schedule
    out["next_steps"] = next_steps
    out["next"] = next_steps[0] if next_steps else ""
    out["checks"] = {k: str(paths.layer_check(module, k).relative_to(paths.module_dir(module)))
                     for k in ("2-common", "3-req", "4-case", "5-plan")}
    out["checks"]["4-fixtures"] = str(paths.fixtures_runtime(module, "check.json").relative_to(paths.module_dir(module)))
    artifacts.write_json(paths.coverage_path(module), coverage(ctx, ready))
    try:
        from core.pipeline import docs as docs_mod
        docs_mod.normalize_requirements_md(module)
        docs_mod.normalize_upstream_md(module)
    except Exception:  # noqa: BLE001
        pass
    artifacts.write_text(paths.order_md(module), render_order(ctx, order, out))
    artifacts.write_text(paths.plan_md(module), render_design_plan(ctx, order, out))
    artifacts.write_json(paths.status_path(module), out)
    return out


_LIMIT_FAIL_PREFIXES = ("限制未核对", "limits-check", "限制未全过")


def classify_data_failures(details: list[str]) -> str:
    """data_ready 失败归桶：draft / limits / schema。

    「限制未全过」是已交核对但未过，仍走 limits，不能当成 schema。
    """
    if any("scenario.md 缺失" in d for d in details):
        return "draft"
    if details and all(d.startswith(_LIMIT_FAIL_PREFIXES) for d in details):
        return "limits"
    return "schema"


def _env_recorded_pass(module: str) -> bool:
    from core.pipeline import advance as advance_mod
    return advance_mod.env_recorded_pass(module)


# 未分类、用例缺陷、继承冲突都还要在本循环里修。程序 / 服务 / 不支持可以留在失败名单。
_CLOSED_FAILURES = ("implementation_defect", "server_defect", "unsupported")


def _case_census(ctx: gates.Ctx, stage_ids: list[str]) -> dict[str, Any]:
    """执行序内每条用例的结局。state 里没有的行算 not_run，不能当成没这条用例。"""
    buckets: dict[str, list[str]] = {"passed": [], "failed": [], "blocked": [], "not_run": []}
    seen: set[str] = set()
    open_ids: list[str] = []
    recorded = (ctx.state.get("cases") or {})
    for sid in stage_ids:
        for case in ctx.stage_cases(sid):
            cid = case["case_id"]
            if cid in seen:
                continue
            seen.add(cid)
            status = ctx.case_exec(cid)
            if status not in buckets:
                status = "not_run"
            buckets[status].append(cid)
            if status == "failed":
                klass = str((recorded.get(cid) or {}).get("failure_class") or "")
                if klass not in _CLOSED_FAILURES:
                    open_ids.append(cid)
    total = len(seen)
    passed, failed = len(buckets["passed"]), len(buckets["failed"])
    blocked, not_run = len(buckets["blocked"]), len(buckets["not_run"])
    return {
        "total": total,
        "passed": passed,
        "failed": failed,
        "blocked": blocked,
        "not_run": not_run,
        "open_failures": len(open_ids),
        "passed_ids": buckets["passed"],
        "failed_ids": buckets["failed"],
        "blocked_ids": buckets["blocked"],
        "not_run_ids": buckets["not_run"],
        "open_failure_ids": open_ids,
        "complete": bool(total and not_run == 0 and blocked == 0 and passed + failed == total and not open_ids),
    }


def _prune_runtime_stages(module: str, keep: list[str]) -> None:
    """机读面 6-stages 只保留执行序内（非 waived）阶；缩小范围后的孤儿目录删除。"""
    import shutil
    root = paths.design_runtime(module, "6-stages")
    for d in sorted(root.iterdir()) if root.is_dir() else []:
        if d.is_dir() and d.name not in keep:
            shutil.rmtree(d)


def coverage(ctx: gates.Ctx, ready: dict[str, bool]) -> dict[str, Any]:
    index = artifacts.read_yaml_or(paths.fixtures_index(ctx.module), None) or {}
    fx = {(e.get("case_id"), int(e.get("players") or 0)) for e in index.get("fixtures") or []}
    rows = []
    for r in ctx.reqs:
        for dim in r["dimensions"]:
            cases = [c for c in ctx.cases if c["req_id"] == r["req_id"] and c["dimension"] == dim]
            rows.append({"req_id": r["req_id"], "status": r["status"], "dimension": dim,
                         "coverage": r.get("coverage") or "—",
                         "cases": [{"case_id": c["case_id"], "source": c["source"],
                                    "fixtures": ["%dp" % n for n in ctx.players if (c["case_id"], n) in fx],
                                    "exec": state_mod.case_exec(ctx.state, c["case_id"])} for c in cases]})
    scope = {"base_in": sum(1 for c in ctx.all_cases if c["source"] == "base" and c["case_status"] != "excluded"),
             "base_excluded": sum(1 for c in ctx.all_cases if c["case_status"] == "excluded"),
             "reuse": sum(1 for c in ctx.cases if c["source"] == "reuse"),
             "derived": sum(1 for c in ctx.cases if c["source"] == "derived"),
             "derived_unstaged_reqs": sum(1 for r in ctx.reqs if r["status"] == "unstaged")}
    return {"schema_version": "xflow-test-coverage", "scope": scope, "rows": rows}


# ── 渲染 ─────────────────────────────────────────────────────────────────

def _dash(v: Any) -> str:
    if v in (None, "", []):
        return "—"
    return "、".join(v) if isinstance(v, list) else str(v)


def _active_order_rows(order: dict[str, Any], status: dict[str, Any]) -> list[dict[str, Any]]:
    """真正要执行的阶：非 waived、设计态非「不做」、且有用例（或知识库批次）。不含 deferred。"""
    out = []
    for r in order.get("order") or []:
        if r.get("waived"):
            continue
        st = (status.get("stages") or {}).get(r["stage_id"], {})
        design = st.get("design") or ("waived" if r.get("waived") else "todo")
        if design in ("waived", "deferred"):
            continue
        if ids.show(design, ids.DESIGN_LABEL) == "不做":
            continue
        case_ids = list(r.get("case_ids") or [])
        if not case_ids and not r.get("batch"):
            continue
        out.append(r)
    return out


def render_order(ctx: gates.Ctx, order: dict[str, Any], status: dict[str, Any]) -> str:
    """人读执行序：只列真正要跑的阶；不含不做/暂不排。标题带总数量。"""
    active = _active_order_rows(order, status)
    total_cases = sum(len(r.get("case_ids") or []) for r in active)
    head = ("| 顺序 | 批次/阶段 | 类型 | 大类 | 小类 | 用例数 | 用例 | 锚点 | "
            "依赖阶段 | 并列组 | 设计态 | 执行态 |")
    lines = ["# 执行序（CLI 渲染，只读 · 共 %d 阶 / %d 用例）" % (len(active), total_cases),
             "", head, "|" + " --- |" * 12]
    for i, r in enumerate(active, 1):
        st = status["stages"].get(r["stage_id"], {})
        cids = list(r.get("case_ids") or [])
        cases = ("；".join("%s：%s" % (g, "、".join(v)) for g, v in r["groups"].items())
                 if r.get("batch") else _dash(cids))
        reqs = _dash(r["requires"])
        if r.get("covered_requires"):
            reqs += "（基座覆盖：%s）" % "、".join(r["covered_requires"])
        lines.append("| %s |" % " | ".join([
            str(i), r["stage_id"], ids.type_label(r["type"]), ids.show(r.get("class_id"), ids.CLASS_LABEL),
            _dash(r["subclass_id"]), str(len(cids)),
            cases, _dash(r["anchor_case"]), reqs, _dash(r["parallel_group"]),
            ids.show(st.get("design", "todo"), ids.DESIGN_LABEL),
            ids.show(st.get("exec", "not_run"), ids.EXEC_LABEL)]))
    return "\n".join(lines) + "\n"


def case_profile(module: str, c: dict[str, Any], case_doc: dict[str, Any] | None) -> str:
    """断言档：有 scenario 时以「## 断言」为准（无窗不靠 NEG 维）；否则取用例 index。

    出稿复制知识库卡后，index 若仍是维度默认 window，仍按卡面 no_window 核对，
    避免档位对不上卡死 data_ready。知识库来源无 scenario 时返回空串。
    """
    path = paths.case_scenario(module, c["stage_id"], c["case_id"])
    if path.is_file():
        from core import markdown
        assertion = markdown.section_text(artifacts.read_text(path), "断言").strip()
        if assertion:
            return ids.human_token(assertion, ids.PROFILE_LABEL)
    if c.get("source") in ids.KB_SOURCES:
        return ""
    return ids.human_token(str((case_doc or {}).get("assertion_profile") or ""), ids.PROFILE_LABEL)


_CHANGE_GLOSS = {
    "self_turn.cancel=false": "自己回合不给过",
    "kong.draw.from=tail（墙尾补张）": "墙尾选两张再补回",
}


def _show_change(text: str) -> str:
    return _CHANGE_GLOSS.get(str(text or ""), str(text or "") or "—")


def render_batch_index(ctx: gates.Ctx, order: dict[str, Any], sid: str) -> str:
    row = next((r for r in order.get("order") or [] if r["stage_id"] == sid), {})
    lines = ["# %s 知识库批次（CLI 渲染，只读）" % sid, "",
             *kbmd.render_meta([("batch_id", sid), ("type", ids.stage_type(sid)),
                                ("case_ids", row.get("case_ids") or [])]), ""]
    for group, cids in (row.get("groups") or {}).items():
        lines += ["## %s" % group, "", "| CASE_ID | 来源 | 知识库匹配 | 知识库引用 | 用例名称 | 改什么 |",
                  "| --- | --- | --- | --- | --- | --- |"]
        for cid in cids:
            c = ctx.cases_by_id[cid]
            lines.append("| %s | %s | %s | %s | %s | %s |" % (
                cid, {v: k for k, v in ids.SOURCES.items()}[c["source"]],
                ids.kb_match_label(c["kb_match"]), c["kb_ref"],
                ids.display_case_name(c["name"]), _show_change(c["change"] or "—")))
        lines.append("")
    return "\n".join(lines)


def waived_stages(order: dict[str, Any]) -> set[str]:
    """需求 waived 且无用例的阶：全局 waived，不建规格，作依赖时视为已满足。"""
    return {r["stage_id"] for r in order.get("order") or [] if r.get("waived")}


def stalled(ctx: gates.Ctx, order: dict[str, Any]) -> dict[str, dict[str, str]]:
    """停摆与不可引用 → StallPolicy（`stall.analyze`）唯一入口。

    - human / case_fix_cap：用例自修达 FIX_LIMIT（pending_human）→ 未绿不可 based_on；作 requires 不挡下游。
    - ref / bad：based_on 链污染。详见 `core.pipeline.stall`。
    """
    from core.pipeline import stall as stall_mod
    return stall_mod.analyze(ctx, order)


def _stage_has_case_not_run(ctx: gates.Ctx, sid: str) -> bool:
    return any(ctx.case_exec(c["case_id"]) == "not_run" for c in ctx.stage_cases(sid))


def _handed_off_stages(ctx: gates.Ctx, order: dict[str, Any]) -> set[str]:
    """程序类已移交（handed_off）的阶：作 requires 门控终态，不挡下游。"""
    stages = (ctx.state or {}).get("stages") or {}
    out: set[str] = set()
    for r in order.get("order") or []:
        sid = r["stage_id"]
        if (stages.get(sid) or {}).get("handed_off"):
            out.add(sid)
    return out


def _wave_stuck_stages(module: str) -> set[str]:
    """连续 ≥3 波失败指纹不变 → 该批 repair 阶视为卡死（与停循环口径对齐）。"""
    try:
        from core.pipeline import advance as advance_mod
        progress = advance_mod.load_progress(module)
    except Exception:  # noqa: BLE001
        return set()
    if int(progress.get("unchanged_waves") or 0) < 3:
        return set()
    fp = str(progress.get("last_failure_fingerprint") or "")
    repair_part = fp.split("#", 1)[0].strip()
    if not repair_part:
        return set()
    return {s for s in repair_part.split("|") if s}


def pending_requires(ctx: gates.Ctx, order: dict[str, Any], sid: str) -> list[str]:
    """未满足的前置：执行序内必需依赖阶。

    passed / waived / pending_human / handed_off / FIX_LIMIT / 3 波卡死 → 门控满足（卡死≠通过）。
    based_on 不参与本函数（无 draft/run 锁）；只认阶梯硬 requires 的调度序。
    """
    waived = waived_stages(order)
    halt = stalled(ctx, order)
    handed = _handed_off_stages(ctx, order)
    state_st = (ctx.state or {}).get("stages") or {}
    stuck = set(handed)
    for u_sid, srow in state_st.items():
        if wave_mod.is_stuck_row(srow):
            stuck.add(u_sid)
    try:
        stuck |= _wave_stuck_stages(ctx.module)
    except Exception:  # noqa: BLE001
        pass
    row = next((r for r in order.get("order") or [] if r["stage_id"] == sid), None)
    reqs = (row.get("requires") if row is not None and "requires" in row else ctx.stage(sid).get("requires")) or []
    out = [u for u in reqs
           if u not in waived
           and u not in halt["human"]
           and u not in halt["ref"]
           and u not in stuck
           and ctx.stage_exec(u) != "passed"]
    return out


def ref_stall(ctx: gates.Ctx, order: dict[str, Any], sid: str) -> str:
    """本阶因引用不可用用例而停摆的原因；空串 = 未停摆。"""
    return stalled(ctx, order)["ref"].get(sid, "")


def runnable(ctx: gates.Ctx, order: dict[str, Any], status: dict[str, Any]) -> tuple[list[str], dict[str, str]]:
    """只读提示：(建议可跑阶, {阶: 阻塞原因})。

    开跑以 Agent 指定 `--stage/--case` + `fixture_ready` 指纹为准；本函数不读 design 态、不筛当前执行集合。
    有 lanes 时只返回各线头（波次 ready），避免同线非头阶挤进并行池。
    """
    run, blocked = [], {}
    waived = waived_stages(order)
    halt = stalled(ctx, order)
    for r in order["order"]:
        sid = r["stage_id"]
        st = status["stages"].get(sid, {})
        if st.get("exec") == "passed" or sid in waived:
            continue
        pending = pending_requires(ctx, order, sid)
        if sid in halt["human"]:
            blocked[sid] = "自修已达上限：%s" % halt["human"][sid]
        elif sid in halt["ref"]:
            blocked[sid] = "停摆：%s" % halt["ref"][sid]
        elif st.get("blocked"):
            blocked[sid] = st["blocked"]
        elif st.get("fixture_ready") != "pass":
            if st.get("data_ready") == "pass":
                blocked[sid] = "数据已通过，待编码（fixtures --stage %s）" % sid
            else:
                blocked[sid] = "数据未通过（补场景后再编码）"
        elif pending:
            blocked[sid] = "依赖未通过: %s" % "、".join(pending)
        else:
            run.append(sid)
    lanes = list(order.get("lanes") or [])
    if lanes:
        stages_st = status.get("stages") or {}
        state_st = (ctx.state or {}).get("stages") or {}
        term = wave_mod.terminal_stages(stages_st, state_st, _handed_off_stages(ctx, order))
        passed = {r["stage_id"] for r in order.get("order") or []
                  if stages_st.get(r["stage_id"], {}).get("exec") == "passed"}
        heads = set(ladder_list.lane_heads(
            lanes, passed, waived, by_id=ctx.by_id, terminal=term))
        run = [s for s in run if s in heads]
    return run, blocked


def _gate_text(pairs) -> str:
    return "，".join("%s=%s" % (ids.GATE_LABEL.get(k, k), ids.show(v, ids.GATE_VALUE_LABEL)) for k, v in pairs)


def render_plan(ctx: gates.Ctx, order: dict[str, Any], status: dict[str, Any]) -> str:
    run, blocked = runnable(ctx, order, status)
    lines = ["# 执行计划（CLI 渲染，只读；开跑由 Agent 指定阶）", "",
             "- 闸: %s" % _gate_text(status["gates"].items()),
             "- 建议可跑的阶: %s" % (_dash(run)), "", "## 阻塞", ""]
    lines += ["- %s：%s" % kv for kv in blocked.items()] or ["- 无"]
    bad = stalled(ctx, order)["bad"]
    if bad:
        lines += ["", "## 不可引用用例（停摆阶不挡下游；引用这些用例的阶随之停摆）", ""]
        lines += ["- %s：%s" % kv for kv in bad.items()]
    return "\n".join(lines) + "\n"


def _stage_desc(ctx: gates.Ctx, sid: str) -> str:
    """阶段中文描述。知识库批次只写类型。"""
    st = ctx.stage(sid)
    if st.get("batch"):
        return ids.TYPES.get(st.get("type") or ids.stage_type(sid), "") or "—"
    return str(st.get("name") or "").strip().replace("|", "/") or "—"


def render_design_plan(ctx: gates.Ctx, order: dict[str, Any], status: dict[str, Any]) -> str:
    """人读设计 PLAN：只列要做的阶；验证闸摘要指向 status.verify_gates。"""
    design_gates = [(k, status.get("gates", {}).get(k, "pending")) for k in ids.GATES]
    vg = status.get("verify_gates") or {}
    active = _active_order_rows(order, status)
    total_cases = sum(len(r.get("case_ids") or []) for r in active)
    lines = ["# 设计计划（CLI 渲染，只读；终态 已定规格 · 共 %d 阶 / %d 用例）"
             % (len(active), total_cases), "",
             "- 设计闸: %s" % _gate_text(design_gates),
             "- 验证闸（不挡已定规格）: 数据=%s，回放包=%s"
             % (ids.show(vg.get("data_ready", "pending"), ids.GATE_VALUE_LABEL),
                ids.show(vg.get("fixture_ready", "pending"), ids.GATE_VALUE_LABEL)), "",
             "| 阶段ID | 描述 | 用例数 | 设计态 | 规格 | 执行态 |",
             "| --- | --- | --- | --- | --- | --- |"]
    for r in active:
        sid = r["stage_id"]
        st = status["stages"].get(sid, {})
        n = len(r.get("case_ids") or [])
        lines.append("| %s | %s | %s | %s | %s | %s |" % (
            sid, _stage_desc(ctx, sid), str(n),
            ids.show(st.get("design"), ids.DESIGN_LABEL),
            ids.show(st.get("spec_ready"), ids.GATE_VALUE_LABEL),
            ids.show(st.get("exec"), ids.EXEC_LABEL)))
    failing = [k for k, v in design_gates if v != "pass" and k in ("req_ready", "plan_ready", "spec_ready")]
    stages = status.get("stages") or {}
    blocked = {s: r["blocked"] for s, r in stages.items() if r.get("blocked")}
    layout = status.get("layout_problems") or []
    if layout:
        nxt = ["清设计面非法产物（data.md / 设计面 fixtures 树）：见 layout_problems"]
    elif failing:
        nxt = ["修%s（见该闸检查结果）" % ids.GATE_LABEL.get(failing[0], failing[0])]
    else:
        need_data = [s for s, r in stages.items()
                     if r.get("design") == "specified" and r.get("data_ready") != "pass"
                     and r.get("exec") != "waived"]
        need_fx = [s for s, r in stages.items()
                   if r.get("data_ready") == "pass" and r.get("fixture_ready") != "pass"]
        nxt = ["出稿 %s：`data --case … --draft` → settlement → limits" % s for s in need_data[:3]]
        nxt += ["编码 %s：`fixtures --stage %s` → `run --stage %s`" % (s, s, s) for s in need_fx[:3]]
        if not nxt:
            nxt = ["设计已定规格；验证面按阶推进场景、结算、编码，再运行"]
    lines += ["", "## 下一步", ""] + ["- %s" % x for x in nxt]
    sch = status.get("schedule") or {}
    pool = list(sch.get("wave_pool") or [])
    if pool or sch.get("failed_exhausted") or sch.get("ready_repair") is not None:
        lines += ["", "## 本波 wave_pool（线头 · repair∥execute）", "",
                  "| kind | action | stage_id | lane_id |",
                  "| --- | --- | --- | --- |"]
        for w in pool:
            lines.append("| %s | %s | %s | %s |" % (
                w.get("kind") or "—", w.get("action") or "—",
                w.get("stage_id") or "—", w.get("lane_id") or "—"))
        if not pool:
            lines.append("| — | — | （空） | — |")
        exhausted = list(sch.get("failed_exhausted") or [])
        if exhausted:
            lines += ["", "- 自修耗尽: %s" % "、".join(exhausted)]
    if blocked:
        lines += ["", "## case_ready 阻断（只挡本阶与下游）", ""] + ["- %s：%s" % kv for kv in blocked.items()]
    if layout:
        lines += ["", "## 设计面布局违规（须清理后重 check）", ""] + ["- %s" % x for x in layout]
    return "\n".join(lines) + "\n"


def _text(v: Any) -> str:
    if isinstance(v, list):
        return "；".join(str(x) for x in v if x)
    return str(v or "").strip()


def _kb_hu_summary_line(ctx: gates.Ctx, kb_ref: str) -> str:
    """从 KB 卡 ### 终局 摘组成一行；无则 —。"""
    from core.pipeline import data as data_mod
    from core import markdown as md
    sample = next((c for c in ctx.cases_by_id.values() if str(c.get("kb_ref") or "") == kb_ref), None)
    if not sample:
        return "—"
    card = data_mod.kb_card(sample)
    if not card:
        return "—"
    raw = artifacts.read_text(card)
    body = md.sub_section(md.section_text(raw, "4 人") or raw, "终局") or ""
    lines = [ln.strip() for ln in body.splitlines() if ln.strip()]
    if not lines:
        return "—"
    for ln in lines:
        if ln.startswith("组成"):
            return ln
    return "；".join(lines[:2])


def draft_stage_md(ctx: gates.Ctx, sid: str) -> str:
    from core.pipeline import case_scaffold
    st = ctx.stage(sid)
    cases = ctx.stage_cases(sid)
    anchor = next((c["case_id"] for c in cases if c["anchor"]), "")
    rows = ["| %s | %s | %s | %s | %s | %s |" % (
        c["case_id"], ids.display_case_name(c["name"]), ids.show(c["dimension"], ids.DIM_LABEL),
        c["anchor_raw"], _dash(c["based_on"]), _dash(c["kb_ref"])) for c in cases]
    hu = "—"
    if ids.stage_type(sid) == type_plugins.fan_type() and anchor:
        ac = next((c for c in cases if c["case_id"] == anchor), None)
        ref = str((ac or {}).get("kb_ref") or "").strip()
        if ref and ref not in docs._EMPTY_REF:
            hu = _kb_hu_summary_line(ctx, ref)
    return "\n".join([
        "# %s %s" % (sid, st.get("name") or ""), "",
        *kbmd.render_meta([("stage_id", sid), ("type", ids.stage_type(sid)), ("class_id", st.get("class_id")),
                           ("case_ids", [c["case_id"] for c in cases]), ("anchor_case", anchor)]), "",
        "## 验什么", _text(st.get("must_see")) or "（Agent 写）", "",
        "## 不要夹带", _text(st.get("forbid")) or "—", "",
        "## 更改点", case_scaffold.stage_change_text(ctx, sid), "",
        "## 终局组成摘要", hu, "",
        "## 用例", "", "| CASE_ID | 用例名称 | 维度 | 锚点 | 基于用例 | 知识库引用 |",
        "| --- | --- | --- | --- | --- | --- |", *rows, ""])


def draft_case_md(ctx: gates.Ctx, c: dict[str, Any]) -> str:
    """规格草稿：类型+kb_ref 不写验什么/限制（继承 KB Index段）；操作类仍抄阶梯。"""
    st = ctx.stage(c["stage_id"])
    profile = registry.default_profile(c["type"], c["dimension"])
    must_see = _text(st.get("must_see"))
    forbid = _text(st.get("forbid")) or "—"
    change = _text(st.get("change"))
    agent_new = c.get("kb_match") == "new"
    has_see = bool(must_see and must_see not in ("—", "-"))
    inherit = docs.inherits_kb_index(c)

    rows: list[str] = []
    if agent_new:
        if c.get("based_on"):
            rows.append("| （Agent 写） | %s | （Agent 写） | Agent |" % c["based_on"])
    else:
        for part in (change.split("；") if c["anchor"] and change else []):
            item, sep, after = part.partition("：")
            if not sep:
                item, after = "改动", part
            before, arrow, now = after.partition("→")
            if not arrow:
                before, now = "—", after
            if item.strip() or now.strip():
                rows.append("| %s | %s | %s | 阶梯清单 |" % (item.strip(), before.strip() or "—", now.strip() or "—"))
        if c.get("based_on") and not rows:
            if c.get("kb_match") == "exact":
                # exact：免业务差分，一行声明原样沿用（过 出处/changes_quality，勿写空壳 —）
                rows.append("| 知识库匹配 | — | 本维度原样沿用知识库卡 | Agent |")
            else:
                rows.append("| （Agent 写） | %s | （Agent 写） | Agent |" % c["based_on"])

    parts = [
        "# %s %s" % (c["case_id"], c["name"]), "",
        *kbmd.render_meta([("case_id", c["case_id"]), ("req_id", c["req_id"]), ("stage_id", c["stage_id"]),
                           ("anchor", bool(c["anchor"])), ("dimension", ids.show(c["dimension"], ids.DIM_LABEL)),
                           ("based_on", c["based_on"]), ("kb_ref", c["kb_ref"]),
                           ("assertion_profile", ids.PROFILE_LABEL.get(profile, profile)),
                           ("config", [])]), "",
    ]
    if not inherit:
        if agent_new or not has_see:
            verify, must = "（Agent 写）", "（Agent 写）"
        else:
            verify = must_see
            # 不按正负向分流。正常流程跑完后，settlement.json 的 traceRounds 每步状态与期望一致即通过。
            rule = "正常流程跑完后，settlement.json 的 traceRounds 每步状态与期望一致即通过"
            if c["anchor"] or c.get("kb_match") == "exact" or c["dimension"] in ("FLOW", "POS", "WIN", "BND", "NEG"):
                must = "%s。%s" % (must_see, rule)
            else:
                must = "（Agent 写）"
        parts += ["## 验什么", verify, "", "## 限制", "- 必须：%s" % must, "- 禁止：%s" % forbid, ""]
    parts += ["## 改什么（相对 based_on）", "| 项 | based_on | 本用例 | 出处 |",
              "| --- | --- | --- | --- |", *rows, ""]
    return "\n".join(parts)


def draft_kb_case_md(c: dict[str, Any]) -> str:
    change = c.get("change") or "—"
    item = "kong.draw" if "墙尾" in change or "补牌" in change else "适配"
    return "\n".join([
        "# %s %s" % (c["case_id"], c["name"]), "",
        *kbmd.render_meta([("case_id", c["case_id"]), ("source", c["source"]), ("kb_ref", c["kb_ref"]),
                           ("config", [])]), "",
        "## %s" % docs.KB_CHANGE_SECTION, "| 项 | kb_ref | 本用例 | 出处 |", "| --- | --- | --- | --- |",
        "| %s | — | %s | Agent |" % (item, change), ""])

def _draft_batch(ctx: gates.Ctx, sid: str) -> list[str]:
    """知识库批次：exact 直接复制知识库卡为 scenario.md。"""
    written = []
    for c in ctx.stage_cases(sid):
        if c["kb_match"] == "exact":
            dst = paths.case_scenario(ctx.module, sid, c["case_id"])
            if not dst.is_file():
                msgs = data_mod.draft(ctx.module, ctx.base, c, ctx.cases_by_id, None, ctx.players)
                _write_lock(ctx, c)
                if msgs:
                    written.append("%s（注意：%s）" % (dst, "；".join(str(m) for m in msgs)))
                else:
                    written.append(str(dst))
            continue
        cpath = paths.case_index(ctx.module, sid, c["case_id"])
        if not cpath.is_file():
            artifacts.write_text(cpath, draft_kb_case_md(c))
            written.append(str(cpath))
    return written


def draft(module: str, stage_ids: list[str] | None = None, *, refresh_lock: bool = False) -> list[str]:
    """写缺失的阶段 / 用例 index.md 草稿（已存在不覆盖）；记录草稿时阶梯清单行哈希。"""
    ctx = gates.Ctx(module)
    order = artifacts.read_yaml_or(paths.design_runtime(module, "5-plan", "order.yaml"), None) or {}
    plan = artifacts.read_json_or(paths.layer_check(module, "5-plan"), {}) or {}
    if plan.get("status") != "pass":
        raise FlowError("plan_ready 未通过，先跑 check 并修 3-req / 4-case")
    rows = {r["stage_id"]: r for r in order.get("order") or []}
    skip = {sid for sid, r in rows.items() if r.get("waived") or r.get("blocked")}
    targets = stage_ids or [sid for sid in rows if sid not in skip]
    written = []
    for sid in targets:
        if sid not in ctx.by_id or sid not in rows:
            raise FlowError("阶段不在执行序: %s" % sid)
        if sid in skip:
            raise FlowError("%s %s，不建规格" % (sid, "waived" if rows[sid].get("waived")
                                               else "被 case_ready 阻断（%s）" % rows[sid]["blocked"]))
        if ids.is_batch(sid):
            written += _draft_batch(ctx, sid)
            continue
        idx = paths.stage_index(module, sid)
        if not idx.is_file():
            artifacts.write_text(idx, draft_stage_md(ctx, sid))
            written.append(str(idx))
        row_sha = gates.ladder_row_sha(ctx, sid)
        for c in ctx.stage_cases(sid):
            cpath = paths.case_index(module, sid, c["case_id"])
            if not cpath.is_file():
                artifacts.write_text(cpath, draft_case_md(ctx, c))
                written.append(str(cpath))
            cy = paths.runtime_case(module, sid, c["case_id"], "case.yaml")
            doc = artifacts.read_yaml_or(cy, None) or {}
            if refresh_lock or not doc.get("ladder_row_sha256_at_draft"):
                doc["ladder_row_sha256_at_draft"] = row_sha
                artifacts.write_yaml(cy, doc)
    return written


def fill_draft_defaults(module: str, stage_ids: list[str] | None = None) -> int:
    """改写已有 index.md 中的 PLACEHOLDER（更改点 / 必须 / 验什么 / 改什么）。返回改写文件数。"""
    import re
    from core.pipeline import case_scaffold

    ctx = gates.Ctx(module)
    order = artifacts.read_yaml_or(paths.design_runtime(module, "5-plan", "order.yaml"), None) or {}
    rows = {r["stage_id"]: r for r in order.get("order") or []}
    skip = {sid for sid, r in rows.items() if r.get("waived") or r.get("blocked")}
    targets = stage_ids or [sid for sid in rows if sid not in skip]
    n = 0
    for sid in targets:
        if sid not in rows or sid in skip:
            continue
        if ids.is_batch(sid):
            for c in ctx.stage_cases(sid):
                if c["kb_match"] == "exact":
                    continue
                if c["kb_match"] != "new":
                    continue
                cpath = paths.case_index(module, sid, c["case_id"])
                if not cpath.is_file() or docs.PLACEHOLDER not in artifacts.read_text(cpath):
                    continue
                artifacts.write_text(cpath, draft_kb_case_md(c))
                n += 1
            continue
        idx = paths.stage_index(module, sid)
        if idx.is_file() and docs.PLACEHOLDER in artifacts.read_text(idx):
            text = artifacts.read_text(idx)
            chg = case_scaffold.stage_change_text(ctx, sid)
            text2 = re.sub(r"(## 更改点\n)[^\n]*", r"\g<1>" + chg, text, count=1)
            if text2 != text:
                artifacts.write_text(idx, text2)
                n += 1
        for c in ctx.stage_cases(sid):
            cpath = paths.case_index(module, sid, c["case_id"])
            if not cpath.is_file():
                continue
            text = artifacts.read_text(cpath)
            # 派生 new：操作占位留给 Agent；类型已挂 kb_ref 则重出继承骨架
            if c.get("kb_match") == "new":
                ci = docs.read_case_index(cpath)
                expect = {"case_id": c["case_id"], "req_id": c["req_id"], "stage_id": sid,
                          "anchor": c["anchor"], "dimension": c["dimension"],
                          "based_on": c["based_on"], "kb_ref": c["kb_ref"]}
                meta_bad = False
                for key, val in expect.items():
                    got = ci["fm"].get(key)
                    if (got in ("", "—") and val is None) or got == val:
                        continue
                    meta_bad = True
                    break
                inherit_placeholder = docs.inherits_kb_index(c) and docs.PLACEHOLDER in text
                if meta_bad or inherit_placeholder:
                    artifacts.write_text(cpath, draft_case_md(ctx, c))
                    n += 1
                continue
            # 有占位才整页重出；仅元信息与 4-case 不一致时只补表，禁止冲掉 Agent 已写验什么/改什么
            if docs.PLACEHOLDER in text:
                artifacts.write_text(cpath, draft_case_md(ctx, c))
                n += 1
                continue
            ci = docs.read_case_index(cpath)
            expect = {"case_id": c["case_id"], "req_id": c["req_id"], "stage_id": sid,
                      "anchor": c["anchor"], "dimension": c["dimension"],
                      "based_on": c["based_on"], "kb_ref": c["kb_ref"]}
            patched = _sync_case_meta(text, expect, ci.get("fm") or {})
            if patched != text:
                artifacts.write_text(cpath, patched)
                n += 1
    return n


def _sync_case_meta(text: str, expect: dict[str, Any], got_fm: dict[str, Any]) -> str:
    """只改 `## 元信息` 表中与 4-case 不一致的单元格；正文不动。"""
    from core import kbmd
    out = text
    for key, val in expect.items():
        got = got_fm.get(key)
        if (got in ("", "—") and val is None) or got == val:
            continue
        cn = kbmd.META_CN.get(key)
        if not cn:
            continue
        cell = kbmd.cell(val)
        # 知识库引用列对齐 4-case
        pat = r"(\|\s*%s\s*\|\s*)([^|\n]+)(\s*\|)" % re.escape(cn)
        out2, k = re.subn(pat, r"\g<1>%s\g<3>" % cell.replace("\\", r"\\"), out, count=1)
        if k:
            out = out2
    return out

# ── data / limits / fixtures ─────────────────────────────────────────────

def _case(ctx: gates.Ctx, cid: str) -> dict[str, Any]:
    c = ctx.cases_by_id.get(cid)
    if not c:
        raise FlowError("用例不在 4-case: %s" % cid)
    return c


def _data_prereq(ctx: gates.Ctx, c: dict[str, Any]) -> None:
    sc = artifacts.read_json_or(paths.runtime_stage(ctx.module, c["stage_id"], "check.json"), {}) or {}
    if ((sc.get("gates") or {}).get("spec_ready") or {}).get("status") != "pass":
        raise FlowError("%s spec_ready 未通过（先跑 check）" % c["stage_id"])
    # based_on 不设跑锁/draft 锁：harness 直接出稿→跑→发现问题再修；允许只读引用任意上游


def _write_lock(ctx: gates.Ctx, c: dict[str, Any]) -> None:
    artifacts.write_json(paths.data_runtime(ctx.module, c["stage_id"], c["case_id"], "data.lock.json"),
                         gates.lock_now(ctx, c))
    try:
        doc = data_mod.parse_data(ctx.module, ctx.base, c, ctx.players)
    except Exception:  # noqa: BLE001 - 解析失败留给 check 报 data_schema
        return
    artifacts.write_yaml(paths.data_runtime(ctx.module, c["stage_id"], c["case_id"], "data.yaml"), doc)


def data_draft(module: str, cid: str, *, force: bool = False) -> list[str]:
    ctx = gates.Ctx(module)
    c = _case(ctx, cid)
    _data_prereq(ctx, c)
    errors = data_mod.draft(module, ctx.base, c, ctx.cases_by_id, ctx.baseline(c["stage_id"]),
                            ctx.players, force=force)
    _write_lock(ctx, c)
    return errors


def data_render(module: str, cid: str) -> list[str]:
    ctx = gates.Ctx(module)
    c = _case(ctx, cid)
    _data_prereq(ctx, c)
    _changed, notes = data_mod.realign_derived(module, c)
    errors = data_mod.render(module, ctx.base, c)
    if not errors:
        _write_lock(ctx, c)
    return list(notes) + list(errors)


def data_realign(module: str, cid: str) -> tuple[bool, list[str]]:
    """按设计面重写跨阶照抄的正文，再渲染状态行。渲染后正文未变则不算修好。"""
    ctx = gates.Ctx(module)
    c = _case(ctx, cid)
    _data_prereq(ctx, c)
    scenario = paths.case_scenario(module, c["stage_id"], cid)
    before = artifacts.sha256_file(scenario) if scenario.is_file() else ""
    _changed, notes = data_mod.realign_derived(module, c)
    errors = data_mod.render(module, ctx.base, c)
    after = artifacts.sha256_file(scenario) if scenario.is_file() else ""
    if not errors:
        _write_lock(ctx, c)
    return bool(before != after and not errors), list(notes) + list(errors)


def _profile(module: str, c: dict[str, Any]) -> str:
    if c.get("source") in ids.KB_SOURCES:
        return case_profile(module, c, None)
    ci = docs.read_case_index(paths.case_index(module, c["stage_id"], c["case_id"]))
    return case_profile(module, c, {"assertion_profile": ci["fm"].get("assertion_profile")})


def limits(module: str, cid: str, results: dict[str, Any]) -> dict[str, Any]:
    ctx = gates.Ctx(module)
    c = _case(ctx, cid)
    if c["source"] in ids.KB_SOURCES:
        return {"schema_version": "xflow-test-limits-check", "case_id": cid, "status": "skipped",
                "problems": [],
                "reason": "知识库来源用例无需 limits 核对（data-schema --check + 锁即放行）"}
    ci = docs.read_case_index(paths.case_index(module, c["stage_id"], cid))
    # kb_ref 继承：用例 index 不写限制时，从 KB Index段取必须/禁止
    if (ci.get("inherits_kb_index") or docs.inherits_kb_index(c)) and not ci.get("must") and not ci.get("forbid"):
        card = data_mod.kb_card(c)
        if card and card.is_file():
            sec = markdown.section_text(artifacts.read_text(card), "限制") or ""
            ci = {**ci, "must": docs._bullets(sec, "必须"), "forbid": docs._bullets(sec, "禁止")}
    doc = data_mod.limits_from_agent(module, ci, results)
    artifacts.write_json(paths.data_runtime(module, c["stage_id"], cid, "limits-check.json"), doc)
    return doc


def diagnose_fixtures(module: str, sid: str) -> dict[str, Any]:
    """预检：data_ready 即可编码到 diagnostics/4-fixtures/；不写 index / 质量，不是证据。"""
    ctx = gates.Ctx(module)
    st = ((artifacts.read_json_or(paths.status_path(module), {}) or {}).get("stages") or {}).get(sid) or {}
    if st.get("data_ready") != "pass":
        raise FlowError("%s data_ready 未过（须 scenario[+settlement] + limits 全过），当前=%s"
                        % (sid, st.get("data_ready") or "pending"))
    out: dict[str, Any] = {}
    for c in ctx.stage_cases(sid):
        cid = c["case_id"]
        profile = _profile(module, c)
        try:
            for n in ctx.players:
                scenario, expect = data_mod.encode(module, ctx.base, {**c, "assertion_profile": profile}, n)
                fdir = paths.diagnostics_dir(module) / "4-fixtures" / cid / ("%dp" % n)
                artifacts.write_json(fdir / "scenario.json", scenario)
                artifacts.write_json(fdir / "expect.json", expect)
                probs = data_mod.fixture_quality(scenario, expect, n, profile)
                out["%s/%dp" % (cid, n)] = {"status": "fail" if probs else "generated", "error": "；".join(probs),
                                            "case_id": cid, "players": n, "assertion_profile": profile,
                                            "type": c["type"]}
        except Exception as exc:  # noqa: BLE001
            out[cid] = {"status": "blocked", "error": str(exc)[:300], "case_id": cid}
    return out


def _write_yaml_if_changed(path: Path, doc: Any) -> None:
    """内容没变就不写。refresh 反复落同一份 case.yaml 会改掉 sha，把已核对的 limits 打成过期。"""
    import yaml
    text = yaml.safe_dump(doc, allow_unicode=True, sort_keys=False, default_flow_style=False)
    if path.is_file() and path.read_text(encoding="utf-8") == text:
        return
    artifacts.write_text(path, text)


def refresh_stage(module: str, sid: str) -> dict[str, Any]:
    """就地重算单阶 spec/data_ready → check.json + status.json（不等整轮 check）。

    用于上游 based_on 已 passed、或 data.lock 刷新后消除 stale fail，供 fixtures/topo_run 继续。
    """
    ctx = gates.Ctx(module)
    if sid not in ctx.by_id:
        raise FlowError("阶段不在 ladder: %s" % sid)
    order = artifacts.read_yaml_or(paths.design_runtime(module, "5-plan", "order.yaml"), None) or {"order": []}
    spec, stage_doc, case_docs = gates.gate_spec(ctx, sid)
    if stage_doc:
        _write_yaml_if_changed(paths.runtime_stage(module, sid, "stage.yaml"), stage_doc)
    for cid, doc in case_docs.items():
        _write_yaml_if_changed(paths.runtime_case(module, sid, cid, "case.yaml"), doc)
    if ids.is_batch(sid):
        artifacts.write_text(paths.stage_index(module, sid), render_batch_index(ctx, order, sid))
    data_problems: dict[str, list[str]] = {}
    for c in ctx.stage_cases(sid):
        c2 = {**c, "assertion_profile": case_profile(module, c, case_docs.get(c["case_id"]))}
        probs = data_mod.check_data(module, ctx.base, c2, ctx.players) if spec["status"] == "pass" else ["spec_ready 未通过"]
        if not probs:
            try:
                doc = data_mod.parse_data(module, ctx.base, c2, ctx.players)
                artifacts.write_yaml(paths.data_runtime(module, sid, c["case_id"], "data.yaml"), doc)
            except Exception as exc:  # noqa: BLE001
                probs = ["codec 解析失败: %s" % str(exc)[:200]]
        data_problems[c["case_id"]] = probs
    stage_check, flags = gates.gate_stage(ctx, sid, case_docs, spec["status"], data_problems)
    _write_check(paths.runtime_stage(module, sid, "check.json"),
                 {"scope": sid, "gates": {"spec_ready": spec, "data_ready": stage_check}})
    data_st = stage_check["status"]
    # fixture_ready：有 index 条目且文件在则 pass，否则 data 过→pending/fail，data 不过→pending
    fx_ready = "pending"
    if data_st == "pass":
        case_ids = [c["case_id"] for c in ctx.stage_cases(sid)]
        index = artifacts.read_yaml_or(paths.fixtures_index(module), None) or {}
        entries = [e for e in index.get("fixtures") or [] if e.get("stage_id") == sid and e.get("case_id") in case_ids]
        missing = sorted({(c, n) for c in case_ids for n in ctx.players}
                         - {(e["case_id"], int(e["players"])) for e in entries})
        fresh = case_ids and not missing and all(
            (paths.fixture_dir(module, cid, n) / "scenario.json").is_file()
            for cid in case_ids for n in ctx.players)
        if fresh and not _stage_fixture_stale(module, ctx, sid):
            fx_ready = "pass"
        else:
            fx_ready = "fail" if case_ids else "pending"
    status = artifacts.read_json_or(paths.status_path(module), {}) or {}
    stages = status.setdefault("stages", {})
    stages[sid] = {
        **(stages.get(sid) or {}),
        "design": gates.design_state(spec["status"]),
        "exec": ctx.stage_exec(sid),
        "spec_ready": spec["status"],
        "data_ready": data_st,
        "fixture_ready": fx_ready if data_st == "pass" else (stages.get(sid) or {}).get("fixture_ready") or "pending",
        "data_ok": bool(flags.get("designed") and data_st == "pass"),
        "check": str(paths.runtime_stage(module, sid, "check.json").relative_to(paths.module_dir(module))),
    }
    if data_st != "pass":
        stages[sid]["fixture_ready"] = "pending"
    artifacts.write_json(paths.status_path(module), status)
    return {"stage_id": sid, "spec_ready": spec["status"], "data_ready": data_st,
            "fixture_ready": stages[sid]["fixture_ready"], "designed": bool(flags.get("designed"))}


def fixtures(module: str, sid: str) -> dict[str, Any]:
    ctx = gates.Ctx(module)
    sc = artifacts.read_json_or(paths.runtime_stage(module, sid, "check.json"), {}) or {}
    if ((sc.get("gates") or {}).get("data_ready") or {}).get("status") != "pass":
        # 上游刚绿 / lock 刚刷新时 check 常 stale：就地 refresh 再判
        refreshed = refresh_stage(module, sid)
        if refreshed.get("data_ready") != "pass":
            raise FlowError("%s data_ready 未通过（先跑 check）" % sid)
        sc = artifacts.read_json_or(paths.runtime_stage(module, sid, "check.json"), {}) or {}
    if ((sc.get("gates") or {}).get("data_ready") or {}).get("status") != "pass":
        raise FlowError("%s data_ready 未通过（先跑 check）" % sid)
    if not paths.sources(module, "module.yaml").is_file():
        raise FlowError("1-sources 缺失，先跑 sources")
    idx_path = paths.fixtures_index(module)
    index = artifacts.read_yaml_or(idx_path, None) or {"schema_version": "xflow-test-fixtures", "fixtures": []}
    known = {c["case_id"] for c in ctx.cases}
    entries = [e for e in index.get("fixtures") or []
               if e.get("stage_id") != sid and e.get("case_id") in known]
    before = {(e.get("case_id"), int(e.get("players") or 0)): e.get("sha256")
              for e in index.get("fixtures") or [] if e.get("stage_id") == sid}
    rep_path = paths.fixtures_runtime(module, "compile-report.json")
    q_path = paths.fixtures_runtime(module, "quality.json")
    report = artifacts.read_json_or(rep_path, {}) or {}
    quality = artifacts.read_json_or(q_path, {}) or {}
    report.setdefault("cases", {})
    quality.setdefault("cases", {})
    for c in ctx.stage_cases(sid):
        inputs_sha = data_mod.fixture_inputs_sha(module, c["type"], c)
        cid = c["case_id"]
        data_yaml = paths.data_runtime(module, sid, cid, "data.yaml")
        data_sha = artifacts.sha256_file(data_yaml) if data_yaml.is_file() else ""
        profile = _profile(module, c)
        try:
            for n in ctx.players:
                scenario, expect = data_mod.encode(module, ctx.base, {**c, "assertion_profile": profile}, n)
                fdir = paths.fixture_dir(module, cid, n)
                artifacts.write_json(fdir / "scenario.json", scenario)
                artifacts.write_json(fdir / "expect.json", expect)
                probs = data_mod.fixture_quality(scenario, expect, n, profile)
                quality["cases"]["%s/%dp" % (cid, n)] = {"status": "fail" if probs else "pass", "problems": probs}
                entries.append({"case_id": cid, "players": n, "stage_id": sid, "type": c["type"],
                                "assertion_profile": profile, "kb_ref": c["kb_ref"], "data_sha256": data_sha,
                                "inputs_sha256": inputs_sha,
                                "sha256": artifacts.sha256_text(artifacts.dumps_readable(
                                    {"scenario": scenario, "expect": expect}))})
            report["cases"][cid] = {"status": "generated", "data_sha256": data_sha, "error": ""}
        except Exception as exc:  # noqa: BLE001
            report["cases"][cid] = {"status": "blocked", "data_sha256": data_sha, "error": str(exc)[:300]}
    index["fixtures"] = sorted(entries, key=lambda e: (str(e["case_id"]), int(e["players"])))
    artifacts.write_yaml(idx_path, index)
    artifacts.write_json(rep_path, report)
    artifacts.write_json(q_path, quality)
    stage_ids = [c["case_id"] for c in ctx.stage_cases(sid)]
    changed = sorted({str(e["case_id"]) for e in entries if e.get("stage_id") == sid
                      and (e["case_id"], int(e["players"])) in before
                      and before[(e["case_id"], int(e["players"]))] != e["sha256"]})
    reset = state_mod.invalidate_cases(module, sid, changed, stage_ids, ctx.players,
                                       "fixture 已变（%s 重编码）" % artifacts.now_iso())
    # fixtures --no-check 后 status 仍可能停在 fixture_ready=fail；本阶全 generated 则就地刷新，免整轮 check
    status = artifacts.read_json_or(paths.status_path(module), {}) or {}
    stages = status.setdefault("stages", {})
    row = stages.setdefault(sid, {})
    if stage_ids and all(
            (report.get("cases") or {}).get(cid, {}).get("status") == "generated" for cid in stage_ids):
        row["data_ready"] = "pass"
        row["fixture_ready"] = "pass"
        if row.get("exec") == "failed" and changed:
            row["exec"] = "not_run"
        vg = status.setdefault("verify_gates", {})
        specified = [s for s, st in stages.items()
                     if (st or {}).get("design") == "specified"]
        if specified and all((stages.get(s) or {}).get("fixture_ready") == "pass" for s in specified):
            vg["fixture_ready"] = "pass"
        artifacts.write_json(paths.status_path(module), status)
    return {cid: {**report["cases"][cid], **({"exec_reset": True} if cid in reset else {})} for cid in stage_ids}


def _provisional_limits(module: str, sid: str, cid: str, case: dict[str, Any]) -> None:
    """非 KB 用例：按 index/KB 限制条目标记 agent_provisional 全过（topo unlock 用）。"""
    if case.get("source") in ids.KB_SOURCES:
        return
    lim = artifacts.read_json_or(paths.data_runtime(module, sid, cid, "limits-check.json"), None)
    want = {"data.yaml": artifacts.sha256_file(paths.data_runtime(module, sid, cid, "data.yaml"))
            if paths.data_runtime(module, sid, cid, "data.yaml").is_file() else "",
            "case.yaml": artifacts.sha256_file(paths.runtime_case(module, sid, cid, "case.yaml"))
            if paths.runtime_case(module, sid, cid, "case.yaml").is_file() else ""}
    if lim and lim.get("status") == "pass" and lim.get("inputs_sha256") == want:
        return
    ci = docs.read_case_index(paths.case_index(module, sid, cid))
    must = list(ci.get("must") or [])
    forbid = list(ci.get("forbid") or [])
    if (ci.get("inherits_kb_index") or docs.inherits_kb_index(case)) and not must and not forbid:
        card = data_mod.kb_card(case)
        if card and Path(card).is_file():
            sec = markdown.section_text(artifacts.read_text(card), "限制") or ""
            must = docs._bullets(sec, "必须")
            forbid = docs._bullets(sec, "禁止")
    items = ([{"kind": "必须", "item": x, "status": "pass", "evidence": "topo_provisional"} for x in must]
             + [{"kind": "禁止", "item": x, "status": "pass", "evidence": "topo_provisional"} for x in forbid])
    if items:
        limits(module, cid, {"checked_by": "agent_provisional", "items": items})


def _stage_has_scenario(module: str, sid: str, cid: str) -> bool:
    return paths.case_scenario(module, sid, cid).is_file()


def _stage_fixture_stale(module: str, ctx: gates.Ctx, sid: str) -> bool:
    """status 仍写 fixture_ready=pass 时，用编码输入指纹判断是否过期。"""
    index = artifacts.read_yaml_or(paths.fixtures_index(module), None) or {}
    entries = {(e.get("case_id"), int(e.get("players") or 0)): e
               for e in index.get("fixtures") or [] if e.get("stage_id") == sid}
    for c in ctx.stage_cases(sid):
        for n in ctx.players:
            entry = entries.get((c["case_id"], n))
            if not entry:
                return True
            if data_mod.stale_fixture_inputs(module, c, entry.get("inputs_sha256") or {}):
                return True
    return False


def topo_run(module: str, *, max_iters: int = 80, dry_run: bool = False) -> dict[str, Any]:
    """有序推进：refresh/unlock → fixtures → run（按 runnable），消除手工依赖序空档。

    unlock：已有 scenario 且 data_ready 因 upstream/expired stale 时，render+provisional limits+refresh。
    """
    from core.pipeline import run as run_mod
    from core.pipeline import harness as harness_mod

    ran: list[str] = []
    unlocked: list[str] = []
    fixture_done: list[str] = []
    drafted: list[str] = []
    errors: list[dict[str, str]] = []
    dry_planned: set[str] = set()
    fixture_attempted: set[str] = set()
    run_attempted: set[str] = set()
    iters = 0
    for iters in range(1, max_iters + 1):
        ctx = gates.Ctx(module)
        order = artifacts.read_yaml_or(paths.design_runtime(module, "5-plan", "order.yaml"), None) or {"order": []}
        status = artifacts.read_json_or(paths.status_path(module), {}) or {}
        if not status.get("stages"):
            # 无 status 时用轻量：先不整轮 check，逐阶 refresh 有 scenario 的阶
            status = {"stages": {}}
        waived = waived_stages(order)
        progressed = False
        stage_ids = [r["stage_id"] for r in order.get("order") or [] if r["stage_id"] not in waived]

        for sid in stage_ids:
            st = (status.get("stages") or {}).get(sid) or {}
            if (ctx.stage_exec(sid) == "passed"
                    and st.get("data_ready") == "pass"
                    and st.get("fixture_ready") == "pass"
                    and not _stage_fixture_stale(module, ctx, sid)):
                continue
            cases = ctx.stage_cases(sid)
            if not cases:
                continue
            has_sc = any(_stage_has_scenario(module, sid, c["case_id"]) for c in cases)
            stale_fx = _stage_fixture_stale(module, ctx, sid)
            if (st.get("data_ready") == "pass" and st.get("fixture_ready") == "pass"
                    and not stale_fx):
                continue
            missing = [c for c in cases if not _stage_has_scenario(module, sid, c["case_id"])]
            if missing and st.get("data_ready") != "pass":
                for c in missing:
                    cid = c["case_id"]
                    if dry_run:
                        key = "draft:%s" % cid
                        if key not in dry_planned:
                            drafted.append(cid)
                            dry_planned.add(key)
                            progressed = True
                        continue
                    try:
                        data_draft(module, cid)
                        drafted.append(cid)
                        progressed = True
                    except Exception as exc:  # noqa: BLE001
                        err = {"stage_id": sid, "case_id": cid, "op": "draft", "error": str(exc)[:200]}
                        if err not in errors:
                            errors.append(err)
                has_sc = any(_stage_has_scenario(module, sid, c["case_id"]) for c in cases)
                if not has_sc:
                    continue
            # refresh 或 unlock
            if st.get("data_ready") != "pass":
                for c in cases:
                    cid = c["case_id"]
                    if not _stage_has_scenario(module, sid, cid):
                        continue
                    try:
                        data_render(module, cid)
                    except Exception as exc:  # noqa: BLE001
                        errors.append({"stage_id": sid, "case_id": cid, "op": "render", "error": str(exc)[:200]})
                        continue
                    try:
                        _provisional_limits(module, sid, cid, c)
                    except Exception as exc:  # noqa: BLE001
                        errors.append({"stage_id": sid, "case_id": cid, "op": "limits", "error": str(exc)[:200]})
                info = refresh_stage(module, sid)
                status = artifacts.read_json_or(paths.status_path(module), {}) or {}
                if info.get("data_ready") == "pass":
                    unlocked.append(sid)
                    progressed = True
                    st = (status.get("stages") or {}).get(sid) or {}
                else:
                    continue
            if st.get("data_ready") == "pass" and (
                    st.get("fixture_ready") != "pass" or stale_fx):
                if dry_run:
                    if sid not in dry_planned:
                        fixture_done.append(sid)
                        dry_planned.add(sid)
                        progressed = True
                    continue
                if sid in fixture_attempted:
                    continue
                fixture_attempted.add(sid)
                try:
                    fixtures(module, sid)
                    status = artifacts.read_json_or(paths.status_path(module), {}) or {}
                    st = (status.get("stages") or {}).get(sid) or {}
                    if st.get("fixture_ready") == "pass":
                        fixture_done.append(sid)
                        progressed = True
                    else:
                        errors.append({"stage_id": sid, "op": "fixtures",
                                       "error": "fixture_ready=%s" % (st.get("fixture_ready") or "pending")})
                except Exception as exc:  # noqa: BLE001
                    errors.append({"stage_id": sid, "op": "fixtures", "error": str(exc)[:200]})

        status = artifacts.read_json_or(paths.status_path(module), {}) or {}
        ctx = gates.Ctx(module)
        run_list, _blocked = runnable(ctx, order, status)
        # 有 lanes 时按 wave_pool 序（repair 先于 execute）；无池则回落 runnable
        lanes = list(order.get("lanes") or [])
        if not lanes:
            lanes = list((artifacts.read_yaml_or(
                paths.design_runtime(module, "5-plan", "lanes.yaml"), None) or {}).get("lanes") or [])
        if lanes:
            waived_set = set(waived_stages(order))
            need_fx_t = [s for s in stage_ids
                         if ((status.get("stages") or {}).get(s) or {}).get("data_ready") == "pass"
                         and ((status.get("stages") or {}).get(s) or {}).get("fixture_ready") != "pass"
                         and not pending_requires(ctx, order, s)]
            pool = wave_mod.build_pool(
                lanes=lanes, by_id=ctx.by_id,
                stages_status=status.get("stages") or {},
                state_stages=(state_mod.load(module).get("stages") or {}),
                waived=waived_set, runnable=run_list, need_fx=need_fx_t,
                need_data=[], need_draft=[], need_limits=[],
                terminal=_wave_stuck_stages(module),
            )
            want = wave_mod.run_targets(pool)
            if want:
                allowed = set(run_list)
                run_list = [s for s in want if s in allowed]
        for sid in run_list:
            if dry_run:
                if sid not in dry_planned:
                    ran.append(sid)
                    dry_planned.add(sid)
                    progressed = True
                continue
            if sid in run_attempted:
                continue
            run_attempted.add(sid)
            try:
                run_mod.run(module, sid)
                ran.append(sid)
                # sync status.exec from state
                status = artifacts.read_json_or(paths.status_path(module), {}) or {}
                stages = status.setdefault("stages", {})
                exec_now = gates.Ctx(module).stage_exec(sid)
                stages.setdefault(sid, {})["exec"] = exec_now
                artifacts.write_json(paths.status_path(module), status)
                if exec_now == "passed":
                    progressed = True
                else:
                    errors.append({"stage_id": sid, "op": "run", "error": "exec=%s" % exec_now})
            except Exception as exc:  # noqa: BLE001
                errors.append({"stage_id": sid, "op": "run", "error": str(exc)[:200]})
                # 单阶失败不挡同轮其他已 runnable 的阶
                continue

        if not progressed:
            break

    cov = harness_mod.coverage_stats(module)
    last_pool = []
    try:
        order_final = artifacts.read_yaml_or(paths.design_runtime(module, "5-plan", "order.yaml"), None) or {}
        lanes_final = list(order_final.get("lanes") or [])
        st_final = artifacts.read_json_or(paths.status_path(module), {}) or {}
        if lanes_final:
            last_pool = list(wave_mod.build_pool(
                lanes=lanes_final, by_id=gates.Ctx(module).by_id,
                stages_status=st_final.get("stages") or {},
                state_stages=(state_mod.load(module).get("stages") or {}),
                waived=set(waived_stages(order_final)), runnable=[], need_fx=[],
                need_data=[], need_draft=[], need_limits=[],
                terminal=_wave_stuck_stages(module),
            ).get("wave_pool") or [])
    except Exception:  # noqa: BLE001
        last_pool = []
    return {
        "module": module,
        "iters": iters,
        "ran": ran,
        "unlocked": unlocked,
        "drafted": drafted,
        "fixtures": fixture_done,
        "errors": errors,
        "coverage": cov,
        "wave_pool": last_pool,
    }


RESULT_KEYS = ("case_id", "players", "result", "so", "formal_so", "live_run")


def _evidence_files(evidence: Any) -> list[Path]:
    values = (list(evidence.values()) if isinstance(evidence, dict)
              else list(evidence) if isinstance(evidence, list) else [evidence])
    out: list[Path] = []
    for v in values:
        if not isinstance(v, str) or not v.strip():
            continue
        p = Path(v) if Path(v).is_absolute() else paths.resolve_data(v)
        out += [p] if p.is_file() else ([f for f in p.rglob("*") if f.is_file()] if p.is_dir() else [])
    return out


def manual_pass_problems(module: str, results: list[dict[str, Any]]) -> list[str]:
    """`record --results` 手录 pass 行：须带存在的 evidence 文件，且 so_sha256 与解析出的正式 SO 一致。

    正式 SO = 逻辑验证可计 `formal_so` 的 SO（默认 debug；显式 `--so` 路径按行内 so 校验）。
    """
    from adapters import assets as assets_adapter
    ctx = gates.Ctx(module)
    target = str(ctx.module_doc.get("target_game") or module)
    out = []
    for item in results:
        if str(item.get("result")) != "pass":
            continue
        cid = "%s/%sp" % (item.get("case_id"), item.get("players"))
        if not _evidence_files(item.get("evidence")):
            out.append("%s pass 行缺存在的 evidence 文件" % cid)
        try:
            # 行内已带 so 路径则按该文件校验；否则按默认 debug 解析。
            so = assets_adapter.resolve_so(module, target, explicit=str(item.get("so") or "") or None)
        except assets_adapter.AssetError as exc:
            out.append("%s SO 解析失败: %s" % (cid, exc))
            continue
        if so.get("status") != "ok" or not so.get("gate_eligible") or so.get("source") == "temp":
            out.append("%s SO 非正式: %s" % (cid, so.get("path") or "未找到"))
        elif str(item.get("so_sha256") or "") != str(so.get("sha256") or ""):
            out.append("%s so_sha256 与正式 SO %s 不一致" % (cid, so.get("path")))
    return out


def case_ids_of(ctx: gates.Ctx, sid: str) -> list[str]:
    return [c["case_id"] for c in ctx.stage_cases(sid)]


def record(module: str, sid: str, results: list[dict[str, Any]]) -> dict[str, Any]:
    """验证面：本阶回放结果 → run-result.json upsert + state.json + summary.json + report.md。"""
    ctx = gates.Ctx(module)
    status = artifacts.read_json_or(paths.status_path(module), {}) or {}
    st = (status.get("stages") or {}).get(sid) or {}
    order = artifacts.read_yaml_or(paths.design_runtime(module, "5-plan", "order.yaml"), None) or {"order": []}
    blocked_only = bool(results) and all(str(r.get("result")) == "blocked" for r in results)
    if sid not in {r["stage_id"] for r in order.get("order") or []}:
        raise FlowError("阶段不在执行序: %s" % sid)
    if not blocked_only:
        if st.get("fixture_ready") != "pass":
            raise FlowError("%s fixture_ready 未过（data=%s），只能记 blocked（附 reason）"
                            % (sid, st.get("data_ready") or "pending"))
        pending = pending_requires(ctx, order, sid)
        if pending:
            raise FlowError("%s 必需依赖未 passed: %s" % (sid, "、".join(pending)))
        why = ref_stall(ctx, order, sid)
        if why:
            raise FlowError("%s 停摆：%s" % (sid, why))
    case_ids = [c["case_id"] for c in ctx.stage_cases(sid)]
    rows = []
    for item in results:
        if blocked_only:
            if not str(item.get("reason") or item.get("summary") or "").strip():
                raise FlowError("blocked 须写 reason: %s" % item)
            item = {"so": "", "formal_so": False, "live_run": False,
                    "summary": item.get("reason") or item.get("summary"), **item}
        missing = [k for k in RESULT_KEYS if k not in item]
        if missing:
            raise FlowError("回放结果缺字段 %s: %s" % (missing, item))
        if item["case_id"] not in case_ids:
            raise FlowError("非本阶用例: %s" % item["case_id"])
        if str(item["result"]) not in ("pass", "fail", "blocked"):
            raise FlowError("result 须为 pass/fail/blocked: %s" % item["result"])
        bad = state_mod.failure_problem(item.get("failure_class"), item.get("defect_id"))
        if bad:
            raise FlowError("%s: %s" % (item["case_id"], bad))
        rows.append({**item, "stage_id": sid, "at": item.get("at") or artifacts.now_iso()})
    doc = state_mod.apply_run_result(module, sid, case_ids, rows, ctx.players)
    after = gates.Ctx(module)
    for s, row in (status.get("stages") or {}).items():
        if row.get("design") != "waived":
            row["exec"] = after.stage_exec(s)
    run, _ = runnable(after, order, status)
    doc["pointer"] = {"current": sid, "next": run[0] if run else None}
    state_mod.save(module, doc)
    summary: dict[str, Any] = {"schema_version": "xflow-test-run-summary", "by_type": {}, "by_stage": {}}
    current = {c["case_id"] for c in ctx.all_cases}
    for s, row in (doc.get("stages") or {}).items():
        if not isinstance(row, dict) or s not in ctx.by_id or not any(c in current for c in case_ids_of(ctx, s)):
            continue
        exec_ = state_mod.exec_of(row)
        summary["by_stage"][s] = exec_
        bucket = summary["by_type"].setdefault(ctx.stage(s).get("type"), {})
        bucket[exec_] = bucket.get(exec_, 0) + 1
    artifacts.write_json(paths.run_summary(module), summary)
    report(module)
    return {"stage_id": sid, "exec": state_mod.stage_exec(doc, sid),
            "fix_attempt": int(((doc.get("stages") or {}).get(sid) or {}).get("fix_attempt") or 0)}


def diagnosis(module: str, sid: str, items: list[dict[str, Any]]) -> dict[str, Any]:
    """失败分类 → `6-fixed/diagnosis.json` + state 用例行 + `6-fixed/record.md`。分类由 Agent 判定。"""
    ctx = gates.Ctx(module)
    case_ids = {c["case_id"] for c in ctx.stage_cases(sid)}
    if not items:
        raise FlowError("diagnosis 为空")
    for item in items:
        if str(item.get("case_id") or "") not in case_ids:
            raise FlowError("非本阶用例: %s" % item.get("case_id"))
        if not item.get("class"):
            raise FlowError("%s 缺 class" % item["case_id"])
        bad = state_mod.failure_problem(item["class"], item.get("defect_id"))
        if bad:
            raise FlowError("%s: %s" % (item["case_id"], bad))
    doc = state_mod.apply_diagnosis(module, sid, items)
    artifacts.write_text(paths.fixed_record(module), state_mod.render_fixed_record(module))
    return doc


PROMOTE_KINDS = ("confirm", "fix", "add")
LADDER_MAP_MD = "ladder-map.md"
MAP_SECTION = "挂阶"
MAP_COLS = ("用例ID", "阶ID", "基准例", "挂阶状态", "来源")


def _run_evidence(module: str, cid: str) -> list[dict[str, Any]]:
    doc = artifacts.read_json_or(paths.run_result(module), {}) or {}
    return [{k: r.get(k) for k in ("players", "result", "so", "formal_so", "live_run", "at")}
            for r in doc.get("results") or [] if str(r.get("case_id")) == cid]


def _run_problems(evidence: list[dict[str, Any]]) -> list[str]:
    if not evidence:
        return ["无实跑记录"]
    bad = [r for r in evidence if r.get("result") != "pass" or not r.get("formal_so") or not r.get("live_run")]
    return ["实跑证据须全部 pass + formal_so + live_run"] if bad else []


def _kb_feature(typ: str) -> str:
    from core import registry
    raw = str(typ or "").strip()
    code = str(ids.TYPE_FROM_CN.get(raw, raw) or raw)
    feat = registry.type_feature()
    if code in feat:
        return feat[code]
    if raw in feat:
        return feat[raw]
    # FEATURE_TYPE 反查：传入 fan/operation 时直接返回
    if raw in ids.FEATURE_TYPE or code in ids.FEATURE_TYPE:
        return raw if raw in ("fan", "operation") else code
    raise KeyError("未知类型/feature: %s" % typ)


KIND_BY_OK = frozenset({"agent", "harness"})


def suggest_add_kb_id(case_id: str) -> str:
    """add 用 kb_id：去掉非法 `-Mnn` 后缀（历史）。"""
    cid = str(case_id or "").strip()
    m = ids.ADAPT_SUFFIX_RE.match(cid)
    return m.group(1) if m else cid


def suggest_add_index_row(target_base: str, typ: str, kb_id: str,
                          case: dict[str, Any], scenario) -> str:
    """按目标库 index.md 表头拼一行；无表头则最小 `| kb_id |`。"""
    feature = _kb_feature(typ)
    index = paths.base_dir(str(target_base)) / feature / "index.md"
    header = None
    if index.is_file():
        for ln in artifacts.read_text(index).splitlines():
            if ln.startswith("|") and "---" not in ln:
                cells = [c.strip() for c in ln.strip().strip("|").split("|")]
                if cells and cells[0] in ("用例ID", "CASE_ID", "编号"):
                    header = cells
                    break
    if not header:
        return "| %s |" % kb_id
    cells = ["—"] * len(header)
    cells[0] = kb_id
    # 尽量从 scenario Index / 用例行填常见列
    body = artifacts.read_text(scenario) if scenario is not None and getattr(scenario, "is_file", lambda: False)() else ""
    fmap = {
        "模式": "无财神",
        "语义键": "",
        "番型名": str(case.get("name") or case.get("用例名称") or "—"),
        "胡法": "自摸",
        "边界": "正向",
        "用例维度": str(case.get("dimension") or "—"),
        "条件": str(case.get("condition") or "—"),
    }
    for ln in body.splitlines():
        if not ln.startswith("|"):
            continue
        parts = [p.strip() for p in ln.strip().strip("|").split("|")]
        if len(parts) >= 2 and parts[0] in ("语义键", "番型名", "模式", "胡法", "边界", "用例维度"):
            fmap[parts[0]] = parts[1] or fmap.get(parts[0], "—")
    for i, col in enumerate(header):
        if i == 0:
            continue
        if col in fmap and fmap[col]:
            cells[i] = fmap[col]
    return "| " + " | ".join(cells) + " |"


def promote_plan(module: str, kinds: dict[str, str] | None = None,
                 targets: dict[str, str] | None = None,
                 *, kind_by: str = "agent") -> dict[str, Any]:
    """验证面：passed 用例 → `7-kb-evolve/promote.json`。

    无默认种类：须 `promote --kind CASE=confirm|fix|add`。
    CLI 没有 `--kind` 时直接退出，不写计划。未定种在计划里仍是 `pending`，`--apply` 不处理。
    `add` 填 `kb_id` / `index_row`；`--target-base` 改写入库；重跑保留已填字段。
    """
    if kind_by not in KIND_BY_OK:
        raise FlowError("定种来源无法识别，收到 %s。请用 promote --kind CASE=confirm|fix|add" % kind_by)
    ctx = gates.Ctx(module)
    kinds = dict(kinds or {})
    targets = dict(targets or {})
    unknown = sorted(k for k in kinds if k not in ctx.cases_by_id)
    if unknown:
        raise FlowError("--kind 用例不在 4-case 用例表: %s" % unknown)
    unknown_t = sorted(k for k in targets if k not in ctx.cases_by_id)
    if unknown_t:
        raise FlowError("--target-base 用例不在 4-case 用例表: %s" % unknown_t)
    path = paths.promote_path(module)
    prev = {r.get("case_id"): r for r in (artifacts.read_json_or(path, {}) or {}).get("items") or []}
    items = []
    for c in ctx.cases:
        sid = c["stage_id"]
        kb_src = c["source"] in ids.KB_SOURCES
        if state_mod.case_exec(ctx.state, c["case_id"]) != "passed":
            continue
        old = prev.get(c["case_id"]) or {}
        scenario = paths.case_scenario(module, sid, c["case_id"])
        sha = artifacts.sha256_file(scenario) if scenario.is_file() else ""
        old_sha = old.get("scenario_sha256") or old.get("data_md_sha256")
        keep = old_sha == sha
        kind, filled_by = "pending", "pending"
        if c["case_id"] in kinds:
            kind, filled_by = kinds.pop(c["case_id"]), kind_by
        elif old.get("kind_by") in KIND_BY_OK and old.get("kind") in PROMOTE_KINDS:
            kind, filled_by = str(old["kind"]), str(old["kind_by"])
        kb_base = ""
        if c.get("kb_ref") and (kb_src or kind == "confirm"):
            kb_base = str((ctx.kb_row(c["kb_ref"]) or {}).get("base") or "")
        if kind in ("confirm", "fix"):
            target_base = kb_base
        elif c["case_id"] in targets:
            target_base = targets.pop(c["case_id"])
        elif old.get("target_base") and filled_by in KIND_BY_OK and kind == "add":
            target_base = str(old["target_base"])
        else:
            target_base = str(module)
        item = {"case_id": c["case_id"], "stage_id": sid, "type": c["type"], "source": c["source"],
                "kind": kind, "kind_by": filled_by, "kb_ref": c["kb_ref"], "kb_match": c["kb_match"],
                "kb_base": kb_base, "target_base": target_base,
                "kb_id": old.get("kb_id") or "",
                "index_row": old.get("index_row") or "pending",
                "ladder_map": ({"stage_id": sid, "standard_example": bool(c["anchor"])}
                               if (not kb_src) and kind in ("add", "pending")
                               else None),
                "scenario_md": str(scenario.relative_to(paths.module_dir(module))),
                "scenario_sha256": sha,
                "status": "applied" if keep and old.get("status") == "applied" else "verified_by_run",
                "evidence": _run_evidence(module, c["case_id"])}
        if not kb_src and ctx.stage_exec(sid) != "passed":
            item["stage_pending"] = "阶 %s 未全过（%s）" % (sid, ctx.stage_exec(sid))
        if kind in ("confirm", "fix"):
            item.update({"kb_id": c["kb_ref"], "index_row": old.get("index_row") if kind == "fix"
                         and old.get("index_row") and old.get("index_row") != "pending" else "—"})
        elif kind == "add" and filled_by in KIND_BY_OK:
            # C2：定种 add 时自动填 kb_id（去 -Mnn）与 index 表行草稿，避免 --apply 整批 skip
            if not str(item.get("kb_id") or "").strip():
                item["kb_id"] = suggest_add_kb_id(c["case_id"])
            if str(item.get("index_row") or "") in ("", "pending"):
                item["index_row"] = suggest_add_index_row(
                    target_base, c["type"], str(item["kb_id"]), c, scenario)
        if filled_by in KIND_BY_OK and kind in ("confirm", "fix", "add"):
            bad = _kind_problems(ctx, item)
            why = gates.confirm_block(ctx, c) if kind == "confirm" else ""
            if why:
                bad = list(bad) + [why]
            if bad:
                raise FlowError("--kind %s=%s 拒收：%s" % (c["case_id"], kind, "；".join(bad)))
        items.append(item)
    if kinds:
        raise FlowError("--kind 用例未 passed（不进 promote）: %s" % sorted(kinds))
    if targets:
        raise FlowError("--target-base 用例未 passed（不进 promote）: %s" % sorted(targets))
    doc = {"schema_version": "xflow-test-promote", "module": str(module), "items": items}
    artifacts.write_json(path, doc)
    return doc


def _scenario_matches_card(ctx: gates.Ctx, case: dict[str, Any]) -> bool:
    """场景换成所引卡编号后，正文与卡一致。"""
    card = data_mod.kb_card(case)
    if card is None:
        return False
    cid = str(case.get("case_id") or "")
    ref = str(case.get("kb_ref") or "")
    scenario = paths.case_scenario(ctx.module, str(case.get("stage_id") or ""), cid)
    if not scenario.is_file():
        return False
    body = data_mod.replace_case_id(artifacts.read_text(scenario), cid, ref).strip()
    return body == artifacts.read_text(card).strip()


def _kind_problems(ctx: gates.Ctx, item: dict[str, Any]) -> list[str]:
    c = ctx.cases_by_id.get(str(item["case_id"])) or {}
    kind = item.get("kind")
    if item.get("kind_by") not in KIND_BY_OK:
        return ["种类未填写（promote --kind CASE=%s）" % "|".join(PROMOTE_KINDS)]
    if kind not in PROMOTE_KINDS:
        return ["kind 须为 %s" % "/".join(PROMOTE_KINDS)]
    if not c:
        return ["用例不在 4-case 用例表"]
    kb_src = c.get("source") in ids.KB_SOURCES
    if kind == "confirm":
        exact = c.get("kb_match") == "exact" and c.get("kb_ref") == item.get("kb_id")
        if kb_src and exact:
            return []
        if exact and _scenario_matches_card(ctx, c):
            return []
        return ["confirm 只限知识库来源 exact，或与所引卡正文一致的 exact"]
    if kind == "fix":
        row = ctx.kb_row(str(c.get("kb_ref") or "")) or {}
        if not (kb_src and c.get("kb_match") == "exact" and item.get("kb_id") == c.get("kb_ref")):
            return ["fix 只限知识库来源 exact 用例且 kb_id = kb_ref"]
        if str(row.get("base") or "") != ctx.base:
            return ["fix 只限模块基座 %s 的卡（卡属 %s，改用 add）" % (ctx.base, row.get("base") or "—")]
        return []
    probs = []
    kb_id = str(item.get("kb_id") or "").strip()
    bad = ids.kb_id_problem(kb_id, str(item.get("type") or (c or {}).get("type") or ""))
    if bad:
        probs.append(bad)
    row = str(item.get("index_row") or "")
    if not row.startswith("|") or row == "pending":
        probs.append("index_row 须为 index.md 表格行")
    if kb_src and c.get("kb_match") == "exact":
        probs.append("exact 用例只能 confirm")
    return probs


def _lm_path(fdir) -> Any:
    return fdir / LADDER_MAP_MD


def _case_use(body: str) -> str:
    for ln in str(body or "").splitlines():
        if not ln.startswith("| 用例维度 |"):
            continue
        parts = [p.strip() for p in ln.strip().strip("|").split("|")]
        return parts[1] if len(parts) > 1 else ""
    return ""


def same_function_owner(feature: str, text: str, kb_id: str = "") -> str:
    """全库已有同名同功能的卡时返回 `基座/编号`。没有功能项则不过滤。

    操作卡认用例维度的功能项。番型卡没有这列时，认番型名和验什么首行。
    """
    from adapters.kb import card_name_function
    from core import kb_catalog
    name, fn = card_name_function(text)
    if not fn:
        return ""
    for row in kb_catalog.case_rows():
        if row.get("feature") != feature or str(row.get("case_id") or "") == kb_id:
            continue
        rel = str(row.get("kb_path") or "")
        path = paths.KB_ROOT / rel if rel else None
        if path is not None and path.is_file():
            other_name, other_fn = card_name_function(path.read_text(encoding="utf-8"))
        else:
            other_name, other_fn = card_name_function(str(row.get("use") or ""))
        if other_fn and (other_name, other_fn) == (name, fn):
            return "%s/%s" % (row.get("base"), row.get("case_id"))
    return ""


def promote_purpose(module: str, stage_id: str) -> str:
    """本阶缺口用途。回写时把它写成用例维度，下一局按这句话选卡。"""
    return data_mod.stage_purpose(module, stage_id)


def stamp_case_use(body: str, purpose: str) -> str:
    """把明确用途写入卡的用例维度。已有该行则替换，没有则跟在配置行后。"""
    purpose = str(purpose or "").strip().replace("|", "／")
    if not purpose:
        return body
    row = "| 用例维度 | %s |" % purpose
    found = re.compile(r"^\| 用例维度 \|[^\n]*", re.M)
    if found.search(body):
        return found.sub(row, body, count=1)
    cfg = re.search(r"^\| 配置 \|[^\n]*\n", body, re.M)
    if not cfg:
        return body.rstrip() + "\n\n" + row + "\n"
    return body[:cfg.end()] + row + "\n" + body[cfg.end():]


def index_row_with_use(index_path, index_row: str, kb_id: str, purpose: str) -> str:
    """登记表有用例维度列时，把用途写入该列。没有该列则保持原行。"""
    purpose = str(purpose or "").strip().replace("|", "／")
    row = str(index_row or "").strip()
    if not purpose or not row.startswith("|") or not index_path.is_file():
        return row
    header = None
    for ln in artifacts.read_text(index_path).splitlines():
        if ln.startswith("|") and "---" not in ln:
            header = [c.strip() for c in ln.strip().strip("|").split("|")]
            break
    if not header or "用例维度" not in header:
        return row
    cells = [c.strip() for c in row.strip().strip("|").split("|")]
    while len(cells) < len(header):
        cells.append("—")
    cells[0] = kb_id or cells[0]
    cells[header.index("用例维度")] = purpose
    return "| " + " | ".join(cells[:len(header)]) + " |"


def _index_upsert(index_path, kb_id: str, index_row: str) -> None:
    """按 kb_id 替换 index.md 表行；无匹配行则追加。"""
    text = artifacts.read_text(index_path) if index_path.is_file() else ""
    row = index_row.strip()
    if not row.startswith("|"):
        return
    lines = text.splitlines()
    out, hit = [], False
    for ln in lines:
        cells = [c.strip() for c in ln.strip().strip("|").split("|")] if ln.startswith("|") else []
        if cells and cells[0] == kb_id and "---" not in cells[0]:
            out.append(row)
            hit = True
        else:
            out.append(ln)
    if not hit:
        if out and out[-1].strip():
            out.append(row)
        else:
            out.append(row)
    artifacts.write_text(index_path, "\n".join(out) + "\n")


def _target_base_problems(base: str, typ: str) -> list[str]:
    """目标库须存在 test-config 与对应 feature 目录。"""
    if not base:
        return ["缺 target_base"]
    root = paths.base_dir(base)
    if not (root / "test-config.yaml").is_file():
        return ["目标库不存在或无 test-config.yaml: %s" % base]
    feat = _kb_feature(typ)
    if not (root / feat).is_dir():
        return ["目标库无 feature 目录 %s/%s" % (base, feat)]
    return []


def _md_append(text: str, section: str, cols: tuple[str, ...], rows: list[list[Any]]) -> str:
    """在 `## <section>` 表尾追加行（按该表表头填列，缺列写 —）；无该节则文末新建。"""
    lines = text.rstrip("\n").split("\n") if text.strip() else []
    head = "## %s" % section
    if head not in lines:
        lines += ["", head] + kbmd.render_table(list(cols), rows)
        return "\n".join(lines) + "\n"
    i = lines.index(head) + 1
    while i < len(lines) and not lines[i].startswith("|"):
        i += 1
    header = [h.strip() for h in lines[i].strip().strip("|").split("|")] if i < len(lines) else list(cols)
    j = i
    while j < len(lines) and lines[j].startswith("|"):
        j += 1
    by = [dict(zip(cols, r)) for r in rows]
    new = ["| %s |" % " | ".join(kbmd.cell(r.get(h)) for h in header) for r in by]
    lines[j:j] = new
    return "\n".join(lines) + "\n"


def _lm_record(fdir, base: str, *, stage_row: dict[str, Any]) -> str:
    """ladder-map 只追加 `## 挂阶`。来源不写模块用例号；实跑记录留在模块 `record.md`。"""
    path = _lm_path(fdir)
    text = artifacts.read_text(path) if path.is_file() else "# %s %s 挂阶\n" % (base, fdir.name)
    text = _md_append(text, MAP_SECTION, MAP_COLS, [[
        stage_row["case_id"], stage_row["stage_id"], bool(stage_row["standard_example"]), "active",
        stage_row["provenance"]]])
    artifacts.write_text(path, text)
    return str(path.relative_to(paths.KB_ROOT))


def _promote_with_constraints(module: str, stage_id: str, case_id: str, body: str) -> str:
    """派生用例 promote：把 index 的验什么/限制写入卡；改什么改写为相对基于阶。"""
    cpath = paths.case_index(module, stage_id, case_id)
    if not cpath.is_file():
        return body
    ci = docs.read_case_index(cpath)
    verify = data_mod._FAN_ID_RE.sub(
        "（语义名）", str((ci.get("sections") or {}).get("验什么") or "").strip())
    changes_out: list[dict[str, str]] = []
    for row in ci.get("changes") or []:
        item = str(row.get("项") or "").strip() or "差分"
        now = data_mod._FAN_ID_RE.sub("（语义名）", str(row.get("本用例") or "").strip())
        if "正向触发" in item and "本阶目标" in now:
            continue
        base_col = str(row.get("based_on") or row.get("基于阶") or "").strip() or "基于阶可达态"
        if re.search(r"[A-Z]{2,}-[A-Z0-9-]+-\d{2}", base_col):
            base_col = "基于阶可达态"
        changes_out.append({
            "项": item, "基于阶": base_col, "本用例": now,
            "出处": str(row.get("出处") or "Agent").strip() or "Agent",
        })
    return data_mod.merge_constraint_sections(
        body, verify=verify, must=list(ci.get("must") or []),
        forbid=list(ci.get("forbid") or []),
        changes=changes_out or None)


def promote_apply(module: str) -> dict[str, Any]:
    """回写项 → 知识库；共同前置：passed + 实跑证据全 pass / 正式 SO / live_run + scenario.md 未变。

    `confirm`：不改卡，不写 ladder-map。
    `fix`：原卡备份 → scenario.md（换回知识库ID）覆盖（仅模块基座的卡）；写入前合并验什么/限制。
    `add`：新卡 + index.md 行；派生用例另挂阶；目标卡已存在即跳过。写入后重锁 1-sources。
    """
    path = paths.promote_path(module)
    doc = artifacts.read_json_or(path, None)
    if not doc:
        raise FlowError("promote.json 缺失（先跑 promote）")
    st = state_mod.load(module)
    ctx = gates.Ctx(module)
    applied, skipped = [], {}
    for item in doc.get("items") or []:
        cid = str(item["case_id"])
        if item.get("status") == "applied":
            continue
        if item.get("kind") == "pending":
            continue
        probs = _kind_problems(ctx, item)
        item["evidence"] = _run_evidence(module, cid)
        probs += _run_problems(item["evidence"])
        if state_mod.case_exec(st, cid) != "passed":
            probs.append("用例未 passed")
        sid = str(item.get("stage_id") or "")
        if item.get("source") not in ids.KB_SOURCES and sid and ctx.stage_exec(sid) != "passed":
            probs.append("同阶未全过：阶 %s 为 %s（派生用例待整阶 passed 再回写）" % (sid, ctx.stage_exec(sid)))
        scenario_rel = str(item.get("scenario_md") or item.get("data_md") or "")
        scenario_sha = item.get("scenario_sha256") or item.get("data_md_sha256")
        scenario_path = paths.module_dir(module) / scenario_rel if scenario_rel else None
        if (not scenario_path or not scenario_path.is_file()
                or artifacts.sha256_file(scenario_path) != scenario_sha):
            probs.append("scenario.md 已变化（重跑 run 与 promote）")
        kind = item.get("kind")
        if kind in ("confirm", "fix"):
            base = str(item.get("kb_base") or item.get("target_base") or "")
        else:
            base = str(item.get("target_base") or module)
        kb_id = str(item.get("kb_id") or "").strip()
        probs += _target_base_problems(base, str(item.get("type") or ""))
        fdir = paths.base_dir(base) / _kb_feature(item["type"]) if base else None
        card = fdir / "data" / ("%s.md" % kb_id) if fdir and kb_id else None
        if not probs and kind in ("confirm", "fix") and not (card and card.is_file()):
            probs.append("知识库卡不存在: %s/%s" % (base, kb_id))
        if not probs and kind == "add" and card is not None and card.exists():
            probs.append("知识库已有 %s（add 不覆盖；换 kb_id）" % card.name)
        if probs:
            skipped[cid] = "；".join(probs)
            continue
        raw = artifacts.read_text(scenario_path).replace(cid, kb_id)
        body, _settle = data_mod.split_scenario_settlement(raw, kb_id)
        refuse = data_mod._settle_call("promote_refuse_reason", body, default=None)
        if refuse:
            skipped[cid] = refuse
            continue
        # 约束分节：从用例 index 合并验什么/限制；改什么映射为相对基于阶（不写 based_on 用例号）
        if kind in ("fix", "add") and item.get("source") not in ids.KB_SOURCES:
            body = _promote_with_constraints(module, sid, cid, body)
        purpose = promote_purpose(module, sid) if kind in ("fix", "add") else ""
        if purpose:
            body = stamp_case_use(body, purpose)
        if kind in ("fix", "add"):
            # 回写卡必须齐 Index段（与 data-schema / kb --check 同口径）
            for sec in ("语义定义", "验什么", "限制"):
                if not markdown.section_text(body, sec).strip():
                    probs.append("回写卡缺 Index段 ## %s（合 data-schema）" % sec)
            if probs:
                skipped[cid] = "；".join(probs)
                continue
        if kind == "add":
            owner = same_function_owner(_kb_feature(item["type"]), body, kb_id)
            if owner:
                skipped[cid] = "同名同功能已有 %s，不再开卡" % owner
                continue
        now = artifacts.now_iso()
        stage_row = None
        index = fdir / "index.md"
        if kind == "confirm":
            old_sha = new_sha = artifacts.sha256_file(card)
            mode = "confirmed"
        elif kind == "fix":
            old_sha = artifacts.sha256_file(card)
            backup = paths.verify_runtime(module, "7-kb-evolve", "backup",
                                          "%s-%s-%s-%s.md" % (base, fdir.name, kb_id, old_sha[:12]))
            artifacts.write_text(backup, artifacts.read_text(card))
            artifacts.write_text(card, body)
            item["backup"] = str(backup.relative_to(paths.module_dir(module)))
            new_sha = artifacts.sha256_file(card)
            mode = "fixed"
            row = index_row_with_use(index, str(item.get("index_row") or ""), kb_id, purpose)
            if row.startswith("|") and row != "—":
                _index_upsert(index, kb_id, row)
        else:
            (fdir / "data").mkdir(parents=True, exist_ok=True)
            artifacts.write_text(card, body)
            row = index_row_with_use(index, str(item.get("index_row") or ""), kb_id, purpose)
            if row.startswith("|"):
                _index_upsert(index, kb_id, row)
            old_sha, new_sha = "", artifacts.sha256_file(card)
            mode = "added"
            if item.get("ladder_map"):
                stage_row = {"case_id": kb_id, "stage_id": item["ladder_map"]["stage_id"],
                             "standard_example": bool(item["ladder_map"]["standard_example"]),
                             "provenance": ""}
        if stage_row:
            item["ladder_map_path"] = _lm_record(fdir, base, stage_row=stage_row)
        item.update({"mode": mode, "old_sha256": old_sha, "new_sha256": new_sha, "status": "applied",
                     "applied_at": now, "kb_path": str(card.relative_to(paths.KB_ROOT)),
                     "target_base": base})
        applied.append(cid)
    artifacts.write_json(path, doc)
    names = _case_names(module)
    applied_items = [item for item in doc.get("items") or [] if item.get("status") == "applied"]
    artifacts.write_text(paths.kb_evolve_record(module), render_kb_evolve_record(applied_items, names))
    relocked = False
    kb_check: list[str] = []
    kb_warns: list[str] = []
    coverage_tips: list[str] = []
    if applied:
        from core import kb_catalog, sources
        try:
            sources.load(module, write=True)
            relocked = True
        except Exception as exc:  # noqa: BLE001
            skipped["_relock"] = "1-sources 重锁失败（手动跑 sources）: %s" % str(exc)[:200]
        # sources.load → kb_catalog.write 刷新 catalog/families/CONSUME；失败则单独 write
        try:
            if not relocked:
                kb_catalog.write(None)
            kb_check = kb_catalog.check()
            kb_warns = kb_catalog.warnings()
        except Exception as exc:  # noqa: BLE001
            skipped["_kb_check"] = "kb check 失败: %s" % str(exc)[:200]
        if kb_check:
            skipped["_kb_check"] = "；".join(kb_check[:5]) + ("…" if len(kb_check) > 5 else "")
        coverage_tips = sync_coverage_after_promote(module, applied_items)
    return {"applied": applied, "skipped": skipped, "relocked": relocked,
            "kb_check": kb_check, "kb_warns": kb_warns, "coverage_tips": coverage_tips}


def sync_coverage_after_promote(module: str, applied_items: list[dict[str, Any]]) -> list[str]:
    """add/confirm 后：若需求下用例均为 exact 且有 kb_ref，提示覆盖改复用（不自动改表，防偷写）。

    返回人读 tip 列表；真正改覆盖由 Agent 按 tip 改 3-req 后重 scaffold。
    """
    tips: list[str] = []
    try:
        ctx = gates.Ctx(module)
    except Exception:  # noqa: BLE001
        return tips
    touched_reqs = set()
    for item in applied_items:
        if item.get("kind") not in ("add", "confirm", "新增", "确认"):
            continue
        cid = str(item.get("case_id") or "")
        c = ctx.cases_by_id.get(cid)
        if c and c.get("req_id"):
            touched_reqs.add(c["req_id"])
    for rid in sorted(touched_reqs):
        req = next((r for r in ctx.reqs if r["req_id"] == rid), None)
        if not req or req.get("status") != "in":
            continue
        cov = ids.SOURCES.get(req.get("coverage"), req.get("coverage"))
        if cov != "derived":
            continue
        mine = [c for c in ctx.cases if c["req_id"] == rid and c["case_status"] == "in"]
        if not mine:
            continue
        if all(c.get("kb_match") == "exact" and c.get("kb_ref") for c in mine):
            tips.append(
                "%s 已回写且用例均为 exact：将 3-req 覆盖改为「复用」或「基座」，"
                "用例迁 base-cases 后重 scaffold，避免下局再当派生缺口" % rid)
    return tips


def _case_names(module: str) -> dict[str, str]:
    try:
        ctx = gates.Ctx(module)
    except Exception:  # noqa: BLE001
        return {}
    return {c["case_id"]: ids.display_case_name(c.get("name") or "") for c in ctx.all_cases}


def render_kb_evolve_record(items: list[dict[str, Any]], names: dict[str, str] | None = None) -> str:
    """人读回写记录：确认 / 修正 / 新增，带用例名称。"""
    names = names or {}
    kind_cn = {
        "confirm": "确认", "fix": "修正", "add": "新增",
        "确认（verified_in）": "确认", "修正（备份覆盖）": "修正",
        "确认": "确认", "修正": "修正", "新增": "新增",
    }
    lines = ["# 知识库回写", "",
             "| 用例ID | 用例名称 | 知识库卡 | 回写 | 位置 | 时间 |",
             "| --- | --- | --- | --- | --- | --- |"]
    for item in items:
        cid = str(item.get("case_id") or "")
        kind = kind_cn.get(str(item.get("kind") or ""), str(item.get("kind") or "—"))
        where = str(item.get("kb_path") or item.get("位置") or "").strip() or "—"
        lines.append("| %s | %s | %s | %s | %s | %s |" % (
            cid, names.get(cid) or "—", item.get("kb_id") or "—", kind, where,
            artifacts.format_clock(item.get("applied_at") or item.get("时间"))))
    return "\n".join(lines) + "\n"


def report(module: str) -> str:
    """验证面渲染：运行报告、失败分类、验证计划。"""
    ctx = gates.Ctx(module)
    names = {c["case_id"]: ids.display_case_name(c.get("name") or "") for c in ctx.all_cases}
    players = ctx.players[0] if len(ctx.players) == 1 else "—"
    roster = [{"case_id": c["case_id"], "stage_id": c["stage_id"], "players": players}
              for c in ctx.cases]
    text = state_mod.render_report(module, {sid: s["type"] for sid, s in ctx.by_id.items()},
                                   {c["case_id"] for c in ctx.cases}, names, roster)
    artifacts.write_text(paths.run_report(module), text)
    artifacts.write_text(paths.fixed_record(module), state_mod.render_fixed_record(module, names))
    order = artifacts.read_yaml_or(paths.design_runtime(module, "5-plan", "order.yaml"), None) or {"order": []}
    status = artifacts.read_json_or(paths.status_path(module), {}) or {"gates": {}, "stages": {}}
    for sid, row in (status.get("stages") or {}).items():
        if row.get("design") != "waived":
            row["exec"] = ctx.stage_exec(sid)
    artifacts.write_text(paths.verify_dir(module) / "PLAN.md", render_plan(ctx, order, status))
    return text
