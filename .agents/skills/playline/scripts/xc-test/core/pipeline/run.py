# -*- coding: utf-8 -*-
"""验证面 `run`：本阶 `4-fixtures/{case_id}/{N}p/` → 执行引擎回放 → compare → `record`。

前置：`fixture_ready`、必需依赖满足、未引用不可用用例。
SO 只认 replay-table/2-so/ 下的 debug Logic `.so`（或 `--so`；读兼容旧 1-so）；缺则先 env → so-prep。
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from adapters import assets as assets_adapter
from core import artifacts, contracts, paths, registry
from core.pipeline import flow, gates, ids
from execution import compare as compare_mod
from execution.autogp import AutogpBackend
from execution.backend import ExecutionResult



def _so(module: str, ctx: gates.Ctx, explicit: str | None, allow_temp: bool,
        require_debug: bool = True) -> dict[str, Any]:
    target = str(ctx.module_doc.get("target_game") or ctx.module)
    try:
        doc = assets_adapter.resolve_so(module, target, explicit=explicit, allow_temp=allow_temp,
                                        require_debug=require_debug)
    except assets_adapter.AssetError as exc:
        raise flow.FlowError("SO 解析失败: %s" % exc) from exc
    if doc.get("status") != "ok":
        hint = doc.get("compile_hint") or assets_adapter.debug_compile_hint(target)
        raise flow.FlowError(
            "debug SO 未找到（须 2-so 下 debug Logic 或 --so 文件）；先跑 env → 2-test-so-prep: %s" % hint)
    if doc.get("source") == "temp" and not allow_temp:
        raise flow.FlowError("temp SO 需显式 --allow-temp-so（仅 smoke，不计 passed）: %s" % doc.get("path"))
    return doc


def _proto(module: str, ctx: gates.Ctx) -> Path:
    proto = paths.sources(module, "format", "scenario.proto")
    if not proto.is_file():
        raise flow.FlowError("scenario.proto 缺失（先跑 sources）: %s" % proto)
    fmt = artifacts.read_yaml_or(paths.sources(module, "format.yaml"), None) or {}
    want = str((fmt.get("sha256") or {}).get("proto") or "")
    if want and artifacts.sha256_file(proto) != want:
        raise flow.FlowError("scenario.proto 哈希与 format.yaml 不一致")
    return proto


def _fixture(module: str, entry: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    fdir = paths.fixture_dir(module, entry["case_id"], entry["players"])
    scenario = artifacts.read_json(fdir / "scenario.json")
    expect = artifacts.read_json(fdir / "expect.json")
    sha = artifacts.sha256_text(artifacts.dumps_readable({"scenario": scenario, "expect": expect}))
    if entry.get("sha256") and sha != entry["sha256"]:
        raise flow.FlowError("%s/%sp fixture 与 index.yaml 哈希不一致（重跑 fixtures）"
                             % (entry["case_id"], entry["players"]))
    problems = contracts.validate_fixture_pair(scenario, expect)
    if problems:
        raise flow.FlowError("%s/%sp fixture 非法: %s" % (entry["case_id"], entry["players"], "; ".join(problems)))
    return scenario, expect


def _log_text(result: ExecutionResult) -> str | None:
    raw_dir = (result.evidence or {}).get("raw_dir")
    log = Path(raw_dir) / "gamelogic.log" if raw_dir else None
    return log.read_text(encoding="utf-8", errors="replace") if log and log.is_file() else None


def _compact(value: Any) -> str:
    """失败摘要单行（报告表格单元格不断行）。"""
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return " ".join(text.split())


def _failure_summary(raw: dict[str, Any], hint: str) -> str:
    parts = ["服务端流程未完成（failure.json）"]
    if raw.get("last_step") is not None:
        parts.append("停在步 %s" % raw["last_step"])
    if raw.get("total_actions"):
        parts.append("已发动作 %s/%s" % (raw.get("actions_issued", "?"), raw["total_actions"]))
    if raw.get("error"):
        parts.append(str(raw["error"]))
    if hint:
        parts.append(hint)
    return "；".join(parts)


def failure_hinter(module: str, feature: str):
    """插件钩子 `failure_hint(日志, 能力)`：回放未收尾时附加的引擎侧线索（如末轮挂起权限）。"""
    assets = artifacts.read_yaml_or(paths.sources(module, "assets.yaml"), None) or {}
    caps = (assets.get("game_def") or {}).get("capabilities")
    return lambda text: str(registry.call_hook(feature, "failure_hint", text, caps, default="") or "")


def judge(profile: str, expect: dict[str, Any], result: ExecutionResult | None,
          hint: Any = None) -> tuple[str, str]:
    """单条回放结果 → (pass|fail|blocked, 摘要)。reject 用例被引擎拒绝即通过。"""
    if result is None:
        return "blocked", "未产出结果"
    if result.status == "rejected":
        if profile != ids.REJECT:
            extra = hint(_log_text(result)) if hint else ""
            return "fail", _failure_summary(result.raw or {}, extra)
        cmp = compare_mod.compare_rejected(profile, expect, result.raw or {}, _log_text(result))
        if cmp["status"] == "pass":
            return "pass", "引擎拒绝（%s）" % "；".join(cmp.get("evidence") or [])[:200]
        detail = _compact(cmp.get("diffs") or cmp.get("reason") or "")
        return "blocked", detail[:300]
    if result.status != "executed":
        return "blocked", result.reason or result.status
    if result.exit_code not in (None, 0):
        # 非 0 退出本应伴随 failure.json（rejected）；仍产出 settlement 说明引擎异常收尾，结果不可信 → 阻断
        return "blocked", "autogp 退出码 %s 却产出 settlement（引擎异常收尾，结果不可信）" % result.exit_code
    if result.messages is None:
        cmp = compare_mod.compare(profile, expect, result.raw)
    else:
        cmp = compare_mod.compare(profile, expect, result.raw, messages=result.messages)
    if cmp["status"] == "pass":
        return "pass", ""
    detail = _compact(cmp.get("diffs") or cmp.get("reason") or "")
    return ("fail" if cmp["status"] == "fail" else "blocked"), detail[:300]


def diagnose(module: str, sid: str, *, so: str | None = None, allow_temp_so: bool = False,
             require_debug: bool = True, image: str | None = None, only: list[str] | None = None,
             backend: Any | None = None) -> dict[str, Any]:
    """预检回放：读 `diagnostics/4-fixtures/`，证据写 `diagnostics/replay/`；不写 run-result / state，不计 passed。"""
    ctx = gates.Ctx(module)
    root = paths.diagnostics_dir(module)
    cases = [c for c in ctx.stage_cases(sid) if not only or c["case_id"] in only]
    if not cases:
        raise flow.FlowError("阶段无用例: %s" % sid)
    so_doc = _so(module, ctx, so, allow_temp_so, require_debug=require_debug)
    so_path = Path(so_doc["path"])
    so_path = so_path if so_path.is_absolute() else paths.resolve_data(so_path)
    proto = _proto(module, ctx)
    engine = backend or AutogpBackend(image=image)
    rows = []
    for c in cases:
        for n in ctx.players:
            fdir = root / "4-fixtures" / c["case_id"] / ("%dp" % n)
            if not (fdir / "scenario.json").is_file():
                raise flow.FlowError("预检 fixture 缺失（先跑 fixtures --diagnose）: %s/%dp" % (c["case_id"], n))
            scenario = artifacts.read_json(fdir / "scenario.json")
            expect = artifacts.read_json(fdir / "expect.json")
            profile = str(expect.get("assertion_profile") or "window")
            feature = registry.type_feature().get(c["type"]) or registry.names()[0]
            encoded = engine.encode([scenario], {"feature": feature, "players": n})
            results = engine.run(encoded, {"run_dir": root / "replay" / c["case_id"] / ("%dp" % n),
                                           "so_path": str(so_path), "proto_path": str(proto),
                                           "feature": feature, "players": n})
            result = next((r for r in results if r.case_id == str(scenario.get("id") or c["case_id"])), None)
            verdict, summary = judge(profile, expect, result, failure_hinter(module, feature))
            rows.append({"case_id": c["case_id"], "players": n, "result": verdict, "summary": summary,
                         "so": so_doc["path"], "formal_so": so_doc.get("source") != "temp",
                         "live_run": result is not None and result.status != "error",
                         "engine_exit_code": result.exit_code if result else None,
                         "counts_as_evidence": False, "at": artifacts.now_iso()})
    artifacts.write_json(root / "run-result.json", {"schema_version": "xflow-test-diagnostics",
                                                     "stage_id": sid, "results": rows})
    return {"stage_id": sid, "rows": rows}


def should_replay(rerun: bool, exec_status: str, prev: dict[str, Any] | None,
                  fixture_sha: str, so_sha: str) -> bool:
    """已通过、场景文件没变、程序没换，且不是指定重跑 → 不再进引擎。"""
    if rerun or exec_status != "passed" or not prev:
        return True
    return (str(prev.get("fixture_sha256") or "") != fixture_sha
            or str(prev.get("so_sha256") or "") != so_sha)


def _regression_index(module: str) -> dict[tuple[str, int], dict[str, Any]]:
    doc = artifacts.read_yaml_or(paths.regression_path(module), None) or {}
    out: dict[tuple[str, int], dict[str, Any]] = {}
    for row in doc.get("cases") or []:
        try:
            out[(str(row.get("case_id")), int(row.get("players") or 0))] = row
        except (TypeError, ValueError):
            continue
    return out


def run(module: str, sid: str, *, so: str | None = None, allow_temp_so: bool = False,
        require_debug: bool = True, image: str | None = None, only: list[str] | None = None,
        rerun: bool = False, backend: Any | None = None) -> dict[str, Any]:
    """rerun=True：修复复跑，证据写 `6-fixed/replay-rerun/`，不覆盖 5-run 证据。"""
    ctx = gates.Ctx(module)
    if sid not in ctx.by_id:
        raise flow.FlowError("阶段不在 1-sources/ladder.yaml: %s" % sid)
    status = artifacts.read_json_or(paths.status_path(module), {}) or {}
    st = (status.get("stages") or {}).get(sid) or {}
    if st.get("fixture_ready") != "pass":
        raise flow.FlowError("%s fixture_ready 未过（data=%s）；先 fixtures / check --module %s"
                             % (sid, st.get("data_ready") or "pending", module))
    order = artifacts.read_yaml_or(paths.design_runtime(module, "5-plan", "order.yaml"), None) or {"order": []}
    pending = flow.pending_requires(ctx, order, sid)
    if pending:
        raise flow.FlowError("%s 必需依赖未 passed: %s" % (sid, "、".join(pending)))
    why = flow.ref_stall(ctx, order, sid)
    if why:
        raise flow.FlowError("%s 停摆：%s" % (sid, why))
    stage_ids = [c["case_id"] for c in ctx.stage_cases(sid)]
    if only:
        unknown = [cid for cid in only if cid not in stage_ids]
        if unknown:
            raise flow.FlowError("%s 无用例: %s" % (sid, "、".join(unknown)))
        case_ids = [cid for cid in stage_ids if cid in only]
    else:
        case_ids = list(stage_ids)
    index = artifacts.read_yaml_or(paths.fixtures_index(module), None) or {}
    entries = [e for e in index.get("fixtures") or []
               if e.get("stage_id") == sid and e.get("case_id") in case_ids]
    missing = sorted({(c, n) for c in case_ids for n in ctx.players}
                     - {(e["case_id"], int(e["players"])) for e in entries})
    if missing:
        raise flow.FlowError("fixture 缺失（先跑 fixtures）: %s" % ["%s/%dp" % m for m in missing])

    so_doc, so_path, proto, formal = _engine_inputs(module, ctx, so, allow_temp_so, require_debug)
    so_sha = str(so_doc.get("sha256") or "")
    reg = _regression_index(module)
    todo, skipped = [], []
    for entry in entries:
        cid, n = str(entry["case_id"]), int(entry["players"])
        if should_replay(rerun, ctx.case_exec(cid), reg.get((cid, n)), _fixture_sha(module, entry), so_sha):
            todo.append(entry)
        else:
            skipped.append({"case_id": cid, "players": n})
    if not todo:
        from core.pipeline import state as state_mod
        doc = state_mod.load(module)
        fix = int(((doc.get("stages") or {}).get(sid) or {}).get("fix_attempt") or 0)
        return {"stage_id": sid, "exec": ctx.stage_exec(sid), "fix_attempt": fix,
                "rows": [], "skipped": skipped, "formal_so": formal}
    engine = backend or AutogpBackend(image=image)
    evidence_root = (lambda cid: paths.rerun_dir(module, cid)) if rerun else (lambda cid: paths.run_replay(module, cid))
    rows = _replay(module, todo, so_doc, so_path, proto, formal, engine, evidence_root)
    out = flow.record(module, sid, rows)
    snapshot(module, sid, rows, entries)
    update_regression(module, sid, rows)
    out["rows"] = rows
    out["skipped"] = skipped
    out["formal_so"] = formal
    return out


def _engine_inputs(module: str, ctx: gates.Ctx, so: str | None,
                   allow_temp_so: bool,
                   require_debug: bool = True) -> tuple[dict[str, Any], Path, Path, bool]:
    so_doc = _so(module, ctx, so, allow_temp_so, require_debug=require_debug)
    so_path = Path(so_doc["path"])
    so_path = so_path if so_path.is_absolute() else paths.resolve_data(so_path)
    # 逻辑验证：debug（及显式非 temp）均算 formal_so；live_run=false 仍不算通过。
    formal = so_doc.get("source") != "temp" and bool(so_doc.get("gate_eligible"))
    return so_doc, so_path, _proto(module, ctx), formal


def _replay(module: str, entries: list[dict[str, Any]], so_doc: dict[str, Any], so_path: Path, proto: Path,
            formal: bool, engine: Any, evidence_root: Any) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for entry in sorted(entries, key=lambda e: (str(e["case_id"]), int(e["players"]))):
        cid, n = str(entry["case_id"]), int(entry["players"])
        scenario, expect = _fixture(module, entry)
        profile = str(entry.get("assertion_profile") or expect.get("assertion_profile") or "window")
        feature = registry.type_feature().get(str(entry.get("type") or "")) or registry.names()[0]
        encoded = engine.encode([scenario], {"feature": feature, "players": n})
        results = engine.run(encoded, {"run_dir": evidence_root(cid) / ("%dp" % n),
                                       "so_path": str(so_path), "proto_path": str(proto),
                                       "feature": feature, "players": n})
        result = next((r for r in results if r.case_id == str(scenario.get("id") or cid)), None)
        verdict, summary = judge(profile, expect, result, failure_hinter(module, feature))
        rows.append({"case_id": cid, "players": n, "result": verdict, "summary": summary,
                     "so": so_doc["path"], "so_sha256": so_doc.get("sha256") or "",
                     "formal_so": formal, "live_run": result is not None and result.status != "error",
                     "assertion_profile": profile, "fixture_sha256": _fixture_sha(module, entry),
                     "engine_exit_code": result.exit_code if result else None,
                     "evidence": (result.evidence if result else {})})
    return rows


def _fixture_sha(module: str, entry: dict[str, Any]) -> str:
    fdir = paths.fixture_dir(module, entry["case_id"], entry["players"])
    pair = {"scenario": artifacts.read_json(fdir / "scenario.json"), "expect": artifacts.read_json(fdir / "expect.json")}
    return artifacts.sha256_text(artifacts.dumps_readable(pair))


def snapshot(module: str, sid: str, rows: list[dict[str, Any]], entries: list[dict[str, Any]]) -> Path:
    """阶段快照 `stages/{sid}/`：state 片段 + run 行 + fixture 哈希。

    `--case` 部分复跑按 (用例, 人数) 合并进既有快照，未复跑的用例保留上次结果。
    """
    from core.pipeline import state as state_mod
    doc = state_mod.load(module)
    root = paths.stage_snapshot(module, sid)
    prev = artifacts.read_json_or(root / "run-result.json", None) or {}
    key = lambda r: (str(r["case_id"]), int(r["players"]))  # noqa: E731
    fresh = {key(r) for r in rows}
    merged = sorted([r for r in prev.get("results") or [] if key(r) not in fresh] + list(rows), key=key)
    ids_ = {str(e["case_id"]) for e in entries} | {str(r["case_id"]) for r in merged}
    artifacts.write_json(root / "state.json", {
        "stage_id": sid, "stage": (doc.get("stages") or {}).get(sid) or {},
        "cases": {k: v for k, v in (doc.get("cases") or {}).items() if k in ids_}, "at": artifacts.now_iso()})
    artifacts.write_json(root / "run-result.json", {"stage_id": sid, "results": merged})
    artifacts.write_json(root / "fixtures.json", {"stage_id": sid, "fixtures": [
        {"case_id": r["case_id"], "players": r["players"], "sha256": r.get("fixture_sha256") or ""} for r in merged]})
    return root


def update_regression(module: str, sid: str, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """`regression.yaml`：正式 SO + live_run + pass 的 (用例, 人数) upsert，带 fixture 哈希；失败不删。"""
    path = paths.regression_path(module)
    doc = artifacts.read_yaml_or(path, None) or {"schema_version": "xflow-test-regression", "cases": []}
    index = {(str(r["case_id"]), int(r["players"])): i for i, r in enumerate(doc.get("cases") or [])}
    for r in rows:
        if r.get("result") != "pass" or not r.get("formal_so") or not r.get("live_run"):
            continue
        row = {"case_id": r["case_id"], "stage_id": sid, "players": int(r["players"]),
               "assertion_profile": r.get("assertion_profile") or "", "fixture_sha256": r.get("fixture_sha256") or "",
               "so_sha256": r.get("so_sha256") or "", "passed_at": r.get("at") or artifacts.now_iso()}
        key = (str(r["case_id"]), int(r["players"]))
        if key in index:
            doc["cases"][index[key]] = row
        else:
            doc.setdefault("cases", []).append(row)
            index[key] = len(doc["cases"]) - 1
    doc["cases"] = sorted(doc.get("cases") or [], key=lambda r: (str(r["stage_id"]), str(r["case_id"]), r["players"]))
    artifacts.write_yaml(path, doc)
    return doc["cases"]


def run_regression(module: str, *, stage: str | None = None, so: str | None = None, allow_temp_so: bool = False,
                   require_debug: bool = True, image: str | None = None,
                   backend: Any | None = None) -> dict[str, Any]:
    """只回放 `regression.yaml` 里的已过用例并对比：结果写 `5-run/regression-result.json`，不改 state。"""
    ctx = gates.Ctx(module)
    reg = [r for r in (artifacts.read_yaml_or(paths.regression_path(module), None) or {}).get("cases") or []
           if not stage or r.get("stage_id") == stage]
    if not reg:
        raise flow.FlowError("regression.yaml 无可回放用例%s" % (" (%s)" % stage if stage else ""))
    index = artifacts.read_yaml_or(paths.fixtures_index(module), None) or {}
    by_key = {(str(e["case_id"]), int(e["players"])): e for e in index.get("fixtures") or []}
    missing = ["%s/%sp" % (r["case_id"], r["players"]) for r in reg if (str(r["case_id"]), int(r["players"])) not in by_key]
    if missing:
        raise flow.FlowError("回归集 fixture 缺失（先跑 fixtures）: %s" % missing)
    entries = [by_key[(str(r["case_id"]), int(r["players"]))] for r in reg]
    so_doc, so_path, proto, formal = _engine_inputs(module, ctx, so, allow_temp_so, require_debug)
    engine = backend or AutogpBackend(image=image)
    rows = _replay(module, entries, so_doc, so_path, proto, formal, engine,
                   lambda cid: paths.run_dir(module) / "regression" / cid)
    base = {(str(r["case_id"]), int(r["players"])): r for r in reg}
    items = []
    for r in rows:
        then = base[(str(r["case_id"]), int(r["players"]))]
        items.append({"case_id": r["case_id"], "stage_id": then["stage_id"], "players": r["players"],
                      "result": r["result"], "summary": r["summary"],
                      "fixture_changed": r["fixture_sha256"] != then.get("fixture_sha256"),
                      "regressed": r["result"] != "pass", "formal_so": r["formal_so"], "live_run": r["live_run"]})
    doc = {"schema_version": "xflow-test-regression-result", "module": str(module), "stage": stage or "",
           "at": artifacts.now_iso(), "total": len(items), "regressed": sum(i["regressed"] for i in items),
           "items": items}
    artifacts.write_json(paths.regression_result(module), doc)
    return doc
