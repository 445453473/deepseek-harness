#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# @xc.asset id: tool-common-stage-run
# @layer: tool
# @stage: -
# @profile: -
# @purpose: 记录阶段运行开始/结束、输入与产物快照，供清理后重生成判定
# @owners: tools/common

"""阶段运行记录。

start  在阶段生成开始前记录 run_id / started_at / 清理事件
mark   在生成完成后记录 finished_at / 输入与产物快照。需求和概要另记 analysis_passed；详设和写码的服务端记录不带这栏
"""
from __future__ import annotations

import sys as _xc_sys
from pathlib import Path as _xc_Path
_xc_common = _xc_Path(__file__).resolve()
for _xc_parent in [_xc_common.parent, *_xc_common.parents]:
    _xc_boot = _xc_parent / "common" / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
    _xc_boot = _xc_parent / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
    _xc_boot = _xc_parent / "scripts" / "common" / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
from bootstrap import resolve_workspace_path, workspace_root  # noqa: E402

import argparse
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import yaml

_COMMON = Path(__file__).resolve().parent
if str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
from lane_lib import SERVER_ANALYSIS_OPTIONAL_STAGES, assert_lane_enabled, expand_run_lanes, lane_enabled, resolve_profile_lane  # noqa: E402
from path_guard import assert_under_run  # noqa: E402
from profile_yaml import normalize_profile  # noqa: E402
from stage_snapshot import snapshot, content_hash  # noqa: E402
import flow_log  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
CHANGE = workspace_root() / "run" / "change.yaml"
ANALYSIS = _COMMON / "tool-common-analysis.py"
ANALYSIS_CONFIG = _COMMON / "analysis" / "stages.yaml"
PERF = _COMMON / "tool-common-perf-stats.py"
METRICS = _COMMON / "tool-common-agent-metrics.py"
TIMER = _COMMON / "tool-common-pipeline-timer.py"
STAGE_NUM = {"brief": "1", "contract": "2", "blueprint": "3", "land-source": "4", "replay-table": "5", "accept-build": "6"}


def read_yaml(path: Path) -> dict:
    if not path.is_file():
        return {}
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8-sig")) or {}
    except (OSError, ValueError):
        return {}


def module_dir(raw: str) -> Path:
    if raw:
        p = Path(raw)
        p = p if p.is_absolute() else resolve_workspace_path(raw)
        return assert_under_run(p, "--module-dir")
    change = read_yaml(CHANGE)
    game = str((change.get("game_info") or {}).get("game_id") or "").strip()
    if not game:
        raise SystemExit("FAIL 缺 --module-dir，且 change.yaml 无 game_id")
    return assert_under_run(workspace_root() / "run" / game, "--module-dir")


def run_dir(module: Path) -> Path:
    return module / "runtime" / "stage_runs"


def run_path(module: Path, stage: str, lane: str, suffix: str = "") -> Path:
    client = ".client" if lane == "client" and stage in ("blueprint", "land-source") else ""
    return run_dir(module) / (stage + client + suffix + ".json")


def clean_entry(module: Path, stage: str) -> dict:
    marker = read_yaml(module / "runtime" / "clean_stale.yaml")
    return ((marker.get("stages") or {}).get(stage) or {})


def profile_lanes() -> dict:
    change = read_yaml(CHANGE)
    profile = str(change.get("project_profile") or "").strip()
    if not profile:
        return {}
    data = normalize_profile(
        read_yaml(__import__("pack").profile_yaml_path(profile))
    )
    return data.get("lanes") or {}


def required_lanes(stage: str, lanes: dict) -> set[str]:
    if stage == "brief":
        return {"server"}
    if stage == "contract":
        lane = resolve_profile_lane("auto", lanes)
        return {"server", "client"} if lane == "both" else {lane}
    if stage not in ("blueprint", "land-source", "replay-table", "accept-build"):
        return {"server"}
    lane = resolve_profile_lane("auto", lanes)
    return {"server", "client"} if lane == "both" else {lane}


def has_analysis(stage: str) -> bool:
    """阶段是否在公共分析配置里定义（verify 阶段目前不跑分片分析）。"""
    stages = (read_yaml(ANALYSIS_CONFIG).get("stages") or {})
    return stage in stages


def lanes_of_token(lane: str) -> set[str]:
    """both 是服务端和客户端。three 在记录里代表三端。逗号列表按写出的端。"""
    if lane == "both":
        return {"server", "client"}
    if lane == "three":
        return {"server", "client", "test"}
    if "," in (lane or ""):
        return {part.strip() for part in lane.split(",") if part.strip()}
    return {lane} if lane else set()


def start_covers(started_lane: str, requested: str) -> bool:
    if not started_lane:
        return False
    if started_lane == requested:
        return True
    return lanes_of_token(requested) <= lanes_of_token(started_lane)


def code_sides(lane: str) -> tuple[str, ...]:
    names = lanes_of_token(lane)
    sides = tuple(name for name in ("server", "client") if name in names)
    return sides or ((lane,) if lane else ())


def resolve_lane(stage: str, requested: str, lanes: dict) -> str:
    if requested != "auto":
        if requested == "three" or "," in requested:
            expand_run_lanes(requested, lanes, "blueprint" if stage == "blueprint" else "land-source")
            return requested
        return assert_lane_enabled(lanes, requested)
    if stage == "blueprint" and all(lane_enabled(lanes, name) for name in ("server", "client", "test")):
        return "three"
    required = required_lanes(stage, lanes)
    return "both" if len(required) == 2 else next(iter(required))



def _close_stage_timer(module: Path, stage: str) -> None:
    """mark 记性能前结束本阶段计时，避免 perf_stats 把已交卷阶段记成未完成。"""
    if not TIMER.is_file():
        return
    timer_path = module / "runtime" / "pipeline_timer.json"
    if not timer_path.is_file():
        return
    try:
        data = json.loads(timer_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    stage_num = STAGE_NUM.get(stage, stage)
    steps = data.get("steps") or {}
    open_steps = [key for key, row in steps.items()
                  if str(key).startswith(str(stage_num) + "/") and not (row or {}).get("end")]
    if open_steps:
        return
    rec = (data.get("stages") or {}).get(str(stage_num)) or {}
    if rec.get("end"):
        return
    subprocess.call(
        [sys.executable, str(TIMER), "end", "--module", module.name, "--stage", str(stage_num)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )


def _record_perf(module: Path, stage: str, result: str, note: str = "", step: str = "") -> None:
    """Best-effort 性能统计；失败只告警，不影响阶段返回码。"""
    if not PERF.is_file():
        return
    run_id = ""
    start_path = run_dir(module) / ("%s.start.json" % stage)
    try:
        run_id = str(json.loads(start_path.read_text(encoding="utf-8")).get("run_id") or "")
    except (OSError, ValueError):
        run_id = ""
    label = run_id + (":" + step if run_id and step else "") if run_id else ""
    cmd = [sys.executable, str(PERF), "--module-dir", str(module),
           "--stage", STAGE_NUM.get(stage, stage), "--result", result, "--note", note]
    if label:
        cmd += ["--label", label]
    if step:
        cmd += ["--step", step]
    if run_id:
        cmd += ["--run-id", run_id]
        if METRICS.is_file():
            subprocess.call(
                [sys.executable, str(METRICS), "--module", module.name, "--module-dir", str(module),
                 "--run-id", run_id],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
    try:
        rc = subprocess.call(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if rc != 0:
            print("[WARN] perf-stats 记录失败 rc=%s（不影响阶段）" % rc)
    except OSError as exc:
        print("[WARN] perf-stats 未执行：%s（不影响阶段）" % exc)


def start(args) -> int:
    module = module_dir(args.module_dir)
    lane = resolve_lane(args.stage, args.lane, profile_lanes())
    env_module = os.environ.get("XC_FLOW_MODULE_DIR", "").strip()
    env_pipeline = os.environ.get("XC_FLOW_PIPELINE_ID", "").strip() if env_module and Path(env_module).resolve() == module.resolve() else ""
    requested = getattr(args, "pipeline_id", "") or env_pipeline
    if args.stage != "brief" and not requested:
        requested = flow_log.registered_pipeline(module) or flow_log.indexed_active_pipeline(module)
        if not requested:
            requested = flow_log.new_pipeline_id()
            print("[WARN] 没有主流程记录，已新建流程 %s" % requested, file=sys.stderr)
    entry = clean_entry(module, args.stage)
    selected = code_sides(lane)
    for side in selected:
        done = module / "runtime" / "lane_done" / ("%s.%s.json" % (args.stage, side))
        if done.is_file():
            done.unlink()
    payload = {
        "version": 1,
        "stage": args.stage,
        "lane": lane,
        "module": args.module or module.name,
        "run_id": flow_log.new_pipeline_id(),
        "started_at": time.time(),
        "clean_event_id": str(entry.get("event_id") or ""),
        "clean_at": float(entry.get("at") or 0),
    }
    try:
        pipeline_id = requested or flow_log.new_pipeline_id()
        payload["pipeline_id"] = pipeline_id
        pipeline_id = flow_log.active_pipeline(module, pipeline_id, fresh=args.stage == "brief" and not pipeline_id)
        inputs = getattr(args, "log_inputs", "")
        previous = {}
        for side in code_sides(lane):
            try:
                old = json.loads(run_path(module, args.stage, side, ".start").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if old.get("pipeline_id") == pipeline_id and start_covers(str(old.get("lane") or ""), side):
                previous[side] = old.get("run_id")
        try:
            automatic_inputs, prior = flow_log.collect_stage_lineage(module, pipeline_id, args.stage, lane, previous=previous)
        except (OSError, ValueError, TypeError) as exc:
            print("[WARN] 阶段输入谱系未采集: %s" % exc, file=sys.stderr)
            automatic_inputs, prior = "unknown", {}
        explicit_rerun = getattr(args, "rerun_of", "")
        unique_prior = set(prior.values())
        flow_log.start_stage(module, pipeline_id, args.stage, lane, stage_run_id=payload["run_id"],
                             inputs=json.loads(inputs) if inputs else automatic_inputs,
                             rerun_of=explicit_rerun or (next(iter(unique_prior)) if len(unique_prior) == 1 else ""),
                             rerun_by_lane=prior if not explicit_rerun else None)
    except Exception as exc:
        print("[WARN] 统一日志启动失败: %s" % exc, file=sys.stderr)
        payload["log_status"] = "unavailable"
    path = run_path(module, args.stage, lane, ".start")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if payload.get("pipeline_id") and payload.get("log_status") != "unavailable":
        try:
            flow_log.project_stage(module, payload["pipeline_id"], payload["run_id"])
        except Exception as exc:
            print("[WARN] 流程索引更新失败: %s" % exc, file=sys.stderr)
    print("OK stage-run start stage=%s run=%s" % (args.stage, payload["run_id"]))
    return 0


OPEN_BLOCKER = re.compile(r"状态\s*[:：]\s*(?:blocked|open)", re.I)


def open_blocker_lines(module: Path, stage: str) -> list[str]:
    """blockers.md 中显式标记 `状态: blocked|open` 的条目；未标记的历史文件不误判。"""
    path = module / stage / "runtime" / "blockers.md"
    if not path.is_file():
        return []
    out = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if OPEN_BLOCKER.search(line):
            out.append(line.strip())
    return out


def cross_step_evidence_issues(module: Path, run_id: str) -> list[str]:
    """核对已登记的跨步骤结果及阶段运行身份。"""
    manifest = read_yaml(module / "blueprint/runtime/run_manifest.yaml")
    result = module / "blueprint/runtime/cross_step_result.md"
    if not result.is_file() or not result.read_text(encoding="utf-8-sig").strip():
        return ["缺跨步骤分析结果"]
    if not (manifest.get("artifacts") or {}):
        return ["运行清单缺跨步骤输入登记"]
    if str((manifest.get("meta") or {}).get("run_id") or "") != run_id or not run_id:
        return ["跨步骤结果运行标识不匹配"]
    matches = []
    for raw, expected in (manifest.get("artifacts") or {}).items():
        p = Path(raw)
        candidates = [p] if p.is_absolute() else [workspace_root() / p, ROOT / p, module / p]
        if any(candidate.resolve() == result.resolve() for candidate in candidates):
            matches.append(str(expected))
        target = next((candidate for candidate in candidates if candidate.is_file()), None)
        if target is None or content_hash(target) != str(expected):
            return ["运行清单登记文件缺失或内容已变更：%s" % raw]
    if content_hash(result) not in matches:
        return ["跨步骤结果未登记或内容已变更"]
    if len(manifest.get("artifacts") or {}) < 2:
        return ["跨步骤结果缺输入登记"]
    return []


def mark(args) -> int:
    module = module_dir(args.module_dir)
    lane = resolve_lane(args.stage, args.lane, profile_lanes())
    start_path = run_path(module, args.stage, lane, ".start")
    if (not start_path.is_file() and lane == "client"
            and args.stage in ("blueprint", "land-source")):
        both_start = run_path(module, args.stage, "both", ".start")
        if both_start.is_file():
            start_path = both_start
    if not start_path.is_file():
        print("FAIL 缺阶段开始记录：%s（先跑 start）" % start_path)
        return 2
    started = json.loads(start_path.read_text(encoding="utf-8"))
    if not start_covers(str(started.get("lane") or ""), lane):
        print("FAIL 阶段开始记录 lane 与请求不一致：%s" % start_path)
        return 2
    lanes = lanes_of_token(lane)
    omit_analysis = lane == "server" and args.stage in SERVER_ANALYSIS_OPTIONAL_STAGES
    analysis_skipped = "server" not in lanes or not has_analysis(args.stage)
    analysis_passed = False
    if omit_analysis or args.skip_analysis or analysis_skipped:
        analysis_passed = False
    else:
        proc = subprocess.run(
            [sys.executable, str(ANALYSIS), "check", "--stage", args.stage,
             "--module-dir", str(module), "--gate"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"},
        )
        analysis_passed = proc.returncode == 0
        if not analysis_passed:
            print((proc.stdout or proc.stderr).strip()[-2000:])
    blocked = open_blocker_lines(module, args.stage)
    if args.stage == "blueprint" and "server" in lanes:
        blocked.extend(cross_step_evidence_issues(module, str(started.get("run_id") or "")))
    if blocked and (not getattr(args, "allow_open_blockers", False) or
                    (args.stage == "blueprint" and "server" in lanes)):
        print("FAIL stage-run mark: blockers.md 仍有未关闭项（状态: blocked/open）")
        for line in blocked[:10]:
            print("- " + line)
        return 2

    snap = snapshot(module, args.stage, lane)
    payload = {
        "version": 1,
        "stage": args.stage,
        "lane": lane,
        "module": args.module or module.name,
        "run_id": started.get("run_id"),
        "started_at": float(started.get("started_at") or 0),
        "finished_at": time.time(),
        "clean_event_id": str(started.get("clean_event_id") or ""),
        "clean_at": float(started.get("clean_at") or 0),
        "inputs_snapshot": snap["inputs"],
        "artifacts_snapshot": snap["artifacts"],
    }
    if not omit_analysis:
        payload["analysis_skipped"] = analysis_skipped
        payload["analysis_passed"] = analysis_passed
    if started.get("pipeline_id"):
        payload["pipeline_id"] = started["pipeline_id"]
    sides = code_sides(lane)
    if len(sides) == 2 and args.stage in ("blueprint", "land-source"):
        payload["lane_snapshots"] = {side: snapshot(module, args.stage, side) for side in sides}
    path = run_path(module, args.stage, lane)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    ok = omit_analysis or analysis_skipped or analysis_passed
    if started.get("pipeline_id"):
        flow_log.safe_emit(module, started["pipeline_id"], {
            "event": "stage.marked", "stage_run_id": started.get("run_id"),
            "stage": args.stage, "lane": lane, "status": "passed" if ok else "failed",
             "duration_ms": int((payload["finished_at"] - payload["started_at"]) * 1000),
             "inputs_snapshot": snap["inputs"], "artifacts_snapshot": snap["artifacts"],
             "lane_snapshots": payload.get("lane_snapshots"),
              "capture_status": "partial"})
        try:
            flow_log.project_stage(module, started["pipeline_id"], started["run_id"])
        except Exception as exc:
            print("[WARN] 流程索引更新失败: %s" % exc, file=sys.stderr)
    if omit_analysis:
        analysis_note = "analysis=omit"
    else:
        analysis_note = "analysis_passed=%s analysis_skipped=%s" % (analysis_passed, analysis_skipped)
    print("%s stage-run mark stage=%s run=%s %s"
          % ("OK" if ok else "FAIL", args.stage, payload["run_id"], analysis_note))
    if ok:
        _close_stage_timer(module, args.stage)
    _record_perf(module, args.stage, "success" if ok else "failed", "stage-run mark")
    return 0 if ok else 1



def fail(args) -> int:
    """记录阶段失败/中断到性能统计；不改变原始失败处理。"""
    module = module_dir(args.module_dir)
    result = args.result or "failed"
    note = args.reason or "stage-run fail"
    _record_perf(module, args.stage, result, note, args.step)
    path = run_dir(module) / ("%s.fail.json" % args.stage)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "version": 1,
        "stage": args.stage,
        "module": args.module or module.name,
        "result": result,
        "step": args.step,
        "reason": note,
        "at": time.time(),
    }
    context = flow_log.stage_context(module, args.stage, os.environ.get("XC_FLOW_LANE", ""))
    if context:
        flow_log.safe_emit(module, context["pipeline_id"], {
            "event": "stage.failed", "stage_run_id": context["stage_run_id"],
            "stage": args.stage, "lane": context["lane"], "status": result,
             "step": args.step, "message": note, "capture_status": "partial"})
        try:
            flow_log.project_stage(module, context["pipeline_id"], context["stage_run_id"])
        except Exception as exc:
            print("[WARN] 流程索引更新失败: %s" % exc, file=sys.stderr)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("OK stage-run fail stage=%s result=%s step=%s" % (args.stage, result, args.step or "-"))
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("start", "mark"):
        p = sub.add_parser(name)
        p.add_argument("--stage", required=True)
        p.add_argument("--lane", default="auto")
        p.add_argument("--module", default="")
        p.add_argument("--module-dir", default="")
        p.add_argument("--skip-analysis", action="store_true")
        p.add_argument("--allow-open-blockers", action="store_true")
        p.add_argument("--pipeline-id", default="", help="统一日志的已有流程 ID")
        p.add_argument("--log-inputs", default="", help="实际输入引用 JSON")
        p.add_argument("--rerun-of", default="", help="本阶段重跑关联的运行 ID")
    p = sub.add_parser("fail")
    p.add_argument("--stage", required=True)
    p.add_argument("--module", default="")
    p.add_argument("--module-dir", default="")
    p.add_argument("--result", choices=("failed", "aborted", "partial"), default="failed")
    p.add_argument("--reason", default="")
    p.add_argument("--step", default="")
    args = ap.parse_args(argv)
    if args.cmd == "start":
        return start(args)
    if args.cmd == "mark":
        return mark(args)
    return fail(args)


if __name__ == "__main__":
    raise SystemExit(main())
