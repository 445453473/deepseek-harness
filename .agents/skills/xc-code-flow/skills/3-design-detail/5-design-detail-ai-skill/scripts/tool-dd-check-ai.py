#!/usr/bin/env python3
"""校验 AI 详设章节、协议覆盖及文件落点。"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

_COMMON = next(
    (p / "xc" / "tools" / "common" for p in Path(__file__).resolve().parents
     if (p / "xc" / "tools" / "common").is_dir()),
    None,
)
if _COMMON and str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
from server import hld_proto_contract  # noqa: E402

REQUIRED = [
    "## 1. 回放",
    "### 1.1 协议分类",
    "## 2. 场景",
    "## 3. 文件与落点",
    "## 4. 禁令",
    "## 5. 验收",
]
KEYWORDS = ("正常", "失败", "超时", "重连")
FILE_PLAN = (
    "common_ai_model/replay",
    "common_ai_model/scenario",
    "ai_model_game/replay",
    "ai_model_game/scenario",
)
EXEMPT = ("禁止", "不改", "只读", "不修改", "不动")


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def resolve_module(raw: str) -> Path:
    path = Path(raw).resolve()
    for name in ("3-design", "2-arch"):
        if path.name == name:
            return path.parent
    return path


def protocol_names(path: Path) -> list[str]:
    result = hld_proto_contract.parse(path.read_text(encoding="utf-8-sig"))
    if not result["freeze_table"]:
        raise ValueError("缺协议冻结表")
    return list(result["messages"])


def check(module: Path) -> tuple[list[str], list[str], int]:
    errors: list[str] = []
    warnings: list[str] = []
    try:
        names = protocol_names(module / "2-arch" / "hld_proto.md")
    except (OSError, ValueError) as exc:
        errors.append(f"协议概要不可读取：{exc}")
        names = []
    dd = module / "3-design" / "server" / "dd_ai.md"
    text = read_text(dd) if dd.is_file() else ""
    if not dd.is_file():
        errors.append("缺 dd_ai.md")
    elif not text.strip():
        errors.append("dd_ai.md 为空")
    else:
        for section in REQUIRED:
            if section not in text:
                errors.append(f"缺小节：{section}")
        for word in KEYWORDS:
            if word not in text:
                errors.append(f"缺验收关键词：{word}")
        for name in names:
            if name not in text:
                errors.append(f"协议未分类：{name}")
        for path in FILE_PLAN:
            if path not in text:
                errors.append(f"缺文件落点：{path}")
        for line in text.splitlines():
            low = line.strip()
            if not low:
                continue
            if (
                ("interface/" in low or "external_interface.h" in low)
                and not any(word in low for word in EXEMPT)
            ):
                errors.append(f"出现改 interface 的表述：{low[:80]}")
            if (
                "EndGame" in low
                and "FinalizeAndReport" in low
                and "禁止" not in low
            ):
                errors.append(f"EndGame 与 FinalizeAndReport 同句：{low[:80]}")
    coverage = 0
    if names and text:
        coverage = sum(1 for name in names if name in text)
    return errors, warnings, coverage


def write_report(module: Path, errors: list[str], warnings: list[str], coverage: int) -> Path:
    out = module / "3-design" / "runtime" / "ai_check.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# AI 详设校验",
        "",
        f"结果：{'通过' if not errors else '失败'}",
        "",
        "| 指标 | 数量 |",
        "| --- | --- |",
        f"| 协议覆盖 | {coverage} |",
        f"| 错误 | {len(errors)} |",
        f"| 警告 | {len(warnings)} |",
        "",
        "## 问题",
        "",
    ]
    lines.extend(f"- {item}" for item in errors) if errors else lines.append("- 无")
    lines.extend(["", "## 警告", ""])
    lines.extend(f"- {item}" for item in warnings) if warnings else lines.append("- 无")
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--module-dir", required=True)
    args = parser.parse_args(argv)
    module = resolve_module(args.module_dir)
    errors, warnings, coverage = check(module)
    report = write_report(module, errors, warnings, coverage)
    if errors:
        print(f"FAIL {len(errors)} issue(s)")
        for item in errors:
            print(f"- {item}")
        print(f"report={report}")
        return 1
    print(f"OK coverage={coverage} warnings={len(warnings)}")
    print(f"report={report}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
