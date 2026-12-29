#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""核对详设消息引用与协议概要冻结表。"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

COMMON = next(p / "scripts/common" for p in Path(__file__).resolve().parents
              if (p / "scripts/common").is_dir())
sys.path.insert(0, str(COMMON))
from server import hld_proto_contract  # noqa: E402

MESSAGE = re.compile(r"\bMsg[A-Z][A-Za-z0-9_]*\b")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--module-dir", required=True)
    args = ap.parse_args()
    module_dir = Path(args.module_dir)
    issues = []
    try:
        text = (module_dir / "contract/hld_proto.md").read_text(encoding="utf-8-sig")
        frozen = hld_proto_contract.parse(text)
        if not frozen["freeze_table"]:
            raise ValueError("缺协议冻结表")
        known = set(frozen["messages"])
        for header, rows in hld_proto_contract.tables(text):
            if "全限定消息名" in header:
                known.update(name for row in rows for name in MESSAGE.findall(row["全限定消息名"]))
            if {"消息", "层", "字段", "类型"}.issubset(header):
                known.update(name for row in rows for name in MESSAGE.findall(row["消息"]))
        for path in sorted((module_dir / "blueprint/server").glob("dd_*.md")):
            for line_no, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
                for name in set(MESSAGE.findall(line)) - known:
                    issues.append(f"{path.name}:{line_no} 消息未冻结：{name}")
    except (OSError, ValueError) as exc:
        issues.append(f"协议概要不可读取：{exc}")
    report = module_dir / "blueprint/runtime/truth_index_check.md"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text("# 详设协议引用检查\n\n" + ("\n".join("- " + issue for issue in issues) if issues else "- 无") + "\n", encoding="utf-8")
    print(f"{'FAIL' if issues else 'OK'} issues={len(issues)} report={report}")
    return 1 if issues else 0


if __name__ == "__main__":
    raise SystemExit(main())
