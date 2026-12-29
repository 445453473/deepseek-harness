#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# @xc.asset id: lane_window_lib
# @layer: tool
# @stage: -
# @profile: -
# @purpose: blueprint / 组合编排共用的可视化终端窗口基建（单一实现）
# @owners: tools/common

"""可视化终端窗口基建：lane 任务、窗口启动、轮询与 CLI 派发。

供 run_design_detail.py（纯 blueprint）与 tool-common-run-detail-code.py（顶层 3+4 组合）复用，
二者只各自负责任务/prompt/流程，窗口机制只此一处实现。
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

import json
import os
import re
import shlex
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import yaml

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))
import flow_log  # noqa: E402
import flow_phase  # noqa: E402

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

ROOT = Path(__file__).resolve().parents[2]
TIMER = ROOT / "scripts" / "common" / "tool-common-pipeline-timer.py"
CHANGE = workspace_root() / "run" / "change.yaml"
RUNNERS = ("main", "agent")
DEFAULT_LOG_STAGE = "blueprint"
TRANSPORT_RETRIES = 3
TRANSPORT_WAIT_SECONDS = 5
TRANSPORT_MARKERS = (
    "ECONNRESET",
    "ETIMEDOUT",
    "ECONNREFUSED",
    "EAI_AGAIN",
    "socket connection was closed",
    "socket hang up",
    "UND_ERR_",
    "Error: Transport:",
)


@dataclass(frozen=True)
class LeafTask:
    phase: str
    kind: str
    index: int
    total: int
    prompt: str
    skills: tuple[str, ...]
    stage_range: str = "3-3"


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
    from lane_lib import resolve_stage_lane

    return resolve_stage_lane("blueprint", requested, profile_lanes())


def read_module() -> str:
    if not CHANGE.is_file():
        raise SystemExit("[ERR] 缺少 %s" % workspace_relative(CHANGE))
    data = read_yaml(CHANGE)
    info = data.get("game_info") if isinstance(data.get("game_info"), dict) else {}
    module = str(info.get("game_id") or "").strip()
    if not module:
        raise SystemExit("[ERR] change.yaml 缺少 game_info.game_id")
    return module


def phase_skills(phase: dict) -> list[str]:
    return flow_phase.phase_skills(phase)


def phase_runner(phase: dict) -> str:
    return flow_phase.phase_runner(phase)


def _pipeline_timer(action: str, module: str, stage: str) -> None:
    if not TIMER.is_file():
        return
    try:
        subprocess.run([sys.executable, str(TIMER), action, "--module", module, "--stage", stage],
                       check=False)
    except Exception:  # noqa: BLE001
        pass


def write_run_metadata(run_dir: Path, task: LeafTask) -> tuple[Path, Path, Path]:
    stem = f"{task.phase}-{task.kind}"
    prompt_path = run_dir / f"{stem}.prompt.md"
    log_path = run_dir / f"{stem}.log"
    pid_path = run_dir / f"{stem}.pid"
    prompt_path.write_text(task.prompt + "\n", encoding="utf-8")
    return prompt_path, log_path, pid_path


def powershell_literal(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


_SAFE_ID = re.compile(r"^[A-Za-z0-9_-]+$")


def progress_identity() -> tuple[str, str]:
    """主会话注入的进度身份。缺一或含非法字符时不往端窗口传。"""
    run_id = os.environ.get("XC_PROGRESS_RUN_ID", "").strip()
    session = os.environ.get("XC_PROGRESS_SESSION_ID", "").strip()
    if _SAFE_ID.fullmatch(run_id) and _SAFE_ID.fullmatch(session):
        return run_id, session
    return "", ""


def write_progress_stamp(prompt_path: Path, lane: str) -> None:
    """写在 prompt 旁边，长驻 DSH 进程读不到启动环境时仍能挂上这次运行。"""
    stamp = prompt_path.with_name("lane-%s.progress.json" % lane)
    run_id, session = progress_identity()
    if not run_id or lane not in ("server", "client"):
        stamp.unlink(missing_ok=True)
        return
    stamp.write_text(json.dumps({
        "runId": run_id,
        "parentSession": session,
        "lane": lane,
    }, ensure_ascii=False) + "\n", encoding="utf-8")


def progress_powershell() -> str:
    run_id, session = progress_identity()
    if not run_id:
        return ""
    return (
        "$env:XC_PROGRESS_RUN_ID = " + powershell_literal(run_id) + "\n"
        + "$env:XC_PROGRESS_SESSION_ID = " + powershell_literal(session) + "\n"
    )


def progress_shell() -> str:
    run_id, session = progress_identity()
    if not run_id:
        return ""
    return (
        "export XC_PROGRESS_RUN_ID=%s\n" % shlex.quote(run_id)
        + "export XC_PROGRESS_SESSION_ID=%s\n" % shlex.quote(session)
    )


def transport_pattern() -> str:
    return "|".join(TRANSPORT_MARKERS)


def continue_message(prompt_path: Path) -> str:
    return (
        "传输连接已中断。已有进度就从断点继续，不要重做已完成的步骤。"
        "还没有执行过任务，就读取并执行这份说明：%s" % prompt_path
    )


def write_cmd_launcher(
    task: LeafTask,
    prompt_path: Path,
    status_path: Path,
    runner_bin: str,
    model: str,
) -> Path:
    stem = f"{task.phase}-{task.kind}"
    title = f"{stem} {task.stage_range}"
    powershell_path = prompt_path.with_suffix(".ps1")
    cmd_path = prompt_path.with_suffix(".cmd")
    # DSH 2.x：目录靠 cwd，模型由 run 子命令接收。
    # 同一 --session 贯穿重试，传输中断后续跑原会话，不新开 lane。
    # 外层是 CMD。PowerShell 只负责重试，不改控制台配色。
    # 2>&1 把输出收进传输日志；Windows PowerShell 会把原程序的错误输出当成错误记录并用默认错误色显示，先转成普通字符串再交给 Tee-Object。
    # Mac 的 bash 用 2>&1 | tee，终端不会因此改色，那边保持原样。
    command = [
        "&",
        powershell_literal(runner_bin),
        "run",
        "$message",
        "--auto",
        "--session",
        "$session",
    ]
    if model:
        command.extend(["--model", powershell_literal(model)])
    failed_path = status_path.with_suffix(".failed")
    log_path = status_path.with_suffix(".transport.log")
    write_progress_stamp(prompt_path, task.kind)
    powershell_path.write_text(
        "Set-Location -LiteralPath " + powershell_literal(str(ROOT)) + "\n"
        + "$ErrorActionPreference = 'Continue'\n"
        + "$env:XC_LANE_TITLE = " + powershell_literal(title) + "\n"
        + progress_powershell()
        + "$prompt = " + powershell_literal(f"Read the complete instructions in {prompt_path} and execute them.") + "\n"
        + "$continue = " + powershell_literal(continue_message(prompt_path)) + "\n"
        + "$session = 'ses_' + [guid]::NewGuid().ToString('N')\n"
        + "$failed = " + powershell_literal(str(failed_path)) + "\n"
        + "$log = " + powershell_literal(str(log_path)) + "\n"
        + "$pattern = " + powershell_literal(transport_pattern()) + "\n"
        + "$code = 1\n"
        + "$doneRetries = 0\n"
        + "while ($true) {\n"
        + "  if ($doneRetries -eq 0) { $message = $prompt }\n"
        + "  else {\n"
        + "    Write-Host \"[传输中断] 第 $doneRetries 次续跑原会话 $session\"\n"
        + "    $message = $continue\n"
        + "  }\n"
        + "  " + " ".join(command) + " 2>&1 | ForEach-Object { if ($_ -is [System.Management.Automation.ErrorRecord]) { $_.Exception.Message } else { \"$_\" } } | Tee-Object -FilePath $log\n"
        + "  if ($null -eq $LASTEXITCODE) { $code = 1 } else { $code = $LASTEXITCODE }\n"
        + "  if ($code -eq 0) { break }\n"
        + "  if (Test-Path -LiteralPath $failed) { break }\n"
        + "  $tail = ''\n"
        + "  if (Test-Path -LiteralPath $log) { $tail = (Get-Content -LiteralPath $log -Tail 80 -ErrorAction SilentlyContinue) -join \"`n\" }\n"
        + "  if ($tail -notmatch $pattern) { break }\n"
        + "  if ($doneRetries -ge %d) { break }\n" % TRANSPORT_RETRIES
        + "  $doneRetries++\n"
        + "  Write-Host \"[传输中断] %d 秒后继续原会话（$doneRetries/%d）\"\n" % (TRANSPORT_WAIT_SECONDS, TRANSPORT_RETRIES)
        + "  Start-Sleep -Seconds %d\n" % TRANSPORT_WAIT_SECONDS
        + "}\n"
        + "exit $code\n",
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
    title = f"{stem} {task.stage_range}"
    write_progress_stamp(prompt_path, task.kind)
    launcher_path = prompt_path.with_suffix(".command")
    command = [
        shlex.quote(runner_bin),
        "run",
        '"$message"',
        "--auto",
        "--session",
        '"$session"',
    ]
    if model:
        command.extend(["--model", shlex.quote(model)])
    failed_path = status_path.with_suffix(".failed")
    log_path = status_path.with_suffix(".transport.log")
    launcher_path.write_text(
        "#!/bin/bash\n"
        "set -o pipefail\n"
        f"cd {shlex.quote(str(ROOT))}\n"
        f"export XC_LANE_TITLE={shlex.quote(title)}\n"
        + progress_shell()
        + f"printf '\\033]0;{title}\\007'\n"
        f"prompt=$(cat {shlex.quote(str(prompt_path))})\n"
        f"continue_prompt={shlex.quote(continue_message(prompt_path))}\n"
        "session=\"ses_$(od -An -N16 -tx1 /dev/urandom | tr -d ' \\n')\"\n"
        f"failed={shlex.quote(str(failed_path))}\n"
        f"log={shlex.quote(str(log_path))}\n"
        "done_retries=0\n"
        "while true; do\n"
        "  if [ \"$done_retries\" -eq 0 ]; then message=\"$prompt\";\n"
        "  else echo \"[传输中断] 第 ${done_retries} 次续跑原会话 ${session}\"; message=\"$continue_prompt\"; fi\n"
        "  " + " ".join(command) + " 2>&1 | tee \"$log\"\n"
        "  task_exit=$?\n"
        "  if [ \"$task_exit\" -eq 0 ]; then break; fi\n"
        "  if [ -f \"$failed\" ]; then break; fi\n"
        f"  if ! tail -n 80 \"$log\" | grep -E {shlex.quote(transport_pattern())} >/dev/null; then break; fi\n"
        f"  if [ \"$done_retries\" -ge {TRANSPORT_RETRIES} ]; then break; fi\n"
        "  done_retries=$((done_retries + 1))\n"
        f"  echo \"[传输中断] {TRANSPORT_WAIT_SECONDS} 秒后继续原会话（${{done_retries}}/{TRANSPORT_RETRIES}）\"\n"
        f"  sleep {TRANSPORT_WAIT_SECONDS}\n"
        "done\n"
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
    module = ""
    run_json = run_dir / "run.json"
    if run_json.is_file():
        try:
            module = str(json.loads(run_json.read_text(encoding="utf-8")).get("module") or "").strip()
        except (OSError, ValueError):
            module = ""
    if not module:
        module = run_dir.parent.parent.name
    name = f"{task.phase}-{task.kind}-{task.index}"
    subprocess.run(
        [sys.executable, str(TIMER), "event", "--module", module, "--kind", "agent", "--name", name, "--status", status],
        check=False,
    )


def run_cmd_wave(
    runner_bin: str,
    model: str,
    run_dir: Path,
    tasks: list[LeafTask],
    dry_run: bool,
    log_stage: str = DEFAULT_LOG_STAGE,
) -> None:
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
        module_root = run_dir.parent.parent.parent
        context = flow_log.safe_launch_context(module_root, log_stage, task.kind, "cmd", f"{task.phase}-{task.kind}")
        contexts[task.kind] = context
        started_at[task.kind] = time.monotonic()
        env = {**os.environ, **context, "XC_WORKSPACE": str(workspace_root())}
        try:
            if os.name == "nt":
                process = subprocess.Popen(
                    ["cmd.exe", "/c", str(launcher_path)],
                    cwd=workspace_root(),
                    env=env,
                    creationflags=subprocess.CREATE_NEW_CONSOLE | subprocess.CREATE_NEW_PROCESS_GROUP,
                )
            else:
                process = subprocess.Popen(["open", "-n", "-a", "Terminal", str(launcher_path)], cwd=workspace_root(), env=env)
        except OSError as exc:
            flow_log.safe_finish_launch(context, "failed", int((time.monotonic() - started_at[task.kind]) * 1000), str(exc))
            raise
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
            failed_path = done_path.with_suffix(".failed")
            if failed_path.is_file():
                reason = failed_path.read_text(encoding="utf-8-sig").strip() or "未提供失败原因"
                flow_log.safe_finish_launch(contexts.get(task.kind, {}), "failed", int((time.monotonic() - started_at[task.kind]) * 1000), reason)
                failed.append(f"{task.phase}-{task.kind} 失败：{reason}")
                continue
            if status_path.is_file():
                code = read_status_code(status_path)
                if code:
                    reason = f"{task.phase}-{task.kind} 可视化终端退出 exit={code}，原因需查看该端窗口与日志"
                else:
                    reason = f"{task.phase}-{task.kind} TUI 已退出但未写 done 文件，原因未记录"
                flow_log.safe_finish_launch(contexts.get(task.kind, {}), "failed", int((time.monotonic() - started_at[task.kind]) * 1000), reason)
                failed.append(reason)
                continue
            if launcher.poll() is not None and (os.name == "nt" or launcher.returncode != 0):
                reason = f"{task.phase}-{task.kind} 可视化终端已退出但未写状态文件 exit={launcher.returncode}，无法确定关闭原因"
                flow_log.safe_finish_launch(contexts.get(task.kind, {}), "unknown", int((time.monotonic() - started_at[task.kind]) * 1000), reason)
                failed.append(reason)
                continue
            remaining.append((task, launcher, status_path, done_path))
        pending = remaining
        if pending:
            time.sleep(1)
    if not dry_run:
        for task in tasks:
            _agent_event(run_dir, task, "end")
    if failed:
        raise RuntimeError("可视化终端任务失败：\n" + "\n".join(failed))


def dsh_command(runner_bin: str, args: list[str]) -> list[str]:
    if os.name == "nt" and runner_bin.lower().endswith((".cmd", ".bat")):
        return ["cmd.exe", "/c", runner_bin, *args]
    return [runner_bin, *args]


def run_wave(
    runner_bin: str,
    model: str,
    run_dir: Path,
    tasks: list[LeafTask],
    dry_run: bool,
    runner: str,
    cli_title_prefix: str = "blueprint",
    log_stage: str = DEFAULT_LOG_STAGE,
) -> None:
    if runner == "cmd":
        run_cmd_wave(runner_bin, model, run_dir, tasks, dry_run, log_stage)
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
        context = flow_log.safe_launch_context(run_dir.parent.parent.parent, log_stage, task.kind, "cli", f"{task.phase}-{task.kind}")
        contexts[task.kind] = context
        started_at[task.kind] = time.monotonic()
        try:
            process = subprocess.Popen(
                dsh_command(runner_bin, [
                "run",
                "--auto",
                *(["--model", model] if model else []),
                "--format",
                "json",
                "--title",
                f"{cli_title_prefix}-{task.phase}-{task.kind}",
                task.prompt,
                ]),
                cwd=workspace_root(),
                env={**os.environ, **context, "XC_WORKSPACE": str(workspace_root())},
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                start_new_session=True,
            )
        except OSError as exc:
            flow_log.safe_finish_launch(context, "failed", int((time.monotonic() - started_at[task.kind]) * 1000), str(exc))
            raise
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
            continue
        if not done_path.is_file():
            failed.append(f"{task.phase}-{task.kind} exit=0 但未写 {done_path.name}")
            continue
        print(f"[OK] {task.phase}-{task.kind}", flush=True)
    if not dry_run:
        for task in tasks:
            _agent_event(run_dir, task, "end")
    if failed:
        raise RuntimeError("后台 CLI 任务失败：\n" + "\n".join(failed))


def pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def read_orch_result(result_path: Path) -> tuple[str, str]:
    if not result_path.is_file():
        return "", ""
    try:
        data = json.loads(result_path.read_text(encoding="utf-8"))
    except (ValueError, TypeError, json.JSONDecodeError):
        return "", ""
    return str(data.get("status") or ""), str(data.get("reason") or "")


def orch_pid(run_dir: Path) -> int:
    meta = run_dir / "run.json"
    if not meta.is_file():
        return 0
    try:
        return int(json.loads(meta.read_text(encoding="utf-8")).get("pid") or 0)
    except (ValueError, TypeError, json.JSONDecodeError):
        return 0


def wait_orchestration(run_dir: Path) -> int:
    """阻塞到编排器写出结果或进程退出。主会话只调用一次。"""
    run_dir = run_dir.resolve()
    if not run_dir.is_dir():
        print(f"[ERR] 编排目录不存在：{run_dir}", flush=True)
        return 1
    result_path = run_dir / "result.json"
    while True:
        status, reason = read_orch_result(result_path)
        if status:
            print(f"[WAIT] status={status}" + (f" reason={reason}" if reason else ""), flush=True)
            return 0 if status == "pass" else 1
        pid = orch_pid(run_dir)
        if pid > 0 and not pid_alive(pid):
            time.sleep(1)
            status, reason = read_orch_result(result_path)
            if status:
                print(f"[WAIT] status={status}" + (f" reason={reason}" if reason else ""), flush=True)
                return 0 if status == "pass" else 1
            print("[WAIT] 编排器已退出且未写 result.json，原因未知。另一端可能仍在执行。", flush=True)
            return 1
        time.sleep(1)


def _registered_pids(run_dir: Path) -> list[int]:
    pids: list[int] = []
    pid = orch_pid(run_dir)
    if pid > 0:
        pids.append(pid)
    for pid_path in sorted(run_dir.glob("lane-*.pid")):
        text = pid_path.read_text(encoding="ascii", errors="ignore").strip()
        if text.isdigit():
            pids.append(int(text))
    return list(dict.fromkeys(pids))


def stop_orchestration(run_dir: Path) -> int:
    """按登记终止编排进程树；已写出的 result.json 不覆盖。"""
    run_dir = run_dir.resolve()
    if not run_dir.is_dir():
        print(f"[ERR] 编排目录不存在：{run_dir}", flush=True)
        return 1
    result_path = run_dir / "result.json"
    finished, _reason = read_orch_result(result_path)
    pids = _registered_pids(run_dir)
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


def launch_worker(script: Path, run_dir: Path, args: list[str]) -> int:
    """独立运行编排脚本。端窗口仍由该脚本按原样打开。"""
    if os.name != "nt":
        raise RuntimeError("--detach 当前仅支持 Windows；未启动双端")
    run_dir = run_dir.resolve()
    flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_BREAKAWAY_FROM_JOB
    with (run_dir / "runner.log").open("ab") as log:
        process = subprocess.Popen(
            [sys.executable, str(script), *args],
            cwd=workspace_root(),
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
            creationflags=flags,
        )
    return process.pid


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
