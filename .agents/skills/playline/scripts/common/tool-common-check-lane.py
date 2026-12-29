#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# @xc.asset id: tool-common-check-lane
# @layer: tool
# @stage: -
# @profile: -
# @purpose: 检查单端 lane 完成记录；可选 OR 全局 phase
# @owners: tools/common

"""检查 lane_done 记录；--or-phase 允许全局 phase 已推进时通过。"""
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
from bootstrap import workspace_root  # noqa: E402

import argparse
import json
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
CHANGE = workspace_root() / "run" / "change.yaml"
COMMON = Path(__file__).resolve().parent
if str(COMMON) not in sys.path:
    sys.path.insert(0, str(COMMON))
from lane_lib import (  # noqa: E402
    resolve_stage_lane,
    server_analysis_satisfied,
)
from path_guard import assert_under_run  # noqa: E402
from stage_snapshot import snapshot, snapshot_matches  # noqa: E402


def read_change() -> tuple[str, str, str]:
    text = CHANGE.read_text(encoding="utf-8", errors="replace") if CHANGE.is_file() else ""
    game = re.search(r"(?m)^\s*game_id:\s*['\"]?([\w-]+)", text)
    phase = re.search(r"(?m)^\s*phase:\s*['\"]?([\w-]+)", text)
    profile = re.search(r"(?m)^\s*project_profile:\s*['\"]?([\w-]+)", text)
    return (game.group(1) if game else "", phase.group(1) if phase else "",
            profile.group(1) if profile else "")


def profile_lanes(profile: str) -> dict:
    if not profile:
        return {}
    from pack import profile_yaml_path

    path = profile_yaml_path(profile)
    if not path.is_file():
        return {}
    data = yaml.safe_load(path.read_text(encoding="utf-8-sig")) or {}
    return (data.get("common") or {}).get("lanes") or {}


def resolve_lane(stage: str, requested: str, lanes: dict) -> str:
    return resolve_stage_lane(stage, requested, lanes)


def clean_entry(module_dir: Path, stage: str) -> dict:
    path = module_dir / "runtime" / "clean_stale.yaml"
    if not path.is_file():
        return {}
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8-sig")) or {}
    except (OSError, ValueError):
        return {}
    return ((data.get("stages") or {}).get(stage) or {})


def validate_run(module_dir: Path, stage: str) -> tuple[bool, str, str]:
    path = module_dir / "runtime" / "stage_runs" / ("%s.json" % stage)
    if not path.is_file():
        return False, "缺阶段运行记录：%s" % path, ""
    try:
        run = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False, "阶段运行记录不可解析：%s" % path, ""
    if not str(run.get("run_id") or ""):
        return False, "阶段运行记录缺 run_id：%s" % path, ""
    run_lane = str(run.get("lane") or "")
    if run_lane not in ("server", "client", "both"):
        return False, "阶段运行记录 lane 非法：%s" % path, ""
    if run_lane == "client":
        if not run.get("analysis_skipped"):
            return False, "client 阶段运行记录不应伪造分析结果：%s" % path, run_lane
    elif not server_analysis_satisfied(stage, run):
        return False, "阶段运行记录分析未通过：%s" % path, run_lane
    snap = snapshot(module_dir, stage, run_lane)
    if not snapshot_matches(module_dir, run.get("inputs_snapshot") or {}, snap.get("inputs") or {}):
        return False, "阶段输入快照已变化：%s" % path, run_lane
    if not snapshot_matches(module_dir, run.get("artifacts_snapshot") or {}, snap.get("artifacts") or {}):
        return False, "阶段产物快照已变化：%s" % path, run_lane
    return True, "", run_lane


def validate_lane_done(module_dir: Path, stage: str, lane: str, marker: dict) -> tuple[bool, str]:
    path = module_dir / "runtime" / "lane_done" / ("%s.%s.json" % (stage, lane))
    if not path.is_file():
        return False, "缺 lane 完成记录：%s" % path
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False, "lane 完成记录不可解析：%s" % path
    if data.get("status") != "pass" or str(data.get("lane") or "") != lane:
        return False, "lane %s 未通过：%s" % (lane, path)
    if stage in ("blueprint", "land-source") and data.get("gate_passed") is not True:
        return False, "lane %s 聚合闸门未通过：%s" % (lane, path)
    if not str(data.get("run_id") or ""):
        return False, "lane %s 缺运行身份：%s" % (lane, path)
    if stage in ("blueprint", "land-source"):
        tag = ".client" if lane == "client" else ""
        start = module_dir / "runtime" / "stage_runs" / (stage + tag + ".start.json")
        if not start.is_file() and lane == "client":
            start = module_dir / "runtime" / "stage_runs" / (stage + ".start.json")
        try:
            started = json.loads(start.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return False, "lane %s 缺开始记录：%s" % (lane, start)
        if started.get("run_id") != data.get("run_id") or started.get("lane") not in (lane, "both"):
            return False, "lane %s 完成记录不是本轮：%s" % (lane, path)
    event_id = str(marker.get("event_id") or "")
    if event_id and (str(data.get("clean_event_id") or "") != event_id
                     or float(data.get("at") or 0) <= float(marker.get("at") or 0)):
        return False, "lane %s 记录不属于本次清理：%s" % (lane, path)
    snap = snapshot(module_dir, stage, lane)
    if not snapshot_matches(module_dir, data.get("inputs_snapshot") or {}, snap.get("inputs") or {}):
        return False, "lane %s 输入快照已变化：%s" % (lane, path)
    if not snapshot_matches(module_dir, data.get("artifacts_snapshot") or {}, snap.get("artifacts") or {}):
        return False, "lane %s 产物快照已变化：%s" % (lane, path)
    return True, ""


def phase_evidence(module_dir: Path, stage: str, lane: str) -> tuple[bool, str]:
    marker = clean_entry(module_dir, stage)
    if marker:
        return False, "阶段存在 clean_stale 失效标记，不能用旧全局 phase 放行"
    ok, reason, run_lane = validate_run(module_dir, stage)
    if not ok:
        return False, reason
    for wanted in (("server", "client") if lane == "both" else (lane,)):
        path = module_dir / "runtime" / "lane_done" / ("%s.%s.json" % (stage, wanted))
        if path.is_file():
            ok, reason = validate_lane_done(module_dir, stage, wanted, marker)
            if not ok:
                return False, reason
        elif run_lane not in (wanted, "both"):
            return False, "phase 证据未覆盖请求的 %s lane（最后运行记录 lane=%s）" % (wanted, run_lane)
    return True, ""


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", required=True)
    ap.add_argument("--lane", required=True)
    ap.add_argument("--module", default="")
    ap.add_argument("--module-dir", default="")
    ap.add_argument("--or-phase", default="")
    args = ap.parse_args(argv)

    game, phase, profile = read_change()
    module = args.module or game
    if not module:
        print("FAIL 缺 module / change.yaml game_id")
        return 2
    args.lane = resolve_lane(args.stage, args.lane, profile_lanes(profile))
    module_dir = assert_under_run(
        Path(args.module_dir) if args.module_dir else (workspace_root() / "run" / module),
        "--module-dir",
    )

    marker = clean_entry(module_dir, args.stage)
    if args.lane in ("both", "three"):
        lanes = ("server", "client")
    elif args.lane == "test":
        lanes = ()
    elif "," in args.lane:
        lanes = tuple(part.strip() for part in args.lane.split(",") if part.strip() in ("server", "client"))
    else:
        lanes = (args.lane,)
    lane_results = [validate_lane_done(module_dir, args.stage, lane, marker) for lane in lanes]

    if all(ok for ok, _ in lane_results):
        print("OK lane=%s stage=%s" % (args.lane, args.stage))
        return 0
    if args.stage in ("blueprint", "land-source"):
        for ok, reason in lane_results:
            if not ok:
                print("FAIL %s" % reason)
        return 1
    if args.or_phase and phase == args.or_phase:
        ok, reason = phase_evidence(module_dir, args.stage, args.lane)
        if ok:
            print("OK phase=%s（请求 lane=%s 的运行记录与快照有效）" % (phase, args.lane))
            return 0
        print("FAIL phase=%s 但%s" % (phase, reason))
        return 1

    for ok, reason in lane_results:
        if not ok:
            print("FAIL %s" % reason)
            return 2 if "缺 lane" in reason else 1
    print("OK lane=%s stage=%s" % (args.lane, args.stage))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
