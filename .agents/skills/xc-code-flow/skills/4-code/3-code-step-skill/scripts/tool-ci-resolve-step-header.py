#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# @xc.asset id: tool-ci-resolve-step-header
# @layer: tool
# @stage: 4-code
# @purpose: 按基类名在系列源码中定位真实声明头，禁止用文件名映射表
"""Resolve a series base class to its declaring header.

Usage:
  py -3 tool-ci-resolve-step-header.py --code-root <root> --series <series> --class BoxHuStep
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

_COMMON = next(
    (p / "xc" / "tools" / "common" for p in Path(__file__).resolve().parents
     if (p / "xc" / "tools" / "common").is_dir()),
    None,
)
if _COMMON and str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
from profile_yaml import layout_path  # noqa: E402


def common_com_dir(code_root: Path, series: str) -> Path:
    common = layout_path(code_root, "common_dir", series=series)
    if common is not None:
        return common / "com_game"
    series_dir = layout_path(code_root, "series_dir", series=series) or (code_root / "src")
    return series_dir / "common_game" / "com_game"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--code-root", required=True)
    ap.add_argument("--series", required=True)
    ap.add_argument("--class", dest="class_name", required=True)
    args = ap.parse_args(argv)
    code_root = Path(args.code_root).resolve()
    base = common_com_dir(code_root, args.series)
    pattern = re.compile(r"(?m)^\s*class\s+%s\b" % re.escape(args.class_name))
    if base.is_dir():
        for path in sorted(base.glob("*.h")):
            if pattern.search(path.read_text(encoding="utf-8", errors="replace")):
                include = path.relative_to(code_root / "src").as_posix()
                print(json.dumps({"class": args.class_name, "header": path.as_posix(),
                                  "cpp": path.with_suffix(".cpp").as_posix(),
                                  "include": include}, ensure_ascii=False))
                return 0
    print("[ERR] 未找到基类声明：%s（目录 %s）" % (args.class_name, base.as_posix()), file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
