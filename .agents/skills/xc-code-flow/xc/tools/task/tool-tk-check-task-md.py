# -*- coding: utf-8 -*-

# @xc.asset id: tool-tk-check-task-md
# @layer: tool
# @stage: tk
# @profile: -
# @purpose: tool-tk-check-task-md
# @owners: tools

"""Generic launcher: run profile task check script from knowledge template.

Resolves:
  .xflow/xc/knowledge/template/<profile>/task/scripts/tpl-tk-script-check-task-md.py

Usage:
  py -3 .xflow/xc/tools/task/tool-tk-check-task-md.py --module-dir … --lane server
  py -3 .xflow/xc/tools/task/tool-tk-check-task-md.py --profile game-mahjong --module-dir …
"""
from __future__ import annotations

import argparse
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


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    # peel --profile before handing off (profile script may not know it)
    profile = None
    rest: list[str] = []
    i = 0
    while i < len(argv):
        if argv[i] == "--profile" and i + 1 < len(argv):
            profile = argv[i + 1]
            i += 2
            continue
        rest.append(argv[i])
        i += 1

    ensure_common_on_path()
    # peel optional --entry (full path to profile script)
    entry = None
    rest2: list[str] = []
    i = 0
    while i < len(rest):
        if rest[i] == "--entry" and i + 1 < len(rest):
            entry = rest[i + 1]
            i += 2
            continue
        rest2.append(rest[i])
        i += 1
    rest = rest2

    if entry:
        script = Path(entry)
        if not script.is_absolute():
            script = repo_root() / script
    else:
        profile = profile or read_project_profile()
        if not profile:
            print(
                "[ERR] check_task_md: need --profile / --entry "
                "or change.yaml project_profile",
                flush=True,
            )
            return 2
        script = profile_scripts_dir(profile, "task") / "tpl-tk-script-check-task-md.py"

    if not script.is_file():
        print(
            "[ERR] profile task check missing: %s"
            % script.as_posix(),
            flush=True,
        )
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
