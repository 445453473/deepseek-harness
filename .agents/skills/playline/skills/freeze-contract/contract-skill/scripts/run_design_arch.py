#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""由当前会话执行 contract 的叶子任务。"""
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
from bootstrap import resolve_workspace_path, skill_root, workspace_relative, workspace_root  # noqa: E402

import argparse
import glob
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
SKILLS = ROOT / "skills" / "freeze-contract"
FLOW = SKILLS / "contract-skill" / "references" / "yaml" / "flow.yaml"
CHANGE = workspace_root() / "run" / "change.yaml"
TIMER = ROOT / "scripts" / "common" / "tool-common-pipeline-timer.py"

_COMMON = ROOT / "scripts" / "common"
if str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
from game_identity import load_spce  # noqa: E402
from profile_yaml import resolve_skill_yaml, file_path, profile_data  # noqa: E402
import flow_log  # noqa: E402
import flow_phase  # noqa: E402
from knowledge_paths import resolve_template_ref  # noqa: E402


def load_target() -> dict:
    data = load_spce(ROOT)
    if not data:
        raise RuntimeError("缺少 xc_spce_info.json")
    return data


def logic_names(info: dict) -> tuple[str, str]:
    gi = info.get("game_info") if isinstance(info.get("game_info"), dict) else {}
    sv = info.get("server") if isinstance(info.get("server"), dict) else {}
    series = str(sv.get("logic_series") or gi.get("logic_series") or "")
    game = str(sv.get("logic_game") or gi.get("logic_game") or "")
    return series, game


def _pipeline_timer(action: str, module: str, stage: str) -> None:
    if not TIMER.is_file():
        return
    try:
        subprocess.run([sys.executable, str(TIMER), action, "--module", module, "--stage", stage],
                       check=False)
    except Exception:  # noqa: BLE001
        pass
PLACEHOLDER = re.compile(r"\{([a-z_]+)\}")
FLOW_EX_STATE = re.compile(r"kGameExState(?!Init\b)(?!Count\b)(?!Max\b)[A-Za-z0-9]+")
FLOW_NONE = "本玩法无新增流程阶段宏"
MODULE_SKILLS = {
    "3-contract-other-module-skill": "other",
    "4-contract-proto-skill": "proto",
}
RUNNERS = ("main", "agent")
DSH_SERVER_ENV = ("DSH_UNUSED_USERNAME", "DSH_UNUSED_PASSWORD")


@dataclass(frozen=True)
class LeafTask:
    phase: str
    kind: str
    index: int
    total: int
    prompt: str
    wave: int = 1


def read_yaml(path: Path) -> dict:
    with path.open(encoding="utf-8") as source:
        return yaml.safe_load(source) or {}


def read_module() -> str:
    if not CHANGE.is_file():
        raise SystemExit("[ERR] 缺少 %s" % CHANGE)
    data = read_yaml(CHANGE)
    info = data.get("game_info") if isinstance(data.get("game_info"), dict) else {}
    module = str(info.get("game_id") or "").strip()
    if not module:
        raise SystemExit("[ERR] change.yaml 缺少 game_info.game_id")
    return module


def repo_path(path: str, module: str, series: str, game: str, profile: str = "") -> str:
    expanded = (
        path.replace("<module>", module)
        .replace("<series>", series)
        .replace("<game>", game)
        .replace("<profile>", profile)
    )
    if expanded.startswith("knowledge/"):
        from pack import knowledge_root

        from pack import flatten_pack_rel

        return str((knowledge_root() / flatten_pack_rel(expanded)).resolve())
    if expanded.startswith("kb/") or expanded.startswith("packs/"):
        from pack import knowledge_root

        from pack import flatten_pack_rel

        rel = expanded.split("/", 2)[-1] if expanded.startswith("packs/") else expanded
        return str((knowledge_root() / flatten_pack_rel(rel)).resolve())
    return expanded


def item_outputs(item: dict, module: str, series: str, game: str, profile: str = "") -> list[Path]:
    raw = item["output"]
    names = [raw] if isinstance(raw, str) else list(raw)
    paths = []
    for name in names:
        expanded = repo_path(str(name), module, series, game, profile)
        path = Path(expanded)
        paths.append(path if path.is_absolute() else module_dir(module) / expanded)
    return paths


def format_template(template: str, values: dict[str, str]) -> str:
    return PLACEHOLDER.sub(lambda match: values.get(match.group(1), match.group(0)), template)


def module_dir(module: str) -> Path:
    return workspace_root() / "run" / module / "contract"


def game_series() -> str:
    series, _game = logic_names(load_target())
    return series


def expand_input_paths(raw_inputs, module, series, game, profile, code_root, template_id):
    result = []
    for raw in raw_inputs:
        value = repo_path(str(raw), module, series, game, profile).replace("<template_id>", template_id)
        match = re.fullmatch(r"<([A-Za-z_][A-Za-z0-9_]*)>", value)
        if match:
            path = file_path(code_root, match.group(1), series=series, game=game)
            if path is None:
                raise ValueError(f"无法展开输入占位符：{value}")
            value = str(path)
        if re.search(r"<[^>]+>", value):
            raise ValueError(f"无法展开输入占位符：{value}")
        path = Path(value)
        value = str(path if path.is_absolute() else resolve_workspace_path(str(path)))
        if glob.has_magic(value):
            matches = sorted(match for match in glob.glob(value, recursive=True) if Path(match).is_file())
            if not matches:
                raise ValueError(f"输入路径未匹配：{value}")
            result.extend(str(Path(match).resolve()) for match in matches)
        else:
            if not path.is_absolute():
                path = resolve_workspace_path(str(path))
            if not path.is_file():
                raise ValueError(f"输入文件不存在：{path}")
            from pack import knowledge_root

            client_root = (knowledge_root(profile) / "frameworks" / "client").resolve()
            resolved = path.resolve()
            if resolved.is_relative_to(client_root):
                resolved = resolve_template_ref(resolved, client_root)
            result.append(str(resolved))
    return list(dict.fromkeys(result))


def build_tasks(module: str, phase: str, selected_wave: int | None = None) -> list[LeafTask]:
    definitions = {
        "proto": {
            "skill": SKILLS / "4-contract-proto-skill",
            "yaml": "references/yaml/proto.yaml",
            "agent": "agents/proto-architect.md",
        },
        "other": {
            "skill": SKILLS / "3-contract-other-module-skill",
            "yaml": "references/yaml/other.yaml",
            "agent": "references/agents/module-architect.md",
        },
    }
    definition = definitions[phase]
    skill_root = definition["skill"]
    config = read_yaml(resolve_skill_yaml(skill_root, Path(definition["yaml"]).name))
    info = load_target()
    series, game = logic_names(info)
    profile = str(info["project_profile"])
    profile_info = profile_data(ROOT, profile)
    raw_root = str(profile_info.get("code_root") or "")
    if not raw_root:
        raise ValueError("profile 缺 code_root")
    code_root = Path(raw_root)
    if not code_root.is_absolute():
        code_root = resolve_workspace_path(str(raw_root))
    template_id = str((info.get("project_info") or {}).get("baseline_game_id") or "10001")
    modules = config.get("modules", [])
    tasks: list[LeafTask] = []
    for index, item in enumerate(modules, start=1):
        if selected_wave is not None and int(item.get("wave") or 1) != selected_wave:
            continue
        kind = str(item["type"])
        publish = item.get("publish", config.get("publish"))
        rules = item.get("rules", config.get("rules"))
        if not publish or not rules:
            raise ValueError(f"{phase}-{kind} 缺少 publish 或 rules")
        agent_path = skill_root / str(item.get("agent") or definition["agent"])
        agent_text = agent_path.read_text(encoding="utf-8-sig")
        prompt_section = agent_text.split("## 标准 Prompt", 1)[1]
        prompt_template = prompt_section.split("```", 1)[1].split("```", 1)[0].strip()
        closing_card = agent_text.split("## 收尾硬卡", 1)[1].split("```", 1)[1].split("```", 1)[0].strip()
        inputs = expand_input_paths(item.get("input_files", []), module, series, game, profile, code_root, template_id)
        outputs = item_outputs(item, module, series, game, profile)
        values = {
            "type": kind,
            "n": str(index),
            "total": str(len(modules)),
            "input_files": "\n  - ".join(inputs),
            "publish_template_path": str((skill_root / str(publish)).resolve()),
            "rules_path": str((skill_root / str(rules)).resolve()),
            "module_arch_dir": str(module_dir(module).resolve()),
            "output_path": "\n  - ".join(str(path.resolve()) for path in outputs),
            "series": series,
        }
        if phase == "proto":
            ownership_path = module_dir(module) / "runtime/code_ownership.yaml"
            if not ownership_path.is_file():
                raise ValueError(f"缺代码归属：{ownership_path}")
            state = str(read_yaml(ownership_path).get("series_state") or "")
            if state not in {"existing", "new"}:
                raise ValueError("代码归属缺有效 series_state")
            common = file_path(code_root, "common_proto", series=series, game=game)
            if state == "existing" and (common is None or not common.is_file()):
                raise ValueError("系列协议基线不存在")
            values["series_state"] = state
            values["series_proto_path"] = str(common if state == "existing" else module_dir(module) / "protocol" / f"{series}_protocol.proto")
            values["play_proto_path"] = str(module_dir(module) / "protocol" / f"{game}_protocol.proto")
            if state == "existing":
                series_output = module_dir(module) / "protocol" / f"{series}_protocol.proto"
                values["output_path"] = "\n  - ".join(str(path.resolve()) for path in outputs if path != series_output)
        prompt = format_template(prompt_template, values)
        prompt = prompt.replace("<series>", series).replace("<game>", game)
        prompt = f"{prompt}\n\n{format_template(closing_card, values)}"
        tasks.append(LeafTask(phase, kind, index, len(modules), prompt, int(item.get("wave") or 1)))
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


def standalone_runner_env() -> dict[str, str]:
    env = os.environ.copy()
    for name in DSH_SERVER_ENV:
        env.pop(name, None)
    env["XC_WORKSPACE"] = str(workspace_root())
    return env


def write_cmd_launcher(
    task: LeafTask,
    prompt_path: Path,
    status_path: Path,
    runner_bin: str,
    model: str,
) -> Path:
    stem = f"{task.phase}-{task.kind}"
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
    powershell_path.write_text(
        "Set-Location -LiteralPath " + powershell_literal(str(ROOT)) + "\n"
        + "Remove-Item Env:DSH_UNUSED_USERNAME, Env:DSH_UNUSED_PASSWORD -ErrorAction SilentlyContinue\n"
        + "$prompt = " + powershell_literal(f"Read the complete instructions in {prompt_path} and execute them.") + "\n"
        + " ".join(command)
        + "\nexit $LASTEXITCODE\n",
        encoding="utf-8-sig",
    )
    cmd_path.write_text(
        "@echo off\n"
        "chcp 65001 >nul\n"
        f"title contract-{stem}\n"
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
        "unset DSH_UNUSED_USERNAME DSH_UNUSED_PASSWORD\n"
        f"printf '\\033]0;contract-{stem}\\007'\n"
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


def _agent_event(run_dir: Path, task: "LeafTask", status: str) -> None:
    module = run_dir.parent.parent.name
    name = f"{task.phase}-{task.kind}-{task.index}"
    subprocess.run(
        [sys.executable, str(TIMER), "event", "--module", module, "--kind", "agent", "--name", name, "--status", status],
        check=False,
    )


def run_cmd_wave(runner_bin: str, model: str, run_dir: Path, tasks: list[LeafTask], dry_run: bool) -> None:
    launches: list[tuple[LeafTask, subprocess.Popen[bytes], Path]] = []
    contexts = {}
    starts = {}
    for task in tasks:
        prompt_path, log_path, pid_path = write_run_metadata(run_dir, task)
        status_path = pid_path.with_suffix(".status")
        if os.name == "nt":
            launcher_path = write_cmd_launcher(task, prompt_path, status_path, runner_bin, model)
        elif sys.platform == "darwin":
            launcher_path = write_terminal_launcher(task, prompt_path, status_path, runner_bin, model)
        else:
            raise RuntimeError("runner=cmd 仅支持 Windows CMD 与 macOS Terminal.app")
        if dry_run:
            pid_path.write_text("dry-run\n", encoding="ascii")
            print(f"[DRY-RUN] {task.phase}-{task.kind} launcher={workspace_relative(launcher_path)}", flush=True)
            continue
        context = flow_log.safe_launch_context(run_dir.parent.parent.parent, "contract", "shared", "cmd", f"{task.phase}-{task.kind}")
        contexts[(task.phase, task.kind)] = context
        starts[(task.phase, task.kind)] = time.monotonic()
        env = {**standalone_runner_env(), **context}
        if os.name == "nt":
            process = subprocess.Popen(
                ["cmd.exe", "/c", str(launcher_path)],
                cwd=workspace_root(),
                env=env,
                creationflags=subprocess.CREATE_NEW_CONSOLE | subprocess.CREATE_NEW_PROCESS_GROUP,
            )
        else:
            process = subprocess.Popen(
                ["open", "-n", "-a", "Terminal", str(launcher_path)],
                cwd=workspace_root(),
                env=env,
            )
        pid_path.write_text(f"{process.pid}\n", encoding="ascii")
        print(f"[START] {task.phase}-{task.kind} launcher={workspace_relative(launcher_path)}", flush=True)
        launches.append((task, process, status_path))
        _agent_event(run_dir, task, "start")

    pending = list(launches)
    failed: list[str] = []
    while pending:
        remaining: list[tuple[LeafTask, subprocess.Popen[bytes], Path]] = []
        for task, launcher, status_path in pending:
            if status_path.is_file():
                raw_code = status_path.read_text(encoding="ascii").strip()
                try:
                    code = int(raw_code)
                except ValueError:
                    code = -1
                key = (task.phase, task.kind)
                flow_log.safe_finish_launch(contexts.get(key, {}), "passed" if code == 0 else "failed", int((time.monotonic() - starts[key]) * 1000), f"exit={code}")
                if code:
                    failed.append(f"{task.phase}-{task.kind} exit={code}")
                else:
                    print(f"[OK] {task.phase}-{task.kind}", flush=True)
                continue
            if launcher.poll() not in (None, 0):
                key = (task.phase, task.kind)
                flow_log.safe_finish_launch(contexts.get(key, {}), "failed", int((time.monotonic() - starts[key]) * 1000), f"exit={launcher.returncode}")
                failed.append(f"{task.phase}-{task.kind} 可视化终端启动失败 exit={launcher.returncode}")
                continue
            remaining.append((task, launcher, status_path))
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
    starts = {}
    captures = {}
    for task in tasks:
        prompt_path, log_path, pid_path = write_run_metadata(run_dir, task)
        if dry_run:
            pid_path.write_text("dry-run\n", encoding="ascii")
            log_path.write_text("[DRY-RUN] 未启动外部 CLI\n", encoding="utf-8")
            print(f"[DRY-RUN] {task.phase}-{task.kind} prompt={workspace_relative(prompt_path)}", flush=True)
            continue
        key = (task.phase, task.kind)
        context = flow_log.safe_launch_context(run_dir.parent.parent.parent, "contract", "shared", "cli", f"{task.phase}-{task.kind}")
        contexts[key] = context
        starts[key] = time.monotonic()
        process = subprocess.Popen(
            [
                runner_bin,
                "run",
                "--auto",
                *flow_phase.model_args(model),
                "--format",
                "json",
                "--title",
                f"contract-{task.phase}-{task.kind}",
                task.prompt,
            ],
                cwd=workspace_root(),
            env={**standalone_runner_env(), **context},
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=True,
        )
        captures[key] = flow_log.capture_process(context, process, log_path)
        pid_path.write_text(f"{process.pid}\n", encoding="ascii")
        print(f"[START] {task.phase}-{task.kind} pid={process.pid} model={model} prompt={workspace_relative(prompt_path)}", flush=True)
        processes.append((task, process, log_path))
        _agent_event(run_dir, task, "start")

    failed: list[str] = []
    for task, process, log_path in processes:
        code = process.wait()
        key = (task.phase, task.kind)
        for thread in captures[key]:
            thread.join()
        flow_log.safe_finish_launch(contexts.get(key, {}), "passed" if code == 0 else "failed", int((time.monotonic() - starts[key]) * 1000), f"exit={code}")
        if code:
            failed.append(f"{task.phase}-{task.kind} exit={code} log={workspace_relative(log_path)}")
        else:
            print(f"[OK] {task.phase}-{task.kind}", flush=True)
    for task in tasks:
        _agent_event(run_dir, task, "end")
    if failed:
        raise RuntimeError("后台 CLI 任务失败：\n" + "\n".join(failed))


def validate_wave(module: str, tasks: list[LeafTask]) -> None:
    missing: list[str] = []
    for task in tasks:
        config_name = {"proto": "proto.yaml", "other": "other.yaml"}[task.phase]
        skill_name = {
            "proto": "4-contract-proto-skill",
            "other": "3-contract-other-module-skill",
        }[task.phase]
        config = read_yaml(resolve_skill_yaml(SKILLS / skill_name, config_name))
        item = config["modules"][task.index - 1]
        series, game = logic_names(load_target())
        outputs = item_outputs(item, module, series, game)
        if task.phase == "proto":
            owner = module_dir(module) / "runtime/code_ownership.yaml"
            if not owner.is_file():
                raise RuntimeError(f"缺代码归属：{owner}")
            state = str(read_yaml(owner).get("series_state") or "")
            if state not in {"existing", "new"}:
                raise RuntimeError("代码归属缺有效 series_state")
            if state == "existing":
                outputs = [path for path in outputs if path != module_dir(module) / "protocol" / f"{series}_protocol.proto"]
        for output in outputs:
            if not output.is_file() or not output.read_text(encoding="utf-8").strip():
                missing.append(f"{task.phase}-{task.kind}: 缺少或为空 {workspace_relative(output)}")
                continue
            content = output.read_text(encoding="utf-8")
            if "{{" in content or "TBD" in content:
                missing.append(f"{task.phase}-{task.kind}: 产物含模板占位 {workspace_relative(output)}")
            if task.phase == "other" and task.kind == "flow":
                leftover = "{kGameExStateXxx}" in content or "| `{N}` |" in content
                has_ex = bool(FLOW_EX_STATE.search(content))
                has_none = FLOW_NONE in content
                if leftover:
                    missing.append(f"{task.phase}-{task.kind}: 仍含模板占位 {workspace_relative(output)}")
                elif has_ex and has_none:
                    missing.append(f"{task.phase}-{task.kind}: 同时有业务宏与「无新增」声明 {workspace_relative(output)}")
                elif not has_ex and not has_none:
                    missing.append(
                        f"{task.phase}-{task.kind}: 空表 {workspace_relative(output)}："
                        "须有 kGameExState* 业务行，或写「本玩法无新增流程阶段宏」"
                    )
            if task.phase == "other" and task.kind == "fan":
                leftover = "{fan_name}" in content or "{kFTXxx}" in content or "{mult}" in content
                if leftover:
                    missing.append(f"{task.phase}-{task.kind}: 仍含模板占位 {workspace_relative(output)}")
    if missing:
        raise RuntimeError("产物闸门失败：\n" + "\n".join(missing))


def run_scaffold() -> None:
    for script in ("tool-da-scaffold-server.py", "tool-da-scaffold-client.py"):
        path = SKILLS / "freeze-contract-scaffold-skill" / "scripts" / script
        subprocess.run([sys.executable, str(path)], cwd=workspace_root(), check=True)


def proto_runtime_ids() -> tuple[str, str, str, Path]:
    info = load_target()
    series, game = logic_names(info)
    scaffold_scripts = SKILLS / "freeze-contract-scaffold-skill" / "scripts"
    sys.path.insert(0, str(scaffold_scripts))
    try:
        from _identity import bundle_block  # type: ignore[import-not-found]
    finally:
        sys.path.pop(0)
    code_root = bundle_block(str(info["project_profile"]), "scaffold").get("code_root")
    if not code_root:
        raise RuntimeError("scaffold.code_root 未声明，无法执行 proto compute/sync/validate")
    return series, game, str(info["project_profile"]), resolve_workspace_path(str(code_root))


def run_proto_compute(module: str) -> None:
    series, game, _profile, code_root = proto_runtime_ids()
    script = SKILLS / "4-contract-proto-skill" / "scripts" / "tool-da-compute-proto-xyid.py"
    subprocess.run(
        [
            sys.executable,
            str(script),
            "--module-dir",
            str(module_dir(module)),
            "--code-root",
            str(code_root),
            "--series",
            series,
            "--game",
            game,
        ],
                cwd=workspace_root(),
        check=True,
    )


def run_proto_gate(module: str) -> None:
    series, game, _profile, code_root = proto_runtime_ids()
    arch_dir = module_dir(module)
    proto_scripts = SKILLS / "4-contract-proto-skill" / "scripts"
    for script in ("tool-da-sync-proto-to-code-root.py", "tool-da-validate-proto-artifacts.py"):
        subprocess.run(
            [
                sys.executable,
                str(proto_scripts / script),
                "--module-dir",
                str(arch_dir),
                "--code-root",
                str(code_root),
                "--series",
                series,
                "--game",
                game,
            ],
                cwd=workspace_root(),
            check=True,
        )


def phase_skills(phase: dict) -> list[str]:
    return flow_phase.phase_skills(phase)


def phase_runner(phase: dict) -> str:
    return flow_phase.phase_runner(phase)


def run_script_skill(skill: str, module: str) -> None:
    if skill == "freeze-contract-scaffold-skill":
        run_scaffold()
        return
    raise ValueError(f"未知脚本 skill: {skill}")


def run_gate(script: str, module: str, extra: list[str] | None = None) -> None:
    path = SKILLS / "4-contract-proto-skill" / "scripts" / script
    cmd = [sys.executable, str(path), "--module-dir", str(module_dir(module))]
    if extra:
        cmd.extend(extra)
    subprocess.run(cmd, cwd=workspace_root(), check=True)


def finish_module_skill(skill: str, module: str, tasks: list[LeafTask], dry_run: bool) -> None:
    if dry_run:
        return
    validate_wave(module, tasks)
    if skill == "3-contract-other-module-skill":
        run_gate("tool-da-check-fan-freeze.py", module)
    if skill == "4-contract-proto-skill":
        run_gate("tool-da-check-step-chain.py", module)
        run_gate("tool-da-check-slot-capacity.py", module)
        series, _game, _profile, code_root = proto_runtime_ids()
        run_gate("tool-da-check-relink.py", module, ["--code-root", str(code_root), "--series", series])
        run_proto_gate(module)


def run_module_skill(
    skill: str,
    module: str,
    runner_bin: str,
    model: str,
    run_dir: Path,
    dry_run: bool,
    mode: str,
    runner: str,
) -> None:
    if skill == "4-contract-proto-skill" and not dry_run:
        run_proto_compute(module)
    phase = MODULE_SKILLS[skill]
    skill_root = SKILLS / skill
    config = read_yaml(resolve_skill_yaml(skill_root, phase + ".yaml"))
    waves = sorted({int(item.get("wave") or 1) for item in config.get("modules", [])})
    tasks = []
    for wave in waves:
        group = build_tasks(module, phase, wave)
        tasks.extend(group)
        if mode == "sequential":
            for task in group:
                run_wave(runner_bin, model, run_dir, [task], dry_run, runner)
        else:
            run_wave(runner_bin, model, run_dir, group, dry_run, runner)
        if phase == "other" and not dry_run and any(task.kind == "config" for task in group):
            run_gate("tool-da-check-config-spec.py", module)
        if not dry_run:
            validate_wave(module, group)
    finish_module_skill(skill, module, tasks, dry_run)


def execute_phase(
    phase: dict,
    module: str,
    runner_bin: str,
    run_dir: Path,
    dry_run: bool,
    runner: str,
) -> None:
    mode = flow_phase.phase_mode(phase)
    model = flow_phase.phase_model(phase)
    if not dry_run:
        flow_phase.require_known_model(model, runner_bin, ",".join(phase_skills(phase)))
    names = phase_skills(phase)
    if not dry_run and "4-contract-proto-skill" in names and mode == "parallel":
        run_proto_compute(module)
    if mode == "parallel":
        tasks: list[LeafTask] = []
        scripts: list[str] = []
        for name in names:
            if name in MODULE_SKILLS:
                tasks.extend(build_tasks(module, MODULE_SKILLS[name]))
            else:
                scripts.append(name)
        if tasks:
            run_wave(runner_bin, model, run_dir, tasks, dry_run, runner)
            for name in names:
                if name in MODULE_SKILLS:
                    skill_tasks = [task for task in tasks if task.phase == MODULE_SKILLS[name]]
                    finish_module_skill(name, module, skill_tasks, dry_run)
        if not dry_run:
            for name in scripts:
                run_script_skill(name, module)
        return
    for name in names:
        if name in MODULE_SKILLS:
            run_module_skill(name, module, runner_bin, model, run_dir, dry_run, mode, runner)
        elif not dry_run:
            run_script_skill(name, module)


def execute_flow(module: str, runner_bin: str, run_dir: Path, dry_run: bool, flow: dict, phase_name: str | None) -> None:
    phases = list(flow.get("phases", []))
    if not phase_name:
        runners = [phase_runner(phase) for phase in phases]
        if not any(runner in ("agent") for runner in runners):
            raise RuntimeError("没有可由 CLI 执行的步骤，请由主 Agent 按 flow.yaml 执行")
        if any(runner not in ("agent") for runner in runners):
            raise RuntimeError("流程包含主 Agent 或其他执行者步骤，禁止 CLI 跳过后报告完成")
    selected = False
    for phase in phases:
        names = phase_skills(phase)
        if phase_name and phase_name not in names:
            continue
        selected = True
        runner = phase_runner(phase)
        label = ",".join(names)
        if runner not in ("agent"):
            if phase_name:
                raise SystemExit(f"[ERR] {label} runner={runner}：由主 Agent 执行，不要跑本脚本")
            print(f"[SKIP] {label} runner={runner}", flush=True)
            continue
        selected_phase = phase
        if phase_name and len(names) > 1:
            selected_phase = {**phase, "skills": [phase_name]}
            label = phase_name
        print(f"[PHASE] {label} mode={phase.get('mode', 'sequential')} runner={runner} model={phase.get('model')}", flush=True)
        execute_phase(selected_phase, module, runner_bin, run_dir, dry_run, runner)
    if phase_name and not selected:
        raise SystemExit(f"[ERR] flow.yaml 中没有 phase: {phase_name}")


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
    raise SystemExit("[ERR] 不另开外部进程或可视化窗口。本阶段由当前会话按 flow.yaml 执行。")
    started = time.time()
    parser = argparse.ArgumentParser(description="按 flow.yaml 执行 runner=agent/cmd 的 phase")
    parser.add_argument("--phase", help="只跑指定 skill")
    parser.add_argument("--runner-bin", default=os.environ.get("DSH_UNUSED_BIN", "agent"))
    parser.add_argument("--dry-run", action="store_true", help="仅展开任务与 Prompt，不启动 CLI 或脚本")
    args = parser.parse_args()
    module = read_module()
    _pipeline_timer("start", module, "2")
    flow = read_yaml(FLOW)
    runner_bin = shutil.which(args.runner_bin) or args.runner_bin
    if not args.dry_run and not Path(runner_bin).exists() and shutil.which(args.runner_bin) is None:
        raise SystemExit("[ERR] 本入口不启动外部 CLI。请在当前会话执行本阶段。")

    run_id = time.strftime("%Y%m%d-%H%M%S") + f"-{time.time_ns() % 1_000_000_000:09d}"
    run_dir = module_dir(module) / ".orchestration" / run_id
    run_dir.mkdir(parents=True, exist_ok=False)
    (run_dir / "run.json").write_text(
        json.dumps({"module": module, "pid": os.getpid(), "phase": args.phase}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"[RUN] module={module} orchestration={workspace_relative(run_dir)}", flush=True)
    try:
        execute_flow(module, runner_bin, run_dir, args.dry_run, flow, args.phase)
    except BaseException:
        _pipeline_timer("end", module, "2")
        print(f"[FAIL] contract ⏱ 总耗时 {format_elapsed(time.time() - started)}", flush=True)
        raise
    _pipeline_timer("end", module, "2")
    print(f"[OK] contract 已完成 ⏱ 总耗时 {format_elapsed(time.time() - started)}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
