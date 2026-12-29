#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""以独立可视化终端执行 blueprint 的 server / client / test 三端。"""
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
from bootstrap import workspace_relative, workspace_root  # noqa: E402

import argparse
import glob
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
_COMMON = ROOT / "scripts/common"
if str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))

import flow_log  # noqa: E402
import flow_phase  # noqa: E402
from lane_window_lib import (  # noqa: E402
    LeafTask,
    _agent_event,
    _pipeline_timer,
    format_elapsed,
    dsh_command,
    phase_runner,
    phase_skills,
    powershell_literal,
    read_module,
    read_status_code,
    read_yaml,
    resolve_lane as window_resolve_lane,
    launch_worker,
    run_cmd_wave,
    run_wave,
    stop_orchestration,
    wait_orchestration,
    write_cmd_launcher,
    write_run_metadata,
    write_terminal_launcher,
)

SKILL_ROOT = ROOT / "skills" / "write-blueprint" / "blueprint-skill"
DESIGN = ROOT / "skills" / "write-blueprint"
FLOW = SKILL_ROOT / "references" / "yaml" / "flow.yaml"
AGENT = SKILL_ROOT / "references" / "agents" / "lane-orchestrator.md"
PLACEHOLDER = re.compile(r"\{([a-z_]+)\}")
LANES = ("server", "client", "test")
LANE_FLOW = {
    "server": SKILL_ROOT / "references" / "yaml" / "flow-server.yaml",
    "client": SKILL_ROOT / "references" / "yaml" / "flow-client.yaml",
    "test": SKILL_ROOT / "references" / "yaml" / "flow-test.yaml",
}
LANE_OUTPUTS = {
    "server": {
        "1-blueprint-data-skill": (
            "dd_define.md",
            "dd_data.md",
            "dd_config.md",
        ),
        "2-blueprint-core-skill": (
            "dd_context.md",
            "dd_algorithm.md",
            "dd_fantype.md",
        ),
        "write-blueprint-step-skill": (
            "dd_step_hu.md",
            "dd_step_result.md",
        ),
        "4-blueprint-logic-skill": (
            "dd_init.md",
            "dd_logic.md",
        ),
        "6-blueprint-check-skill": (),
    },
    "client": {
        # 产物清单由 bundle.yaml + flow-client.yaml 派生（见 _client_skill_outputs）；
        # 无 bundle 的 skill 在这里留空，输出走 flow 的 outputs。
        "7-blueprint-client-check-skill": (),
    },
    "test": {
        # 相对 blueprint/；终态与 design.yaml check.result / flow-test outputs 对齐。
        "7-test-check-skill": (
            "runtime/test/7-check/status.json",
            "runtime/test/7-check/coverage.json",
            "test/7-check/PLAN.md",
        ),
    },
}


def module_dir(module: str) -> Path:
    return workspace_root() / "run" / module / "blueprint"


def format_template(template: str, values: dict[str, str]) -> str:
    return PLACEHOLDER.sub(lambda match: values.get(match.group(1), match.group(0)), template)


def lane_phase_skills(lane: str) -> list[str]:
    flow = read_yaml(LANE_FLOW[lane])
    names: list[str] = []
    for phase in flow.get("phases", []):
        names.extend(phase_skills(phase))
    return names


def find_lane_for_skill(skill: str) -> str | None:
    if skill in LANES:
        return skill
    for lane in LANES:
        if skill in lane_phase_skills(lane):
            return lane
    return None


def build_prompt(module: str, lane: str, phase_name: str | None, done_path: Path) -> str:
    agent_text = AGENT.read_text(encoding="utf-8")
    prompt_template = agent_text.split("## 标准 Prompt 模板", 1)[1].split("```", 1)[1].split("```", 1)[0].strip()
    closing_card = agent_text.split("## 收尾硬卡", 1)[1].split("```", 1)[1].split("```", 1)[0].strip()
    if phase_name and phase_name not in LANES:
        phase_hint = f"【范围】只跑 {phase_name}，须在本端 flow 的 phases[] 里。"
    else:
        phase_hint = "【范围】跑本端 flow 的全部 phases[]。"
    values = {
        "lane": lane,
        "module": module,
        "flow_path": str(LANE_FLOW[lane].relative_to(ROOT)),
        "phase_hint": phase_hint,
        "done_path": str(done_path),
    }
    prompt = format_template(prompt_template, values)
    return f"{prompt}\n\n{format_template(closing_card, values)}"


def build_tasks(module: str, lanes: list[str], phase_name: str | None, run_dir: Path) -> list[LeafTask]:
    tasks: list[LeafTask] = []
    for index, lane in enumerate(lanes, start=1):
        skills = tuple(lane_phase_skills(lane))
        if phase_name and phase_name not in LANES:
            skills = (phase_name,)
        done_path = run_dir / f"lane-{lane}.done"
        prompt = build_prompt(module, lane, phase_name, done_path)
        tasks.append(
            LeafTask(
                phase="lane",
                kind=lane,
                index=index,
                total=len(lanes),
                prompt=prompt,
                skills=skills,
            )
        )
    return tasks


def lane_output_dir(module: str, lane: str) -> Path:
    return module_dir(module) / lane


def _client_skill_outputs(module: str) -> dict[str, list[Path]]:
    """客户端产物清单以 bundle.yaml + flow-client.yaml 为唯一源，不再在脚本里写死。"""
    tool = ROOT / "scripts/client/tool-client-skill-config.py"
    if not tool.is_file():
        return {}
    spec = importlib.util.spec_from_file_location("xc_client_skill_config", tool)
    mod = importlib.util.module_from_spec(spec)
    sys.modules.setdefault("xc_client_skill_config", mod)
    spec.loader.exec_module(mod)
    # bundle 的 output 是相对 module 根（blueprint/client/...），不是相对 blueprint/
    base = workspace_root() / "run" / module
    out: dict[str, list[Path]] = {}
    for row in mod.list_skills("design").get("skills") or []:
        out[row["skill"]] = [base / rel for rel in row.get("outputs") or []]
    return out


def validate_wave(module: str, tasks: list[LeafTask]) -> None:
    missing: list[str] = []
    client_rows = _client_skill_outputs(module) if any(t.kind == "client" for t in tasks) else {}
    client_check = None
    if client_rows:
        checker = DESIGN / "client" / "7-blueprint-client-check-skill" / "scripts" / "tool-client-check.py"
        spec = importlib.util.spec_from_file_location("xc_design_client_check", checker)
        if spec is None or spec.loader is None:
            raise RuntimeError(f"无法加载客户端占位检查：{checker}")
        client_check = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(client_check)
    for task in tasks:
        base = module_dir(module) if task.kind == "test" else lane_output_dir(module, task.kind)
        expected = LANE_OUTPUTS.get(task.kind, {})
        for skill in task.skills:
            if task.kind == "client":
                targets = client_rows.get(skill, [])
            else:
                targets = [base / name for name in expected.get(skill, ())]
            for target in targets:
                outputs = [Path(p) for p in glob.glob(str(target), recursive=True)] if glob.has_magic(str(target)) else [target]
                if not outputs:
                    missing.append(f"{task.kind}: 缺少或为空 {workspace_relative(target)}")
                for output in outputs:
                    if not output.is_file() or not output.read_text(encoding="utf-8-sig").strip():
                        missing.append(f"{task.kind}: 缺少或为空 {workspace_relative(output)}")
                        continue
                    content = output.read_text(encoding="utf-8-sig")
                    has_placeholder = (bool(client_check._placeholder_hits(output)) if task.kind == "client"
                                       else "TBD" in content or "{{" in content)
                    if has_placeholder:
                        missing.append(f"{task.kind}: 产物含模板占位 {workspace_relative(output)}")
    if missing:
        raise RuntimeError("产物闸门失败：\n" + "\n".join(missing))


def run_server_check(module: str) -> None:
    script = DESIGN / "server" / "6-blueprint-check-skill" / "scripts" / "tool-dd-check-blueprint.py"
    subprocess.run(
        [sys.executable, str(script), "--module-dir", str(workspace_root() / "run" / module)],
        cwd=workspace_root(),
        check=True,
    )


def finish_lane(module: str, tasks: list[LeafTask], dry_run: bool) -> None:
    if dry_run:
        return
    validate_wave(module, tasks)
    for task in tasks:
        if task.kind == "server" and "6-blueprint-check-skill" in task.skills:
            run_server_check(module)


def enabled_lanes() -> list[str]:
    """profile.common.lanes 为能力上限；缺省键视为启用。"""
    import lane_window_lib as lane_window

    configured = lane_window.profile_lanes()
    return [name for name in LANES if configured.get(name) is not False]


def select_lanes(lane: str, phase_name: str | None) -> list[str]:
    import lane_window_lib as lane_window
    from lane_lib import expand_run_lanes

    chosen = expand_run_lanes(lane, lane_window.profile_lanes(), "blueprint")
    if not phase_name:
        return chosen
    owner = find_lane_for_skill(phase_name)
    if owner is None:
        raise SystemExit(f"[ERR] 找不到 phase: {phase_name}")
    if owner not in chosen:
        raise SystemExit(f"[ERR] --phase {phase_name} 不属于 --lane {lane}")
    return [owner]


def execute_flow(
    module: str,
    runner_bin: str,
    run_dir: Path,
    dry_run: bool,
    flow: dict,
    lane: str,
    phase_name: str | None,
) -> None:
    selected = False
    lanes = select_lanes(lane, phase_name)
    for phase in flow.get("phases", []):
        names = phase_skills(phase)
        if not any(item in names for item in lanes):
            continue
        selected = True
        runner = phase_runner(phase)
        if runner not in ("agent"):
            raise ValueError(f"选中的端无法由本脚本执行：{','.join(names)} runner={runner}")
        mode = flow_phase.phase_mode(phase)
        model = flow_phase.phase_model(phase)
        if not dry_run:
            flow_phase.require_known_model(model, runner_bin, ",".join(names))
        tasks = build_tasks(module, lanes, phase_name, run_dir)
        label = ",".join(lanes)
        print(f"[PHASE] {label} mode={mode} runner={runner} model={model}", flush=True)
        waves = [[task] for task in tasks] if mode == "sequential" else [tasks]
        for wave in waves:
            run_wave(runner_bin, model, run_dir, wave, dry_run, runner)
        finish_lane(module, tasks, dry_run)
    if not selected:
        raise SystemExit("[ERR] flow.yaml 中没有可执行的 server/client/test phase")


def resolve_lane(requested: str) -> str:
    """缺省 auto：server、client、test 都启用时开三端。显式 both 仍只有服务端和客户端。"""
    from lane_lib import lane_enabled
    import lane_window_lib as lane_window

    if (requested or "").strip() == "auto":
        lanes = lane_window.profile_lanes()
        if all(lane_enabled(lanes, name) for name in ("server", "client", "test")):
            return "three"
    return window_resolve_lane(requested)


def main() -> int:
    if "--stop" not in sys.argv and "--wait" not in sys.argv:
        raise SystemExit("[ERR] 不另开外部进程或可视化窗口。多端并行由当前会话派 subagent / subagent_fork。")
    started = time.time()
    parser = argparse.ArgumentParser(description="按 flow.yaml 并行启动 server/client/test 可视化终端")
    parser.add_argument("--lane", default="auto", help="server|client|test|both|three|server,test")
    parser.add_argument("--phase", help="只跑指定 skill 或 server/client/test")
    parser.add_argument("--runner-bin", default=os.environ.get("DSH_UNUSED_BIN", "agent"))
    parser.add_argument("--dry-run", action="store_true", help="仅展开任务与 Prompt，不启动 CLI")
    parser.add_argument("--detach", action="store_true", help="独立启动双端可视化编排器")
    parser.add_argument("--stop", metavar="ORCH_DIR", help="终止指定编排目录的进程树并核实无残留")
    parser.add_argument("--wait", metavar="ORCH_DIR", help="阻塞到该编排写出 result.json 或编排器退出")
    parser.add_argument("--worker-run-dir", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.stop and args.wait:
        parser.error("--stop 与 --wait 不能同时使用")
    if args.stop:
        return stop_orchestration(Path(args.stop))
    if args.wait:
        return wait_orchestration(Path(args.wait))
    if args.detach and (args.dry_run or args.worker_run_dir):
        parser.error("--detach 仅支持完整的实际运行")
    args.lane = resolve_lane(args.lane)
    if args.detach and args.lane not in ("both", "three") and "," not in args.lane:
        parser.error("--detach 仅支持双端、三端或端组合")
    module = read_module()
    flow = read_yaml(FLOW)
    runner_bin = shutil.which(args.runner_bin) or args.runner_bin
    if not args.dry_run and not Path(runner_bin).exists() and shutil.which(args.runner_bin) is None:
        raise SystemExit("[ERR] 本入口不启动外部 CLI。请在当前会话执行本阶段。")

    if args.worker_run_dir:
        run_dir = Path(args.worker_run_dir).resolve()
        if run_dir.parent != (module_dir(module) / ".orchestration").resolve() or not run_dir.is_dir():
            parser.error("worker 目录必须是本模块现有编排目录")
    else:
        run_id = time.strftime("%Y%m%d-%H%M%S") + f"-{time.time_ns() % 1_000_000_000:09d}"
        run_dir = module_dir(module) / ".orchestration" / run_id
        run_dir.mkdir(parents=True, exist_ok=False)
    (run_dir / "run.json").write_text(
        json.dumps(
            {"module": module, "pid": os.getpid(), "lane": args.lane, "phase": args.phase},
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"[RUN] module={module} lane={args.lane} orchestration={workspace_relative(run_dir)}", flush=True)
    if args.detach:
        worker_args = ["--lane", args.lane, "--runner-bin", runner_bin, "--worker-run-dir", str(run_dir.resolve())]
        if args.phase:
            worker_args.extend(["--phase", args.phase])
        try:
            pid = launch_worker(Path(__file__).resolve(), run_dir, worker_args)
        except (OSError, RuntimeError) as exc:
            (run_dir / "result.json").write_text(
                json.dumps({"status": "failed", "reason": str(exc)}, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            raise SystemExit(f"[ERR] 独立编排器启动失败，未降级：{exc}") from exc
        (run_dir / "run.json").write_text(
            json.dumps(
                {"module": module, "pid": pid, "lane": args.lane, "phase": args.phase},
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        print(f"[START] 双端编排器 pid={pid}；日志={run_dir / 'runner.log'}；结果={run_dir / 'result.json'}", flush=True)
        return 0
    _pipeline_timer("start", module, "3")
    try:
        execute_flow(module, runner_bin, run_dir, args.dry_run, flow, args.lane, args.phase)
    except BaseException as exc:
        _pipeline_timer("cancel", module, "3")
        _pipeline_timer("end", module, "3")
        (run_dir / "result.json").write_text(json.dumps({"status": "failed", "reason": str(exc)}, ensure_ascii=False) + "\n", encoding="utf-8")
        raise
    _pipeline_timer("end", module, "3")
    if not args.dry_run:
        (run_dir / "result.json").write_text(json.dumps({"status": "pass"}, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"✅ blueprint 已完成 ⏱ 总耗时 {format_elapsed(time.time() - started)}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
