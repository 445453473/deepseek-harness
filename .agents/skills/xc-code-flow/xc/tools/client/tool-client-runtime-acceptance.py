#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# @xc.asset id: tool-client-runtime-acceptance
# @layer: tool
# @stage: dd,code,verify
# @profile: -
# @purpose: 客户端 P0 运行时验收声明/静态汇总/record/enforce
# @owners: tools

"""客户端 runtime acceptance CLI。

用法：
  py -3 ... init     --module-dir <module>
  py -3 ... check    --module-dir <module> --phase design|code|verify --mode record|enforce
  py -3 ... summarize --module-dir <module> --phase code
  py -3 ... record   --module-dir <module> --item RA-... --status RUNTIME_PASS --evidence <path> --note ...
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import client_scope_lib as L
import client_runtime_acceptance_lib as R


def cmd_init(args) -> int:
    mod = L.module_dir(args.module_dir)
    data, gaps = R.build(mod)
    print("runtime acceptance: %s (%d P0 items, gaps=%d)" % (R.decl_path(mod), len(data.get("items") or []), len(gaps)))
    for gap in gaps:
        print("  GAP %s %s" % (gap.get("kind"), gap.get("detail")))
    return 0 if not gaps else 1


def cmd_check(args) -> int:
    mod = L.module_dir(args.module_dir)
    if args.phase == "design":
        gaps = R.validate(mod, phase="design")
        print("runtime acceptance design: %d gap(s)" % len(gaps))
        for gap in gaps:
            print("  GAP %s %s" % (gap.get("kind"), gap.get("detail")))
        return 1 if gaps else 0
    data, gaps = R.summarize(mod, phase=args.phase, mode=args.mode,
                             fail_on_static=args.fail_on_static)
    summary = data.get("summary") or {}
    print("runtime acceptance %s: status=%s p0=%s static_pass=%s runtime_pass=%s not_run=%s"
          % (args.phase, summary.get("status"), summary.get("p0_total"),
             summary.get("static_pass"), summary.get("runtime_pass"), summary.get("not_run")))
    for gap in gaps:
        print("  GAP %s %s" % (gap.get("kind"), gap.get("detail")))
    return 1 if gaps else 0


def cmd_summarize(args) -> int:
    mod = L.module_dir(args.module_dir)
    data, gaps = R.summarize(mod, phase=args.phase, mode=args.mode,
                             fail_on_static=args.fail_on_static)
    print("runtime acceptance: %s" % R.static_path(mod))
    print(json.dumps({"summary": data.get("summary"), "gaps": gaps}, ensure_ascii=False))
    return 1 if gaps else 0


def cmd_record(args) -> int:
    mod = L.module_dir(args.module_dir)
    R.record(mod, args.item, args.status, args.evidence or [], args.note or "")
    print("recorded %s -> %s (%s)" % (args.item, args.status, R.result_path(mod)))
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="客户端 P0 运行时验收")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("init")
    s.add_argument("--module-dir", required=True)
    s.set_defaults(func=cmd_init)

    s = sub.add_parser("check")
    s.add_argument("--module-dir", required=True)
    s.add_argument("--phase", choices=("design", "code", "verify"), default="design")
    s.add_argument("--mode", choices=("record", "enforce"), default="record")
    s.add_argument("--fail-on-static", action="store_true",
                   help="P0 项 STATIC_FAIL 即失败（code 阶段收口用）")
    s.set_defaults(func=cmd_check)

    s = sub.add_parser("summarize")
    s.add_argument("--module-dir", required=True)
    s.add_argument("--phase", choices=("code", "verify"), default="code")
    s.add_argument("--mode", choices=("record", "enforce"), default="record")
    s.add_argument("--fail-on-static", action="store_true")
    s.set_defaults(func=cmd_summarize)

    s = sub.add_parser("record")
    s.add_argument("--module-dir", required=True)
    s.add_argument("--item", required=True)
    s.add_argument("--status", required=True, choices=R.STATUSES)
    s.add_argument("--evidence", action="append", default=[])
    s.add_argument("--note", default="")
    s.set_defaults(func=cmd_record)

    args = p.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
