# -*- coding: utf-8 -*-
"""用例验证 Harness：需求场景验证 → 结论 → 程序问题写报告交外环 fixcode（同轮必修）。

核心（Agent 握外环）：本模块只做查询、闸门判断、固定格式记录和轮次记账。
不分析场景、不排查失败、不改场景正文。数据闸未过时只记下闸门原文并返回驱动 Agent。
Agent 改完场景再开下一拍。程序问题本管线不改 SO；波次内可写 program-defects，
缺陷未清则外环同轮必修，复用已生成 fixtures 复验（禁止假停在「已移交」）。

编排壳：RepairAttempt 选招/执行 + 机械 CLI + promote + 队列 + program-defects 人读报告。
`needs_agent` 写入 agent-tasks 并结束本进程，不记入人工定稿。
选招/METHODS 唯一 home：`core.pipeline.repair`；playbook：`scripts/test-harness/experience-playbook.md`。
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from core import artifacts, paths
from core.pipeline import data as data_mod
from core.pipeline import flow, gates, ids, repair, stall, state as state_mod

PROMOTE_CAP = 20  # 每轮自动定种上限；溢出 → report_queue pending
# 已决复用：不进人工定稿。派生 exact/new 已有引用，或人已决定 local。
SETTLED_REUSE = frozenset({
    "reuse_cited_card",
    "reuse_keep_local",
})

# 兼容 re-export：选招真源在 repair
METHODS = repair.METHODS
METHOD_ACTIONS = repair.METHOD_ACTIONS
PROGRAM_DEFECT_CLASSES = repair.PROGRAM_DEFECT_CLASSES
CASE_SELF_FIX_CLASSES = repair.CASE_SELF_FIX_CLASSES
is_program_defect = repair.is_program_defect
is_case_self_fix = repair.is_case_self_fix
pick_method = repair.pick_method
method_action = repair.method_action


def parse_prior_hits(text: str) -> dict[str, list[str]]:
    hits: dict[str, list[str]] = {}
    for m in re.finditer(
        r"class=(\w+)\s+method=([\w-]+)\s+attempt=\d+\s+→\s+passed", text or ""
    ):
        cls, method = m.group(1), m.group(2)
        hits.setdefault(cls, [])
        if method not in hits[cls]:
            hits[cls].append(method)
    return hits


def append_experience(path: Path, case_id: str, cls: str, method: str, attempt: int) -> None:
    line = "- %s class=%s method=%s attempt=%d → passed" % (case_id, cls, method, attempt)
    prev = path.read_text(encoding="utf-8") if path.is_file() else ""
    if line in prev:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    if not prev.strip():
        prev = "# harness experience\n\n## verified methods\n\n"
    if not prev.endswith("\n"):
        prev += "\n"
    path.write_text(prev + line + "\n", encoding="utf-8")


def _pipeline_only_change(change: str) -> bool:
    """改什么只写管线能力（本轮取消 / 补牌来源）时，不覆盖共享数据卡。"""
    parts = [p.strip() for p in re.split(r"[；;]", change or "") if p.strip() and p.strip() not in ("—", "-", "无")]
    if not parts:
        return False
    return all(p.startswith("self_turn.cancel") or p.startswith("kong.draw.from") for p in parts)


def _applied_promote_ids(module: str) -> set[str]:
    """promote 已落盘的 confirm/fix/add。下一轮不再占自动定种名额。"""
    doc = artifacts.read_json_or(paths.promote_path(module), {}) or {}
    out: set[str] = set()
    for row in doc.get("items") or []:
        if row.get("status") == "applied" and row.get("kind") in ("confirm", "fix", "add"):
            cid = str(row.get("case_id") or "")
            if cid:
                out.add(cid)
    return out


def _reuse_overrides(module: str) -> dict[str, tuple[str, str]]:
    """runtime/harness/reuse-decisions.json：人已决定复用哪张卡，或只留在本局。"""
    doc = artifacts.read_json_or(harness_dir(module) / "reuse-decisions.json", {}) or {}
    cases = doc.get("cases") if isinstance(doc.get("cases"), dict) else {}
    out: dict[str, tuple[str, str]] = {}
    for cid, row in cases.items():
        if not cid:
            continue
        if isinstance(row, dict):
            ref = str(row.get("kb_ref") or "")
            if row.get("local"):
                out[str(cid)] = ("reuse_keep_local", ref)
            elif ref:
                out[str(cid)] = ("reuse_cited_card", ref)
        elif row:
            out[str(cid)] = ("reuse_cited_card", str(row))
    return out


def _queue_reuse(cid: str, sid: str, match: str, kb_ref: str, reason: str) -> dict[str, Any]:
    return {
        "case_id": cid, "stage_id": sid, "reason": reason,
        "match": match, "kb_ref": kb_ref, "action": "pending",
    }


def cap_promote_kinds(kinds: dict[str, str], *, cap: int = PROMOTE_CAP
                      ) -> tuple[dict[str, str], list[dict[str, Any]]]:
    items = sorted(kinds.items())
    keep = dict(items[: max(0, cap)])
    overflow = [
        {"case_id": cid, "kind": kind, "reason": "promote_cap", "action": "pending"}
        for cid, kind in items[max(0, cap):]
    ]
    return keep, overflow


def _run_stage(module: str, stage_id: str, **kwargs: Any) -> dict[str, Any]:
    from core.pipeline import run as run_mod
    return run_mod.run(module, stage_id, **kwargs)


def _case_of(module: str, case_id: str) -> dict[str, Any] | None:
    try:
        return gates.Ctx(module).cases_by_id.get(case_id)
    except Exception:  # noqa: BLE001 — 模块尚未成型时按原动作
        return None


def _exec_status(module: str, case_id: str) -> str:
    try:
        return state_mod.case_exec(gates.Ctx(module).state, case_id)
    except Exception:  # noqa: BLE001
        return ""


def not_run_data_attempt(case_id: str, stage_id: str, problems: list[str],
                         fix_attempt: int = 0) -> dict[str, Any] | None:
    """未跑且数据闸有原文时只记账。不按措辞选招，不改场景。"""
    if not problems:
        return None
    return {
        "case_id": case_id,
        "stage_id": stage_id,
        "failure_class": "case_defect",
        "fix_attempt": int(fix_attempt or 0),
        "fix_limit": state_mod.FIX_LIMIT,
        "defect_id": "",
        "method": "",
        "mechanical": "needs_agent",
        "action": "retry_with_method",
        "executor": "needs_agent",
        "reason": "data_gate",
        "problems": list(problems[:8]),
        "detail": "数据闸未过，本拍不改场景",
    }


def scenario_blocking(module: str, case_id: str) -> list[str] | None:
    """数据闸认为场景正文还不能编码时的问题。None 表示这轮判断不了，调用方按原动作。

    断言档与整轮 check 相同，先按用例索引或卡面「## 断言」补上再核对。
    裸用例没有该档，会把每条都报成断言不符，整轮被判成跨阶照抄。
    """
    try:
        ctx = gates.Ctx(module)
        case = ctx.cases_by_id.get(case_id)
        if not case:
            return None
        case = {**case, "assertion_profile": flow._profile(module, case)}
        return data_mod.check_data(module, ctx.base, case, ctx.players)
    except Exception:  # noqa: BLE001
        return None


def remember_passed(module: str) -> int:
    """已通过、且不是原样沿用的场景：写回本游戏的卡或 verified 稿。"""
    ctx = gates.Ctx(module)
    kept = 0
    for case in ctx.cases:
        if case.get("kb_match") == "exact":
            continue
        if state_mod.case_exec(ctx.state, case["case_id"]) != "passed":
            continue
        path = paths.case_scenario(module, case["stage_id"], case["case_id"])
        if not path.is_file():
            continue
        if data_mod.remember_verified(module, case, artifacts.read_text(path)):
            kept += 1
    return kept


def apply_method(module: str, case_id: str, stage_id: str, method: str | None,
                 *, dry_run: bool = False) -> dict[str, Any]:
    action = method_action(method)
    out: dict[str, Any] = {
        "case_id": case_id, "stage_id": stage_id, "method": method, "action": action, "ok": False,
    }
    if action in ("needs_agent", "queue"):
        out["detail"] = "non_mechanical"
        return out
    if dry_run:
        out["ok"] = True
        out["detail"] = "dry_run"
        return out
    blocking = scenario_blocking(module, case_id) if action in (
        "data_draft_force", "fixtures_regen", "run_stage") else None
    case = _case_of(module, case_id)
    try:
        if blocking:
            out["executor"] = "needs_agent"
            out["problems"] = list(blocking[:8])
            out["detail"] = "数据闸未过，本拍不改场景"
            return out
        if action == "data_draft_force":
            # --force 已取消：删 scenario[/settlement]/verified 后重 draft
            if blocking is None:
                sc = paths.case_scenario(module, stage_id, case_id)
                if sc.is_file():
                    sc.unlink()
                sp = paths.case_settlement(module, stage_id, case_id)
                if sp.is_file():
                    sp.unlink()
                if case:
                    data_mod.clear_verified(module, case)
                flow.data_draft(module, case_id, force=False)
                out["ok"] = True
                out["detail"] = "redraft_after_unlink"
            else:
                if case and _exec_status(module, case_id) == "passed":
                    scenario = paths.case_scenario(module, stage_id, case_id)
                    if scenario.is_file():
                        data_mod.remember_verified(module, case, artifacts.read_text(scenario))
                out["ok"] = True
                out["detail"] = "scenario_held"
        elif action == "fixtures_regen":
            flow.fixtures(module, stage_id)
            out["ok"] = True
        elif action == "run_stage":
            result = _run_stage(module, stage_id, only=case_id, rerun=True)
            out["ok"] = True
            out["exec"] = result.get("exec")
        elif action == "diverge_cross_stage":
            still = scenario_blocking(module, case_id) or []
            out["executor"] = "needs_agent"
            out["problems"] = list(still[:8])
            out["detail"] = "场景改写不在本拍，闸门原文交给驱动 agent"
        else:
            out["detail"] = "unknown_action"
    except Exception as exc:  # noqa: BLE001 — 单案失败不挡整轮
        out["detail"] = str(exc)
        out["ok"] = False
    return out


def coverage_stats(module: str, ctx: gates.Ctx | None = None) -> dict[str, int]:
    ctx = ctx or gates.Ctx(module)
    counts = {"passed": 0, "failed": 0, "blocked": 0, "not_run": 0, "total": 0}
    for c in ctx.cases:
        counts["total"] += 1
        st = state_mod.case_exec(ctx.state, c["case_id"])
        if st in counts:
            counts[st] += 1
        else:
            counts["not_run"] += 1
    return counts


def render_program_report(report: dict[str, Any]) -> str:
    """全量验证后的人可读移交报告骨架；Agent 补「结合游戏逻辑代码」分析节。"""
    cov = report.get("coverage") or {}
    items = report.get("program_defects") or []
    lines = [
        "# 程序缺陷移交报告",
        "",
        "> 供 **`skills/playline/fixcode`** 外环同轮必修。本管线不改 SO。"
        "修完后 `env` → `so-prep --rebuild` → **复用已生成用例/fixtures** `--rerun`。移交≠收工。",
        "",
        "- 模块：`%s`" % report.get("module"),
        "- 轮次：%s" % report.get("round"),
        "- 覆盖：合计=%s 通过=%s 未通过=%s 阻断=%s 未跑=%s" % (
            cov.get("total", 0), cov.get("passed", 0), cov.get("failed", 0),
            cov.get("blocked", 0), cov.get("not_run", 0),
        ),
        "- 程序缺陷条数：%d" % len(items),
        "",
        "## 结论摘要",
        "",
        ("下列为明确归因为程序/SO 的问题，有问题必修；"
         "须结合游戏逻辑代码分析后在外环修复并复验。" if items else
         "本轮无程序类缺陷移交项（仍可能有用例自修队列，见 report-queue）。"),
        "",
        "## 缺陷清单",
        "",
        "| 用例ID | 阶段 | 分类 | 缺陷号 | 建议方法 | 动作 |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    if not items:
        lines.append("| — | — | — | — | — | — |")
    for it in items:
        suggested = it.get("suggested_methods") or []
        sug = ", ".join(suggested[:4]) if suggested else "—"
        lines.append("| %s | %s | %s | %s | %s | %s |" % (
            it.get("case_id") or "—",
            it.get("stage_id") or "—",
            it.get("failure_class") or "—",
            it.get("defect_id") or "—",
            sug,
            it.get("action") or "handoff_program",
        ))
    lines += [
        "",
        "## 结合游戏逻辑代码分析（Agent 必填）",
        "",
        "对每条缺陷给出：复现要点、相关源码/`文件:行`、根因、建议改法。"
        "证据优先 `5-run/replay/` 与 `run-result.json`。"
        "建议方法列来自 RepairAttempt playbook，供 fixcode 参考，本管线不执行。",
        "",
    ]
    # 同 defect_id 合并一块公共根因，避免逐条空壳；无号仍按用例分节
    groups: dict[str, list[dict[str, Any]]] = {}
    for it in items:
        key = str(it.get("defect_id") or "").strip() or ("case:%s" % (it.get("case_id") or "?"))
        groups.setdefault(key, []).append(it)
    for key, group in groups.items():
        suggested: list[str] = []
        for it in group:
            for m in it.get("suggested_methods") or []:
                if m not in suggested:
                    suggested.append(m)
        cases = "、".join(str(it.get("case_id") or "—") for it in group)
        cls = group[0].get("failure_class") or "—"
        title = key if not key.startswith("case:") else cases
        lines += [
            "### %s（%s · %d 条：%s）" % (title, cls, len(group), cases),
            "",
            "- 建议方法：%s" % (", ".join(suggested) if suggested else "—"),
            "- 复现：（移交前必填）",
            "- 代码位置：（须写源码完整符号 / `文件:行`，禁止截短类名）",
            "- 根因：（移交前必填）",
            "- 建议改法：（移交前必填）",
            "",
        ]
    lines += [
        "## 复验约定",
        "",
        "- fixcode 改代码后，**复用本模块已生成用例/fixtures** 再跑 `/replay-table`。",
        "- 目标：持续优化，直至程序缺陷清单为空且需求场景验证通过。",
        "",
    ]
    return "\n".join(lines)


def build_round(module: str, *, round_n: int = 1, promote_cap: int = PROMOTE_CAP,
                prior_hits: dict[str, list[str]] | None = None,
                method_offsets: dict[str, int] | None = None) -> dict[str, Any]:
    ctx = gates.Ctx(module)
    stages = ctx.state.get("stages") or {}
    cases_state = ctx.state.get("cases") or {}
    prior = prior_hits if prior_hits is not None else {}
    offsets = method_offsets or {}

    # StallPolicy：优先用执行序；无 order 时回落 stages.pending_human
    order = artifacts.read_yaml_or(
        paths.design_runtime(module, "5-plan", "order.yaml"), None
    ) or {"order": [{"stage_id": s} for s in stages]}
    halt = stall.analyze(ctx, order)
    halt_human = halt.get("case_fix_cap") or halt.get("human") or {}
    applied_ids = _applied_promote_ids(module)
    reuse_of = _reuse_overrides(module)
    kinds: dict[str, str] = {}
    queue: list[dict[str, Any]] = []
    fix_plan: list[dict[str, Any]] = []
    program_defects: list[dict[str, Any]] = []

    for c in ctx.cases:
        cid = c["case_id"]
        sid = c.get("stage_id") or ""
        exec_st = state_mod.case_exec(ctx.state, cid)
        crow = cases_state.get(cid) or {}
        srow = stages.get(sid) or {}
        fix_n = int(srow.get("fix_attempt") or 0)
        fcls = str(crow.get("failure_class") or "")

        if sid in halt_human or cid in (halt.get("bad") or {}):
            if exec_st != "passed":
                # 用例自修达限 / based_on 污染：入队列继续整轮；不等人
                queue.append({
                    "case_id": cid, "stage_id": sid, "reason": "case_fix_cap",
                    "detail": halt_human.get(sid) or (halt.get("bad") or {}).get(cid),
                    "fix_attempt": fix_n,
                    "action": "skip_continue",
                })
            continue

        if exec_st == "failed":
            att = repair.plan_attempt(
                case_id=cid, stage_id=sid, failure_class=fcls or None,
                fix_attempt=fix_n, defect_id=crow.get("defect_id"),
                prior_hits=prior, method_offset=int(offsets.get(sid) or 0),
            )
            if att.get("action") == "handoff_program":
                program_defects.append({**att, "evidence": "state/run-result"})
                continue
            fix_plan.append(att)
            if att.get("action") == "skip_continue" and att.get("reason") == "case_fix_cap":
                queue.append({**att, "reason": "case_fix_cap"})
            continue

        if exec_st != "passed":
            probs = scenario_blocking(module, cid) or []
            attempt = not_run_data_attempt(cid, sid, probs, fix_n)
            if attempt:
                fix_plan.append(attempt)
            continue
        if cid in applied_ids:
            continue

        kb_src = c.get("source") in ids.KB_SOURCES
        match = c.get("kb_match") or ""
        kb_ref = str(c.get("kb_ref") or "")
        if cid in reuse_of:
            reason, ref = reuse_of[cid]
            queue.append(_queue_reuse(cid, sid, match, ref or kb_ref, reason))
            continue
        if kb_src and match == "exact":
            kinds[cid] = "confirm"
        elif kb_src and match == "new":
            queue.append({
                "case_id": cid, "stage_id": sid, "reason": "needs_add_or_dedupe",
                "match": match, "kb_ref": kb_ref, "action": "pending",
            })
        elif match == "exact" and kb_ref:
            queue.append(_queue_reuse(cid, sid, match, kb_ref, "reuse_cited_card"))
        elif match == "new" and kb_ref:
            queue.append(_queue_reuse(cid, sid, match, kb_ref, "reuse_cited_card"))
        else:
            queue.append({
                "case_id": cid, "stage_id": sid, "reason": "needs_manual_or_add",
                "match": match, "kb_ref": kb_ref, "action": "pending",
            })

    capped, overflow = cap_promote_kinds(kinds, cap=promote_cap)
    queue.extend(overflow)
    cov = coverage_stats(module, ctx)
    return {
        "schema_version": "xflow-harness-report/v1",
        "module": module,
        "round": round_n,
        "fix_limit": state_mod.FIX_LIMIT,
        "promote_cap": promote_cap,
        "coverage": cov,
        "auto_kinds": capped,
        "fix_plan": fix_plan,
        "program_defects": program_defects,
        "report_queue": queue,
        "pending_human_stages": halt_human,
        "goal": "verify_all_requirement_scenarios_then_handoff_program_issues",
        "handoff": "fixcode" if program_defects else None,
    }


def harness_dir(module: str) -> Path:
    return paths.module_dir(module) / "replay-table/runtime/harness"


def write_round_artifacts(module: str, report: dict[str, Any], *, prior_text: str = "") -> Path:
    out = harness_dir(module)
    out.mkdir(parents=True, exist_ok=True)
    artifacts.write_json(out / "report-queue.json", report)
    artifacts.write_json(out / "fix-plan.json", {
        "schema_version": "xflow-harness-fix-plan/v1",
        "module": module,
        "fix_limit": report.get("fix_limit"),
        "items": report.get("fix_plan") or [],
    })
    artifacts.write_json(out / "program-defects.json", {
        "schema_version": "xflow-harness-program-defects/v1",
        "module": module,
        "purpose": "handoff_to_fixcode",
        "reuse_cases": True,
        "coverage": report.get("coverage") or {},
        "items": report.get("program_defects") or [],
    })
    artifacts.write_text(out / "program-defects-report.md", render_program_report(report))
    exp = out / "experience.md"
    success_lines = _method_hit_lines(prior_text or "")
    if exp.is_file() and not success_lines:
        success_lines = _method_hit_lines(exp.read_text(encoding="utf-8"))
    artifacts.write_text(exp, render_experience(module, report, success_lines))
    _mark_stages_handed_off(module, report)
    return out


def _mark_stages_handed_off(module: str, report: dict[str, Any]) -> None:
    """程序类已移交且本阶无用例自修计划 → 标 handed_off（按侧放行后续，不挡旁路）；
    本轮已无程序缺陷的阶撤标，回到用例自修。"""
    program = report.get("program_defects") or []
    fix_stages = {str(it.get("stage_id") or "") for it in (report.get("fix_plan") or [])
                  if it.get("stage_id")}
    by_stage: set[str] = set()
    for it in program:
        sid = str(it.get("stage_id") or "")
        if sid and sid not in fix_stages:
            by_stage.add(sid)
    doc = state_mod.load(module)
    stages = doc.setdefault("stages", {})
    changed = False
    for sid, srow in stages.items():
        if isinstance(srow, dict) and srow.get("handed_off") and sid not in by_stage:
            srow.pop("handed_off")
            changed = True
    for sid in by_stage:
        srow = stages.setdefault(sid, {})
        if not srow.get("handed_off"):
            srow["handed_off"] = True
            changed = True
    if changed:
        state_mod.save(module, doc)


def _method_hit_lines(text: str) -> list[str]:
    """只收机器命中行，避免说明文字里的 `→ passed` 被下一轮当成方法。"""
    return [
        ln for ln in (text or "").splitlines()
        if ln.startswith("- ") and "class=" in ln and "method=" in ln
        and "attempt=" in ln and "→ passed" in ln
    ]


def _fixed_repairs(module: str) -> list[dict[str, str]]:
    path = paths.fixed_record(module)
    if not path.is_file():
        return []
    aliases = {
        "case_id": ("CASE_ID", "用例ID"),
        "stage_id": ("阶段",),
        "failure_class": ("分类",),
        "action": ("处理",),
        "at": ("时间",),
    }
    header: dict[str, int] = {}
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.startswith("|"):
            continue
        parts = [part.strip() for part in line.strip().strip("|").split("|")]
        if not parts or all(not part or set(part) <= set("-: ") for part in parts):
            continue
        if not header and parts[0] in ("CASE_ID", "用例ID"):
            header = {name: i for i, name in enumerate(parts)}
            continue
        if not header or not parts[0] or parts[0] in ("—", "---"):
            continue

        def cell(key: str) -> str:
            for name in aliases[key]:
                idx = header.get(name)
                if idx is not None and idx < len(parts):
                    return parts[idx]
            return ""

        rows.append({
            "case_id": cell("case_id"),
            "stage_id": cell("stage_id"),
            "failure_class": cell("failure_class"),
            "action": cell("action"),
            "at": cell("at"),
        })
    return rows


def render_experience(module: str, report: dict[str, Any], success_lines: list[str]) -> str:
    """人读经验：计数之外，写清已验证的修复方法和复跑结果。"""
    lines = [
        "# harness experience",
        "",
        "- round: %s" % report.get("round"),
        "- fix_limit: %s" % report.get("fix_limit"),
        "- promote_cap: %s" % report.get("promote_cap"),
        "- auto_kinds: %d" % len(report.get("auto_kinds") or {}),
        "- fix_plan: %d" % len(report.get("fix_plan") or []),
        "- queue: %d" % len(report.get("report_queue") or []),
        "- pending_human_stages: %d" % len(report.get("pending_human_stages") or {}),
        "",
        "## 已验证修复方法",
        "",
    ]
    if success_lines:
        lines.append("下列方法在本模块修过，并且该用例随后通过：")
        lines.append("")
        lines.extend(success_lines)
        lines.append("")
        lines.append("## verified methods")
        lines.append("")
        lines.extend(success_lines)
    else:
        lines.append("方法命中：无。本模块还没有 `method=… → passed` 的自修成功行。")
        lines.append("")
        lines.append("## verified methods")
        lines.append("")
        lines.append("- (none)")
    repairs = _fixed_repairs(module)
    latest = {}
    run_doc = artifacts.read_json_or(paths.run_result(module), {}) or {}
    for item in run_doc.get("results") or []:
        cid = str(item.get("case_id") or "")
        if cid:
            latest[cid] = item
    lines += ["", "## 6-fixed 已验证修复", ""]
    if not repairs:
        lines.append("6-fixed 没有已记录的修复。")
    else:
        lines.append("这些修复写在 `6-fixed/record.md`。复跑结果取 `runtime/5-run/run-result.json` 的最新记录。")
        lines.append("")
        lines.append("| 用例 | 阶段 | 分类 | 修了什么 | 复跑结果 | 复跑时间 | 场景文件 |")
        lines.append("| --- | --- | --- | --- | --- | --- | --- |")
        for row in repairs:
            scenario = paths.case_scenario(module, row["stage_id"], row["case_id"])
            try:
                scenario_text = str(scenario.resolve().relative_to(paths.ROOT))
            except ValueError:
                scenario_text = str(scenario)
            if not scenario.is_file():
                scenario_text = "场景文件未找到"
            hit = latest.get(row["case_id"]) or {}
            result = ids.show(hit.get("result"), ids.RESULT_LABEL) if hit.get("result") else "未找到复跑结果"
            when = artifacts.format_clock(hit.get("at"))
            lines.append("| %s | %s | %s | %s | %s | %s | `%s` |" % (
                row["case_id"], row["stage_id"], row["failure_class"],
                row["action"], result, when, scenario_text))
    lines.append("")
    return "\n".join(lines)


def agent_tasks(applied: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """机械方法没解开的数据闸。驱动 agent 按这些任务改场景，然后继续下一轮。"""
    tasks: list[dict[str, Any]] = []
    for item in applied:
        if item.get("ok"):
            continue
        if item.get("executor") != "needs_agent" and item.get("action") != "diverge_cross_stage":
            continue
        if item.get("executor") != "needs_agent" and not item.get("problems"):
            continue
        tasks.append({
            "case_id": item.get("case_id") or "",
            "stage_id": item.get("stage_id") or "",
            "method": item.get("method") or "",
            "problems": list(item.get("problems") or [])[:8],
            "detail": str(item.get("detail") or ""),
            "next": "读门禁原文，分析并改场景后继续下一轮",
        })
    return tasks


def write_agent_tasks(module: str, tasks: list[dict[str, Any]]) -> Path:
    out = harness_dir(module)
    out.mkdir(parents=True, exist_ok=True)
    artifacts.write_json(out / "agent-tasks.json", {
        "schema_version": "xflow-harness-agent-tasks/v1",
        "module": module,
        "purpose": "gate_block_continue",
        "items": tasks,
    })
    lines = [
        "# 驱动任务",
        "",
        "机械方法没有解开的数据闸。由驱动 agent 分析并改场景，改完继续下一轮。",
        "",
        "- 模块：`%s`" % module,
        "- 待解条数：%d" % len(tasks),
        "",
    ]
    if not tasks:
        lines += ["本轮没有要驱动 agent 接手的门禁。", ""]
    for item in tasks:
        lines += [
            "## %s" % (item.get("case_id") or "未写用例"),
            "",
            "- 阶段：`%s`" % (item.get("stage_id") or "—"),
            "- 方法：`%s`" % (item.get("method") or "—"),
            "- 门禁：%s" % ("；".join(str(p) for p in item.get("problems") or []) or item.get("detail") or "未写明"),
            "- 下一步：%s" % (item.get("next") or "按改什么重写后继续"),
            "",
        ]
    artifacts.write_text(out / "agent-tasks.md", "\n".join(lines))
    return out / "agent-tasks.json"


def run_round(module: str, *, round_n: int = 1, promote_cap: int = PROMOTE_CAP,
              apply_promote: bool = True, apply_fixes: bool = True,
              dry_run: bool = False, method_offsets: dict[str, int] | None = None) -> dict[str, Any]:
    """一轮：读 experience → build_round → 机械 fix → promote_plan → 写产物 → 可选 --apply。"""
    out_dir = harness_dir(module)
    exp_path = out_dir / "experience.md"
    prior_text = exp_path.read_text(encoding="utf-8") if exp_path.is_file() else ""
    prior = parse_prior_hits(prior_text)
    offsets = method_offsets if method_offsets is not None else {}
    report = build_round(module, round_n=round_n, promote_cap=promote_cap, prior_hits=prior,
                         method_offsets=offsets)

    applied: list[dict[str, Any]] = []
    if apply_fixes:
        for item in report.get("fix_plan") or []:
            if item.get("action") != "retry_with_method":
                continue
            result = repair.execute_attempt(module, item, dry_run=dry_run)
            applied.append(result)
            if result.get("ok") and result.get("exec") == "passed":
                fcls = str(item.get("failure_class") or "case_defect")
                if fcls in ("(unset)", ""):
                    fcls = "case_defect"
                append_experience(
                    exp_path, item["case_id"], fcls,
                    str(item.get("method") or ""),
                    int(item.get("fix_attempt") or 0),
                )
            elif result.get("executor") in ("needs_agent", "queue"):
                sid = str(item.get("stage_id") or "")
                if sid and not dry_run:
                    offsets[sid] = int(offsets.get(sid) or 0) + 1
                report.setdefault("report_queue", []).append({
                    "case_id": item["case_id"], "stage_id": item["stage_id"],
                    "reason": "method_%s" % result.get("executor"),
                    "method": item.get("method"), "action": "driver_continue",
                })

    report["applied_fixes"] = applied
    report["agent_tasks"] = agent_tasks(applied)
    if not dry_run:
        write_agent_tasks(module, report["agent_tasks"])
    kinds = report.get("auto_kinds") or {}
    if kinds:
        flow.promote_plan(module, kinds, kind_by="harness")
    write_round_artifacts(module, report, prior_text=prior_text)

    promote_applied: list[str] = []
    if apply_promote and kinds and not dry_run:
        try:
            out = flow.promote_apply(module)
            promote_applied = list(out.get("applied") or [])
        except Exception as exc:  # noqa: BLE001
            report["promote_apply_error"] = str(exc)
    report["promote_applied"] = promote_applied
    status = artifacts.read_json_or(paths.status_path(module), {}) or {}
    report["verify_gates"] = dict(status.get("verify_gates") or {})
    report["coverage"] = coverage_stats(module)
    return report


MAX_ROUNDS = 6
# 同一结果连续这么多轮仍无变化，就停止。
SAME_ROUNDS = 3


def _fingerprint(report: dict[str, Any]) -> tuple[Any, ...]:
    cov = report.get("coverage") or {}
    gates = report.get("verify_gates") or {}
    fixes = report.get("applied_fixes") or []
    return (
        int(cov.get("passed") or 0),
        int(cov.get("failed") or 0),
        int(cov.get("blocked") or 0),
        int(cov.get("not_run") or 0),
        str(gates.get("data_ready") or ""),
        str(gates.get("fixture_ready") or ""),
        len(report.get("promote_applied") or []),
        sum(1 for item in fixes if item.get("ok")),
        len(report.get("auto_kinds") or {}),
        tuple(sorted(
            (str(item.get("case_id") or ""), str(item.get("method") or ""), int(item.get("fix_attempt") or 0))
            for item in report.get("fix_plan") or []
        )),
    )


def round_needs_agent(report: dict[str, Any]) -> bool:
    """本拍有须驱动方分析才能改的条目。进程应返回，不空转下一轮。"""
    if report.get("agent_tasks"):
        return True
    for item in report.get("applied_fixes") or []:
        if item.get("executor") == "needs_agent":
            return True
    for item in report.get("report_queue") or []:
        reason = str(item.get("reason") or "")
        if reason.startswith("method_needs_agent"):
            return True
    return False


def round_complete(report: dict[str, Any]) -> bool:
    """全部用例都已跑完，且每条都是明确正确（passed）或明确错误（failed）。

    有未跑、阻断，或还没有用例，都不算一轮。
    """
    cov = report.get("coverage") or {}
    total = int(cov.get("total") or 0)
    if total <= 0:
        return False
    if int(cov.get("not_run") or 0) or int(cov.get("blocked") or 0):
        return False
    return int(cov.get("passed") or 0) + int(cov.get("failed") or 0) == total


def round_settled(report: dict[str, Any]) -> bool:
    """需求场景已全过、验证闸已过，且本轮没有还能自动推进的定种或修复。"""
    cov = report.get("coverage") or {}
    if any(int(cov.get(k) or 0) for k in ("failed", "blocked", "not_run")):
        return False
    gates = report.get("verify_gates") or {}
    if gates.get("data_ready") != "pass" or gates.get("fixture_ready") != "pass":
        return False
    if report.get("promote_applied") or report.get("auto_kinds"):
        return False
    if any(item.get("ok") for item in report.get("applied_fixes") or []):
        return False
    return True


def prepare_debug_so(module: str) -> str:
    """回放前：先 1-env 通道闸，再按 so_action 落到 2-so/。

    advance 只检查文件在不在，不编译。缺文件就直接进轮训时，回放尚未开始就会停在缺 SO。
    """
    from core.pipeline import env as env_mod
    from core.pipeline import so_prep

    ctx = gates.Ctx(module)
    game_id = str(ctx.module_doc.get("target_game") or module)
    env_out = env_mod.check(module)
    if env_out.get("status") != "pass":
        raise flow.FlowError("环境验收未过（含回放通道）：先 fixcode / 修 host 再 env")
    out = so_prep.prepare(module, game_id, publish=False)
    return str(out.get("so_path") or "")


def prerequisite_block(module: str) -> str:
    """replay-table 的 1-env 与 2-so 还没落地时，返回原因。空字符串表示可以记账。"""
    from core.pipeline import advance as advance_mod

    try:
        ctx = gates.Ctx(module)
        game_id = str(ctx.module_doc.get("target_game") or module)
        advance_mod.ensure_env(module)
        advance_mod.ensure_so_prep(module, game_id)
    except Exception as exc:  # noqa: BLE001 — 缺技能产物时停住，不把空转记成一轮
        text = str(exc).strip() or exc.__class__.__name__
        return ("%s 本调用不成一轮。先按 replay-table 从 1-test-env-skill 做到 2-test-so-prep-skill，"
                "再开机械拍。" % text)
    return ""


def drive(module: str, *, max_rounds: int = MAX_ROUNDS, promote_cap: int = PROMOTE_CAP,
          apply_promote: bool = True, apply_fixes: bool = True, dry_run: bool = False,
          check: bool = True, advance: bool = True, topo: bool = True) -> dict[str, Any]:
    """连续机械拍。缺 env 或 2-so 时不成一轮。语义任务交回驱动 Agent。"""
    from core.pipeline import advance as advance_mod

    if advance and not dry_run:
        block = prerequisite_block(module)
        if block:
            return {
                "module": module,
                "rounds": 0,
                "done": False,
                "round_complete": False,
                "stopped": "prerequisite",
                "last": {"notes": [block], "coverage": {}},
                "reports": [],
                "human_finalization": [],
                "prerequisite": block,
            }

    rounds: list[dict[str, Any]] = []
    prev = None
    same = 0
    stopped = "max_rounds"
    done = False
    offsets: dict[str, int] = {}
    max_rounds = min(max(1, int(max_rounds)), MAX_ROUNDS)
    for n in range(1, max(1, int(max_rounds)) + 1):
        notes: list[str] = []
        if n == 1 and not dry_run:
            try:
                remember_passed(module)
            except Exception as exc:  # noqa: BLE001
                notes.append("remember: %s" % exc)
        if check:
            try:
                flow.check(module)
            except Exception as exc:  # noqa: BLE001
                notes.append("check: %s" % exc)
        if advance:
            try:
                from core.pipeline import env as env_mod
                report = paths.env_dir(module) / "report.md"
                if not (paths.env_status(module).is_file() and report.is_file()):
                    env_out = env_mod.check(module)
                    if env_out.get("status") != "pass":
                        notes.append("env: %s" % env_out.get("status"))
            except Exception as exc:  # noqa: BLE001
                notes.append("env: %s" % exc)
            try:
                advance_mod.advance(module, mode="advance")
            except Exception as exc:  # noqa: BLE001
                notes.append("advance: %s" % exc)
        topo_out = None
        if topo:
            try:
                topo_out = flow.topo_run(module, dry_run=dry_run)
            except Exception as exc:  # noqa: BLE001
                notes.append("topo_run: %s" % exc)
        report = run_round(
            module, round_n=n, promote_cap=promote_cap,
            apply_promote=apply_promote, apply_fixes=apply_fixes, dry_run=dry_run,
            method_offsets=offsets,
        )
        if topo and not dry_run and any(item.get("ok") for item in report.get("applied_fixes") or []):
            try:
                topo_out = flow.topo_run(module, dry_run=False)
                report["coverage"] = coverage_stats(module)
                status = artifacts.read_json_or(paths.status_path(module), {}) or {}
                report["verify_gates"] = dict(status.get("verify_gates") or {})
            except Exception as exc:  # noqa: BLE001
                notes.append("topo_rerun: %s" % exc)
        report["notes"] = notes
        report["topo"] = {
            "iters": (topo_out or {}).get("iters"),
            "ran": len((topo_out or {}).get("ran") or []),
            "fixtures": len((topo_out or {}).get("fixtures") or []),
            "errors": len((topo_out or {}).get("errors") or []),
        } if topo_out else {}
        rounds.append(report)
        cov = report.get("coverage") or {}
        # 语义问题交回驱动方。其余未写入项留在机械轮里，同一状态连续无变化就停止。
        if round_needs_agent(report):
            stopped = "needs_agent"
            break
        if int(cov.get("not_run") or 0) == 0 and round_settled(report):
            done = True
            stopped = "settled"
            break
        fp = _fingerprint(report)
        same = same + 1 if fp == prev else 1
        prev = fp
        if same >= SAME_ROUNDS:
            stopped = "no_progress"
            break
    last = rounds[-1] if rounds else {}
    leftovers = human_finalization(last, module=module)
    write_human_finalization(module, leftovers, stopped=stopped, done=done)
    return {
        "module": module,
        "rounds": len(rounds),
        "done": done,
        "round_complete": round_complete(last),
        "stopped": stopped,
        "last": last,
        "reports": rounds,
        "human_finalization": leftovers,
    }


def human_finalization(report: dict[str, Any], module: str | None = None) -> list[dict[str, Any]]:
    """机械轮停住后仍未写入知识库的条目。待驱动方改写的语义任务不在此列。"""
    applied = set()
    if module:
        promo_doc = artifacts.read_json_or(paths.promote_path(module), {}) or {}
        for row in promo_doc.get("items") or []:
            if row.get("status") == "applied" and row.get("kind") in ("confirm", "fix", "add"):
                applied.add(str(row.get("case_id") or ""))
    out = []
    seen = set()
    for item in report.get("report_queue") or []:
        reason = str(item.get("reason") or "")
        if reason in (
                "case_fix_cap", "needs_manual_or_add", "needs_add_or_dedupe", "promote_cap"):
            cid = str(item.get("case_id") or "")
            if cid and cid not in seen and cid not in applied:
                seen.add(cid)
                out.append(item)
    return out


def explain_human_item(module: str, item: dict[str, Any],
                       promo: dict[str, Any] | None = None) -> dict[str, Any]:
    """给人读：为什么没有写入、下一步按名和功能项做什么、场景文件在哪。"""
    promo = promo or {}
    cid = str(item.get("case_id") or promo.get("case_id") or "")
    stage = str(item.get("stage_id") or promo.get("stage_id") or "")
    scenario = str(promo.get("scenario_md") or item.get("scenario") or "")
    if not scenario and stage and cid:
        scenario = str(paths.case_scenario(module, stage, cid))
    if scenario and scenario != "场景文件未找到":
        scenario_path = Path(scenario)
        if not scenario_path.is_absolute():
            scenario_path = paths.module_dir(module) / scenario
        try:
            scenario = str(scenario_path.resolve().relative_to(paths.ROOT))
        except ValueError:
            scenario = str(scenario_path)
    reason = str(item.get("reason") or "")
    match = str(item.get("match") or promo.get("kb_match") or "")
    source = str(promo.get("source") or item.get("source") or "")
    kb_ref = str(promo.get("kb_ref") or item.get("kb_ref") or "")
    method = str(item.get("method") or "")
    if reason == "promote_cap":
        why = "本轮已定种条数达到上限，这条还没有写入知识库。"
        decision = "下一次回写再按已定种类写入。说不清功能项则 pending，不写盘。"
    elif reason == "needs_add_or_dedupe" or match == "new":
        why = "脚本不能判断应新增知识库卡，还是复用已有卡。"
        decision = "按名和功能项定种。同名同功能选库里那张，confirm。同名不同功能且本游戏库没有，add，用例维度写成原名：功能项。"
    elif match == "exact" and source != "base":
        why = "派生用例原样沿用所引卡时，再新增会变成正文一样的本游副本。"
        decision = "同名同功能则 confirm，不另开卡。功能项不同且本游戏库没有才 add。"
    elif reason.startswith("method_needs_agent"):
        why = "方法 %s 要改场景。轮内由驱动方继续处理，不中途停下来等人。" % (method or "未写明")
        decision = "连续多轮仍未改通。审核场景要改的内容，并改对应 scenario.md。"
    elif reason == "case_fix_cap":
        why = "该阶用例自修已达上限，继续自动重跑不会再换新方法。"
        decision = "记入报告队列，不挡其余用例。本循环不再换方法重跑。"
    else:
        why = "队列原因是 %s，自动规则没有给出可执行的回写种类。" % (reason or "未写明")
        decision = "决定这条用例的 confirm、fix、add 或继续 pending。"
    if kb_ref:
        why += " 所引知识库卡：%s。" % kb_ref
    return {
        **item,
        "case_id": cid,
        "stage_id": stage,
        "scenario": scenario or "场景文件未找到",
        "why_not_auto": why,
        "decision": decision,
    }


_STOP_TEXT = {
    "settled": "用例已跑完，没有还能自动推进的项",
    "no_progress": "连续多轮没有新进展，列出未写入项后停止",
    "max_rounds": "达到轮次上限",
    "needs_agent": "机械轮停住，待驱动 agent 按 agent-tasks 改场景后继续",
    "prerequisite": "replay-table 的 SO 或环境还没落地，本调用不成一轮",
    "existing_queue": "按当前仍待定的队列整理",
}


def render_human_finalization(module: str, items: list[dict[str, Any]], *,
                              stopped: str, done: bool) -> str:
    lines = [
        "# 未回写条目",
        "",
        "机械轮停住后仍未写入知识库的用例。定种按名和功能项，不在这里等人选择。",
        "",
        "- 模块：`%s`" % module,
        "- 待定条数：%d" % len(items),
        "- 收口情况：%s" % _STOP_TEXT.get(stopped, stopped),
        "- 自动推进是否结束：%s" % ("是" if done else "否"),
        "",
    ]
    if not items:
        lines += ["本轮没有未回写的用例。", ""]
        return "\n".join(lines)
    for item in items:
        lines += [
            "## %s" % (item.get("case_id") or "未写用例"),
            "",
            "- 为什么不能自动处理：%s" % (item.get("why_not_auto") or "未写明"),
            "- 下一步：%s" % (item.get("decision") or "未写明"),
            "- 场景文件：`%s`" % (item.get("scenario") or "场景文件未找到"),
            "",
        ]
    return "\n".join(lines)


def write_human_finalization(module: str, items: list[dict[str, Any]], *,
                             stopped: str, done: bool) -> Path:
    promo_path = paths.promote_path(module)
    promo_doc = artifacts.read_json_or(promo_path, {}) or {}
    promo_by_id = {str(row.get("case_id") or ""): row for row in promo_doc.get("items") or []}
    explained = [explain_human_item(module, item, promo_by_id.get(str(item.get("case_id") or "")))
                 for item in items]
    out = harness_dir(module)
    out.mkdir(parents=True, exist_ok=True)
    path = out / "human-finalization.json"
    artifacts.write_json(path, {
        "schema_version": "xflow-harness-human-finalization/v1",
        "module": module,
        "when": "after_full_run",
        "done": done,
        "stopped": stopped,
        "items": explained,
    })
    artifacts.write_text(out / "human-finalization.md", render_human_finalization(
        module, explained, stopped=stopped, done=done))
    return path
