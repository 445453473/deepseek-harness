#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""详设焊装校验：dd_init.md 的节点、边、首末步骤、直接跳转必须闭合。"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

COMMON = next(
    (p / "xc/tools/common" for p in Path(__file__).resolve().parents
     if (p / "xc/tools/common").is_dir()),
    None,
)
if COMMON and str(COMMON) not in sys.path:
    sys.path.insert(0, str(COMMON))
from server import dd_wiring  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--module-dir", required=True)
    args = parser.parse_args()
    module = Path(args.module_dir)
    report = module / "3-design/runtime/wiring_check.md"
    errors: list[str] = []
    try:
        design = dd_wiring.load(module / "3-design/server/dd_init.md")
        stats = (f"- 步骤：{len(design['classes'])}\n- 直接跳转来源：{len(design['jumps'])}")
    except (OSError, ValueError) as exc:
        design, stats = None, ""
        errors.append(str(exc))
    report.parent.mkdir(parents=True, exist_ok=True)
    lines = ["# 详设焊装校验", "", "结果：%s" % ("通过" if not errors else "失败"), ""]
    if stats:
        lines += [stats, ""]
    lines += ["## 问题", ""] + ([f"- {item}" for item in errors] if errors else ["- 无"])
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("%s errors=%d report=%s" % ("FAIL" if errors else "OK", len(errors), report))
    for item in errors:
        print("- " + item)
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
