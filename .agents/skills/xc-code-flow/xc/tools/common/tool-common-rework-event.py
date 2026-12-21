# -*- coding: utf-8 -*-
"""返工埋点：追加一条 JSONL 事件，供 rework-report 汇总。

用法：
  py -3 tool-common-rework-event.py --module 42324 --stage 2 --kind patch \
      --name "修复 relink kou_pai" --status ok --detail "补 relink+proto 字段"

kind: patch / gate / skip / note
root_cause: requirement / contract / design / code / test / infra
"""

from __future__ import annotations

import argparse
import sys
import os
import time
from pathlib import Path

import flow_log



def _utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass


_utf8_stdio()


def repo_root() -> Path:
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "xc" / "knowledge").is_dir() or (parent / "opencode.json").is_file():
            return parent
    return here.parents[3]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--module", required=True)
    ap.add_argument("--stage", required=True, choices=("1", "2", "3", "4"))
    ap.add_argument("--kind", required=True, choices=("patch", "gate", "skip", "note"))
    ap.add_argument("--name", required=True)
    ap.add_argument("--status", choices=("ok", "fail"), default="ok")
    ap.add_argument("--detail", default="")
    ap.add_argument(
        "--root-cause",
        choices=("requirement", "contract", "design", "code", "test", "infra"),
        default="",
        help="返工根因；缺省不填，兼容旧事件",
    )
    ap.add_argument("--domain", default="", help="业务域，如 flow/settle/config/relink")
    ap.add_argument("--owner", default="", help="返工归属（文件/符号/闸门项），用于同根因轮次统计")
    ap.add_argument("--run-id", default="", help="阶段运行标识")
    ap.add_argument("--limit", type=int, default=None, help="显式同根因复检上限")
    ap.add_argument("--across-runs", action="store_true",
                    help="按 stage+owner 跨运行累计 gate 轮次（默认按 run_id）")
    ap.add_argument("--repair-id", default="", help="调用方指定的修复链标识")
    ap.add_argument("--trigger-event-id", default="", help="触发检查事件标识")
    ap.add_argument("--previous-event-id", default="", help="上一轮事件标识")
    ap.add_argument("--round", type=int, default=None, help="调用方指定的修复轮次")
    ap.add_argument("--file", action="append", default=[], help="实际修改的文件，可重复")
    ap.add_argument("--report", default="", help="检查或复检报告路径")
    ap.add_argument("--event-id", default="", help="调用方指定的事件标识")
    ap.add_argument("--phase", choices=("trigger", "execute", "recheck", "finish"), default="", help="修复链阶段")
    args = ap.parse_args()

    common = Path(__file__).resolve().parent
    if str(common) not in sys.path:
        sys.path.insert(0, str(common))
    from bootstrap import workspace_root
    path = workspace_root() / "xtemp" / args.module / "runtime" / "rework_events.jsonl"
    if args.kind == "gate" and (not args.owner.strip() or not args.run_id.strip()):
        print("FAIL gate 事件须提供 owner 与 run-id", file=sys.stderr)
        return 2
    path.parent.mkdir(parents=True, exist_ok=True)
    rec = {
        "ts": time.time(),
        "stage": args.stage,
        "kind": args.kind,
        "name": args.name,
        "status": args.status,
        "detail": args.detail,
        "root_cause": args.root_cause,
        "domain": args.domain,
        "owner": args.owner,
        "run_id": args.run_id,
    }
    for key, value in (("repair_id", args.repair_id), ("trigger_event_id", args.trigger_event_id),
                       ("previous_event_id", args.previous_event_id), ("round", args.round),
                       ("files", args.file), ("report", args.report),
                       ("event_id", args.event_id), ("phase", args.phase)):
        if value not in (None, "", []):
            rec[key] = value
    module_dir = workspace_root() / "xtemp" / args.module
    env_module = os.environ.get("XC_FLOW_MODULE_DIR", "").strip()
    same_module = bool(env_module and Path(env_module).resolve() == module_dir.resolve())
    pipeline_id = os.environ.get("XC_FLOW_PIPELINE_ID", "").strip() if same_module else ""
    stage_name = {"1": "1-spec", "2": "2-arch", "3": "3-design", "4": "4-code"}[args.stage]
    ctx = flow_log.stage_context(module_dir, stage_name, os.environ.get("XC_FLOW_LANE", "") if same_module else "")
    env_stage_run = os.environ.get("XC_FLOW_STAGE_RUN_ID", "").strip() if same_module else ""
    env_stage = os.environ.get("XC_FLOW_STAGE", "").strip() if same_module else ""
    matching = bool(ctx and pipeline_id == ctx.get("pipeline_id") and env_stage_run == ctx.get("stage_run_id")
                    and env_stage == stage_name and (not args.run_id or args.run_id == env_stage_run))
    if matching:
        ctx["task_id"] = os.environ.get("XC_FLOW_TASK_ID") or None
        ctx["repair_id"] = os.environ.get("XC_FLOW_REPAIR_ID") or None
    try:
        if args.phase and not rec.get("repair_id"):
            if args.phase == "trigger":
                rec["repair_id"] = flow_log.new_id()
            elif args.trigger_event_id:
                pipeline = flow_log.pipeline_for_stage_run(module_dir, stage_name, args.run_id) if args.run_id else ctx.get("pipeline_id", "")
                rows, errors = flow_log.read_events(module_dir, pipeline) if pipeline else ([], [])
                if errors:
                    raise ValueError("修复链日志损坏")
                matching_trigger = [row for row in rows if row.get("event_id") == args.trigger_event_id
                                    and row.get("event") == "repair.recorded" and row.get("repair_id")]
                if len(matching_trigger) != 1:
                    raise ValueError("修复链触发事件不存在或不唯一")
                rec["repair_id"] = matching_trigger[0]["repair_id"]
            else:
                raise ValueError("修复链缺 repair-id 或 trigger-event-id")
        limit = args.limit if args.kind == "gate" else None
        flow_log.append_rework(module_dir, rec, limit=limit,
                               across_runs=bool(args.kind == "gate" and args.across_runs),
                               context=ctx)
    except ValueError as exc:
        print("FAIL %s" % exc, file=sys.stderr)
        return 1 if "上限" in str(exc) else 2
    print("OK event kind=%s name=%s%s -> %s" % (args.kind, args.name,
          (" repair_id=" + rec["repair_id"]) if rec.get("repair_id") else "", path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
