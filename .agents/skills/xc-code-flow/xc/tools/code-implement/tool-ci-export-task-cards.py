# -*- coding: utf-8 -*-

# @xc.asset id: tool-ci-export-task-cards
# @layer: tool
# @stage: ci
# @profile: -
# @purpose: tool-ci-export-task-cards
# @owners: tools

"""Generic launcher: 从 task.md 导出 / 补齐 Task Cards（业务逻辑在 profile 侧）。

参数解析 + 路径解析 + 转发（治理约束见 AGENTS.md §3.8）：真正的解析规则（蓝本策略、
`forbidden` 默认清单、ctx.md 文案、`code_root` 兜底路径等）在
`.xflow/xc/knowledge/template/<profile>/code-implement/scripts/tpl-ci-script-export-task-cards.py`。

Usage:
  py -3 .xflow/xc/tools/code-implement/tool-ci-export-task-cards.py \\
    --module-dir .xflow/xc/xtemp/<module> [--profile game-mahjong] --lane server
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


def _peel_profile_and_entry(argv: list[str]) -> tuple[str | None, str | None, list[str]]:
    """剥离 --profile/--entry（本 launcher 用来解路径）；两者都不转发原样，
    --profile 由 main() 用**已解析**的最终值重新拼回 rest，避免 tpl 脚本内部
    `args.profile` 与 launcher 实际解析出的 profile 不一致。
    """
    profile = None
    entry = None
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
        rest.append(argv[i])
        i += 1
    return profile, entry, rest


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    ensure_common_on_path()
    profile, entry, rest = _peel_profile_and_entry(argv)

    if entry:
        script = Path(entry)
        if not script.is_absolute():
            script = repo_root() / script
    else:
        profile = profile or read_project_profile()
        if not profile:
            print(
                "[ERR] export_task_cards: need --profile / --entry "
                "or change.yaml project_profile",
                flush=True,
            )
            return 2
        script = profile_scripts_dir(profile, "code-implement") / "tpl-ci-script-export-task-cards.py"
        rest = ["--profile", profile] + rest

    if not script.is_file():
        print("[ERR] profile script missing: %s" % script.as_posix(), flush=True)
        return 2
    print("[code-implement] entry=%s" % script.as_posix(), flush=True)
    sys.argv = [str(script)] + rest
    runpy.run_path(str(script), run_name="__main__")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
