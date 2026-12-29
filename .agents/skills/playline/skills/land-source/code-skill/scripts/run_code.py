#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""以独立可视化终端执行 code 的 server / client 两端。"""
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
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[4]
_COMMON = ROOT / "scripts/common"
if str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
from lane_lib import expand_run_lanes, resolve_profile_lane
from lane_window_lib import launch_worker, progress_powershell, progress_shell, stop_orchestration, wait_orchestration, write_progress_stamp
import flow_log
import flow_phase
SKILL_ROOT = ROOT / "skills" / "land-source" / "code-skill"
FLOW = SKILL_ROOT / "references" / "yaml" / "flow.yaml"
AGENT = SKILL_ROOT / "references" / "agents" / "lane-orchestrator.md"
CHANGE = workspace_root() / "run" / "change.yaml"
TIMER = ROOT / "scripts" / "common" / "tool-common-pipeline-timer.py"


def _pipeline_timer(action: str, module: str, stage: str) -> None:
    if not TIMER.is_file():
        return
    try:
        subprocess.run([sys.executable, str(TIMER), action, "--module", module, "--stage", stage],
                       check=False)
    except Exception:  # noqa: BLE001
        pass
PLACEHOLDER = re.compile(r"\{([a-z_]+)\}")
RUNNERS = ("main", "agent")
LANES = ("server", "client")
LANE_FLOW = {
    "server": SKILL_ROOT / "references" / "yaml" / "flow-server.yaml",
    "client": SKILL_ROOT / "references" / "yaml" / "flow-client.yaml",
}


@dataclass(frozen=True)
class LeafTask:
    phase: str
    kind: str
    index: int
    total: int
    prompt: str
    skills: tuple[str, ...]


def read_yaml(path: Path) -> dict:
    with path.open(encoding="utf-8") as source:
        return yaml.safe_load(source) or {}


def profile_lanes() -> dict:
    change = read_yaml(CHANGE) if CHANGE.is_file() else {}
    profile = str(change.get("project_profile") or "").strip()
    if not profile:
        return {}
    from pack import profile_yaml_path

    path = profile_yaml_path(profile)
    if not path.is_file():
        return {}
    data = read_yaml(path)
    return (data.get("common") or {}).get("lanes") or {}


def resolve_lane(requested: str) -> str:
    text = (requested or "").strip()
    if text == "three" or "," in text:
        expand_run_lanes(text, profile_lanes(), "land-source")
        return text
    return resolve_profile_lane(requested, profile_lanes())


def read_module() -> str:
    if not CHANGE.is_file():
        raise SystemExit("[ERR] 缺少 %s" % workspace_relative(CHANGE))
    data = read_yaml(CHANGE)
    info = data.get("game_info") if isinstance(data.get("game_info"), dict) else {}
    module = str(info.get("game_id") or "").strip()
    if not module:
        raise SystemExit("[ERR] change.yaml 缺少 game_info.game_id")
    return module


def module_dir(module: str) -> Path:
    return workspace_root() / "run" / module / "land-source"


def format_template(template: str, values: dict[str, str]) -> str:
    return PLACEHOLDER.sub(lambda match: values.get(match.group(1), match.group(0)), template)


def phase_skills(phase: dict) -> list[str]:
    return flow_phase.phase_skills(phase)


def phase_runner(phase: dict) -> str:
    return flow_phase.phase_runner(phase)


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
        tasks.append(
            LeafTask(
                phase="lane",
                kind=lane,
                index=index,
                total=len(lanes),
                prompt=build_prompt(module, lane, phase_name, done_path),
                skills=skills,
            )
        )
    return tasks


def write_run_metadata(run_dir: Path, task: LeafTask) -> tuple[Path, Path, Path]:
    stem = f"{task.phase}-{task.kind}"
    prompt_path = run_dir / f"{stem}.prompt.md"
    log_path = run_dir / f"{stem}.log"
    pid_path = run_dir / f"{stem}.pid"
    prompt_path.write_text(task.prompt + "\n", encoding="utf-8")
    return prompt_path, log_path, pid_path


def powershell_literal(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def write_cmd_launcher(
    task: LeafTask,
    prompt_path: Path,
    status_path: Path,
    runner_bin: str,
    model: str,
) -> Path:
    stem = f"{task.phase}-{task.kind}"
    title = f"{stem} 4-4"
    powershell_path = prompt_path.with_suffix(".ps1")
    cmd_path = prompt_path.with_suffix(".cmd")
    command = [
        "&",
        powershell_literal(runner_bin),
        "run",
        "$prompt",
        "--auto",
    ]
    if model:
        command.extend(["--model", powershell_literal(model)])
    write_progress_stamp(prompt_path, task.kind)
    powershell_path.write_text(
        "Set-Location -LiteralPath " + powershell_literal(str(ROOT)) + "\n"
        + "$env:XC_LANE_TITLE = " + powershell_literal(title) + "\n"
        + progress_powershell()
        + "$prompt = " + powershell_literal(f"Read the complete instructions in {prompt_path} and execute them.") + "\n"
        + " ".join(command)
        + "\nexit $LASTEXITCODE\n",
        encoding="utf-8-sig",
    )
    cmd_path.write_text(
        "@echo off\n"
        "chcp 65001 >nul\n"
        f"title {title}\n"
        f'powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "{powershell_path}"\n'
        "set task_exit=%errorlevel%\n"
        f'>"{status_path}" echo %task_exit%\n'
        "echo.\n"
        "if not %task_exit%==0 (echo [失败] DSH 任务执行失败。) else (echo [成功] DSH 任务已完成。)\n"
        "echo 按任意键关闭此窗口。\n"
        "pause >nul\n",
        encoding="utf-8-sig",
    )
    return cmd_path


def write_terminal_launcher(
    task: LeafTask,
    prompt_path: Path,
    status_path: Path,
    runner_bin: str,
    model: str,
) -> Path:
    stem = f"{task.phase}-{task.kind}"
    title = f"{stem} 4-4"
    write_progress_stamp(prompt_path, task.kind)
    launcher_path = prompt_path.with_suffix(".command")
    command = [
        shlex.quote(runner_bin),
        "run",
        '"$prompt"',
        "--auto",
    ]
    if model:
        command.extend(["--model", shlex.quote(model)])
    launcher_path.write_text(
        "#!/bin/bash\n"
        "set -o pipefail\n"
        f"cd {shlex.quote(str(ROOT))}\n"
        f"export XC_LANE_TITLE={shlex.quote(title)}\n"
        + progress_shell()
        + f"printf '\\033]0;{title}\\007'\n"
        f"prompt=$(cat {shlex.quote(str(prompt_path))})\n"
        + " ".join(command)
        + "\ntask_exit=$?\n"
        + f"printf '%s\\n' \"$task_exit\" > {shlex.quote(str(status_path))}\n"
        + "printf '\\n'\n"
        + "if [ \"$task_exit\" -eq 0 ]; then echo '[成功] DSH 任务已完成。'; else echo '[失败] DSH 任务执行失败。'; fi\n"
        + "read -n 1 -s -r -p '按任意键关闭此窗口。'\n"
        + "printf '\\n'\n"
        + "exit \"$task_exit\"\n",
        encoding="utf-8",
    )
    launcher_path.chmod(0o755)
    return launcher_path


def read_status_code(path: Path) -> int:
    raw_code = path.read_text(encoding="ascii").strip()
    try:
        return int(raw_code)
    except ValueError:
        return -1


def _agent_event(run_dir: Path, task: "LeafTask", status: str) -> None:
    module = run_dir.parent.parent.name
    name = f"{task.phase}-{task.kind}-{task.index}"
    subprocess.run(
        [sys.executable, str(TIMER), "event", "--module", module, "--kind", "agent", "--name", name, "--status", status],
        check=False,
    )


def run_cmd_wave(runner_bin: str, model: str, run_dir: Path, tasks: list[LeafTask], dry_run: bool) -> None:
    launches: list[tuple[LeafTask, subprocess.Popen[bytes], Path, Path]] = []
    contexts = {}
    started_at = {}
    for task in tasks:
        prompt_path, log_path, pid_path = write_run_metadata(run_dir, task)
        status_path = pid_path.with_suffix(".status")
        done_path = pid_path.with_suffix(".done")
        if os.name == "nt":
            launcher_path = write_cmd_launcher(task, prompt_path, status_path, runner_bin, model)
        elif sys.platform == "darwin":
            launcher_path = write_terminal_launcher(task, prompt_path, status_path, runner_bin, model)
        else:
            raise RuntimeError("runner=cmd 仅支持 Windows CMD 与 macOS Terminal.app")
        if dry_run:
            pid_path.write_text("dry-run\n", encoding="ascii")
            print(f"[DRY-RUN] {task.phase}-{task.kind} launcher={workspace_relative(launcher_path)} done={workspace_relative(done_path)}", flush=True)
            continue
        context = flow_log.safe_launch_context(run_dir.parent.parent.parent, "land-source", task.kind, "cmd", f"{task.phase}-{task.kind}")
        contexts[task.kind] = context
        started_at[task.kind] = time.monotonic()
        env = {**os.environ, **context, "XC_WORKSPACE": str(workspace_root())}
        if os.name == "nt":
            process = subprocess.Popen(
                ["cmd.exe", "/c", str(launcher_path)],
                cwd=workspace_root(),
                env=env,
                creationflags=subprocess.CREATE_NEW_CONSOLE | subprocess.CREATE_NEW_PROCESS_GROUP,
            )
        else:
            process = subprocess.Popen(["open", "-n", "-a", "Terminal", str(launcher_path)], cwd=workspace_root(), env=env)
        pid_path.write_text(f"{process.pid}\n", encoding="ascii")
        print(f"[START] {task.phase}-{task.kind} launcher={workspace_relative(launcher_path)}", flush=True)
        launches.append((task, process, status_path, done_path))
        _agent_event(run_dir, task, "start")

    pending = list(launches)
    failed: list[str] = []
    while pending:
        remaining: list[tuple[LeafTask, subprocess.Popen[bytes], Path, Path]] = []
        for task, launcher, status_path, done_path in pending:
            if done_path.is_file():
                flow_log.safe_finish_launch(contexts.get(task.kind, {}), "unknown", int((time.monotonic() - started_at[task.kind]) * 1000), "已写 done，终端退出状态未采集")
                print(f"[OK] {task.phase}-{task.kind}", flush=True)
                continue
            if status_path.is_file():
                code = read_status_code(status_path)
                flow_log.safe_finish_launch(contexts.get(task.kind, {}), "failed", int((time.monotonic() - started_at[task.kind]) * 1000), f"exit={code}; 未写 done")
                if code:
                    failed.append(f"{task.phase}-{task.kind} exit={code}")
                else:
                    failed.append(f"{task.phase}-{task.kind} TUI 已退出但未写 done 文件")
                continue
            if launcher.poll() not in (None, 0):
                flow_log.safe_finish_launch(contexts.get(task.kind, {}), "failed", int((time.monotonic() - started_at[task.kind]) * 1000), f"exit={launcher.returncode}")
                failed.append(f"{task.phase}-{task.kind} 可视化终端启动失败 exit={launcher.returncode}")
                continue
            remaining.append((task, launcher, status_path, done_path))
        pending = remaining
        if pending:
            time.sleep(1)
    for task in tasks:
        _agent_event(run_dir, task, "end")
    if failed:
        raise RuntimeError("可视化终端任务失败：\n" + "\n".join(failed))


def run_wave(
    runner_bin: str,
    model: str,
    run_dir: Path,
    tasks: list[LeafTask],
    dry_run: bool,
    runner: str,
) -> None:
    if runner == "cmd":
        run_cmd_wave(runner_bin, model, run_dir, tasks, dry_run)
        return
    processes: list[tuple[LeafTask, subprocess.Popen[bytes], Path]] = []
    contexts = {}
    started_at = {}
    captures = {}
    for task in tasks:
        prompt_path, log_path, pid_path = write_run_metadata(run_dir, task)
        if dry_run:
            pid_path.write_text("dry-run\n", encoding="ascii")
            log_path.write_text("[DRY-RUN] 未启动外部 CLI\n", encoding="utf-8")
            print(f"[DRY-RUN] {task.phase}-{task.kind} prompt={workspace_relative(prompt_path)}", flush=True)
            continue
        context = flow_log.safe_launch_context(run_dir.parent.parent.parent, "land-source", task.kind, "cli", f"{task.phase}-{task.kind}")
        contexts[task.kind] = context
        started_at[task.kind] = time.monotonic()
        process = subprocess.Popen(
            [
                runner_bin,
                "run",
                "--auto",
                *flow_phase.model_args(model),
                "--format",
                "json",
                "--title",
                f"code-{task.phase}-{task.kind}",
                task.prompt,
            ],
            cwd=workspace_root(),
            env={**os.environ, **context, "XC_WORKSPACE": str(workspace_root())},
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=True,
        )
        captures[task.kind] = flow_log.capture_process(context, process, log_path)
        pid_path.write_text(f"{process.pid}\n", encoding="ascii")
        print(f"[START] {task.phase}-{task.kind} pid={process.pid} model={model} prompt={workspace_relative(prompt_path)}", flush=True)
        processes.append((task, process, log_path))
        _agent_event(run_dir, task, "start")

    failed: list[str] = []
    for task, process, log_path in processes:
        code = process.wait()
        for thread in captures[task.kind]:
            thread.join()
        done_path = run_dir / f"lane-{task.kind}.done"
        flow_log.safe_finish_launch(contexts.get(task.kind, {}), "passed" if code == 0 and done_path.is_file() else "failed", int((time.monotonic() - started_at[task.kind]) * 1000), f"exit={code}")
        if code:
            failed.append(f"{task.phase}-{task.kind} exit={code} log={workspace_relative(log_path)}")
        else:
            print(f"[OK] {task.phase}-{task.kind}", flush=True)
    for task in tasks:
        _agent_event(run_dir, task, "end")
    if failed:
        raise RuntimeError("后台 CLI 任务失败：\n" + "\n".join(failed))


def select_lanes(lane: str, phase_name: str | None) -> list[str]:
    if lane in ("both", "three") or "," in lane:
        chosen = expand_run_lanes(lane, profile_lanes(), "land-source")
    else:
        chosen = [lane]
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
    if not selected:
        raise SystemExit("[ERR] flow.yaml 中没有可执行的 server/client phase")


def format_elapsed(seconds: float) -> str:
    total = int(seconds)
    if total < 60:
        return f"{seconds:.1f}s"
    if total < 3600:
        minutes, rest = divmod(total, 60)
        return f"{minutes}m{rest:02d}s"
    hours, rest = divmod(total, 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours}h{minutes:02d}m{secs:02d}s"


def main() -> int:
    if "--stop" not in sys.argv and "--wait" not in sys.argv:
        raise SystemExit("[ERR] 不另开外部进程或可视化窗口。多端并行由当前会话派 subagent / subagent_fork。")
    started = time.time()
    parser = argparse.ArgumentParser(description="按 flow.yaml 并行启动 server/client 可视化终端")
    parser.add_argument("--lane", default="auto", help="server|client|both|three|server,client")
    parser.add_argument("--phase", help="只跑指定 skill 或 server/client")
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
    _pipeline_timer("start", module, "4")
    try:
        execute_flow(module, runner_bin, run_dir, args.dry_run, flow, args.lane, args.phase)
    except BaseException as exc:
        _pipeline_timer("end", module, "4")
        (run_dir / "result.json").write_text(
            json.dumps({"status": "failed", "reason": str(exc)}, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        raise
    _pipeline_timer("end", module, "4")
    if not args.dry_run:
        (run_dir / "result.json").write_text(
            json.dumps({"status": "pass"}, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
    print(f"✅ code 已完成 ⏱ 总耗时 {format_elapsed(time.time() - started)}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
