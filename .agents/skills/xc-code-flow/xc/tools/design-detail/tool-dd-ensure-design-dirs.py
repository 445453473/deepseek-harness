# -*- coding: utf-8 -*-

# @xc.asset id: tool-dd-ensure-design-dirs
# @layer: tool
# @stage: dd
# @profile: -
# @purpose: tool-dd-ensure-design-dirs
# @owners: tools

"""Generic launcher: create profile design/{server,client} reserved layout.

Resolves:
  .xflow/xc/knowledge/template/<profile>/design-detail/scripts/tpl-dd-script-ensure-design-dirs.py

README/`code_tree.md` 骨架文案（模块名清单/目录布局）100% 在 profile 脚本里；本文件只做
参数解析 + 路径解析 + 转发（治理约束见 AGENTS.md §3.8）。

Usage:
  py -3 .xflow/xc/tools/design-detail/tool-dd-ensure-design-dirs.py --module-dir .xflow/xc/xtemp/<module>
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


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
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

    ensure_common_on_path()
    if entry:
        script = Path(entry)
        if not script.is_absolute():
            script = repo_root() / script
    else:
        profile = profile or read_project_profile()
        if not profile:
            print(
                "[ERR] ensure_design_dirs: need --profile / --entry "
                "or change.yaml project_profile",
                flush=True,
            )
            return 2
        script = (
            profile_scripts_dir(profile, "design-detail")
            / "tpl-dd-script-ensure-design-dirs.py"
        )

    if not script.is_file():
        print("[ERR] profile design-detail script missing: %s" % script.as_posix(), flush=True)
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
