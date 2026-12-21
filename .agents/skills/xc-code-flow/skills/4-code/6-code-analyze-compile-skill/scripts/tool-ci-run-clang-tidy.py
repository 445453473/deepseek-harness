#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# @xc.asset id: tool-ci-run-clang-tidy
# @layer: skill
# @stage: code
# @profile: -
# @purpose: clang-tidy 静态分析试点（非阻断）：记录工具版本、范围、结果和跳过原因
# @owners: 6-code-analyze-compile-skill

"""clang-tidy 试点：有工具和 compile_commands 才跑；否则写 SKIP 报告。"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import yaml

_COMMON = next(
    (x / "xc" / "tools" / "common" for x in Path(__file__).resolve().parents
     if (x / "xc" / "tools" / "common").is_dir()),
    None,
)
if _COMMON and str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
from profile_yaml import layout_path  # noqa: E402


def read_yaml(path: Path) -> dict:
    if not path.is_file():
        return {}
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8-sig")) or {}
    except (OSError, ValueError):
        return {}


def source_files(code_root: Path, series: str) -> list[Path]:
    root = layout_path(code_root, "series_dir", series=series) or (code_root / "src" / ("game_%s" % series))
    if not root.is_dir():
        return []
    return sorted(p for p in root.rglob("*.cpp") if p.is_file())


def compile_commands(code_root: Path) -> Path | None:
    for raw in (
        code_root / "proj_win32" / "simulator" / "compile_commands.json",
        code_root / "compile_commands.json",
        code_root / "build" / "compile_commands.json",
    ):
        if raw.is_file():
            return raw
    return None


def tool_version(exe: str) -> str:
    try:
        p = subprocess.run([exe, "--version"], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=20)
        return (p.stdout or p.stderr).strip().splitlines()[0] if (p.stdout or p.stderr).strip() else "unknown"
    except (OSError, subprocess.TimeoutExpired):
        return "unknown"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--module-dir", required=True)
    ap.add_argument("--code-root", required=True)
    ap.add_argument("--series", required=True)
    ap.add_argument("--out", default="")
    ap.add_argument("--limit", type=int, default=20)
    ap.add_argument("--timeout", type=int, default=120)
    ap.add_argument("--gate", action="store_true", help="有 finding 时非 0；默认只报告")
    args = ap.parse_args(argv)

    module = Path(args.module_dir)
    code_root = Path(args.code_root)
    report = Path(args.out) if args.out else module / "4-code" / "runtime" / "clang_tidy_check.md"
    exe = os.environ.get("CLANG_TIDY") or shutil.which("clang-tidy") or ""
    cc = compile_commands(code_root)
    files = source_files(code_root, args.series)[: max(0, args.limit)]
    series_dir = layout_path(code_root, "series_dir", series=args.series) or (code_root / "src" / ("game_%s" % args.series))

    lines = [
        "# clang-tidy 静态分析（试点，非阻断）",
        "",
        "| 项 | 值 |",
        "| --- | --- |",
        "| tool | `%s` |" % (exe or "(missing)"),
        "| version | %s |" % (tool_version(exe) if exe else "—"),
        "| scope | `%s/**/*.cpp`（前 %d 个） |" % (series_dir.relative_to(code_root).as_posix(), len(files)),
        "| compile_commands | `%s` |" % (cc.as_posix() if cc else "(missing)"),
        "",
    ]
    findings = 0
    if not exe or not cc or not files:
        reason = "clang-tidy missing" if not exe else ("compile_commands missing" if not cc else "no source files")
        lines += ["## 结果", "", "- status: SKIP", "- skipped_reason: %s" % reason, ""]
        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print("SKIP clang-tidy reason=%s report=%s" % (reason, report))
        return 0

    lines += ["## 结果", "", "| 文件 | exit | warning/error | 首条输出 |", "| --- | --- | --- | --- |"]
    for path in files:
        try:
            p = subprocess.run([exe, "-p", str(cc.parent), str(path)], capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=args.timeout)
            out = (p.stdout or "") + (p.stderr or "")
            hits = len(re.findall(r"\b(?:warning|error):", out, re.I))
            first = out.strip().splitlines()
            if p.returncode != 0 or hits:
                findings += 1
            lines.append("| %s | %d | %d | %s |" % (path.relative_to(code_root).as_posix(), p.returncode,
                                                    hits, first[0][:160] if first else ""))
        except (OSError, subprocess.TimeoutExpired) as exc:
            findings += 1
            lines.append("| %s | error | 0 | %s |" % (path.relative_to(code_root).as_posix(), str(exc)[:160]))
    lines += ["", "- status: %s" % ("FAIL" if findings else "PASS"), "- findings: %d" % findings, ""]
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("%s clang-tidy findings=%d report=%s" % ("FAIL" if findings else "OK", findings, report))
    return (1 if findings else 0) if args.gate else 0


if __name__ == "__main__":
    raise SystemExit(main())
