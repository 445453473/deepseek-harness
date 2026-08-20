# -*- coding: utf-8 -*-

# @xc.asset id: tool-ci-prepare-regen
# @layer: tool
# @stage: ci
# @profile: -
# @purpose: tool-ci-prepare-regen
# @owners: tools
# @xc.role: generic-engine

"""Prepare weak-model rewrite / regen for a task range (lane-aware).

Does:
  1) Uncheck `- [x]` -> `- [ ]` in task_server.md / task_client.md (or legacy task.md)
  2) Force Task Cards status=todo, mode=rewrite; re-export via export_task_cards
  3) Clear gate dirs for those tasks under runtime/gates[/<lane>]

Usage (Python >=3.8):
  py -3 prepare_regen.py --module-dir … --lane server --range T001-T020
  py -3 prepare_regen.py --module-dir … --lane both --all --profile game-mahjong
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

_COMMON = Path(__file__).resolve().parents[1] / "common"
if str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
from task_id_lib import (  # noqa: E402
    TASK_LINE_UNCHECK_RE,
    norm_tid as _norm_tid,
    parse_range,
)
from lane_lib import expand_lanes, norm_lane, resolve_task_file  # noqa: E402
from bootstrap import read_project_profile  # noqa: E402


def uncheck_task_md(task_md: Path, allow: set[str] | None) -> int:
    lines = task_md.read_text(encoding="utf-8").splitlines(keepends=True)
    n = 0
    out = []
    for line in lines:
        m = TASK_LINE_UNCHECK_RE.match(line.rstrip("\n\r"))
        if not m:
            out.append(line)
            continue
        tid = _norm_tid(m.group("id"))
        if allow is not None and tid not in allow:
            out.append(line)
            continue
        if m.group("done").lower() == "x":
            nl = "%s[ ]%s\n" % (m.group(1), m.group(3))
            if line.endswith("\r\n"):
                nl = nl.replace("\n", "\r\n")
            out.append(nl)
            n += 1
        else:
            out.append(line)
    task_md.write_text("".join(out), encoding="utf-8")
    return n


def clear_gates(gates_dir: Path, allow: set[str] | None) -> int:
    if not gates_dir.is_dir():
        return 0
    n = 0
    for p in gates_dir.iterdir():
        if allow is not None and _norm_tid(p.name) not in allow:
            continue
        if p.is_dir():
            for c in p.rglob("*"):
                if c.is_file():
                    c.unlink()
            for c in sorted(p.rglob("*"), reverse=True):
                if c.is_dir():
                    try:
                        c.rmdir()
                    except OSError:
                        pass
            try:
                p.rmdir()
            except OSError:
                pass
            n += 1
    return n


def main(argv: list[str] | None = None) -> int:
    if sys.version_info < (3, 8):
        print("[ERR] need Python >=3.8", flush=True)
        return 1

    p = argparse.ArgumentParser(description="Prepare rewrite regen for task range")
    p.add_argument("--module-dir", required=True)
    p.add_argument(
        "--profile",
        default=None,
        help="默认取 change.yaml.project_profile（治理约束见 AGENTS.md §3.8：不硬编码具体 profile）",
    )
    p.add_argument("--lane", default="server", help="server|client|both")
    p.add_argument("--range", default=None, help="T001-T020 or T003,T012a,T038b")
    p.add_argument("--all", action="store_true", help="reset all tasks")
    p.add_argument(
        "--keep-gates",
        action="store_true",
        help="do not delete runtime/gates/<lane>/<id>",
    )
    args = p.parse_args(argv)

    module_dir = Path(args.module_dir)
    profile = args.profile or read_project_profile()
    if not profile:
        print(
            "[ERR] prepare_regen: need --profile or change.yaml project_profile",
            flush=True,
        )
        return 1
    try:
        lane = norm_lane(args.lane)
    except ValueError as e:
        print("[ERR] %s" % e, flush=True)
        return 1

    concretes = expand_lanes(lane)
    if not concretes:
        print("[ERR] lane=%s not valid for prepare_regen" % lane, flush=True)
        return 1

    if args.all:
        allow = None
    else:
        allow = parse_range(args.range)
        if allow is None:
            print("[ERR] need --range or --all", flush=True)
            return 1

    for ln in concretes:
        task_md = resolve_task_file(module_dir, ln)
        if not task_md.is_file():
            print("[ERR] missing %s" % task_md, flush=True)
            return 2
        if "兼容壳" in task_md.read_text(encoding="utf-8")[:200]:
            print("[ERR] %s is index shell" % task_md, flush=True)
            return 2
        n_uncheck = uncheck_task_md(task_md, allow)
        print("OK unchecked %d line(s) in %s" % (n_uncheck, task_md), flush=True)

        if not args.keep_gates:
            gates = module_dir / "runtime" / "gates" / ln
            # also clear legacy flat gates
            n_g = clear_gates(gates, allow)
            n_g += clear_gates(module_dir / "runtime" / "gates", allow)
            print("OK cleared %d gate dir(s) lane=%s" % (n_g, ln), flush=True)

    export = Path(__file__).resolve().parent / "tool-ci-export-task-cards.py"
    cmd = [
        "py",
        "-3",
        str(export),
        "--module-dir",
        str(module_dir),
        "--profile",
        profile,
        "--lane",
        lane,
        "--rewrite",
        "--require-dispatch-ready",
    ]
    if allow is not None:
        cmd.extend(["--range", args.range or ""])

    print("RUN", " ".join(cmd), flush=True)
    r = subprocess.call(cmd)
    if r != 0:
        print("[ERR] export_task_cards exit %d" % r, flush=True)
        return 3 if r == 3 else r

    print(
        "OK prepare_regen done. Next: 6-code-implement --lane %s --range … --rewrite"
        % lane,
        flush=True,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
