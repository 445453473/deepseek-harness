#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# @xc.asset id: tool-ci-check-reports
# @layer: tool
# @stage: land-source
# @profile: -
# @purpose: 校验 coverage_report / quality_report 章节齐全
# @owners: 7-code-coverage-skill
"""报告一致性校验：只读覆盖报告与质量报告的章节，不改产物。"""

from __future__ import annotations

import argparse
from pathlib import Path

REQUIRED_SECTIONS = [
    "## 1. 结论", "## 2. 数据来源", "## 3. 量化画像", "## 4. 耗时", "## 5. 质量结论细化",
    "## 6. 根因", "## 7. 修复与提高", "## 8. 遗留", "## 9. 复现命令", "## 10. 验证分类",
]


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def _section(text: str, head: str) -> str:
    lines = text.splitlines()
    start = None
    for i, line in enumerate(lines):
        if line.strip() == head:
            start = i + 1
            break
    if start is None:
        return ""
    end = len(lines)
    for i in range(start, len(lines)):
        if lines[i].startswith("## ") and lines[i].strip() != head:
            end = i
            break
    return "\n".join(lines[start:end]).strip()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--module-dir", required=True)
    args = ap.parse_args(argv)

    module = Path(args.module_dir)
    runtime = module / "land-source" / "runtime"
    reports = module / "land-source" / "reports"
    coverage = reports / "coverage_report.md"
    quality = reports / "quality_report.md"
    errors: list[str] = []

    if not coverage.is_file():
        errors.append("缺 land-source/reports/coverage_report.md")
    if not quality.is_file():
        errors.append("缺 land-source/reports/quality_report.md")
    if errors:
        return report(runtime, errors)

    cov_text = read_text(coverage)
    q_text = read_text(quality)
    for sec in REQUIRED_SECTIONS:
        if sec not in q_text:
            errors.append("quality_report 缺章节 %s" % sec)
    verify = _section(q_text, "## 10. 验证分类")
    if verify:
        missing = [x for x in ("静态", "行为", "执行", "通过", "失败", "跳过", "未验证") if x not in verify]
        if missing:
            errors.append("quality_report §10 缺字段：%s" % "、".join(missing))
    cov_verify = _section(cov_text, "## 验证分类")
    if cov_verify:
        missing = [x for x in ("静态", "行为", "执行", "通过", "失败", "跳过", "未验证") if x not in cov_verify]
        if missing:
            errors.append("coverage_report 验证分类缺字段：%s" % "、".join(missing))
    if "（脚本占位" in cov_text or "（人工说明" in cov_text:
        errors.append("coverage_report 仍有脚本占位")

    return report(runtime, errors)


def report(runtime: Path, errors: list[str]) -> int:
    path = runtime / "reports_check.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["# 报告一致性校验", "", "结果：%s" % ("通过" if not errors else "失败"), ""]
    lines += ["- %s" % e for e in errors] if errors else ["- 无"]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(("OK" if not errors else "FAIL") + " report=%s" % path)
    for e in errors:
        print("- %s" % e)
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
