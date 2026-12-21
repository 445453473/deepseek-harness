# -*- coding: utf-8 -*-

# @xc.asset id: tool-tk-check-shard-coverage
# @layer: tool
# @stage: tk
# @profile: -
# @purpose: tool-tk-check-shard-coverage
# @owners: tools

"""Generic launcher: run profile 5-task shard-level SPEC coverage self-check
(docs/3至6阶段效率提升方案-v4-输出侧重构.md §4，L1「shard 交卷即查」)。

Resolves (lane-aware; `<lane>` folder optional, falls back to flat layout):
  xc/knowledge/template/<profile>/task/scripts/<lane>/tpl-tk-script-check-shard-coverage.py
  xc/knowledge/template/<profile>/task/scripts/tpl-tk-script-check-shard-coverage.py

本文件只做参数解析 + 路径解析 + 转发（治理约束见 AGENTS.md §3.8）；业务闸门逻辑
100% 在 profile 脚本里。两个触发点：`lane_hooks.post_unit_tools` 在每个 shard
子 Agent 交卷后按 unit 替换 `<shard>` 占位符触发（`--shard`），W2 收口波在 merge
之前用 `--all` 兜一遍全部 shard（钩子只是散文约定、可能整个漏跑）。

Usage:
  py -3 xc/tools/task/tool-tk-check-shard-coverage.py \\
      --module-dir … --shard runtime/tasks/server/shards/M-context.md
  py -3 xc/tools/task/tool-tk-check-shard-coverage.py \\
      --module-dir … --all
  py -3 xc/tools/task/tool-tk-check-shard-coverage.py \\
      --profile game-mahjong --module-dir … --shard … --lane server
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

_SCRIPT_NAME = "tpl-tk-script-check-shard-coverage.py"
_DEFAULT_LANE = "server"  # 本工具只服务逻辑侧 shard 交卷自检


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
                "[ERR] check_shard_coverage: need --profile / --entry "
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
