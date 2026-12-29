# -*- coding: utf-8 -*-
"""检查 flow.yaml 的 phase 字段。只检查 phase 字段，不读取技能包和工作区以外的目录。"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import yaml

MODES = ("sequential", "parallel")
RUNNERS = ("main", "agent")
DSH_RUNNERS = ("main", "agent")


class PhaseError(ValueError):
    pass


def phase_label(phase: dict) -> str:
    if isinstance(phase.get("skill"), str) and phase.get("skill").strip():
        return phase["skill"].strip()
    skills = phase.get("skills")
    if isinstance(skills, list) and skills:
        return ",".join(str(item) for item in skills)
    return "未命名"


def phase_skills(phase: dict) -> list[str]:
    has_skill = "skill" in phase
    has_skills = "skills" in phase
    if has_skill == has_skills:
        raise PhaseError(f"{phase_label(phase)} 必须且只能写 skill 或 skills 其中一个")
    if has_skill:
        name = phase.get("skill")
        if not isinstance(name, str) or not name.strip():
            raise PhaseError("skill 必须是非空字符串")
        return [name.strip()]
    skills = phase.get("skills")
    if not isinstance(skills, list) or not skills or not all(isinstance(item, str) and item.strip() for item in skills):
        raise PhaseError(f"{phase_label(phase)} 的 skills 必须是非空字符串列表")
    return [item.strip() for item in skills]


def phase_mode(phase: dict) -> str:
    mode = phase.get("mode")
    if not isinstance(mode, str) or mode.strip() not in MODES:
        shown = mode.strip() if isinstance(mode, str) and mode.strip() else "空"
        raise PhaseError(f"{phase_label(phase)} 的 mode 必须是 sequential 或 parallel，当前为 {shown}")
    return mode.strip()


def phase_runner(phase: dict) -> str:
    runner = phase.get("runner")
    if not isinstance(runner, str) or runner.strip() not in RUNNERS:
        shown = runner.strip() if isinstance(runner, str) and runner.strip() else "空"
        raise PhaseError(f"{phase_label(phase)} 的 runner 必须是 {', '.join(RUNNERS)} 之一，当前为 {shown}")
    return runner.strip()


def phase_model(phase: dict) -> str:
    model = phase.get("model")
    if model is None or model == "":
        return ""
    if not isinstance(model, str) or not model.strip():
        raise PhaseError(f"{phase_label(phase)} 的 model 必须是模型 id 或省略")
    return model.strip()


def require_known_model(model: str, runner_bin: str, label: str, known: set[str] | None = None) -> None:
    """编排器启动前核对 model。空值表示沿用当前会话模型。

    DSH 不查询外部模型目录。只有调用方传入 known 时，才核对该集合。
    """
    del runner_bin
    if not model:
        return
    if known is not None and model not in known:
        raise PhaseError(f"{label} 的 model 不存在：{model}")


def parse_phase(phase: dict) -> tuple[list[str], str, str, str]:
    if not isinstance(phase, dict):
        raise PhaseError("phase 必须是映射")
    return phase_skills(phase), phase_mode(phase), phase_runner(phase), phase_model(phase)


def check_flow(flow: dict) -> None:
    phases = flow.get("phases") if isinstance(flow, dict) else None
    if not isinstance(phases, list) or not phases:
        raise PhaseError("flow 缺少 phases")
    for phase in phases:
        parse_phase(phase)
        runner = phase_runner(phase)
        if runner not in DSH_RUNNERS:
            raise PhaseError(f"{phase_label(phase)} 的 runner 必须是 {', '.join(DSH_RUNNERS)} 之一，当前为 {runner}。只接受 main、agent")


def model_args(model: str) -> list[str]:
    return ["--model", model] if model else []


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="检查一份 flow yaml 的 phase")
    parser.add_argument("command", choices=("check",))
    parser.add_argument("--flow", required=True)
    args = parser.parse_args(argv)
    path = Path(args.flow)
    try:
        flow = yaml.safe_load(path.read_text(encoding="utf-8"))
        check_flow(flow)
    except (OSError, yaml.YAMLError, PhaseError) as exc:
        print(f"[ERR] {exc}", file=sys.stderr)
        return 1
    print(f"[OK] {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
