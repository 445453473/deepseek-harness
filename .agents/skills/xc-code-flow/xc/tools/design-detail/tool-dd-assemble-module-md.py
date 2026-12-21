# -*- coding: utf-8 -*-

# @xc.asset id: tool-dd-assemble-module-md
# @layer: tool
# @stage: dd
# @profile: -
# @purpose: tool-dd-assemble-module-md
# @owners: tools

"""Generic launcher: run profile design-detail module assembler from knowledge template.

Resolves (lane-aware; `<lane>` folder optional, falls back to flat layout):
  xc/knowledge/template/<profile>/design-detail/scripts/<lane>/tpl-dd-script-assemble-module-md.py
  xc/knowledge/template/<profile>/design-detail/scripts/tpl-dd-script-assemble-module-md.py

FN 拆分试点第三段（docs 效率方案 §5.3 L2，opt-in）：拼装 `_parts/` 清单相 +
蓝图相为最终 `design/server/M-*.md`，并跑闸门 B（清单↔蓝图严格双射）。全部
业务规则在 profile 脚本里；本文件只做参数解析 + 路径解析 + 转发（治理约束见
AGENTS.md §3.8）。

Usage:
  py -3 xc/tools/design-detail/tool-dd-assemble-module-md.py --module-dir … --module-id M-step-kong
  py -3 xc/tools/design-detail/tool-dd-assemble-module-md.py --profile game-mahjong --lane server --module-dir … --module-id M-step-kong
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

_SCRIPT_NAME = "tpl-dd-script-assemble-module-md.py"
_DEFAULT_LANE = "server"  # 历史上本工具只服务逻辑侧；显式传 --lane 可覆盖


def _resolve_script(profile: str, lane: str | None) -> Path | None:
    base = profile_scripts_dir(profile, "design-detail")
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
                "[ERR] assemble_module_md: need --profile / --entry "
                "or change.yaml project_profile",
                flush=True,
            )
            return 2
        script = _resolve_script(profile, lane or _DEFAULT_LANE)

    if not script or not script.is_file():
        print("[ERR] profile design-detail script missing: %s" % _SCRIPT_NAME, flush=True)
        return 2
    print("[design-detail] entry=%s" % script.as_posix(), flush=True)
    sys.argv = [str(script)] + rest
    runpy.run_path(str(script), run_name="__main__")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
