#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# @xc.asset id: tool-ci-build-quality-report
# @layer: tool
# @stage: land-source
# @purpose: 由 land-source 运行数据生成固定章节质量报告（失败也要出）
"""Build land-source/reports/quality_report.md from runtime evidence.

Usage:
  py -3 tool-ci-build-quality-report.py --module-dir <module> --status fail --reason "<reason>" \
    --change "file1" --change "file2"
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""


def parse_steps(text: str) -> list[tuple[str, str]]:
    rows = []
    for line in text.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 6 and cells[0] == "4" and cells[3] and cells[3] != "状态":
            rows.append((cells[1], cells[5]))
    return rows


def parse_rounds(path: Path) -> list[dict]:
    out = []
    for line in read(path).splitlines():
        try:
            out.append(json.loads(line))
        except ValueError:
            continue
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--module-dir", required=True)
    ap.add_argument("--status", choices=("pass", "fail"), default="fail")
    ap.add_argument("--reason", default="")
    ap.add_argument("--change", action="append", default=[])
    args = ap.parse_args(argv)
    module = Path(args.module_dir).resolve()
    runtime = module / "land-source" / "runtime"
    reports = module / "land-source" / "reports"
    reports.mkdir(parents=True, exist_ok=True)

    timings = module / "runtime" / "step_timings.md"
    steps = parse_steps(read(timings))
    rounds = parse_rounds(runtime / "compile_rounds.jsonl")
    last = rounds[-1] if rounds else {}
    existing = read(runtime / "existing_code_check.md")
    changes = [Path(x).name for x in args.change]

    lines = [
        "# land-source 质量报告（%s）" % module.name,
        "",
        "## 1. 结论",
        "",
        "| 项 | 结论 | 依据 |",
        "| --- | --- | --- |",
        "| 整体 | %s | %s |" % ("通过" if args.status == "pass" else "未通过",
                              args.reason or ("编译/闸门通过" if args.status == "pass" else "见第 6 节")),
        "| 编译 | %s | `land-source/runtime/compile_rounds.jsonl` |" % (
            "exit=%s" % last.get("exit") if rounds else "未执行"),
        "",
        "## 2. 数据来源",
        "",
        "- `%s`" % timings.as_posix(),
        "- `%s`" % (runtime / "compile_rounds.jsonl").as_posix(),
        "- `%s`" % (runtime / "build_rounds").as_posix(),
        "- `%s`" % (runtime / "existing_code_check.md").as_posix(),
        "",
        "## 3. 量化画像",
        "",
        "- land-source 步骤：%d" % len(steps),
        "- 编译轮次：%d" % len(rounds),
        "- 存量改动：%d 个（%s）" % (len(changes), ", ".join(changes) or "见 existing_code_check.md"),
        "",
        "## 4. 耗时",
        "",
        "| 步骤 | 耗时 |",
        "| --- | --- |",
    ]
    lines += ["| %s | %s |" % (name, cost) for name, cost in steps] or ["| - | - |"]
    lines += [
        "",
        "## 5. 质量结论细化",
        "",
        "- 编译最后一轮：%s" % (last.get("first_error") or "无错误" if rounds else "未执行"),
        "- 存量代码检查：%s" % ("见报告" if existing else "未执行"),
        "",
        "## 6. 根因",
        "",
        "- %s" % (args.reason or "无失败原因记录"),
        "",
        "## 7. 修复与提高",
        "",
        "- 失败轮次与改动见 `compile_rounds.jsonl` 的 `reason` / `change` / `log`。",
        "",
        "## 8. 遗留",
        "",
        "- 未运行的闸门按第 10 节标记为未验证。",
        "",
        "## 9. 复现命令",
        "",
        "```bash",
        "py -3 skills/land-source/6-code-analyze-compile-skill/scripts/tool-ci-run-docker-build.py --module-dir %s --round <N>" % module.as_posix(),
        "```",
        "",
        "## 10. 验证分类",
        "",
        "| 类型 | 执行 | 通过 | 失败 | 跳过 | 未验证 |",
        "| --- | --- | --- | --- | --- | --- |",
        "| 静态（编译） | %d | %s | %d | 0 | %s |" % (
            len(rounds), "最后一轮" if last.get("exit") == 0 else "0",
            sum(1 for r in rounds if r.get("exit") != 0), "0" if rounds else "全部"),
        "| 行为/契约 | 0 | 0 | 0 | 0 | 未跑 |",
        "| 覆盖率 | 0 | 0 | 0 | 0 | 未跑 |",
        "| 运行时回归 | 0 | 0 | 0 | 0 | 未跑 |",
        "",
    ]
    out = reports / "quality_report.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    print("OK quality_report -> %s" % out.as_posix())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
