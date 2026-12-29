#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# @xc.asset id: tool-kb-sync-check
# @layer: tool
# @stage: on-demand
# @profile: -
# @purpose: 客户端知识库按需维护的薄封装：只做规范/方法/流程/功能说明层的解析与一致性校验
# @owners: tools

"""客户端知识库按需维护薄封装。

边界：知识库只承载规范 / 方法 / 流程 / 功能说明，不同步代码。
代码事实（符号归属、基线清单）以 tool-client-scope.py scan 产出的
blueprint/runtime/client_baseline_index.json 为准。

用法：
  py -3 tool-kb-sync-check.py --module-dir <module> --mode check
  py -3 tool-kb-sync-check.py --module-dir <module> --mode resolve
  py -3 tool-kb-sync-check.py --module-dir <module> --mode sync
  py -3 tool-kb-sync-check.py --module-dir <module> --mode all
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path


def repo_root(start: Path) -> Path:
    for parent in [start, *start.parents]:
        if ((parent / "SKILL.md").is_file() and (parent / "scripts").is_dir()):
            return parent
    raise RuntimeError("找不到技能包根（缺 xc/）: %s" % start)


def run(cmd: list[str]) -> int:
    print("[RUN] " + " ".join(cmd))
    proc = subprocess.run(cmd)
    return proc.returncode


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description="客户端知识库按需维护（文档层）")
    p.add_argument("--module-dir", required=True)
    p.add_argument("--mode", required=True, choices=("resolve", "check", "sync", "all"))
    p.add_argument("--no-strict", action="store_true",
                   help="只报告，不因缺口返回非零（默认 strict）")
    args = p.parse_args(argv)

    root = repo_root(Path(__file__).resolve())
    resolve_tool = root / "scripts/common/tool-common-knowledge-resolve.py"
    sync_tool = root / "scripts/common/tool-common-kb-sync.py"
    py = sys.executable or "python3"
    strict = not args.no_strict
    rc = 0

    if args.mode in ("resolve", "check", "all"):
        cmd = [py, str(resolve_tool), "resolve", "--module-dir", args.module_dir]
        if strict:
            cmd.append("--strict")
        rc = run(cmd)
        if rc:
            return rc
    if args.mode in ("sync", "check", "all"):
        # sync-check 只对账文档层：父子能力链、继承复核、父层漂移；不碰客户端代码。
        cmd = [py, str(sync_tool), "sync-check", "--module-dir", args.module_dir]
        if strict:
            cmd.append("--strict")
        rc = run(cmd)
    return rc


if __name__ == "__main__":
    sys.exit(main())
