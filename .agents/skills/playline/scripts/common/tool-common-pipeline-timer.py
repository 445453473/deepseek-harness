# -*- coding: utf-8 -*-
"""跨阶段 / 跨步骤计时：brief → contract → blueprint → land-source → replay-table → accept-build。

用法：
  py -3 tool-common-pipeline-timer.py start --module <id> --stage 2
  py -3 tool-common-pipeline-timer.py end   --module <id> --stage 2
  py -3 tool-common-pipeline-timer.py status --module <id>
  py -3 tool-common-pipeline-timer.py start --module <id> --stage 4 --step 7-code-coverage-skill
  py -3 tool-common-pipeline-timer.py end   --module <id> --stage 4 --step 7-code-coverage-skill
  py -3 tool-common-pipeline-timer.py event --module <id> --kind agent --name <label> --status start|end
  py -3 tool-common-pipeline-timer.py import --module <id> --stage 6 --steps-json <file>

start 幂等：同一 stage 已开始不覆盖；上一轮已 finished 时自动开新轮。
end 打印本阶段耗时 + 本轮全流程总耗时。
带 --step 时额外把该步骤耗时写入 runtime/step_timings.md。同名步骤若已结束，再次 start 只留最新一次；若仍在计时，保留第一次开始。
import 一次性写入外部计时行（[{step,start,end}]，秒级 epoch），供无法实时调用的编排器补记。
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
from bootstrap import workspace_root  # noqa: E402

import argparse
import json
import os
import sys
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
        if ((parent / "SKILL.md").is_file() and (parent / "scripts").is_dir()):
            return parent
    return here.parents[2]


def timer_path(module: str) -> Path:
    return workspace_root() / "run" / module / "runtime" / "pipeline_timer.json"


def load(path: Path, *, prefer_projection: bool = False) -> dict:
    module_dir = path.parent.parent
    pipeline = flow_log.registered_pipeline(module_dir)
    dirty = path.parent / ".timer-projection-dirty"
    if path.is_file():
        try:
            projection = json.loads(path.read_text(encoding="utf-8")) or {}
            if prefer_projection or (projection.get("_pipeline_id") == pipeline and pipeline):
                return projection
        except (OSError, ValueError, AttributeError):
            pass
    if pipeline and not prefer_projection and not dirty.exists():
        try:
            state = flow_log.read_timing_state(module_dir, pipeline)
            if isinstance(state, dict):
                return state
            rows, errors = flow_log.read_events(module_dir, pipeline)
            if errors:
                raise ValueError("计时事件损坏: " + "; ".join(errors))
            state = next((row.get("timer_state") for row in reversed(rows) if row.get("event") == "timing.state"), None)
            if isinstance(state, dict):
                return state
            if rows:
                return {}
        except (OSError, ValueError) as exc:
            print("[WARN] 计时日志读取失败: %s" % exc, file=sys.stderr)
    if not path.is_file():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8")) or {}
    except (OSError, ValueError):
        return {}


def save(path: Path, data: dict) -> bool:
    path.parent.mkdir(parents=True, exist_ok=True)
    module_dir = path.parent.parent
    logged = True
    try:
        pipeline = flow_log.registered_pipeline(module_dir) or flow_log.active_pipeline(module_dir)
        data["_pipeline_id"] = pipeline
        flow_log.emit(module_dir, pipeline, {"event": "timing.state", "timer_state": data, "capture_status": "partial"}, timeout=0.5)
    except (OSError, ValueError) as exc:
        logged = False
        print("[WARN] 计时日志写入失败，保留计时状态: %s" % exc, file=sys.stderr)
    dirty = path.parent / ".timer-projection-dirty"
    if not logged:
        dirty.write_text("统一事件未完整写入\n", encoding="utf-8")
    temporary = path.with_name(path.name + "." + flow_log.new_id() + ".tmp")
    try:
        temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(temporary, path)
        if logged:
            dirty.unlink(missing_ok=True)
    finally:
        temporary.unlink(missing_ok=True)
    return logged


def steps_md_path(module: str) -> Path:
    return workspace_root() / "run" / module / "runtime" / "step_timings.md"


def _clock(ts: float) -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))


def write_steps_md(module: str, data: dict) -> Path:
    """把 steps 写成单文件表格；只留每个步骤最新一次记录。"""
    path = steps_md_path(module)
    steps = {key: row for key, row in (data.get("steps") or {}).items()
             if _current_step(data, row)}
    lines = [
        "# 步骤耗时（仅保留最新一轮）",
        "",
        f"更新时间：{_clock(time.time())}",
        "",
        "| 阶段 | 步骤 | 状态 | 开始 | 结束 | 耗时 |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    ordered = sorted(
        steps.items(),
        key=lambda item: (
            int(str((item[1] or {}).get("stage") or 0) or 0),
            float((item[1] or {}).get("start") or 0),
            str((item[1] or {}).get("step") or item[0]),
        ),
    )
    for key, rec in ordered:
        if not isinstance(rec, dict):
            continue
        start = rec.get("start")
        end = rec.get("end")
        wall = float(end) - float(start) if start and end else 0.0
        paused = float(rec.get("paused_total") or 0)
        active = max(0.0, wall - paused)
        dur = fmt(active) if start and end else "进行中"
        if start and end and active > 21600:
            dur += "（疑似挂起）"
        if start and end and paused > 0:
            dur += "（wall %s）" % fmt(wall)
        if rec.get("cancelled"):
            status = "已中断"
        elif end:
            status = "完成"
        else:
            status = "进行中"
        lines.append(
            "| %s | %s | %s | %s | %s | %s |"
            % (
                rec.get("stage") or "-",
                rec.get("step") or key,
                status,
                _clock(float(start)) if start else "-",
                _clock(float(end)) if end else "-",
                dur,
            )
        )
    if not steps:
        lines.append("| - | - | - | - | - | - |")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def agents_md_path(module: str) -> Path:
    return workspace_root() / "run" / module / "runtime" / "agent_timings.md"


def write_agents_md(module: str, data: dict) -> Path:
    path = agents_md_path(module)
    rows = data.get("events") or []
    lines = ["# 子 Agent / Task 计时", "", "| 类型 | 名称 | 状态 | 开始 | 结束 | 耗时 |", "| --- | --- | --- | --- | --- | --- |"]
    for rec in rows:
        start, end = rec.get("start"), rec.get("end")
        dur = fmt(float(end) - float(start)) if start and end else "进行中"
        lines.append("| %s | %s | %s | %s | %s | %s |" % (
            rec.get("kind") or "-", rec.get("name") or "-", "完成" if end else "进行中",
            _clock(float(start)) if start else "-", _clock(float(end)) if end else "-", dur))
    if not rows:
        lines.append("| - | - | - | - | - | - |")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def _open_steps(data: dict, stage: str) -> list[dict]:
    return [
        rec for rec in (data.get("steps") or {}).values()
        if isinstance(rec, dict)
        and str(rec.get("stage") or "") == stage
        and rec.get("start")
        and not rec.get("end")
    ]


def _close_lone_predecessor(data: dict, stage: str, now: float, current: str) -> str:
    """同阶段只剩一条未结束步骤时，在下一步开始或补结束时收口。多条同时开着则不动。"""
    rows = [rec for rec in _open_steps(data, stage) if rec.get("step") != current]
    if len(rows) != 1:
        return ""
    if rows[0].get("step") == ARCH_GATE_STEP:
        return ""
    rows[0]["end"] = now
    return str(rows[0].get("step") or "")


ARCH_GATE_STEP = "5-contract-gate-skill"


def arch_gate_block(module: str) -> str:
    """概要收口步骤不能在聚合闸门通过前记结束。未通过时只点名失败项。"""
    path = workspace_root() / "run" / module / "runtime" / "phase_gate" / "contract.json"
    if not path.is_file():
        return "缺聚合闸门结果。先跑 phase-gate，通过后再结束 5-contract-gate-skill"
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return "聚合闸门结果不可读：%s" % path
    if payload.get("status") == "pass":
        return ""
    bad = [str(item.get("id")) for item in (payload.get("checks") or [])
           if isinstance(item, dict) and item.get("status") not in ("pass", "ok")]
    names = ", ".join(bad) if bad else str(payload.get("status") or "未通过")
    return "聚合闸门未通过：%s。只修这些检查后重跑 phase-gate，禁止重开全部分析分片" % names


def _current_step(data: dict, row: dict) -> bool:
    if not isinstance(row, dict):
        return False
    stage = (data.get("stages") or {}).get(str(row.get("stage") or "")) or {}
    return not stage.get("start") or not row.get("start") or float(row["start"]) >= float(stage["start"])


def _stage_rows(data: dict, stage: str) -> list:
    steps = data.get("steps") or {}
    return [(k, steps[k]) for k in steps if str((steps[k] or {}).get("stage") or "") == stage
            and _current_step(data, steps[k])]


def _ensure_stage_close(data: dict, stage: str) -> None:
    """阶段记录有 start/end 但没有任何步骤行时，补一行 stage-close（数据取真实阶段起止）。"""
    rec = (data.get("stages") or {}).get(stage) or {}
    if not rec.get("start") or not rec.get("end"):
        return
    if _stage_rows(data, stage):
        return
    key = "%s/stage-close" % stage
    data.setdefault("steps", {})[key] = {
        "stage": stage,
        "step": "stage-close",
        "start": rec["start"],
        "end": rec["end"],
        "auto": True,
    }


def print_steps(data: dict, stage: str = "") -> None:
    steps = data.get("steps") or {}
    rows = [(k, steps[k]) for k in steps if (not stage or str((steps[k] or {}).get("stage") or "") == stage)
            and _current_step(data, steps[k])]
    if not rows:
        print("[steps] 无步骤记录", flush=True)
        return
    print("%-8s %-32s %-19s %-19s %s" % ("阶段", "步骤", "开始", "结束", "耗时"), flush=True)
    for _key, rec in rows:
        start, end = rec.get("start"), rec.get("end")
        dur = fmt(float(end) - float(start)) if start and end else "进行中"
        print(
            "%-8s %-32s %-19s %-19s %s"
            % (
                rec.get("stage") or "-",
                rec.get("step") or "-",
                _clock(float(start)) if start else "-",
                _clock(float(end)) if end else "-",
                dur,
            ),
            flush=True,
        )


def fmt(seconds: float) -> str:
    total = max(0, int(round(seconds)))
    if total < 60:
        return f"{total}s"
    minutes, rest = divmod(total, 60)
    if minutes < 60:
        return f"{minutes}m{rest:02d}s"
    minutes, secs = divmod(total, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}h{minutes:02d}m{secs:02d}s"


def _main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=("start", "end", "status", "pause", "resume", "event", "gate", "import", "cancel"))
    ap.add_argument("--module", required=True)
    ap.add_argument("--stage", choices=("1", "2", "3", "4", "5", "6"), default="")
    ap.add_argument("--lane", choices=("server", "client", "both"), default="both")
    ap.add_argument("--steps-json", default="", help="import 用：[{step,start,end}] 秒级 epoch")
    ap.add_argument("--step", default="", help="步骤名（如 7-code-coverage-skill）；已结束的同名步骤再次 start 只留最新一次，未结束则保留第一次开始")
    ap.add_argument("--provisional-step", default="", help="预检查中允许当前执行的步骤仍在计时")
    ap.add_argument("--kind", choices=("agent", "task"), default="")
    ap.add_argument("--name", default="")
    ap.add_argument("--status", choices=("start", "end"), default="")
    ap.add_argument("--reset", action="store_true", help="start 时开新计时轮（清空历史）")
    args = ap.parse_args(argv)

    path = timer_path(args.module)
    data = load(path, prefer_projection=os.environ.get("XC_FLOW_TIMER_RECOVERY") == "1")
    now = time.time()

    if args.action == "event":
        if not args.kind or not args.name or not args.status:
            raise SystemExit("event 需要 --kind/--name/--status")
        events = data.setdefault("events", [])
        if args.status == "start":
            events.append({"kind": args.kind, "name": args.name, "start": now})
        else:
            rec = next((row for row in reversed(events) if row.get("kind") == args.kind and row.get("name") == args.name and not row.get("end")), None)
            if rec is not None:
                rec["end"] = now
        save(path, data)
        out = write_agents_md(args.module, data)
        print("event %s %s %s -> %s" % (args.kind, args.name, args.status, out), flush=True)
        return 0

    if args.action == "import":
        if not args.stage:
            raise SystemExit("import 需要 --stage")
        path_in = Path(args.steps_json)
        if not path_in.is_file():
            raise SystemExit("import 缺 --steps-json 文件：%s" % path_in)
        rows = json.loads(path_in.read_text(encoding="utf-8"))
        if not isinstance(rows, list):
            raise SystemExit("import 的 JSON 必须是 [{step,start,end}] 数组")
        steps = data.setdefault("steps", {})
        for row in rows:
            step = str((row or {}).get("step") or "").strip()
            start = float((row or {}).get("start") or 0)
            end = float((row or {}).get("end") or 0)
            if not step or end <= start:
                raise SystemExit("import 行非法：%r" % (row,))
            steps["%s/%s" % (args.stage, step)] = {
                "stage": args.stage, "step": step, "start": start, "end": end, "imported": True}
        save(path, data)
        out = write_steps_md(args.module, data)
        print("import stage=%s rows=%d -> %s" % (args.stage, len(rows), out), flush=True)
        return 0

    if args.action in ("pause", "resume"):
        if not args.stage:
            raise SystemExit("pause/resume 需要 --stage")
        if args.step:
            rec = data.setdefault("steps", {}).setdefault(
                "%s/%s" % (args.stage, args.step),
                {"stage": args.stage, "step": args.step, "start": now})
        else:
            rec = data.setdefault("stages", {}).setdefault(args.stage, {"start": now})
        if args.action == "pause":
            rec.setdefault("paused_at", now)
        else:
            paused_at = rec.pop("paused_at", None)
            if paused_at:
                rec["paused_total"] = float(rec.get("paused_total") or 0) + (now - float(paused_at))
        save(path, data)
        if args.step:
            write_steps_md(args.module, data)
        print("⏱ %s stage=%s%s" % (args.action, args.stage, (" step=" + args.step) if args.step else ""), flush=True)
        return 0

    if args.action == "cancel":
        if not args.stage:
            raise SystemExit("cancel 需要 --stage")
        changed = []
        for key, rec in (data.get("steps") or {}).items():
            if rec.get("stage") != args.stage or rec.get("end"):
                continue
            if args.step and rec.get("step") != args.step:
                continue
            rec["end"] = now
            rec["cancelled"] = True
            changed.append(str(rec.get("step") or key))
        save(path, data)
        out = write_steps_md(args.module, data)
        print("⏱ cancel stage=%s steps=%s | %s" % (args.stage, ", ".join(changed) or "无", out.as_posix()), flush=True)
        return 0

    if args.action == "start":
        if not args.stage:
            raise SystemExit("start 需要 --stage")
        if not data.get("pipeline_start"):
            data = {"pipeline_start": now, "stages": {}, "steps": {}, "finished": False}
        data["finished"] = False
        if args.reset and args.stage == "1":
            # 阶段 1 的 reset = 新一轮：整份历史重开，避免上一轮耗时混进本轮
            data = {"pipeline_start": now, "stages": {}, "steps": {}, "finished": False}
        elif args.reset:
            # 其它阶段只重置本阶段：跨阶段步骤耗时必须保留，否则后阶段 start 会抹掉前阶段明细
            data.get("stages", {}).pop(args.stage, None)
            steps = data.setdefault("steps", {})
            for key in [k for k in steps if k.startswith(args.stage + "/")]:
                del steps[key]
        stages = data.setdefault("stages", {})
        stage_names = {"1": "brief", "2": "contract", "3": "blueprint", "4": "land-source", "5": "replay-table", "6": "accept-build"}
        lane = args.lane if args.lane in ("server", "client") else ""
        if not lane:
            env_lane = os.environ.get("XC_FLOW_LANE", "").strip()
            if env_lane in ("server", "client"):
                lane = env_lane
        context = flow_log.stage_context(path.parent.parent, stage_names[args.stage], lane)
        run_id = context.get("stage_run_id")
        previous = stages.get(args.stage) or {}
        previous_lanes = [str(item) for item in (previous.get("stage_lanes") or []) if item]
        if previous.get("stage_lane") and previous.get("stage_lane") not in previous_lanes:
            previous_lanes.append(str(previous.get("stage_lane")))
        # 并行端会带着不同 stage_run_id 进入尚未结束的同一阶段。这时清步骤会抹掉另一端已完成的耗时。
        # 同一端换了新 run_id 仍按新一轮清步骤，避免把上一轮明细留在本轮。
        joined_open_stage = bool(
            not args.step and run_id and previous.get("start") and not previous.get("end")
            and previous.get("stage_run_id") and previous.get("stage_run_id") != run_id
            and not args.reset
            and lane in ("server", "client")
            and lane not in previous_lanes
        )
        if (not args.step and run_id and previous.get("start") and previous.get("stage_run_id") != run_id
                and not joined_open_stage):
            stages.pop(args.stage, None)
            steps = data.setdefault("steps", {})
            for key in [k for k in steps if k.startswith(args.stage + "/")]:
                del steps[key]
            previous_lanes = []
        rec = stages.setdefault(args.stage, {})
        if run_id:
            ids = rec.setdefault("stage_run_ids", [])
            old_id = previous.get("stage_run_id")
            if old_id and old_id not in ids:
                ids.append(old_id)
            if run_id not in ids:
                ids.append(run_id)
            rec["stage_run_id"] = run_id
        if lane:
            lanes = rec.setdefault("stage_lanes", [])
            for item in previous_lanes:
                if item not in lanes:
                    lanes.append(item)
            if lane not in lanes:
                lanes.append(lane)
            rec["stage_lane"] = lane
        if joined_open_stage:
            rec["start"] = previous.get("start") or rec.get("start") or now
        elif not args.step:
            steps_now = data.get("steps") or {}
            has_steps = any(
                isinstance(row, dict) and str(row.get("stage") or "") == args.stage
                for row in steps_now.values()
            )
            if not (has_steps and rec.get("start") and not args.reset):
                rec["start"] = now
                rec.pop("paused_total", None)
                rec.pop("paused_at", None)
        else:
            rec.setdefault("start", now)
        if not joined_open_stage:
            rec.pop("end", None)
        if args.step:
            steps = data.setdefault("steps", {})
            closed = _close_lone_predecessor(data, args.stage, now, args.step)
            key = "%s/%s" % (args.stage, args.step)
            existing = steps.get(key)
            # 闸门未通过时步骤保持打开。再次 start 不能把第一次开始冲掉，否则中间的修复和复核会从耗时里消失。
            if isinstance(existing, dict) and existing.get("start") and not existing.get("end"):
                save(path, data)
                write_steps_md(args.module, data)
                if closed:
                    print(
                        "⏱ step end stage=%s step=%s（下一步已开始，补记结束）" % (args.stage, closed),
                        flush=True,
                    )
                print(
                    "⏱ step start stage=%s step=%s（已在计时，保留开始 %s）"
                    % (args.stage, args.step, time.strftime("%H:%M:%S", time.localtime(float(existing["start"])))),
                    flush=True,
                )
                return 0
            steps[key] = {"stage": args.stage, "step": args.step, "start": now}
            save(path, data)
            write_steps_md(args.module, data)
            if closed:
                print(
                    "⏱ step end stage=%s step=%s（下一步已开始，补记结束）" % (args.stage, closed),
                    flush=True,
                )
            print(f"⏱ step start stage={args.stage} step={args.step}", flush=True)
            return 0
        save(path, data)
        write_steps_md(args.module, data)
        print(f"⏱ timer start stage={args.stage} at {time.strftime('%H:%M:%S', time.localtime(rec['start']))}", flush=True)
        return 0

    if args.step and args.stage:
        steps = data.setdefault("steps", {})
        key = "%s/%s" % (args.stage, args.step)
        rec = steps.get(key)
        if not isinstance(rec, dict) or not rec.get("start"):
            closed = _close_lone_predecessor(data, args.stage, now, args.step)
            save(path, data)
            write_steps_md(args.module, data)
            extra = ("；已结束仍开着的 %s" % closed) if closed else ""
            print("[FAIL] step=%s 没有 start，不记 0 秒%s" % (args.step, extra), flush=True)
            return 1
        if args.stage in ("2", "contract") and args.step == ARCH_GATE_STEP:
            blocked = arch_gate_block(args.module)
            if blocked:
                print("[FAIL] %s" % blocked, flush=True)
                return 1
        rec["end"] = now
        save(path, data)
        out = write_steps_md(args.module, data)
        wall = now - float(rec.get("start") or now)
        active = max(0.0, wall - float(rec.get("paused_total") or 0))
        print(
            f"⏱ step={args.step} 耗时 {fmt(active)}"
            + (f"（wall {fmt(wall)}）" if rec.get("paused_total") else "")
            + f" | {out.as_posix()}",
            flush=True,
        )
        return 0

    if args.action == "gate":
        if not args.stage:
            raise SystemExit("gate 需要 --stage")
        _ensure_stage_close(data, args.stage)
        save(path, data)
        out = write_steps_md(args.module, data)
        rows = _stage_rows(data, args.stage)
        if args.lane in ("server", "client"):
            rows = [(key, row) for key, row in rows
                    if not str(row.get("step") or "").startswith(("server-", "client-"))
                    or str(row.get("step") or "").startswith(args.lane + "-")]
        print_steps(data, args.stage)
        print(f"[steps] {out.as_posix()}", flush=True)
        if not rows:
            print(f"[NOTE] stage={args.stage} 无步骤耗时记录，不阻断收口", flush=True)
            return 0
        pending = [k for k, r in rows if not (r or {}).get("end")
                   and str((r or {}).get("step") or "") != args.provisional_step]
        if pending:
            print(f"[FAIL] stage={args.stage} 有未结束步骤：{', '.join(pending)}", flush=True)
            return 1
        cancelled = [k for k, r in rows if (r or {}).get("cancelled")]
        if cancelled:
            print(f"[FAIL] stage={args.stage} 有已中断步骤：{', '.join(cancelled)}", flush=True)
            return 1
        print(f"[OK] stage={args.stage} 步骤耗时 {len(rows)} 条", flush=True)
        return 0

    if not data.get("pipeline_start"):
        print(f"[计时] 无计时记录（先跑 start）", flush=True)
        return 0

    total = now - float(data["pipeline_start"])
    if args.action == "status":
        print(f"⏱ 全流程累计 {fmt(total)}", flush=True)
        return 0

    if not args.stage:
        raise SystemExit("end 需要 --stage")
    rec = (data.get("stages") or {}).get(args.stage) or {}
    rec.setdefault("start", now)
    if not rec.get("end"):
        rec["end"] = now
    data.setdefault("stages", {})[args.stage] = rec
    open_stages = [name for name, row in (data.get("stages") or {}).items()
                   if (row or {}).get("start") and not (row or {}).get("end")]
    if not open_stages:
        data["finished"] = True
    _ensure_stage_close(data, args.stage)
    save(path, data)
    out = write_steps_md(args.module, data)
    wall = rec["end"] - rec["start"]
    active = max(0.0, wall - float(rec.get("paused_total") or 0))
    print(
        f"⏱ stage={args.stage} 耗时 {fmt(active)}"
        + (f"（wall {fmt(wall)}）" if rec.get("paused_total") else "")
        + f" | 全流程总耗时 {fmt(total)}",
        flush=True,
    )
    print_steps(data, args.stage)
    print(f"[steps] {out.as_posix()}", flush=True)
    return 0


def main(argv: list[str] | None = None) -> int:
    import os
    import tempfile
    import hashlib
    args = list(sys.argv[1:] if argv is None else argv)
    try:
        module = args[args.index("--module") + 1]
    except (ValueError, IndexError):
        return _main(argv)
    key = hashlib.sha256(str(timer_path(module).resolve()).encode("utf-8")).hexdigest()
    lock_path = Path(tempfile.gettempdir()) / ("xc-timer-" + key + ".lock")
    with lock_path.open("a+b") as lock:
        if os.name == "nt":
            import msvcrt
            lock.seek(0)
            while True:
                try:
                    lock.seek(0)
                    msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    time.sleep(0.05)
            try:
                rc = _main(argv)
                _log_timer(args, module, rc)
                return rc
            finally:
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
        import fcntl
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            rc = _main(argv)
            _log_timer(args, module, rc)
            return rc
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)


def _log_timer(args: list[str], module: str, rc: int) -> None:
    pipeline = os.environ.get("XC_FLOW_PIPELINE_ID", "").strip()
    stage_run = os.environ.get("XC_FLOW_STAGE_RUN_ID", "").strip()
    if not args:
        return
    def option(name: str) -> str:
        try:
            return args[args.index(name) + 1]
        except (ValueError, IndexError):
            return ""
    action = args[0]
    if action not in ("start", "end", "event", "cancel", "pause", "resume", "gate"):
        return
    module_dir = workspace_root() / "run" / module
    stage_number = option("--stage")
    stage_name = {"1": "brief", "2": "contract", "3": "blueprint", "4": "land-source", "5": "replay-table", "6": "accept-build"}.get(stage_number, "")
    env_dir = os.environ.get("XC_FLOW_MODULE_DIR", "").strip()
    same_module = bool(env_dir and Path(env_dir).resolve() == module_dir.resolve())
    same_stage = not stage_name or not os.environ.get("XC_FLOW_STAGE") or os.environ.get("XC_FLOW_STAGE") == stage_name
    if not same_module or not same_stage:
        pipeline, stage_run = "", ""
    lane = (os.environ.get("XC_FLOW_LANE") if same_module else "") or option("--lane")
    if (not pipeline or not stage_run) and stage_name:
        ctx = flow_log.stage_context(module_dir, stage_name, lane if lane in ("server", "client") else "")
        pipeline, stage_run = ctx.get("pipeline_id", ""), ctx.get("stage_run_id", "")
        lane = ctx.get("lane", lane)
    if not pipeline:
        pipeline = flow_log.registered_pipeline(module_dir)
    if not pipeline:
        print("[WARN] 计时事件未关联流程", file=sys.stderr)
        return
    payload = {"event": "timing." + action, "stage_run_id": stage_run,
               "stage": stage_name or os.environ.get("XC_FLOW_STAGE") or None,
               "lane": lane or "shared",
               "task_id": (os.environ.get("XC_FLOW_TASK_ID") or None) if same_module and same_stage else None,
               "step": option("--step"), "kind": option("--kind"),
               "name": option("--name"), "status": option("--status") or ("ok" if rc == 0 else "failed"),
               "capture_status": "partial"}
    flow_log.safe_emit(module_dir, pipeline, payload)


if __name__ == "__main__":
    raise SystemExit(main())
