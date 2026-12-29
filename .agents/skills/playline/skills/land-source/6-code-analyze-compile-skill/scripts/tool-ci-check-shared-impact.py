#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""检测共享层变更。--run-adjacent 只跑同系列下其他已编译玩法各 1 局；没有则跳过。"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--module-dir", required=True)
    ap.add_argument("--code-root", required=True)
    ap.add_argument("--game", default="", help="当前游戏，自动邻接时跳过")
    ap.add_argument("--series", default="", help="当前系列，限定共享层范围")
    ap.add_argument("--run-adjacent", action="store_true", help="自动跑同系列下其他已编译玩法各 1 局；没有则跳过")
    args = ap.parse_args(argv)

    module_dir = Path(args.module_dir).resolve()
    code_root = Path(args.code_root).resolve()
    runtime = module_dir / "land-source" / "runtime"
    runtime.mkdir(parents=True, exist_ok=True)
    marker_path = runtime / "shared_impact.json"
    marker = {}
    if marker_path.is_file():
        try:
            marker = json.loads(marker_path.read_text(encoding="utf-8", errors="replace"))
        except json.JSONDecodeError:
            marker = {}

    src = code_root / "src"
    candidates: list[Path] = []
    roots = [*src.glob("*frame")]
    if args.series:
        series_root = src / ("game_%s" % args.series)
        if series_root.is_dir():
            roots.extend(series_root.rglob("common_game"))
    for root in roots:
        if root.is_dir():
            candidates.extend(p for p in root.rglob("*") if p.suffix.lower() in (".h", ".hpp", ".cpp", ".cc"))
    baseline = not marker
    changed = []
    for path in candidates:
        rel = path.relative_to(code_root).as_posix()
        if path.stat().st_mtime > float(marker.get(rel, 0)):
            changed.append(rel)

    current = args.game.strip()
    if current and not current.endswith("_server"):
        current = current + "_server"
    series_root = src / ("game_%s" % args.series) if args.series else None
    sibling_names: list[str] = []
    if series_root is not None and series_root.is_dir():
        sibling_names = sorted(
            p.name for p in series_root.iterdir()
            if p.is_dir() and p.name.endswith("_server") and p.name != current
        )
    x64 = code_root / "proj_win32" / "simulator" / "x64"
    compiled = [name for name in sibling_names if (x64 / ("Debug_%s" % name)).is_dir()]
    skipped = bool(args.series) and not compiled
    adjacent: list[tuple[str, bool, str]] = []
    if changed and not baseline and args.run_adjacent and compiled:
        runner = code_root / "proj_win32" / "simulator" / "automation" / "run_random_loop.py"
        if runner.is_file():
            for name in compiled:
                proc = subprocess.run(
                    [sys.executable, str(runner), "--game", name, "--times", "1", "--timeout", "180", "--seed", "1"],
                    capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300,
                )
                detail = (proc.stdout or proc.stderr or "").strip().splitlines()
                adjacent.append((name, proc.returncode == 0, detail[-1] if detail else ""))

    lines = ["# 共享层影响检查", ""]
    if baseline:
        lines.append("结果：已建立基线（下次共享层变更会提示）")
    elif changed:
        ran_ok = bool(adjacent) and all(ok for _, ok, _ in adjacent)
        if not args.series:
            lines.append("结果：未指定系列，不跑其他系列")
        elif not args.run_adjacent:
            lines.append("结果：未跑同系列其他玩法（需 --run-adjacent）")
        elif skipped:
            lines.append("结果：通过（同系列无其他已编译玩法，跳过）")
        elif ran_ok:
            lines.append("结果：通过（同系列其他玩法已跑）")
        else:
            lines.append("结果：需补跑同系列其他已编译玩法")
        lines.append("")
        lines.append("变更文件：")
        lines.extend("- `%s`" % rel for rel in sorted(changed))
        if adjacent:
            lines.append("")
            lines.append("同系列其他玩法：")
            lines.extend("- `%s`：%s %s" % (name, "通过" if ok else "失败", detail)
                         for name, ok, detail in adjacent)
        elif skipped:
            lines.append("")
            lines.append("同系列没有其他已编译玩法，不跑别的系列。")
    else:
        lines.append("结果：通过（自上次标记后无共享层变更）")
    lines.append("")
    (runtime / "shared_impact_check.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    adjacent_ok = skipped or (bool(adjacent) and all(ok for _, ok, _ in adjacent))
    if baseline or not changed or (args.run_adjacent and args.series and adjacent_ok):
        marker = {rel: path.stat().st_mtime for rel, path in
                  ((p.relative_to(code_root).as_posix(), p) for p in candidates)}
        marker_path.write_text(json.dumps(marker, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    settled = baseline or not changed or (args.run_adjacent and args.series and adjacent_ok)
    print("shared-impact: %s changed=%d adjacent=%d" % (
        "OK" if settled else "WARN", len(changed), len(adjacent)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
