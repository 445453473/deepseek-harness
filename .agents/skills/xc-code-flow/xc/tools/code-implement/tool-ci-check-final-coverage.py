# -*- coding: utf-8 -*-

# @xc.asset id: tool-ci-check-final-coverage
# @layer: tool
# @stage: ci
# @profile: -
# @purpose: tool-ci-check-final-coverage
# @owners: tools

"""Generic launcher: run profile G9 final-feature-coverage gate standalone.

Resolves (lane-aware; `<lane>` folder optional, falls back to flat layout):
  .xflow/xc/knowledge/template/<profile>/code-implement/scripts/<lane>/gate-g9-final-feature-coverage.py
  .xflow/xc/knowledge/template/<profile>/code-implement/scripts/gate-g9-final-feature-coverage.py

G9 是**终检**（非每卡），有独立 CLI（`--module-dir`/`--code-root`/`--strict`），不走
`tpl-ci-script-run-gates.py`（那个入口按每张任务卡跑 G1-G8/G10，强制要求 `--task-card`/
`--touched`，不适合全量收尾场景）。供 `mark implemented` 前的终检 —— `bundle.yaml`
里 `validation.tools` 声明本launcher，经 `tool-common-bundle-gate-runner.py` 调用。
`--lane` 只是通用分类占位（server/client/…），不含任何业务字面量；未声明 lane 子目录的
profile 自动落回旧的扁平布局，不受影响。

Usage:
  py -3 .xflow/xc/tools/code-implement/tool-ci-check-final-coverage.py \\
    --module-dir .xflow/xc/xtemp/<module> --code-root <series_code_root> --strict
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

_SCRIPT_NAME = "gate-g9-final-feature-coverage.py"
_DEFAULT_LANE = "server"  # 历史上本工具只服务逻辑侧；显式传 --lane 可覆盖


def _resolve_script(profile: str, lane: str | None) -> Path | None:
    base = profile_scripts_dir(profile, "code-implement")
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
                "[ERR] check_final_coverage: need --profile / --entry "
                "or change.yaml project_profile",
                flush=True,
            )
            return 2
        script = _resolve_script(profile, lane or _DEFAULT_LANE)

    if not script or not script.is_file():
        print("[ERR] profile G9 gate missing: %s" % _SCRIPT_NAME, flush=True)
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
