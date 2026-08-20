# -*- coding: utf-8 -*-

# @xc.asset id: tool-common-completeness-run
# @layer: tool
# @stage: -
# @profile: -
# @purpose: cross-cutting completeness-check launcher (not a flow stage)
# @owners: tools/common

"""Generic launcher for profile completeness-check (common layer, not a 0–6 stage).

Resolves:
  .xflow/xc/knowledge/template/<profile>/common/completeness-check/scripts/tpl-cc-script-run.py

Usage:
  py -3 .xflow/xc/tools/common/tool-common-completeness-run.py --module <module>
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

_STAGE = "common/completeness-check"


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
                "[ERR] completeness-check: need --profile / --entry "
                "or change.yaml project_profile",
                flush=True,
            )
            return 2
        script = profile_scripts_dir(profile, _STAGE) / "tpl-cc-script-run.py"

    if not script.is_file():
        print("[ERR] completeness-check script missing: %s" % script.as_posix(), flush=True)
        return 2
    print("[completeness-check] entry=%s" % script.as_posix(), flush=True)
    sys.argv = [str(script)] + rest
    try:
        runpy.run_path(str(script), run_name="__main__")
    except SystemExit as exc:
        code = exc.code
        if code is None:
            return 0
        if isinstance(code, int):
            return code
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
