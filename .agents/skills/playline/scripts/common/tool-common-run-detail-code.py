#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# @xc.asset id: tool-common-run-detail-code
# @layer: tool
# @stage: -
# @profile: -
# @purpose: 顶层编排：范围含 blueprint 与 land-source 时按端并行开窗。both 只有 server/client；three 才含 test
# @owners: tools/common

"""顶层编排：blueprint + land-source 组合，按端各开一个可视化终端。

不属任何单阶段私有。范围同时含 3 和 4 时由 playline 调用；
both 只开 server/client。选了测试端时，测试设计与写码并行开窗。
写码不核测试设计 specified。测试设计自己的完成仍是 specified，规则回放在第 5 阶段再核。
窗口基建复用 lane_window_lib（单一实现）。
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
from bootstrap import workspace_relative, workspace_root  # noqa: E402

import argparse
from dataclasses import replace
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_COMMON = ROOT / "scripts/common"
if str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))

import flow_log  # noqa: E402
from lane_window_lib import (  # noqa: E402
    LeafTask,
    _agent_event,
    _pipeline_timer,
    format_elapsed,
    dsh_command,
    phase_runner,
    phase_skills,
    powershell_literal,
    profile_lanes,
    read_module,
    read_status_code,
    read_yaml,
    resolve_lane,
    run_cmd_wave,
    run_wave,
    write_cmd_launcher,
    write_run_metadata,
    write_terminal_launcher,
)

DESIGN_SKILL_ROOT = ROOT / "skills" / "write-blueprint" / "blueprint-skill"
FLOW = DESIGN_SKILL_ROOT / "references" / "yaml" / "flow.yaml"
LANES = ("server", "client", "test")
LANE_FLOW = {
    "server": DESIGN_SKILL_ROOT / "references" / "yaml" / "flow-server.yaml",
    "client": DESIGN_SKILL_ROOT / "references" / "yaml" / "flow-client.yaml",
    "test": DESIGN_SKILL_ROOT / "references" / "yaml" / "flow-test.yaml",
}


def module_dir(module: str) -> Path:
    return workspace_root() / "run" / module / "blueprint"


def enabled_lanes() -> list[str]:
    configured = profile_lanes()
    return [name for name in LANES if configured.get(name) is not False]


def select_lanes(lane: str) -> list[str]:
    from lane_lib import expand_run_lanes

    return expand_run_lanes(lane, profile_lanes(), "blueprint")


def build_prompt(module: str, lane: str, done_path: Path, scope: str = "full") -> str:
    """scope: design=只详设；code=只写码；full=无 test 时单窗 3→4。"""
    flow_rel = LANE_FLOW[lane].relative_to(ROOT).as_posix()
    orch = (
        "skills/write-blueprint/blueprint-skill/references/agents/lane-orchestrator.md"
    )
    design = (
        f"1. 用 skill 工具加载 write-blueprint，或读取 skills/write-blueprint/SKILL.md，执行 --module {module} --lane {lane} 的前置、运行记录和收口；"
        f"其中执行 skill 时，在当前会话 Read {flow_rel} 与 {orch}，"
        "按本端 flow 逐项执行并校验，忽略编排卡中的 done 写入与最终输出；完成后继续命令收口，不写最终 done。\n"
    )
    tail_fail = (
        f"全部通过后才写 {done_path}，内容为 0；失败时写 {done_path.with_suffix('.failed')}，"
        "内容为失败阶段与原因，不写成功标记。"
        "禁止再启动 run_design_detail.py 或 run_code.py，禁止另开端会话或执行另一端。"
    )
    if lane == "test":
        return (
            f"你是 test 端独立流水线，module={module}。严格按顺序执行，不询问步骤：\n"
            f"{design}"
            "2. 核 blueprint/runtime/test/7-check/status.json 为 specified；未 specified 则停止本端。"
            "禁止 stage-run mark / phase-gate / check-lane（本端无这些入口）。"
            "禁止进入 land-source。\n"
            f"{tail_fail}"
            "禁止在本端详设后再串行重跑测试设计。"
        )
    if scope == "design":
        return (
            f"你是 {lane} 端详设流水线（本波只做 blueprint），module={module}。严格按顺序执行，不询问步骤：\n"
            f"{design}"
            f"2. 运行 py -3 scripts/common/tool-common-check-lane.py --stage blueprint --lane {lane} --module {module}，非零则停止本端。"
            "测试设计由并行的 test 窗口负责，禁止本端串行重跑测试设计。"
            "禁止进入 land-source（写码在 specified 硬核通过后的下一波）。\n"
            f"{tail_fail}"
        )
    if scope == "code":
        return (
            f"你是 {lane} 端写码流水线（本波只做 land-source），module={module}。严格按顺序执行，不询问步骤：\n"
            f"1. 用 skill 工具加载 land-source，或读取 skills/land-source/SKILL.md，执行 --module {module} --lane {lane} 的前置、运行记录和收口；"
            f"其中执行 skill 时，在当前会话 Read skills/land-source/code-skill/references/yaml/flow-{lane}.yaml 与 "
            "skills/land-source/code-skill/references/agents/lane-orchestrator.md，按本端 flow 逐项执行并校验，"
            "忽略编排卡中的 done 写入与最终输出，完成后继续命令收口（含 --set-phase），不写最终 done。\n"
            f"2. 运行 py -3 scripts/common/tool-common-check-lane.py --stage land-source --lane {lane} --module {module}，非零停止本端。\n"
            f"{tail_fail}"
        )
    return (
        f"你是 {lane} 端独立流水线，module={module}。严格按顺序执行，不询问步骤：\n"
        f"{design}"
        f"2. 运行 py -3 scripts/common/tool-common-check-lane.py --stage blueprint --lane {lane} --module {module}，非零则停止本端。"
        "本局未派 test 端时不挡写码；禁止本端串行重跑测试设计。\n"
        f"3. 用 skill 工具加载 land-source，或读取 skills/land-source/SKILL.md，执行 --module {module} --lane {lane} 的前置、运行记录和收口；"
        f"其中执行 skill 时，在当前会话 Read skills/land-source/code-skill/references/yaml/flow-{lane}.yaml 与 "
        "skills/land-source/code-skill/references/agents/lane-orchestrator.md，按本端 flow 逐项执行并校验，"
        "忽略编排卡中的 done 写入与最终输出，完成后继续命令收口（含 --set-phase），不写最终 done。\n"
        f"4. 运行 py -3 scripts/common/tool-common-check-lane.py --stage land-source --lane {lane} --module {module}，非零停止本端。\n"
        f"{tail_fail}"
    )


def task_kind(lane: str, scope: str) -> str:
    """窗口身份（决定 lane-*.done 文件名）。prompt 里仍用真实 --lane。"""
    if scope == "design" and lane in ("server", "client"):
        return f"{lane}-design"
    if scope == "code":
        return f"{lane}-code"
    return lane


def build_tasks(
    module: str,
    lanes: list[str],
    run_dir: Path,
    scope: str = "full",
) -> list[LeafTask]:
    """组装窗口任务。测试端只做详设；服务端和客户端可以单窗走完详设和写码。"""
    tasks: list[LeafTask] = []
    for index, lane in enumerate(lanes, start=1):
        kind = task_kind(lane, scope)
        # run_wave 等的是 {phase}-{kind}.done → lane-<kind>.done
        done_path = run_dir / f"lane-{kind}.done"
        if lane == "test" or scope == "design":
            stage_range = "3"
        elif scope == "code":
            stage_range = "4"
        else:
            stage_range = "3-4"
        tasks.append(
            LeafTask(
                phase="lane",
                kind=kind,
                index=index,
                total=len(lanes),
                prompt=build_prompt(module, lane, done_path, scope=scope),
                skills=(),
                stage_range=stage_range,
            )
        )
    return tasks


def execute_flow(
    module: str,
    runner_bin: str,
    run_dir: Path,
    dry_run: bool,
    flow: dict,
    lane: str,
) -> None:
    selected = False
    lanes = select_lanes(lane)
    code_lanes = [name for name in lanes if name in ("server", "client")]
    test_lanes = [name for name in lanes if name == "test"]
    for phase in flow.get("phases", []):
        names = phase_skills(phase)
        if not any(item in names for item in lanes):
            continue
        selected = True
        runner = phase_runner(phase)
        if runner not in ("agent"):
            raise ValueError(f"选中的端无法由本脚本执行：{','.join(names)} runner={runner}")
        model = str(phase.get("model") or "").strip()
        if not model:
            raise ValueError("runner=agent/cmd 的 phase 缺少 model")
        if test_lanes and code_lanes:
            tasks = build_tasks(module, code_lanes, run_dir, scope="full")
            tasks += build_tasks(module, test_lanes, run_dir, scope="design")
            total = len(tasks)
            tasks = [replace(task, index=index, total=total) for index, task in enumerate(tasks, start=1)]
            label = ",".join(code_lanes + test_lanes)
            print(
                f"[PHASE] {label} mode={phase.get('mode', 'parallel')} "
                f"runner={runner} model={model}",
                flush=True,
            )
            run_wave(
                runner_bin, model, run_dir, tasks, dry_run, runner,
                cli_title_prefix="detail-code",
            )
        else:
            tasks = build_tasks(module, lanes, run_dir, scope="full")
            label = ",".join(lanes)
            print(
                f"[PHASE] {label} mode={phase.get('mode', 'parallel')} "
                f"runner={runner} model={model}",
                flush=True,
            )
            run_wave(
                runner_bin, model, run_dir, tasks, dry_run, runner,
                cli_title_prefix="detail-code",
            )
    if not selected:
        raise SystemExit("[ERR] flow.yaml 中没有可执行的 server/client/test phase")


def pid_alive(pid: int) -> bool:
    if os.name == "nt":
        out = subprocess.run(
            ["tasklist", "/FI", f"PID eq {pid}", "/NH"],
            capture_output=True, text=True, encoding="utf-8", errors="ignore",
        )
        return str(pid) in (out.stdout or "")
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def registered_pids(run_dir: Path) -> list[int]:
    """PID 登记：run.json 记编排器，lane-*.pid 记各端窗口。"""
    pids: list[int] = []
    meta = run_dir / "run.json"
    if meta.is_file():
        try:
            pid = int(json.loads(meta.read_text(encoding="utf-8")).get("pid") or 0)
        except (ValueError, TypeError, json.JSONDecodeError):
            print(f"[WARN] run.json 无法解析，跳过编排器 PID：{meta}", flush=True)
            pid = 0
        if pid > 0:
            pids.append(pid)
    for pid_path in sorted(run_dir.glob("lane-*.pid")):
        text = pid_path.read_text(encoding="ascii", errors="ignore").strip()
        if text.isdigit():
            pids.append(int(text))
    return list(dict.fromkeys(pids))


def scanned_pids(run_dir: Path) -> list[int]:
    """兜底：命令行包含本编排目录的进程（编排器未登记或已换进程时）。"""
    if os.name != "nt":
        return []
    # 目录经环境变量传入，避免 PowerShell 自身命令行命中
    script = (
        "$d=$env:ORCH_STOP_DIR; Get-CimInstance Win32_Process | "
        "Where-Object { $_.CommandLine -and $_.CommandLine.Contains($d) } | "
        "ForEach-Object { $_.ProcessId }"
    )
    env = dict(os.environ, ORCH_STOP_DIR=str(run_dir))
    out = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
        capture_output=True, text=True, encoding="utf-8", errors="ignore", env=env,
    )
    pids = [int(x) for x in (out.stdout or "").split() if x.strip().isdigit()]
    return [pid for pid in pids if pid != os.getpid()]


def read_result(result_path: Path) -> tuple[str, str]:
    if not result_path.is_file():
        return "", ""
    try:
        data = json.loads(result_path.read_text(encoding="utf-8"))
    except (ValueError, TypeError, json.JSONDecodeError):
        return "", ""
    return str(data.get("status") or ""), str(data.get("reason") or "")


def orchestrator_pid(run_dir: Path) -> int:
    meta = run_dir / "run.json"
    if not meta.is_file():
        return 0
    try:
        return int(json.loads(meta.read_text(encoding="utf-8")).get("pid") or 0)
    except (ValueError, TypeError, json.JSONDecodeError):
        return 0


def wait_run(run_dir: Path) -> int:
    """阻塞到编排器写出结果或进程退出。主会话只调用一次，不再逐轮查文件。"""
    run_dir = run_dir.resolve()
    if not run_dir.is_dir():
        print(f"[ERR] 编排目录不存在：{run_dir}", flush=True)
        return 1
    result_path = run_dir / "result.json"
    while True:
        status, reason = read_result(result_path)
        if status:
            print(f"[WAIT] status={status}" + (f" reason={reason}" if reason else ""), flush=True)
            return 0 if status == "pass" else 1
        pid = orchestrator_pid(run_dir)
        if pid > 0 and not pid_alive(pid):
            time.sleep(1)
            status, reason = read_result(result_path)
            if status:
                print(f"[WAIT] status={status}" + (f" reason={reason}" if reason else ""), flush=True)
                return 0 if status == "pass" else 1
            print("[WAIT] 编排器已退出且未写 result.json，原因未知。另一端可能仍在执行。", flush=True)
            return 1
        time.sleep(1)


def stop_run(run_dir: Path) -> int:
    """按登记终止编排进程树；已结束的编排不覆盖 result.json。"""
    run_dir = run_dir.resolve()
    if not run_dir.is_dir():
        print(f"[ERR] 编排目录不存在：{run_dir}", flush=True)
        return 1
    result_path = run_dir / "result.json"
    finished = ""
    if result_path.is_file():
        try:
            finished = str(json.loads(result_path.read_text(encoding="utf-8")).get("status") or "")
        except (ValueError, TypeError, json.JSONDecodeError):
            finished = ""
    pids = registered_pids(run_dir)
    pids += [pid for pid in scanned_pids(run_dir) if pid not in pids]
    if not pids:
        print(f"[WARN] 未发现该编排目录的进程：{run_dir}", flush=True)
        return 1
    killed: list[int] = []
    for pid in pids:
        if not pid_alive(pid):
            continue
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)
        killed.append(pid)
    alive = [pid for pid in pids if pid_alive(pid)]
    for pid in killed:
        print(f"[STOP] pid={pid}", flush=True)
    if alive:
        print(f"[FAIL] 仍有进程存活：{','.join(map(str, alive))}", flush=True)
        return 1
    if not finished:
        result_path.write_text(
            json.dumps({"status": "stopped", "pids": pids}, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
    print(f"✅ 已终止编排目录 {run_dir}，无残留进程", flush=True)
    return 0


def launch_detached(run_dir: Path, lane: str, runner_bin: str) -> int:
    """独立运行本编排器，端任务仍由配置的可视化终端执行。"""
    if os.name != "nt":
        raise RuntimeError("--detach 当前仅支持 Windows；未启动双端")
    run_dir = run_dir.resolve()
    flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_BREAKAWAY_FROM_JOB
    with (run_dir / "runner.log").open("ab") as log:
        process = subprocess.Popen(
            [sys.executable, str(Path(__file__).resolve()), "--lane", lane,
             "--runner-bin", runner_bin, "--worker-run-dir", str(run_dir)],
            cwd=workspace_root(), stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
            creationflags=flags,
        )
    return process.pid


def main() -> int:
    if "--stop" not in sys.argv and "--wait" not in sys.argv:
        raise SystemExit("[ERR] 不另开外部进程或可视化窗口。多端并行由当前会话派 subagent / subagent_fork。")
    started = time.time()
    parser = argparse.ArgumentParser(description="顶层编排：按端并行启动 blueprint(+test) + land-source 可视化终端")
    parser.add_argument("--lane", default="auto", help="server|client|test|both|three|server,test")
    parser.add_argument("--runner-bin", default=os.environ.get("DSH_UNUSED_BIN", "agent"))
    parser.add_argument("--dry-run", action="store_true", help="仅展开任务与 Prompt，不启动 CLI")
    parser.add_argument("--detach", action="store_true", help="独立启动多端可视化编排器")
    parser.add_argument("--stop", metavar="ORCH_DIR", help="终止指定编排目录的进程树并核实无残留")
    parser.add_argument("--wait", metavar="ORCH_DIR", help="阻塞到该编排写出 result.json 或编排器退出")
    parser.add_argument("--worker-run-dir", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.stop and args.wait:
        parser.error("--stop 与 --wait 不能同时使用")
    if args.stop:
        return stop_run(Path(args.stop))
    if args.wait:
        return wait_run(Path(args.wait))
    if args.detach and (args.dry_run or args.worker_run_dir):
        parser.error("--detach 仅支持完整的实际运行")
    args.lane = resolve_lane(args.lane)
    module = read_module()
    if args.detach and args.lane not in ("both", "three") and "," not in args.lane:
        parser.error("--detach 仅支持双端、三端或端组合")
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
            {"module": module, "pid": os.getpid(), "lane": args.lane},
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"[RUN] module={module} lane={args.lane} orchestration={workspace_relative(run_dir)}", flush=True)
    if args.detach:
        try:
            pid = launch_detached(run_dir, args.lane, runner_bin)
        except (OSError, RuntimeError) as exc:
            (run_dir / "result.json").write_text(json.dumps({"status": "failed", "reason": str(exc)}, ensure_ascii=False) + "\n", encoding="utf-8")
            raise SystemExit(f"[ERR] 独立编排器启动失败，未降级：{exc}") from exc
        print(f"[START] 多端编排器 pid={pid}；日志={run_dir / 'runner.log'}；结果={run_dir / 'result.json'}", flush=True)
        return 0
    _pipeline_timer("start", module, "3")
    try:
        execute_flow(module, runner_bin, run_dir, args.dry_run, flow, args.lane)
    except BaseException as exc:
        # 一端失败时另一端可能还在跑。这里只记编排失败，不 cancel 整段 blueprint。
        (run_dir / "result.json").write_text(json.dumps({"status": "failed", "reason": str(exc)}, ensure_ascii=False) + "\n", encoding="utf-8")
        raise
    _pipeline_timer("end", module, "3")
    timer_path = workspace_root() / "run" / module / "runtime" / "pipeline_timer.json"
    if timer_path.is_file():
        try:
            stage4 = (json.loads(timer_path.read_text(encoding="utf-8")).get("stages") or {}).get("4") or {}
        except (OSError, ValueError, TypeError):
            stage4 = {}
        if stage4.get("start") and not stage4.get("end"):
            _pipeline_timer("end", module, "4")
    if not args.dry_run:
        (run_dir / "result.json").write_text(json.dumps({"status": "pass"}, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"✅ detail-code 已完成 ⏱ 总耗时 {format_elapsed(time.time() - started)}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
