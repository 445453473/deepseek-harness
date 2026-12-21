#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# @xc.asset id: tool-common-stage-gate
# @layer: tool
# @stage: -
# @profile: -
# @purpose: 按清单统一跑一组闸门脚本（只做调度与汇总，不含任何玩法判定）
# @owners: tools/common

"""阶段闸门统一入口：读 manifest 里的 group，按顺序跑脚本并汇总。

设计约束（通用能力，不含玩法分支）：
- 判据仍在各 check 脚本里，本脚本只做"按清单调用 + 汇总 + 写一份报告"；
- manifest 由各阶段 skill 维护（路径/参数/分组），脚本不猜；
- 允许只跑单个 check（--check），也允许只跑一组（--group）。

用法:
  py -3 xc/tools/common/tool-common-stage-gate.py \
    --manifest <gate.yaml> --group <name> --module-dir <dir> \
    [--code-root <dir>] [--series <s>] [--game <g>] [--check <name>]

退出码: 0 全过；1 有失败；2 参数/清单错误。
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

import yaml
import flow_log
from bootstrap import resolve_workspace_path

REPO = next(
    (p for p in Path(__file__).resolve().parents if (p / "xc" / "tools" / "common").is_dir()),
    Path(__file__).resolve().parents[3],
)


def read_text(path: Path) -> str:
    data = path.read_bytes()
    for enc in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def build_args(row: dict, opts: dict) -> list[str] | None:
    """把清单行展开成命令行参数；缺必需参数返回 None。"""
    args: list[str] = []
    raw_args = row.get("args") or {}
    if isinstance(raw_args, list):
        args.extend(str(a) for a in raw_args)
    else:
        for key, value in raw_args.items():
            args.extend([str(key), str(value)])
    for need in row.get("requires") or []:
        value = opts.get(need)
        if not value:
            return None
        flag = {
            "module_dir": "--module-dir",
            "code_root": "--code-root",
            "series": "--series",
            "game": "--game",
        }[need]
        args.extend([flag, str(value)])
    return args


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--group", default="")
    ap.add_argument("--check", default="")
    ap.add_argument("--module-dir", default="")
    ap.add_argument("--code-root", default="")
    ap.add_argument("--series", default="")
    ap.add_argument("--game", default="")
    ap.add_argument("--report-dir", default="")
    args = ap.parse_args(argv)

    if args.module_dir and not Path(args.module_dir).is_absolute():
        args.module_dir = str(resolve_workspace_path(args.module_dir))
    manifest_path = Path(args.manifest)
    if not manifest_path.is_absolute():
        skill_manifest = REPO / manifest_path
        manifest_path = skill_manifest if skill_manifest.is_file() else resolve_workspace_path(str(manifest_path))
    log_context = flow_log.environment_context(Path(args.module_dir)) if args.module_dir else {}
    if not manifest_path.is_file():
        print("FAIL 缺清单：%s" % manifest_path, file=sys.stderr)
        return 2
    started = time.monotonic()
    try:
        doc = yaml.safe_load(read_text(manifest_path)) or {}
    except Exception:
        flow_log.record_access(log_context, "read", manifest_path, "failed", int((time.monotonic() - started) * 1000))
        raise
    flow_log.record_access(log_context, "read", manifest_path, "passed", int((time.monotonic() - started) * 1000))
    groups = doc.get("groups") or {}
    if args.check:
        rows = [r for rs in groups.values() for r in (rs or []) if r.get("name") == args.check]
    elif args.group:
        rows = list(groups.get(args.group) or [])
    else:
        print("FAIL 需要 --group 或 --check", file=sys.stderr)
        return 2
    if not rows:
        print("FAIL 清单无匹配项", file=sys.stderr)
        return 2

    opts = {
        "module_dir": args.module_dir,
        "code_root": args.code_root,
        "series": args.series,
        "game": args.game,
    }
    results: list[tuple[str, int]] = []
    for row in rows:
        name = str(row.get("name") or "")
        raw_script = Path(str(row.get("script") or ""))
        script = raw_script if raw_script.is_absolute() else REPO / raw_script
        extra = build_args(row, opts)
        if extra is None or not script.is_file():
            results.append((name, 2))
            print("[MISS] %s（脚本或参数缺失）" % name)
            continue
        child = flow_log.start_script(log_context, script, Path.cwd(), name)
        started = time.monotonic()
        try:
            proc = subprocess.run(
            [sys.executable, str(script), *extra],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env={**os.environ, **child, "PYTHONIOENCODING": "utf-8"},
            )
        except OSError as exc:
            flow_log.finish_script(child, 127, int((time.monotonic() - started) * 1000), "", str(exc))
            raise
        flow_log.finish_script(child, proc.returncode, int((time.monotonic() - started) * 1000), proc.stdout or "", proc.stderr or "")
        out = (proc.stdout or "") + (proc.stderr or "")
        tail = " | ".join(line for line in out.strip().splitlines()[-2:])
        print("[%s] %s%s" % ("OK" if proc.returncode == 0 else "FAIL", name, (" | " + tail) if tail else ""))
        results.append((name, proc.returncode))

    failed = [n for n, rc in results if rc != 0]
    report_dir = Path(args.report_dir) if args.report_dir else (
        Path(args.module_dir) / "runtime" if args.module_dir else resolve_workspace_path("xtemp")
    )
    report_dir.mkdir(parents=True, exist_ok=True)
    report = report_dir / ("gate_%s.md" % (args.group or args.check))
    lines = ["# 阶段闸门汇总", "", "结果：%s" % ("通过" if not failed else "失败"), "", "| 闸门 | 退出码 |", "| --- | --- |"]
    lines += ["| %s | %d |" % (n, rc) for n, rc in results]
    started = time.monotonic()
    try:
        report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    except OSError:
        flow_log.record_access(log_context, "write", report, "failed", int((time.monotonic() - started) * 1000))
        raise
    flow_log.record_access(log_context, "write", report, "passed", int((time.monotonic() - started) * 1000))

    if failed:
        print("FAIL %d/%d report=%s" % (len(failed), len(results), report))
        for name in failed:
            print("- 失败 %s" % name)
        return 1
    print("OK %d 闸门通过 report=%s" % (len(results), report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
