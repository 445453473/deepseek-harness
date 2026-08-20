# -*- coding: utf-8 -*-

# @xc.asset id: tool-dd-check-design-md
# @layer: tool
# @stage: dd
# @profile: -
# @purpose: tool-dd-check-design-md
# @owners: tools

"""Generic launcher: run profile design-detail check from knowledge template.

Resolves:
  .xflow/xc/knowledge/template/<profile>/design-detail/scripts/tpl-dd-script-check-design-md.py

Usage:
  py -3 .xflow/xc/tools/design-detail/tool-dd-check-design-md.py --module-dir …
  py -3 .xflow/xc/tools/design-detail/tool-dd-check-design-md.py --profile game-mahjong --module-dir …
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
                "[ERR] check_design_md: need --profile / --entry "
                "or change.yaml project_profile",
                flush=True,
            )
            return 2
        script = profile_scripts_dir(profile, "design-detail") / "tpl-dd-script-check-design-md.py"

    if not script.is_file():
        print(
            "[ERR] profile design-detail check missing: %s"
            % script.as_posix(),
            flush=True,
        )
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
