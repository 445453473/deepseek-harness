# -*- coding: utf-8 -*-
"""验证面 `state.json`：每阶 / 每用例执行态 + 指针。只由验证面 CLI 写。"""
from __future__ import annotations

from typing import Any

from core import artifacts, paths, registry
from core.pipeline import ids

SCHEMA = "xflow-test-verify-state"
# 单阶计次修复上限：达限 → pending_human（进报告队列，不挡下游其它阶）
FIX_LIMIT = 10
FAILURE_CLASSES = ("implementation_defect", "case_defect", "inherit_conflict", "server_defect", "unsupported")
# 程序类不计入本管线用例自修上限（移交 fixcode）；仅 case_defect 计次
UNCOUNTED_CLASSES = ("implementation_defect", "inherit_conflict", "server_defect", "unsupported")


def failure_problem(cls: Any, defect_id: Any = None) -> str:
    """失败分类合法性：取值在枚举内；程序类须带缺陷号（报告/移交唯一来源）。"""
    if cls in (None, ""):
        return ""
    if cls not in FAILURE_CLASSES:
        return "failure_class 须为 %s: %s" % ("/".join(FAILURE_CLASSES), cls)
    if cls in ("server_defect", "implementation_defect") and not str(defect_id or "").strip():
        return "%s 须带 defect_id" % cls
    return ""


def _empty(module: str) -> dict[str, Any]:
    return {"schema_version": SCHEMA, "module": str(module), "stages": {}, "cases": {},
            "pointer": {"current": None, "next": None}}



def load(module: str) -> dict[str, Any]:
    path = paths.state_path(module)
    if path.is_file():
        doc = artifacts.read_json(path)
        if isinstance(doc, dict):
            doc.setdefault("stages", {})
            doc.setdefault("cases", {})
            doc.setdefault("pointer", {"current": None, "next": None})
            return doc
    return _empty(module)


def save(module: str, doc: dict[str, Any]) -> None:
    doc["schema_version"] = SCHEMA
    artifacts.write_json(paths.state_path(module), doc)


def archive_orphans(module: str, case_ids: set[str], stage_ids: set[str]) -> dict[str, list[str]]:
    """不在现行 4-case 用例表的用例行 / 不在现行阶梯的阶行 → state `archived` 段（不删除）。"""
    path = paths.state_path(module)
    if not path.is_file():
        return {"cases": [], "stages": []}
    doc = load(module)
    archived = doc.setdefault("archived", {})
    moved: dict[str, list[str]] = {"cases": [], "stages": []}
    for key, keep in (("cases", case_ids), ("stages", stage_ids)):
        for rid in sorted(r for r in doc.get(key) or {} if r not in keep):
            archived.setdefault(key, {})[rid] = {**doc[key].pop(rid), "archived_at": artifacts.now_iso()}
            moved[key].append(rid)
    if moved["cases"] or moved["stages"]:
        save(module, doc)
    return moved


def exec_of(row: dict[str, Any] | None) -> str:
    row = row or {}
    val = str(row.get("exec") or "")
    return val if val in ids.EXEC_STATUS else "not_run"


def stage_exec(doc: dict[str, Any], stage_id: str) -> str:
    return exec_of((doc.get("stages") or {}).get(stage_id))


def case_exec(doc: dict[str, Any], case_id: str) -> str:
    return exec_of((doc.get("cases") or {}).get(case_id))


def record_case(doc: dict[str, Any], *, case_id: str, stage_id: str, ok: bool, so: str,
                formal: bool, live_run: bool, players: int | None = None,
                blocked: bool = False, failure_class: str | None = None,
                defect_id: str | None = None) -> None:
    """单用例回放结果 → state；temp SO / live_run=false 不计 passed。失败分类随行保留到用例 passed。"""
    row = doc.setdefault("cases", {}).setdefault(case_id, {})
    if failure_class:
        row["failure_class"] = failure_class
        if defect_id:
            row["defect_id"] = defect_id
    if blocked:
        val = "blocked"
    elif ok and formal and live_run:
        val = "passed"
    elif ok:
        val = "not_run"
    else:
        val = "failed"
    row.update({"stage_id": stage_id, "exec": val, "so": so, "formal_so": bool(formal),
                "live_run": bool(live_run), "at": artifacts.now_iso()})
    if players is not None:
        per = row.setdefault("players", {})
        per[str(players)] = val
        vals = list(per.values())
        for worst in ("failed", "blocked", "not_run"):
            if worst in vals:
                row["exec"] = worst
                break
        else:
            row["exec"] = "passed"
    if row["exec"] == "passed":
        row.pop("failure_class", None)
        row.pop("defect_id", None)


def _case_state(row: dict[str, Any] | None, players: list[int] | None) -> str:
    """用例执行态；给定启用人数时，任一人数缺结果即不算 passed。"""
    val = exec_of(row)
    if not players or val != "passed":
        return val
    per = (row or {}).get("players") or {}
    return "passed" if all(per.get(str(n)) == "passed" for n in players) else "not_run"


def counted_failures(doc: dict[str, Any], ready_case_ids: list[str]) -> list[str]:
    """当前 failed 且分类计次（diagnosis `counts_fix_attempt=true` 同口径）的用例。"""
    cases = doc.get("cases") or {}
    return [c for c in ready_case_ids if exec_of(cases.get(c)) == "failed"
            and (cases.get(c) or {}).get("failure_class") not in UNCOUNTED_CLASSES]


def settle_stage(doc: dict[str, Any], stage_id: str, ready_case_ids: list[str],
                 players: list[int] | None = None, fixing: bool = False) -> str:
    """本阶 ready 用例（× 启用人数）全 passed → passed；任一 failed → failed。

    fix_attempt = 计次失败之后的复跑次数（首次失败记 0；复跑不论成败 +1；与 diagnosis `counts_fix_attempt` 同口径）：
    - 复跑仍失败：失败用例含计次分类才 +1（全为 UNCOUNTED_CLASSES 不累计）；
    - 复跑通过（`fixing`=复跑前本阶有计次失败）：+1 并保留，作修复记录；
    - 通过后再失败：重新从 0 起算。
    ≥ FIX_LIMIT 且仍 failed → pending_human（报告队列/跳过续跑；不因此停整轮）。
    """
    cases = doc.get("cases") or {}
    states = [_case_state(cases.get(c), players) for c in ready_case_ids]
    row = doc.setdefault("stages", {}).setdefault(stage_id, {})
    prev = str(row.get("exec") or "")
    if ready_case_ids and all(s == "passed" for s in states):
        val = "passed"
        if fixing:
            row["fix_attempt"] = int(row.get("fix_attempt") or 0) + 1
    elif any(s == "failed" for s in states):
        val = "failed"
        if counted_failures(doc, ready_case_ids):
            row["fix_attempt"] = (int(row["fix_attempt"]) + 1
                                  if "fix_attempt" in row and prev != "passed" else 0)
    elif any(s == "blocked" for s in states):
        val = "blocked"
    else:
        val = "not_run"
    row["exec"] = val
    row["at"] = artifacts.now_iso()
    if val == "failed" and int(row.get("fix_attempt") or 0) >= FIX_LIMIT:
        row["pending_human"] = "修复 %d 次仍未通过" % FIX_LIMIT
    elif val == "passed":
        row.pop("pending_human", None)
    return val


def invalidate_cases(module: str, stage_id: str, case_ids: list[str], ready_case_ids: list[str],
                     players: list[int] | None, reason: str) -> list[str]:
    """fixture 内容变了的用例：旧回放结果作废（exec=not_run，记 invalidated）；其余用例结果保留。
    阶执行态按用例重算，不动 fix_attempt（不是一次复跑）。"""
    doc = load(module)
    cases = doc.get("cases") or {}
    hit = []
    for cid in case_ids:
        row = cases.get(cid)
        if not row or exec_of(row) == "not_run":
            continue
        for key in ("players", "failure_class", "defect_id"):
            row.pop(key, None)
        row.update({"exec": "not_run", "invalidated": reason, "at": artifacts.now_iso()})
        hit.append(cid)
    srow = (doc.get("stages") or {}).get(stage_id)
    if hit and isinstance(srow, dict):
        states = [_case_state(cases.get(c), players) for c in ready_case_ids]
        srow["exec"] = ("passed" if states and all(s == "passed" for s in states)
                        else next((s for s in ("failed", "blocked") if s in states), "not_run"))
        if srow["exec"] != "failed":
            srow.pop("pending_human", None)
    if hit:
        save(module, doc)
    return hit


def upsert_run_result(module: str, results: list[dict[str, Any]]) -> dict[str, Any]:
    """`5-run/run-result.json` 按 case_id+players upsert。"""
    path = paths.run_result(module)
    doc = artifacts.read_json_or(path, {"schema_version": "xflow-test-run-result", "results": []})
    index = {(r.get("case_id"), r.get("players")): i for i, r in enumerate(doc.get("results") or [])}
    for item in results:
        key = (item.get("case_id"), item.get("players"))
        if key in index:
            doc["results"][index[key]] = item
        else:
            doc.setdefault("results", []).append(item)
            index[key] = len(doc["results"]) - 1
    artifacts.write_json(path, doc)
    return doc


def apply_run_result(module: str, stage_id: str, ready_case_ids: list[str],
                     results: list[dict[str, Any]], players: list[int] | None = None) -> dict[str, Any]:
    """run-result 行 → run-result.json upsert + state.json 用例/阶执行态。"""
    upsert_run_result(module, results)
    doc = load(module)
    fixing = stage_exec(doc, stage_id) == "failed" and bool(counted_failures(doc, ready_case_ids))
    for item in results:
        record_case(doc, case_id=str(item["case_id"]), stage_id=stage_id,
                    ok=str(item.get("result")) == "pass", so=str(item.get("so") or ""),
                    formal=bool(item.get("formal_so")), live_run=bool(item.get("live_run")),
                    players=item.get("players"), blocked=str(item.get("result")) == "blocked",
                    failure_class=item.get("failure_class"), defect_id=item.get("defect_id"))
    settle_stage(doc, stage_id, ready_case_ids, players, fixing=fixing)
    save(module, doc)
    return doc


def one_line(text: Any, limit: int = 300) -> str:
    """表格单元格：折成单行、`|` 转义、超长截断。"""
    flat = " ".join(str(text or "").split()).replace("|", "/")
    return (flat[:limit] + "…" if len(flat) > limit else flat) or "—"


def engine_exit_problems(rows: list[dict[str, Any]]) -> list[str]:
    """回放行里引擎退出码非 0 的条目（显式列为问题，不只打 warn）。"""
    return ["%s/%sp 引擎退出码 %s → %s%s" % (
        r.get("case_id"), r.get("players"), r.get("engine_exit_code"),
        ids.show(r.get("result"), ids.RESULT_LABEL),
        "（%s）" % one_line(r["summary"], 120) if r.get("summary") else "")
            for r in rows if r.get("engine_exit_code") not in (None, 0)]


def _so_cell(item: dict[str, Any]) -> str:
    """人读 SO 列：通过行省略路径；失败行只留文件名，避免整表被长路径淹没。"""
    so = str(item.get("so") or "").strip()
    if not so:
        return "—"
    if str(item.get("result")) == "pass":
        return "—"
    from pathlib import Path
    return Path(so).name or so


def render_report(module: str, stage_type: dict[str, str], case_ids: set[str] | None = None,
                  names: dict[str, str] | None = None,
                  roster: list[dict[str, Any]] | None = None) -> str:
    """`5-run/report.md`：按 类型 → 阶段 分组累计；`case_ids` 给定时只取现行 4-case 用例。

    `roster` 给出应覆盖的用例。没有运行结果的记一行未跑，摘要写合计。
    """
    names = names or {}
    doc = artifacts.read_json_or(paths.run_result(module), {"results": []})
    diag = {str(r.get("case_id")): r for r in
            (artifacts.read_json_or(paths.diagnosis_path(module), None) or {}).get("items") or []}
    stages = load(module).get("stages") or {}
    groups: dict[tuple[str, str], list[dict[str, Any]]] = {}
    coverage = None
    if roster is None:
        shown = []
        for item in doc.get("results") or []:
            if case_ids is not None and str(item.get("case_id")) not in case_ids:
                continue
            shown.append(item)
            sid = str(item.get("stage_id") or "")
            groups.setdefault((stage_type.get(sid, ids.stage_type(sid)), sid), []).append(item)
    else:
        by_case: dict[str, list[dict[str, Any]]] = {}
        for item in doc.get("results") or []:
            cid = str(item.get("case_id") or "")
            if case_ids is not None and cid not in case_ids:
                continue
            by_case.setdefault(cid, []).append(item)
        buckets = {"pass": 0, "fail": 0, "blocked": 0, "not_run": 0}
        shown = []
        for entry in roster:
            cid = str(entry.get("case_id") or "")
            sid = str(entry.get("stage_id") or "")
            items = list(by_case.get(cid) or [])
            buckets[_coverage_bucket(items)] += 1
            if not items:
                items = [{
                    "case_id": cid, "stage_id": sid,
                    "players": entry.get("players") or "—",
                    "result": "not_run", "summary": "", "so": "", "at": "",
                }]
            shown.extend(items)
            groups.setdefault((stage_type.get(sid, ids.stage_type(sid)), sid), []).extend(items)
        coverage = {"total": len(roster), **buckets}
    lines = ["# 运行报告", ""]
    lines += _summary_lines(shown, diag, coverage)
    problems = engine_exit_problems(shown)
    if problems:
        lines += ["## 问题：引擎退出码非 0", ""] + ["- %s" % p for p in problems] + [""]
    for typ in registry.types():
        keys = sorted((k for k in groups if k[0] == typ), key=lambda k: (not ids.is_batch(k[1]), k[1]))
        if not keys:
            continue
        lines += ["## %s" % ids.TYPES.get(typ, typ), ""]
        for _, sid in keys:
            srow = stages.get(sid) or {}
            lines += ["### %s（%s，修复 %d 次）" % (
                sid, ids.show(exec_of(srow), ids.EXEC_LABEL), int(srow.get("fix_attempt") or 0)), "",
                      "| 用例ID | 用例名称 | 人数 | 结果 | 归因 | SO | 失败摘要 | 时间 |",
                      "| --- | --- | --- | --- | --- | --- | --- | --- |"]
            for item in sorted(groups[(typ, sid)], key=lambda r: (str(r.get("case_id")), str(r.get("players")))):
                cid = str(item.get("case_id") or "")
                lines.append("| %s | %s | %s | %s | %s | %s | %s | %s |" % (
                    cid, names.get(cid) or "—", item.get("players") or "—",
                    ids.show(item.get("result"), ids.RESULT_LABEL),
                    attribution(item, diag), _so_cell(item), one_line(item.get("summary")),
                    artifacts.format_clock(item.get("at"))))
            lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _coverage_bucket(items: list[dict[str, Any]]) -> str:
    """单条用例的覆盖归类：没有结果算未跑；有失败算未通过。"""
    if not items:
        return "not_run"
    results = [str(item.get("result") or "") for item in items]
    if any(result == "fail" for result in results):
        return "fail"
    if any(result == "blocked" for result in results):
        return "blocked"
    if all(result == "pass" for result in results):
        return "pass"
    return "not_run"


UNATTRIBUTED = "未归因"


def attribution(item: dict[str, Any], diag: dict[str, dict[str, Any]]) -> str:
    """失败 / 阻断行的归因：6-fixed/diagnosis.json 的 class / defect_id；无诊断 → 未归因；通过和未跑 —。"""
    if str(item.get("result")) in ("pass", "not_run"):
        return "—"
    d = diag.get(str(item.get("case_id"))) or {}
    cls = str(d.get("class") or item.get("failure_class") or "")
    if not cls:
        return UNATTRIBUTED
    defect = str(d.get("defect_id") or item.get("defect_id") or "")
    return "%s / %s" % (cls, defect) if defect else cls


def _summary_lines(rows: list[dict[str, Any]], diag: dict[str, dict[str, Any]],
                   coverage: dict[str, int] | None = None) -> list[str]:
    """摘要：结果计数 + 未通过行按归因（分类）计数。给出覆盖时写合计。"""
    if not rows and not coverage:
        return []
    by_class: dict[str, int] = {}
    for r in rows:
        res = str(r.get("result"))
        if res in ("pass", "not_run"):
            continue
        key = attribution(r, diag).split(" / ")[0]
        by_class[key] = by_class.get(key, 0) + 1
    if coverage is not None:
        out = ["## 摘要", "", "- 覆盖：合计=%d，通过=%d，未通过=%d，阻断=%d，未跑=%d" % (
            int(coverage.get("total") or 0), int(coverage.get("pass") or 0),
            int(coverage.get("fail") or 0), int(coverage.get("blocked") or 0),
            int(coverage.get("not_run") or 0))]
    else:
        by_result: dict[str, int] = {}
        for r in rows:
            res = str(r.get("result"))
            by_result[res] = by_result.get(res, 0) + 1
        labeled = {ids.show(k, ids.RESULT_LABEL): v for k, v in by_result.items()}
        out = ["## 摘要", "", "- 结果：%s" % "，".join("%s=%d" % kv for kv in sorted(labeled.items()))]
    if by_class:
        out.append("- 未通过归因：%s" % "，".join("%s=%d" % kv for kv in sorted(by_class.items())))
    # 强制记录本轮正式 SO 指纹，避免「同 commit 不同 SO」对照失真
    so_hashes: list[str] = []
    for r in rows:
        h = str(r.get("so_sha256") or "").strip()
        if h and h not in so_hashes and r.get("formal_so") is not False:
            so_hashes.append(h)
    if so_hashes:
        out.append("- so_sha256：%s" % "，".join(so_hashes[:4]))
        if len(so_hashes) > 4:
            out.append("- so_sha256 另有 %d 个变体" % (len(so_hashes) - 4))
    return out + [""]


def apply_diagnosis(module: str, stage_id: str, items: list[dict[str, Any]]) -> dict[str, Any]:
    """失败分类 → `6-fixed/diagnosis.json`（按 case_id upsert）+ state 用例行 failure_class / defect_id。"""
    path = paths.diagnosis_path(module)
    diag = artifacts.read_json_or(path, None) or {"schema_version": "xflow-test-diagnosis", "items": []}
    index = {str(r.get("case_id")): i for i, r in enumerate(diag.get("items") or [])}
    doc = load(module)
    for item in items:
        cid, cls = str(item["case_id"]), str(item["class"])
        row = {"case_id": cid, "stage_id": stage_id, "class": cls, "defect_id": item.get("defect_id") or "",
               "counts_fix_attempt": cls not in UNCOUNTED_CLASSES, "evidence": item.get("evidence") or "",
               "action": item.get("action") or "", "at": item.get("at") or artifacts.now_iso()}
        if cid in index:
            diag["items"][index[cid]] = row
        else:
            diag.setdefault("items", []).append(row)
            index[cid] = len(diag["items"]) - 1
        case = doc.setdefault("cases", {}).setdefault(cid, {"stage_id": stage_id, "exec": "not_run"})
        case["failure_class"] = cls
        if row["defect_id"]:
            case["defect_id"] = row["defect_id"]
        else:
            case.pop("defect_id", None)
    artifacts.write_json(path, diag)
    save(module, doc)
    return diag


def render_fixed_record(module: str, names: dict[str, str] | None = None) -> str:
    """`6-fixed/record.md`：失败分类与处理。没有失败时也落一份说明。"""
    names = names or {}
    diag = artifacts.read_json_or(paths.diagnosis_path(module), None) or {"items": []}
    items = list(diag.get("items") or [])
    if not items:
        results = (artifacts.read_json_or(paths.run_result(module), {"results": []}) or {}).get("results") or []
        bad = [r for r in results if str(r.get("result") or "") not in ("", "pass")]
        body = "有 %d 条失败还没有分类。" % len(bad) if bad else "本轮没有失败，不需要分类。"
        return "# 失败分类\n\n%s\n" % body
    lines = ["# 失败分类", "",
             "| 用例ID | 用例名称 | 阶段 | 分类 | 缺陷号 | 计入修复 | 证据 | 处理 | 时间 |",
             "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for r in sorted(items, key=lambda r: (str(r.get("stage_id")), str(r.get("case_id")))):
        cid = str(r.get("case_id") or "")
        lines.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
            cid, names.get(cid) or "—", r.get("stage_id"), r.get("class"), r.get("defect_id") or "—",
            "是" if r.get("counts_fix_attempt") else "否",
            str(r.get("evidence") or "—").replace("|", "/").replace("\n", " "),
            str(r.get("action") or "—").replace("|", "/"), artifacts.format_clock(r.get("at"))))
    return "\n".join(lines) + "\n"
