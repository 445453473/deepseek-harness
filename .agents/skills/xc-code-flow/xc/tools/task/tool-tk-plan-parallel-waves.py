# -*- coding: utf-8 -*-

# @xc.asset id: tool-tk-plan-parallel-waves
# @layer: tool
# @stage: tk
# @profile: -
# @purpose: tool-tk-plan-parallel-waves
# @owners: tools

"""Generic launcher: run profile task parallel-wave planner from knowledge template.

Resolves (lane-aware; `<lane>` folder optional, falls back to flat layout):
  .xflow/xc/knowledge/template/<profile>/task/scripts/<lane>/tpl-tk-script-plan-parallel-waves.py
  .xflow/xc/knowledge/template/<profile>/task/scripts/tpl-tk-script-plan-parallel-waves.py

模块分片元数据（依赖拓扑/退化分片表）100% 在 profile 脚本里；本文件只做参数解析 +
路径解析 + 转发（治理约束见 AGENTS.md §3.8）。`--lane` 只是通用分类占位（server/client/…），
不含任何业务字面量；未声明 lane 子目录的 profile 自动落回旧的扁平布局，不受影响。

Usage:
  py -3 .xflow/xc/tools/task/tool-tk-plan-parallel-waves.py --module-dir … --lane server
  py -3 .xflow/xc/tools/task/tool-tk-plan-parallel-waves.py --profile game-mahjong --module-dir … --max-parallel 8
"""
from __future__ import annotations

import runpy
import sys
from pathlib import Path

_TOOLS = Path(__file__).resolve().parents[1]
if str(_TOOLS / "common") not in sys.path:
    sys.path.insert(0, str(_TOOLS / "common"))

from bootstrap import (  # noqa: E402
    ensure_common_on_path,
    profile_scripts_dir,
    read_project_profile,
    repo_root,
)

_SCRIPT_NAME = "tpl-tk-script-plan-parallel-waves.py"
_DEFAULT_LANE = "server"  # 历史上本工具只服务逻辑侧；显式传 --lane 可覆盖


def _resolve_script(profile: str, lane: str | None) -> Path | None:
    base = profile_scripts_dir(profile, "task")
    candidates = []
    if lane:
        candidates.append(base / lane / _SCRIPT_NAME)
    candidates.append(base / _SCRIPT_NAME)
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    profile = None
    entry = None
    lane = None
    rest: list[str] = []
    i = 0
    while i < len(argv):
        if argv[i] == "--profile" and i + 1 < len(argv):
            profile = argv[i + 1]
            i += 2
            continue
        if argv[i] == "--entry" and i + 1 < len(argv):
            entry = argv[i + 1]
            i += 2
            continue
        if argv[i] == "--lane" and i + 1 < len(argv):
            lane = argv[i + 1]
            rest.append(argv[i])
            rest.append(argv[i + 1])
            i += 2
            continue
        rest.append(argv[i])
        i += 1

    ensure_common_on_path()
    if entry:
        script = Path(entry)
        if not script.is_absolute():
            script = repo_root() / script
    else:
        profile = profile or read_project_profile()
        if not profile:
            print(
                "[ERR] plan_parallel_waves: need --profile / --entry "
                "or change.yaml project_profile",
                flush=True,
            )
            return 2
        script = _resolve_script(profile, lane or _DEFAULT_LANE)

    if not script or not script.is_file():
        print("[ERR] profile task script missing: %s" % _SCRIPT_NAME, flush=True)
        return 2
    print("[task] entry=%s" % script.as_posix(), flush=True)
    sys.argv = [str(script)] + rest
    runpy.run_path(str(script), run_name="__main__")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
