#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""以独立可视化终端执行 replay-table 的 gamelogic 端。"""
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
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
_COMMON = ROOT / "scripts/common"
if str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))

import flow_phase  # noqa: E402
from lane_window_lib import (  # noqa: E402
    LeafTask,
    _pipeline_timer,
    format_elapsed,
    phase_runner,
    phase_skills,
    read_module,
    read_yaml,
    run_wave,
)

SKILL_ROOT = ROOT / "skills" / "replay-table" / "test-rule-skill"
FLOW = SKILL_ROOT / "references" / "yaml" / "flow.yaml"
AGENT = SKILL_ROOT / "references" / "agents" / "lane-orchestrator.md"
PLACEHOLDER = re.compile(r"\{([a-z_]+)\}")
LANES = ("gamelogic",)
LANE_FLOW = {
    "gamelogic": SKILL_ROOT / "references" / "yaml" / "flow-gamelogic.yaml",
}


def module_dir(module: str) -> Path:
    return workspace_root() / "run" / module / "replay-table"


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
        phase_hint = (
            f"【范围】只跑 {phase_name}（须为本端 flow 的编排卡）；"
            "按线头波次读 schedule.wave_pool 派 gamelogic/ 下 1→7。"
        )
    else:
        phase_hint = (
            "【范围】跑 flow-gamelogic 的 test-gamelogic-rule-skill；"
            "按线头波次读 schedule.wave_pool 派 gamelogic/ 下 1→7。"
        )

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


def select_lanes(lane: str, phase_name: str | None) -> list[str]:
    if lane in ("auto", "both"):
        chosen = list(LANES)
    else:
        if lane not in LANES:
            raise SystemExit(f"[ERR] 未知 lane: {lane}")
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
        raise SystemExit("[ERR] flow.yaml 中没有可执行的 gamelogic phase")


def main() -> int:
    raise SystemExit("[ERR] 不另开外部进程或可视化窗口。本阶段由当前会话执行。")
    started = time.time()
    parser = argparse.ArgumentParser(description="按 flow.yaml 启动 replay-table gamelogic 可视化终端")
    parser.add_argument("--lane", choices=("auto", "gamelogic", "both"), default="auto")
    parser.add_argument("--phase", help="只跑指定 skill 或 gamelogic")
    parser.add_argument("--runner-bin", default=os.environ.get("DSH_UNUSED_BIN", "agent"))
    parser.add_argument("--dry-run", action="store_true", help="仅展开任务与 Prompt，不启动 CLI")
    args = parser.parse_args()
    if args.lane == "auto":
        args.lane = "gamelogic"
    module = read_module()
    flow = read_yaml(FLOW)
    runner_bin = shutil.which(args.runner_bin) or args.runner_bin
    if not args.dry_run and not Path(runner_bin).exists() and shutil.which(args.runner_bin) is None:
        raise SystemExit("[ERR] 本入口不启动外部 CLI。请在当前会话执行本阶段。")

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
    _pipeline_timer("start", module, "5")
    try:
        execute_flow(module, runner_bin, run_dir, args.dry_run, flow, args.lane, args.phase)
    except BaseException as exc:
        _pipeline_timer("cancel", module, "5")
        _pipeline_timer("end", module, "5")
        (run_dir / "result.json").write_text(
            json.dumps({"status": "failed", "reason": str(exc)}, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        raise
    _pipeline_timer("end", module, "5")
    if not args.dry_run:
        (run_dir / "result.json").write_text(
            json.dumps({"status": "pass"}, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
    print(f"✅ test-rule 已完成 ⏱ 总耗时 {format_elapsed(time.time() - started)}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
