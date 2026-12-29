# -*- coding: utf-8 -*-
"""case-advance：按 progress 编排 env → so-prep → …；决策不进本模块。"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from core import artifacts, paths
from core.pipeline import flow


STEPS = (
    (1, "env", "1-test-env-skill"),
    (2, "so_prep", "2-test-so-prep-skill"),
    (3, "data", "3-test-data-skill"),
    (4, "fixtures", "4-test-fixture-skill"),
    (5, "run", "5-test-run-skill"),
    (6, "fixed", "6-test-fixed-skill"),
    (7, "kb_evolve", "7-test-kb-evolve-skill"),
)


def _empty_progress(mode: str = "advance") -> dict[str, Any]:
    return {
        "schema_version": "xflow-test-progress",
        "mode": mode,
        "plan_sha256": "",
        "lanes_sha256": "",
        "wave_index": 0,
        "last_failure_fingerprint": None,
        "unchanged_waves": 0,
        "cursor": {},
        "step": 1,
        "completed": [],
        "blocked": None,
        "resume_at": None,
        "env": None,
        "last_wave_pool": [],
    }


def load_progress(module: str) -> dict[str, Any]:
    path = paths.progress_path(module)
    doc = artifacts.read_json_or(path, None)
    if not isinstance(doc, dict):
        return _empty_progress()
    base = _empty_progress(str(doc.get("mode") or "advance"))
    base.update(doc)
    return base


def save_progress(module: str, doc: dict[str, Any]) -> Path:
    artifacts.write_json(paths.progress_path(module), doc)
    artifacts.write_json(paths.verify_runtime(module, "progress.json"), doc)
    return paths.progress_path(module)


def _plan_sha(module: str) -> str:
    order = paths.design_runtime(module, "5-plan", "order.yaml")
    return artifacts.sha256_file(order) if order.is_file() else ""


def _lanes_sha(module: str) -> str:
    lanes = paths.design_runtime(module, "5-plan", "lanes.yaml")
    return artifacts.sha256_file(lanes) if lanes.is_file() else ""


def _sync_wave_snapshot(module: str, progress: dict[str, Any], status: dict[str, Any]) -> None:
    """从 check.schedule 刷波次快照（last_wave_pool / fingerprint）；编排环可另写 wave_index。"""
    sch = status.get("schedule") or {}
    pool = list(sch.get("wave_pool") or [])
    progress["last_wave_pool"] = pool
    progress["lanes_sha256"] = _lanes_sha(module) or progress.get("lanes_sha256") or ""
    repair = list(sch.get("ready_repair") or [])
    exhausted = list(sch.get("failed_exhausted") or [])
    fp = "|".join(sorted(repair)) + "#" + "|".join(sorted(exhausted))
    prev = progress.get("last_failure_fingerprint")
    if fp and fp == (prev or ""):
        progress["unchanged_waves"] = int(progress.get("unchanged_waves") or 0) + 1
    else:
        progress["last_failure_fingerprint"] = fp or None
        progress["unchanged_waves"] = 1 if fp else 0
    if pool or repair:
        progress["wave_index"] = int(progress.get("wave_index") or 0) + 1


def ensure_so_prep(module: str, game_id: str) -> dict[str, Any]:
    """步2：要求 replay-table/2-so/ 已有 debug Logic .so；不在此编译（归 so-prep）。"""
    paths.migrate_legacy_so(module)
    path = paths.authority_debug_so(module, game_id)
    if path is None or not path.is_file():
        raise flow.FlowError(
            "缺 2-so debug SO：%s；先跑 cli.py so-prep / 2-test-so-prep" % paths.so_dir(module))
    return {"game_id": game_id, "path": str(path), "debug": True, "built_at": ""}


def _env_is_placeholder(doc: dict[str, Any]) -> bool:
    items = doc.get("items") or []
    return any(
        isinstance(item, dict) and str(item.get("id") or "") == "bootstrap"
        for item in items
    )


def env_recorded_pass(module: str) -> bool:
    """1-env 已有实检 pass。缺文件、占位或未过都是 false，不抛错。"""
    try:
        ensure_env(module)
    except flow.FlowError:
        return False
    return True


def ensure_env(module: str) -> dict[str, Any]:
    """步1：只认 1-env 实检结果；缺 status / 占位 / replay_ready 未过不得推进。"""
    status_path = paths.env_status(module)
    report = paths.env_dir(module) / "report.md"
    if not status_path.is_file() or not report.is_file():
        # 兼容旧 2-env 产物（只读一次提示迁路径）
        legacy_status = paths.env_status_legacy(module)
        legacy_report = paths.env_dir_legacy(module) / "report.md"
        if legacy_status.is_file() and legacy_report.is_file():
            status_path, report = legacy_status, legacy_report
        else:
            raise flow.FlowError(
                "环境验收未完成：缺 %s 或 %s；先跑 1-test-env-skill"
                % (paths.env_status(module), paths.env_dir(module) / "report.md")
            )
    doc = artifacts.read_json(status_path) or {}
    if _env_is_placeholder(doc):
        raise flow.FlowError("环境验收仍是占位 pass：%s；先跑 1-test-env-skill 实检" % status_path)
    if doc.get("status") != "pass":
        raise flow.FlowError("环境验收未过：%s" % status_path)
    if doc.get("replay_ready") == "fail":
        raise flow.FlowError("回放通道未过：%s；先 fixcode 再 env" % status_path)
    return {
        "status": "pass",
        "report": str(report.relative_to(paths.module_dir(module))),
        "so_action": doc.get("so_action"),
    }


def advance(module: str, mode: str = "advance") -> dict[str, Any]:
    """最小可跑编排：刷新 progress，强制 env → so-prep，返回下一步提示。"""
    if mode not in ("advance", "rerun_all", "done"):
        raise flow.FlowError("mode 须为 advance|rerun_all|done")
    from core.pipeline import gates
    ctx = gates.Ctx(module)
    game_id = str(ctx.module_doc.get("target_game") or module)
    progress = load_progress(module)
    if mode == "rerun_all":
        progress = _empty_progress("rerun_all")
    elif mode == "done":
        progress["mode"] = "done"
        save_progress(module, progress)
        return {"module": module, "mode": "done", "step": 7, "next": None, "progress": progress}

    progress["mode"] = mode
    progress["plan_sha256"] = _plan_sha(module) or progress.get("plan_sha256") or ""
    progress["blocked"] = None
    completed = list(progress.get("completed") or [])

    env = ensure_env(module)
    progress["env"] = env
    progress["step"] = max(int(progress.get("step") or 1), 2)
    if "env" not in completed:
        completed.append("env")

    so = ensure_so_prep(module, game_id)
    progress["step"] = max(int(progress.get("step") or 2), 3)
    if "so_prep" not in completed:
        completed.append("so_prep")
    progress["completed"] = completed

    try:
        status = flow.check(module)
    except Exception as exc:  # noqa: BLE001
        status = {"gates": {}, "verify_gates": {}, "check_error": str(exc)[:200]}
    _sync_wave_snapshot(module, progress, status)
    next_step = None
    for num, key, skill in STEPS:
        if key in (progress.get("completed") or []):
            continue
        next_step = {"step": num, "id": key, "skill": skill}
        progress["step"] = num
        progress["resume_at"] = {"step": num, "id": key}
        break
    if not next_step:
        progress["mode"] = "done"
        progress["step"] = 7
    save_progress(module, progress)
    return {
        "module": module,
        "mode": progress["mode"],
        "so": so,
        "env": env,
        "step": progress["step"],
        "next": next_step,
        "gates": status.get("gates"),
        "verify_gates": status.get("verify_gates"),
        "progress": progress,
    }
