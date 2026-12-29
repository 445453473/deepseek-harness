# -*- coding: utf-8 -*-
"""波次并行集：线头 → repair | execute（跨游通用）；A⊥B 分席。"""
from __future__ import annotations

from typing import Any

from core.pipeline import ladder_list, state as state_mod

DEFAULT_MAX_POOL = 8


def is_stuck_row(srow: dict[str, Any] | None) -> bool:
    """卡死：pending_human / handed_off / 达 FIX_LIMIT。"""
    row = srow or {}
    return bool(
        row.get("pending_human")
        or row.get("handed_off")
        or int(row.get("fix_attempt") or 0) >= state_mod.FIX_LIMIT
    )


def terminal_stages(
    stages_status: dict[str, dict[str, Any]],
    state_stages: dict[str, dict[str, Any]],
    extra: set[str] | None = None,
) -> set[str]:
    """已终态失败阶（卡死）：作 requires 门控满足，不再独占线头。"""
    out = set(extra or ())
    for sid, st in (stages_status or {}).items():
        if str((st or {}).get("exec") or "") != "failed":
            continue
        if is_stuck_row((state_stages or {}).get(sid)):
            out.add(sid)
    return out


def seat_merge(
    lane_items: list[dict[str, Any]],
    batch_items: list[dict[str, Any]],
    max_pool: int,
) -> list[dict[str, Any]]:
    """A/B 分席：截断前两侧各至少占 1 席（若两边都有 ready），再填剩余，避免饿死。"""
    cap = max(0, int(max_pool))
    if cap == 0:
        return []
    if not batch_items:
        return list(lane_items)[:cap]
    if not lane_items:
        return list(batch_items)[:cap]
    out: list[dict[str, Any]] = []
    # 先各取一侧一头
    out.append(lane_items[0])
    if len(out) < cap:
        out.append(batch_items[0])
    bi, ai = 1, 1
    while len(out) < cap and (bi < len(lane_items) or ai < len(batch_items)):
        if bi < len(lane_items):
            out.append(lane_items[bi])
            bi += 1
            if len(out) >= cap:
                break
        if ai < len(batch_items) and len(out) < cap:
            out.append(batch_items[ai])
            ai += 1
    return out


def build_pool(
    *,
    lanes: list[dict[str, Any]],
    by_id: dict[str, dict[str, Any]],
    stages_status: dict[str, dict[str, Any]],
    state_stages: dict[str, dict[str, Any]],
    waived: set[str],
    runnable: list[str],
    need_fx: list[str],
    need_data: list[str],
    need_draft: list[str],
    need_limits: list[str],
    max_pool: int = DEFAULT_MAX_POOL,
    gap_stages: set[str] | None = None,
    terminal: set[str] | None = None,
) -> dict[str, Any]:
    """线头硬 requires 已满足者 → repair（failed 未耗尽）或 execute（not_run）。

    terminal：卡死阶（exhausted/handed_off/3 波不变）——跳过独占线头，同线后续
    在 requires 仅依赖已终态时放行；依赖卡死 ≠ 上游通过。

    gap_stages：含 new 的缺口阶；截断 wave_pool 时优先于纯 exact 验证阶。
    返回: wave_pool, ready_repair, ready_execute, ready_stages, failed_exhausted, heads
    """
    passed = {s for s, st in stages_status.items() if str((st or {}).get("exec") or "") == "passed"}
    term = terminal_stages(stages_status, state_stages, set(terminal or ()))
    heads = ladder_list.lane_heads(
        lanes, passed, set(waived), by_id=by_id, terminal=term,
    )
    lane_of = {sid: ln.get("lane_id") for ln in lanes for sid in (ln.get("stages") or [])}
    run_set, fx_set = set(runnable), set(need_fx)
    data_set, draft_set, lim_set = set(need_data), set(need_draft), set(need_limits)
    gaps = set(gap_stages or ())

    ready_repair: list[str] = []
    ready_execute: list[str] = []
    # 卡死阶已不在 heads 里，仍须进入 failed_exhausted 供报告/停循环
    failed_exhausted: list[str] = [
        sid for sid in sorted(term)
        if sid in lane_of or sid in (stages_status or {})
    ]
    repairs: list[dict[str, Any]] = []
    executes: list[dict[str, Any]] = []

    for sid in heads:
        st_row = stages_status.get(sid) or {}
        exec_ = str(st_row.get("exec") or "not_run")
        srow = state_stages.get(sid) or {}
        pending_h = bool(srow.get("pending_human"))
        fix_n = int(srow.get("fix_attempt") or 0)
        lid = lane_of.get(sid)
        if exec_ == "failed":
            if sid in term or pending_h or fix_n >= state_mod.FIX_LIMIT or srow.get("handed_off"):
                if sid not in failed_exhausted:
                    failed_exhausted.append(sid)
                continue
            ready_repair.append(sid)
            repairs.append({
                "stage_id": sid, "kind": "repair", "action": "diagnose_fix_rerun",
                "lane_id": lid, "fix_attempt": fix_n,
            })
            continue
        if exec_ in ("passed", "blocked"):
            continue
        if sid in run_set:
            action = "run"
        elif sid in fx_set:
            action = "fixtures"
        elif sid in data_set:
            if sid in draft_set:
                action = "data_draft"
            elif sid in lim_set:
                action = "limits"
            else:
                action = "data_fix"
        else:
            continue
        entry: dict[str, Any] = {
            "stage_id": sid, "kind": "execute", "action": action, "lane_id": lid,
        }
        # 上游卡死后放行：标注，便于报告（不等于上游通过）
        reqs = (by_id.get(sid) or {}).get("requires") or []
        stuck_deps = [r for r in reqs if r in term]
        if stuck_deps:
            entry["note"] = "上游已卡死: %s" % ",".join(stuck_deps)
        ready_execute.append(sid)
        executes.append(entry)

    # repair 先于 execute；execute 内缺口阶（new）优先于纯 exact
    def _exec_key(w: dict[str, Any]) -> tuple[int, int]:
        sid = str(w.get("stage_id") or "")
        return (0 if (not gaps or sid in gaps) else 1, 0)

    executes.sort(key=_exec_key)
    full = repairs + executes
    cap = max(0, int(max_pool))
    wave_pool = full[:cap] if cap else []
    return {
        "heads": list(heads),
        "wave_pool": wave_pool,
        "ready_repair": list(ready_repair),
        "ready_execute": list(ready_execute),
        "ready_stages": list(ready_repair) + list(ready_execute),
        "failed_exhausted": list(failed_exhausted),
        "terminal": sorted(term),
    }


def include_batches(
    pool: dict[str, Any],
    *,
    batch_ids: list[str],
    stages_status: dict[str, dict[str, Any]],
    state_stages: dict[str, dict[str, Any]],
    runnable: list[str],
    need_fx: list[str],
    need_data: list[str],
    need_draft: list[str],
    need_limits: list[str],
    max_pool: int = DEFAULT_MAX_POOL,
    stages_with_not_run: set[str] | None = None,
) -> dict[str, Any]:
    """知识库批次（A）不在 lanes 里。与 B 线分席合并；failed 仍有 case not_run 时派 execute。"""
    lane_items = list(pool.get("wave_pool") or [])
    present = {(w.get("stage_id"), w.get("kind")) for w in lane_items}
    run_set, fx_set = set(runnable), set(need_fx)
    data_set, draft_set, lim_set = set(need_data), set(need_draft), set(need_limits)
    has_nr = set(stages_with_not_run or ())
    extra_repair: list[dict[str, Any]] = []
    extra_execute: list[dict[str, Any]] = []

    def _add_execute(sid: str, action: str) -> None:
        if (sid, "execute") in present:
            return
        if any(w.get("stage_id") == sid and w.get("kind") == "execute" for w in extra_execute):
            return
        extra_execute.append({
            "stage_id": sid, "kind": "execute", "action": action, "lane_id": "kb-batch",
        })
        present.add((sid, "execute"))

    for sid in batch_ids:
        if not sid:
            continue
        st_row = stages_status.get(sid) or {}
        if not st_row:
            continue
        exec_ = str(st_row.get("exec") or "not_run")
        if exec_ in ("passed", "blocked"):
            continue
        srow = state_stages.get(sid) or {}
        stuck = is_stuck_row(srow)
        if exec_ == "failed":
            if stuck:
                exhausted = list(pool.get("failed_exhausted") or [])
                if sid not in exhausted:
                    exhausted.append(sid)
                pool["failed_exhausted"] = exhausted
                # 卡死后仍跑剩余 not_run（用例级）
                if sid in has_nr and sid in run_set:
                    _add_execute(sid, "run")
                continue
            if (sid, "repair") not in present:
                extra_repair.append({
                    "stage_id": sid, "kind": "repair", "action": "diagnose_fix_rerun",
                    "lane_id": "kb-batch", "fix_attempt": int(srow.get("fix_attempt") or 0),
                })
                present.add((sid, "repair"))
            # failed 未耗尽 + 同批仍有 not_run → 同波可派 execute
            if sid in has_nr and sid in run_set:
                _add_execute(sid, "run")
            continue
        # exec == not_run（或其它未终态）
        if sid in run_set:
            action = "run"
        elif sid in fx_set:
            action = "fixtures"
        elif sid in data_set:
            if sid in draft_set:
                action = "data_draft"
            elif sid in lim_set:
                action = "limits"
            else:
                action = "data_fix"
        else:
            continue
        _add_execute(sid, action)

    batch_items = extra_repair + extra_execute
    if not batch_items and not lane_items:
        return pool

    chosen = seat_merge(lane_items, batch_items, max_pool)
    # 空池兜底：仍有 A 候选时至少塞一批
    if not chosen and batch_items:
        chosen = batch_items[:max(0, int(max_pool))]

    pool["wave_pool"] = chosen
    ready_repair = list(pool.get("ready_repair") or [])
    ready_execute = list(pool.get("ready_execute") or [])
    for w in extra_repair:
        if w["stage_id"] not in ready_repair:
            ready_repair.append(w["stage_id"])
    for w in extra_execute:
        if w["stage_id"] not in ready_execute:
            ready_execute.append(w["stage_id"])
    # 也把已选入池的 lane 侧记入 ready（seat 可能裁过）
    for w in chosen:
        sid = w.get("stage_id")
        if not sid:
            continue
        if w.get("kind") == "repair" and sid not in ready_repair:
            ready_repair.append(sid)
        if w.get("kind") == "execute" and sid not in ready_execute:
            ready_execute.append(sid)
    pool["ready_repair"] = ready_repair
    pool["ready_execute"] = ready_execute
    pool["ready_stages"] = ready_repair + [s for s in ready_execute if s not in ready_repair]
    heads = list(pool.get("heads") or [])
    for w in chosen:
        if w.get("stage_id") and w["stage_id"] not in heads:
            heads.append(w["stage_id"])
    pool["heads"] = heads
    return pool


def run_targets(pool: dict[str, Any]) -> list[str]:
    """本波可机械 run / rerun 的阶（action=run 或 diagnose_fix_rerun），保 wave_pool 序。"""
    out = []
    for w in pool.get("wave_pool") or []:
        if w.get("action") in ("run", "diagnose_fix_rerun"):
            sid = w.get("stage_id")
            if sid and sid not in out:
                out.append(sid)
    return out
