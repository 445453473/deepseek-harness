# -*- coding: utf-8 -*-
"""RepairAttempt：失败修复统一接口（diagnosis → 选招 → 执行）。

契约（唯一选招/分流 home；harness 只编排与机械 CLI）：
- 输入：case_id / stage_id / failure_class / fix_attempt /（可选）defect_id、prior_hits
- 输出：attempt 字典；execute 后带 executor ∈ {mechanical, needs_agent, queue, fixcode, none}
- 程序类不改 SO → handoff_program（附 suggested_methods 供移交 fixcode）
- 用例类：METHODS × experience 选招 → 机械 CLI 或 needs_agent/queue

真源方法序：`scripts/test-harness/experience-playbook.md`（改序须双改 + pressure 测试）。
"""
from __future__ import annotations

from typing import Any

from core.pipeline import state as state_mod

# 本管线不改 SO：程序类只汇总 → 移交 `skills/playline/fixcode`
PROGRAM_DEFECT_CLASSES = frozenset({"implementation_defect", "server_defect"})
# 本管线可自修：造数/场景/继承映射
CASE_SELF_FIX_CLASSES = frozenset({"case_defect", "inherit_conflict"})

# 与 experience-playbook.md 对齐
METHODS: dict[str, list[str]] = {
    "case_defect": [
        "limits-align", "scenario-delta", "encode-budget", "safe-pad", "settlement-row",
        "hu-prereq", "assert-skip", "kb-ref-resync", "based-on-chain", "narrow-scope",
    ],
    "implementation_defect": [
        "localize-diff", "rerun-same", "so-formal", "seat-window", "config-key",
        "gang-draw", "multi-hu", "regression-slice", "peer-green", "defect-escalate",
    ],
    "inherit_conflict": ["base-exclude", "base-rehang", "derived-fix", "queue-report"],
    "server_defect": ["defect-id", "evidence-pack", "skip-continue"],
    "unsupported": ["mark-blocked", "waive-design", "queue-report"],
}

# method → 机械动作；未列出 = needs_agent
METHOD_ACTIONS: dict[str, str] = {
    "kb-ref-resync": "data_draft_force",
    "based-on-chain": "diverge_cross_stage",
    "settlement-row": "fixtures_regen",
    "encode-budget": "fixtures_regen",
    "safe-pad": "fixtures_regen",
    "rerun-same": "run_stage",
    "so-formal": "run_stage",
    "regression-slice": "run_stage",
    "queue-report": "queue",
    "skip-continue": "queue",
    "narrow-scope": "needs_agent",
    "defect-escalate": "queue",
    "base-exclude": "needs_agent",
    "base-rehang": "needs_agent",
    "derived-fix": "needs_agent",
    "mark-blocked": "needs_agent",
    "waive-design": "needs_agent",
    "defect-id": "queue",
    "evidence-pack": "queue",
}


def is_program_defect(cls: str | None) -> bool:
    return str(cls or "") in PROGRAM_DEFECT_CLASSES


def is_case_self_fix(cls: str | None) -> bool:
    """用例/管线侧可自修。未定类暂走自修路径（Agent 须尽快 diagnosis），永不默认改 SO。"""
    c = str(cls or "")
    if c in PROGRAM_DEFECT_CLASSES:
        return False
    return c in CASE_SELF_FIX_CLASSES or c in ("", "(unset)")


def pick_method(cls: str, attempt: int, prior: dict[str, list[str]] | None = None) -> str | None:
    base = list(METHODS.get(cls) or [])
    if not base:
        return None
    ordered: list[str] = []
    for m in (prior or {}).get(cls) or []:
        if m in base and m not in ordered:
            ordered.append(m)
    for m in base:
        if m not in ordered:
            ordered.append(m)
    if attempt < 0:
        attempt = 0
    return ordered[attempt] if attempt < len(ordered) else ordered[-1]


def method_action(method: str | None) -> str:
    if not method:
        return "needs_agent"
    return METHOD_ACTIONS.get(method, "needs_agent")


def _normalize_class(failure_class: str | None) -> str:
    fcls = str(failure_class or "").strip()
    return fcls if fcls else "(unset)"


def plan_attempt(
    *,
    case_id: str,
    stage_id: str,
    failure_class: str | None,
    fix_attempt: int = 0,
    defect_id: str | None = None,
    prior_hits: dict[str, list[str]] | None = None,
    method_offset: int = 0,
) -> dict[str, Any]:
    """由 diagnosis/state 上行分类 → 下一步动作（不执行）。"""
    fcls = _normalize_class(failure_class)
    base: dict[str, Any] = {
        "case_id": case_id,
        "stage_id": stage_id,
        "failure_class": fcls,
        "fix_attempt": int(fix_attempt or 0),
        "fix_limit": state_mod.FIX_LIMIT,
        "defect_id": defect_id or "",
        "method": None,
        "mechanical": None,
        "action": "skip_continue",
        "executor": "none",
        "reason": "",
    }

    if is_program_defect(fcls if fcls != "(unset)" else ""):
        suggested = list(METHODS.get(fcls) or [])
        base.update({
            "action": "handoff_program",
            "executor": "fixcode",
            "reason": "program_defect",
            "suggested_methods": suggested,
            "note": "移交 skills/playline/fixcode；用例保留复验",
        })
        return base

    if fcls == "unsupported":
        method = pick_method("unsupported", int(fix_attempt or 0) + int(method_offset or 0), prior_hits)
        mech = method_action(method)
        base.update({
            "method": method,
            "mechanical": mech,
            "action": "retry_with_method" if mech != "queue" else "skip_continue",
            "executor": "queue" if mech == "queue" else (
                "needs_agent" if mech == "needs_agent" else "mechanical"
            ),
            "reason": "unsupported",
        })
        return base

    if int(fix_attempt or 0) >= state_mod.FIX_LIMIT and fcls in ("case_defect", "(unset)"):
        base.update({
            "action": "skip_continue",
            "executor": "none",
            "reason": "case_fix_cap",
        })
        return base

    pick_cls = fcls if fcls != "(unset)" else "case_defect"
    method = pick_method(pick_cls, int(fix_attempt or 0) + int(method_offset or 0), prior_hits)
    if method is None:
        base.update({
            "action": "skip_continue",
            "executor": "none",
            "reason": "unknown_class",
        })
        return base

    mech = method_action(method)
    base.update({
        "method": method,
        "mechanical": mech,
        "action": "retry_with_method",
        "executor": (
            "mechanical" if mech not in ("needs_agent", "queue")
            else ("queue" if mech == "queue" else "needs_agent")
        ),
        "reason": "",
    })
    return base


def execute_attempt(
    module: str,
    attempt: dict[str, Any],
    *,
    dry_run: bool = False,
) -> dict[str, Any]:
    """执行已规划的 attempt；非机械类不调 CLI。"""
    # 懒导入：避免与 harness 编排层循环依赖
    from core.pipeline import harness

    out = dict(attempt)
    action = attempt.get("action")
    if action == "handoff_program":
        out.update({"ok": False, "detail": "handoff_only"})
        return out
    if action != "retry_with_method":
        out.update({"ok": False, "detail": action or "skipped"})
        return out

    mech = attempt.get("mechanical") or method_action(attempt.get("method"))
    if mech in ("needs_agent", "queue"):
        out.update({
            "ok": False,
            "executor": "queue" if mech == "queue" else "needs_agent",
        })
        if not out.get("detail"):
            out["detail"] = "non_mechanical"
        return out

    result = harness.apply_method(
        module,
        str(attempt["case_id"]),
        str(attempt["stage_id"]),
        attempt.get("method"),
        dry_run=dry_run,
    )
    out.update(result)
    if result.get("executor") not in ("needs_agent", "queue"):
        out["executor"] = "mechanical"
    return out
