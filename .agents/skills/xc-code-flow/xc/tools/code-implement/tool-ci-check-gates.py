# -*- coding: utf-8 -*-

# @xc.asset id: tool-ci-check-gates
# @layer: tool
# @stage: ci
# @profile: -
# @purpose: tool-ci-check-gates
# @owners: tools

"""Generic gate dispatcher — NO profile-specific gate list.

Resolves an external entry script, then forwards argv unchanged:

  1) --entry <path>                         (highest priority)
  2) --bundle <code-implement/bundle.yaml>  → gates_entry / checkers_dir
     （该文件读不到则退回同目录 bundle.<lane>.yaml，默认 lane=server；
      server/client 拆分约定同 design-detail/task）
  3) --profile <name>                       → template/<profile>/code-implement/…
     （同上 bundle.yaml → bundle.<lane>.yaml 顺序；仍找不到再 lane-aware 兜底扫描
      scripts/<lane>/ 再退回扁平 scripts/；默认 lane=server）

Usage:
  py -3 xc/tools/code-implement/tool-ci-check-gates.py \\
    --entry xc/knowledge/template/game-mahjong/code-implement/scripts/tpl-ci-script-run-gates.py \\
    --task-card … --touched …

  py -3 …/check_gates.py --profile game-mahjong --task-card … --touched …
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


_DEFAULT_LANE = "server"  # 历史上本工具只服务逻辑侧；显式传 --lane 可覆盖


def _peel(argv: list[str]) -> tuple[dict[str, str | None], list[str]]:
    """Extract dispatcher-only flags; return (opts, rest_for_entry).

    `--lane` 会被同时保留在 rest 中转发给 entry（部分 entry 脚本自身也消费 `--lane`）。
    """
    opts: dict[str, str | None] = {
        "entry": None,
        "bundle": None,
        "profile": None,
        "lane": None,
    }
    rest: list[str] = []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--entry" and i + 1 < len(argv):
            opts["entry"] = argv[i + 1]
            i += 2
            continue
        if a == "--bundle" and i + 1 < len(argv):
            opts["bundle"] = argv[i + 1]
            i += 2
            continue
        if a == "--profile" and i + 1 < len(argv):
            opts["profile"] = argv[i + 1]
            i += 2
            continue
        if a == "--lane" and i + 1 < len(argv):
            opts["lane"] = argv[i + 1]
            rest.append(a)
            rest.append(argv[i + 1])
            i += 2
            continue
        rest.append(a)
        i += 1
    return opts, rest


def _read_bundle_entry(bundle: Path, lane: str | None = None) -> Path | None:
    """读 `bundle`；若其中无 gates_entry/checkers_dir，回退读同目录 `bundle.<lane>.yaml`

    （server/client 拆分约定：顶层 bundle.yaml 只留路由字段，业务字段搬进 bundle.<lane>.yaml）。
    """
    found = _read_bundle_entry_file(bundle)
    if found:
        return found
    if lane:
        sibling = bundle.parent / ("bundle.%s.yaml" % lane)
        if sibling != bundle:
            return _read_bundle_entry_file(sibling)
    return None


def _read_bundle_entry_file(bundle: Path) -> Path | None:
    if not bundle.is_file():
        return None
    text = bundle.read_text(encoding="utf-8", errors="replace")
    # minimal yaml-ish: gates_entry: path
    entry = None
    checkers = None
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("#") or ":" not in s:
            continue
        key, _, val = s.partition(":")
        key = key.strip()
        val = val.split("#", 1)[0].strip().strip("'\"")
        if key == "gates_entry" and val:
            entry = val
        elif key == "checkers_dir" and val:
            checkers = val
    root = repo_root()
    if entry:
        p = Path(entry)
        return p if p.is_absolute() else (root / p)
    if checkers:
        p = Path(checkers)
        d = p if p.is_absolute() else (root / p)
        cand = d / "tpl-ci-script-run-gates.py"
        if cand.is_file():
            return cand
    return None


def _resolve_entry(opts: dict[str, str | None]) -> Path:
    if opts["entry"]:
        p = Path(opts["entry"])
        return p if p.is_absolute() else (repo_root() / p)

    lane = opts.get("lane") or _DEFAULT_LANE

    if opts["bundle"]:
        bp = Path(opts["bundle"])
        if not bp.is_absolute():
            bp = repo_root() / bp
        found = _read_bundle_entry(bp, lane)
        if found:
            return found

    profile = opts["profile"] or read_project_profile()
    if not profile:
        raise SystemExit(
            "[ERR] check_gates: need --entry or --bundle or --profile "
            "(or change.yaml project_profile)"
        )

    # convention: template/<profile>/code-implement/scripts/tpl-ci-script-run-gates.py
    # also try bundle next to scripts
    bundle = (
        repo_root()
        / ".xflow"
        / "xc"
        / "knowledge"
        / "template"
        / profile
        / "code-implement"
        / "bundle.yaml"
    )
    found = _read_bundle_entry(bundle, lane)
    if found:
        return found

    base = profile_scripts_dir(profile, "code-implement")
    for candidate in (base / lane / "tpl-ci-script-run-gates.py", base / "tpl-ci-script-run-gates.py"):
        if candidate.is_file():
            return candidate
    return base / lane / "tpl-ci-script-run-gates.py"


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    ensure_common_on_path()
    opts, rest = _peel(argv)
    try:
        entry = _resolve_entry(opts)
    except SystemExit as e:
        print(e, flush=True)
        return 2

    if not entry.is_file():
        print(
            "[ERR] gates entry missing: %s "
            "(profile should provide scripts/tpl-ci-script-run-gates.py)" % entry.as_posix(),
            flush=True,
        )
        return 2

    print("[gates] entry=%s" % entry.as_posix(), flush=True)
    sys.argv = [str(entry)] + rest
    runpy.run_path(str(entry), run_name="__main__")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
