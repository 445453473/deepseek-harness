#!/usr/bin/env python3
"""@purpose 统一流程日志命令；仅记录调用方提供的事实。"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import uuid
from pathlib import Path

import flow_log

for stream in (sys.stdout, sys.stderr):
    try:
        stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    except (AttributeError, ValueError):
        pass


def main(argv=None):
    parser = argparse.ArgumentParser(description="统一流程日志")
    parser.add_argument("action", choices=("pipeline-start", "stage-start", "task-start", "task-finish", "wave-start", "wave-end", "emit", "emit-batch", "show", "summary", "report", "list", "output", "capture-output", "audit", "recover", "import-workflow", "sync-workflow", "sync-workflows", "sync-dsh", "index", "refresh-stage-index", "diagnostics"))
    parser.add_argument("--module-dir", required=True)
    parser.add_argument("--pipeline-id", default="")
    parser.add_argument("--stage-run-id", default="")
    parser.add_argument("--stage", default="")
    parser.add_argument("--lane", default="")
    parser.add_argument("--runner", default="main")
    parser.add_argument("--name", default="")
    parser.add_argument("--task-id", default="")
    parser.add_argument("--status", default="")
    parser.add_argument("--channel", choices=("stdout", "stderr"), default="stdout")
    parser.add_argument("--parent-task-id", default="")
    parser.add_argument("--rerun-of", default="")
    parser.add_argument("--data", default="{}", help="事件或输入的 JSON 对象")
    parser.add_argument("--stdin", action="store_true", help="从标准输入读取 JSON 对象")
    parser.add_argument("--defer-recovery", action="store_true", help="由调用方后台恢复暂存")
    parser.add_argument("--observations", action="store_true", help="以独立事件文件记录观测")
    parser.add_argument("--workflow-run-id", default="")
    parser.add_argument("--workflow-root", default="", help="Workflow 运行记录目录")
    parser.add_argument("--wave-id", default="")
    parser.add_argument("--session-id", default="")
    args = parser.parse_args(argv)
    try:
        root = Path(args.module_dir).resolve()
        if not root.is_dir():
            raise ValueError("模块目录不存在")
        if args.action == "capture-output":
            context = {"XC_FLOW_MODULE_DIR": str(root), "XC_FLOW_PIPELINE_ID": args.pipeline_id,
                       "XC_FLOW_STAGE_RUN_ID": args.stage_run_id, "XC_FLOW_STAGE": args.stage,
                       "XC_FLOW_LANE": args.lane, "XC_FLOW_TASK_ID": args.task_id}
            flow_log.capture_stream(context, sys.stdin.buffer, args.channel)
            return 0
        if args.action == "index":
            print("已索引阶段运行：%d" % flow_log.rebuild_index(root))
            return 0
        if args.action == "refresh-stage-index":
            refreshed = flow_log.refresh_stage_log_index(root, args.pipeline_id, args.stage_run_id, args.stage)
            if refreshed is not None:
                print(refreshed)
            return 0
        if args.action == "sync-dsh":
            written = flow_log.sync_dsh_tasks(root, args.pipeline_id, args.stage_run_id)
            flow_log.project_stage(root, args.pipeline_id, args.stage_run_id)
            print("已同步 DSH 会话任务：%d" % written)
            return 0
        data = json.loads(sys.stdin.buffer.read().decode("utf-8") if args.stdin else args.data)
        if not isinstance(data, dict):
            raise ValueError("data 必须是 JSON 对象")
        if args.action == "list":
            listing = flow_log.list_pipelines(root)
            print(json.dumps(listing, ensure_ascii=False, indent=2))
            return 1 if any(row["errors"] for row in listing) else 0
        if args.action == "diagnostics":
            report = flow_log.diagnostics_summary(root, args.pipeline_id)
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return 1 if report["errors"] else 0
        if args.action == "pipeline-start":
            result = flow_log.start_pipeline(root, args.pipeline_id)
        elif args.action == "stage-start":
            result = flow_log.start_stage(root, args.pipeline_id, args.stage, args.lane or "shared",
                                          inputs=data.get("inputs"), rerun_of=args.rerun_of,
                                          stage_run_id=args.stage_run_id)
        elif args.action == "task-start":
            result = flow_log.start_task(root, args.pipeline_id, args.stage_run_id, args.lane or "shared",
                                         args.runner, args.name, args.parent_task_id)
        elif args.action == "task-finish":
            result = flow_log.finish_task(root, args.pipeline_id, args.stage_run_id, args.task_id,
                                          args.status or "unknown", duration_ms=data.get("duration_ms"),
                                          message=data.get("message", ""), extra=data.get("extra"))
        elif args.action in ("wave-start", "wave-end"):
            args.pipeline_id = args.pipeline_id or os.environ.get("XC_FLOW_PIPELINE_ID", "")
            args.stage_run_id = args.stage_run_id or os.environ.get("XC_FLOW_STAGE_RUN_ID", "")
            args.task_id = args.task_id or os.environ.get("XC_FLOW_TASK_ID", "")
            args.stage = args.stage or os.environ.get("XC_FLOW_STAGE", "")
            args.lane = args.lane or os.environ.get("XC_FLOW_LANE", "")
            if not args.pipeline_id:
                raise ValueError("波次缺少流程 ID")
            wave = flow_log._valid(args.wave_id) if args.wave_id else (flow_log.new_pipeline_id() if args.action == "wave-start" else "")
            missing = [flag for flag, value in (
                ("--stage-run-id", args.stage_run_id),
                ("--task-id", args.task_id),
                ("--session-id", args.session_id),
                ("--wave-id", wave),
            ) if not value]
            if missing:
                raise ValueError("波次缺少 " + "、".join(missing) + "。wave-start 可不传 --wave-id，由命令生成并打印；wave-end 必须传刚返回的 ID。参数必须写在本条 py 命令上，不能写到下一条命令后面")
            args.session_id = flow_log._valid(args.session_id)
            flow_log.emit_or_spool(root, args.pipeline_id, {"event": "wave.started" if args.action == "wave-start" else "wave.finished",
                "wave_id": wave, "stage_run_id": flow_log._valid(args.stage_run_id), "task_id": flow_log._valid(args.task_id),
                "session_id": args.session_id or None, "stage": args.stage or None, "lane": args.lane or None, "name": args.name or None})
            result = wave
        elif args.action == "emit":
            result = flow_log.emit_or_spool(root, args.pipeline_id, data)
        elif args.action == "emit-batch":
            events = data.get("events")
            if not isinstance(events, list) or not all(isinstance(event, dict) for event in events):
                raise ValueError("events 必须是事件对象数组")
            queue = data.get("diagnostics")
            if isinstance(queue, dict) and isinstance(queue.get("queue_wait_ms"), (int, float)) and not isinstance(queue.get("queue_wait_ms"), bool):
                try:
                    flow_log.diagnostic(flow_log.log_dir(root, args.pipeline_id), "queue", "observed",
                                        wait_ms=max(0, queue["queue_wait_ms"]), stage=queue.get("stage"))
                except Exception:
                    pass
            events = [{**event, "event_id": event.get("event_id") or uuid.uuid4().hex} for event in events]
            recovery_needed = False
            try:
                result = (flow_log.write_observations(root, args.pipeline_id, events) if args.observations
                          else flow_log.emit_many(root, args.pipeline_id, events, timeout=0.5))
                pending = flow_log.pending_dir(root, args.pipeline_id)
                queue_dir = flow_log._internal_dir(flow_log.log_dir(root, args.pipeline_id)) / ".queue"
                if args.defer_recovery and ((pending.is_dir() and next(pending.glob("*.json"), None)) or
                                            (queue_dir.is_dir() and next(queue_dir.glob("*.json"), None))):
                    recovery_needed = True
                elif pending.is_dir() and next(pending.glob("*.json"), None):
                    try:
                        recovered = flow_log._recover_events(root, args.pipeline_id, limit=100, timeout=30)
                        if recovered["errors"]:
                            print("[WARN] 日志暂存恢复失败: %s" % recovered["errors"][0], file=sys.stderr)
                        elif next(flow_log.pending_dir(root, args.pipeline_id).glob("*.json"), None):
                            print("[WARN] 日志暂存恢复延后：仍有待恢复事件", file=sys.stderr)
                    except (OSError, ValueError) as exc:
                        print("[WARN] 日志暂存恢复延后: %s" % exc, file=sys.stderr)
            except flow_log.QueuePending:
                result = [event["event_id"] for event in events]
                if args.defer_recovery:
                    recovery_needed = True
                else:
                    recovered = flow_log.recover_events(root, args.pipeline_id, timeout=30, rebuild_index=True)
                    if recovered["errors"]:
                        print("[WARN] 日志队列恢复失败: %s" % recovered["errors"][0], file=sys.stderr)
                    elif flow_log.pending_events(root, args.pipeline_id):
                        print("[WARN] 日志队列恢复延后：仍有待恢复事件", file=sys.stderr)
            except Exception as exc:
                print("[WARN] 批量日志写入失败，逐条写入或暂存: %s" % exc, file=sys.stderr)
                recovery_needed = True
                result = []
                for event in events:
                    try:
                        flow_log.spool_event(root, args.pipeline_id, event)
                        result.append(event["event_id"])
                    except Exception as spool_exc:
                        print("[WARN] 日志暂存失败: %s" % spool_exc, file=sys.stderr)
                        result.append(flow_log.emit_or_spool(root, args.pipeline_id, event))
            if args.defer_recovery:
                print(json.dumps({"ids": result, "recovery_needed": recovery_needed}, ensure_ascii=False))
                return 0
        elif args.action == "import-workflow":
            run_id = flow_log._valid(args.workflow_run_id)
            workflow_root = Path(args.workflow_root).resolve(strict=True)
            run = json.loads((workflow_root / "runs" / (run_id + ".json")).read_text(encoding="utf-8"))
            journal = json.loads((workflow_root / "journal" / (run_id + ".json")).read_text(encoding="utf-8"))
            flow_log.import_workflow(root, args.pipeline_id, args.stage_run_id, run_id, run, journal)
            result = run_id
        elif args.action == "sync-workflow":
            workflow_root = Path(args.workflow_root).resolve(strict=True)
            try:
                flow_log.sync_workflow(root, args.pipeline_id, args.workflow_run_id, workflow_root)
            except FileNotFoundError:
                # 运行记录还没写出来。轮询下一次再同步，不把缺文件记成失败。
                return 0
            result = args.workflow_run_id
        elif args.action == "sync-workflows":
            workflow_root = Path(args.workflow_root).resolve(strict=True)
            errors = flow_log.sync_linked_workflows(root, args.pipeline_id, workflow_root)
            print(json.dumps({"errors": errors}, ensure_ascii=False))
            return 1 if errors else 0
        elif args.action == "audit":
            findings = flow_log.audit_links(root, args.pipeline_id)
            print(json.dumps({"findings": findings}, ensure_ascii=False, indent=2))
            return 1 if findings else 0
        elif args.action == "recover":
            # 服务端和客户端共用一条队列。后台恢复等到当前写入结束，不把另一端占着写锁当成恢复失败。
            deadline = time.monotonic() + 35.0
            while True:
                try:
                    result = flow_log.recover_events(root, args.pipeline_id, limit=100, timeout=30,
                                                     rebuild_index=True)
                except OSError as exc:
                    result = {"recovered": 0, "errors": [str(exc)]}
                if not result["errors"] and not flow_log.pending_events(root, args.pipeline_id):
                    break
                if time.monotonic() >= deadline:
                    break
                time.sleep(0.2)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            remaining = flow_log.pending_events(root, args.pipeline_id)
            if result["errors"]:
                print("日志暂存恢复失败: %s" % result["errors"][0], file=sys.stderr)
            elif remaining:
                print("日志暂存恢复未完成：仍有 %d 条" % len(remaining), file=sys.stderr)
            return 1 if result["errors"] or remaining else 0
        elif args.action == "output":
            print(flow_log.read_task_output(root, args.pipeline_id, args.task_id, args.channel), end="")
            return 0
        elif args.action == "summary":
            summary = flow_log.summarize(root, args.pipeline_id)
            print(json.dumps(summary, ensure_ascii=False, indent=2))
            return 1 if summary["errors"] else 0
        elif args.action == "report":
            report = flow_log.summary_markdown(root, args.pipeline_id)
            path = flow_log.log_dir(root, args.pipeline_id) / "summary.md"
            temp = path.with_name("summary." + flow_log.new_id() + ".tmp")
            try:
                temp.write_text(flow_log.valid_unicode(report), encoding="utf-8")
                temp.replace(path)
            finally:
                temp.unlink(missing_ok=True)
            print(path)
            return 0
        else:
            rows, errors = flow_log.read_combined_events(root, args.pipeline_id)
            rows = [row for row in rows if (not args.stage or row.get("stage") == args.stage)
                    and (not args.task_id or row.get("task_id") == args.task_id)
                    and (not args.status or row.get("status") == args.status)
                    and (not args.lane or row.get("lane") == args.lane)]
            print(json.dumps({"events": rows, "errors": errors}, ensure_ascii=False, indent=2))
            return 1 if errors else 0
        print(result)
        return 0
    except (OSError, ValueError, TypeError) as exc:
        print("日志错误: %s" % exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
