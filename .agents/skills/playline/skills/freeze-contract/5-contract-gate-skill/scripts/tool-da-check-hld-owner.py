#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""contract 收口：hld_flow 的“新增/调整”阶段必须有承接方（unit waiver / default unit）。

复用阶段视为框架/系列已承接，不要求新增 owner。校验在概要阶段完成，
详细设计阶段只做兜底，不允许回改 hld。
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import yaml

_COMMON = next(
    (p / "scripts" / "common" for p in Path(__file__).resolve().parents
     if (p / "scripts" / "common").is_dir()),
    None,
)
if _COMMON and str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
import profile_yaml  # noqa: E402
from profile_yaml import resolve_skill_yaml  # noqa: E402
from tool_da_common import read_text  # noqa: E402


def cells(line: str) -> list[str]:
    return [c.strip().strip("`") for c in line.strip().strip("|").split("|")]


def step_rows(text: str) -> list[dict[str, str]]:
    lines = text.splitlines()
    header: list[str] | None = None
    out: list[dict[str, str]] = []
    for line in lines:
        s = line.strip()
        if not s.startswith("|"):
            if header is not None and out:
                break
            continue
        row = cells(s)
        if "Step" in row and ("前一步" in row or "后一步" in row):
            header = row
            continue
        if header is None:
            continue
        if all(set(c) <= set("-: ") for c in row):
            continue
        rec = {name: (row[i] if i < len(row) else "") for i, name in enumerate(header)}
        out.append(rec)
    return out


def owned_tokens(profile_yaml: dict) -> set[str]:
    cfg = profile_yaml or {}
    tokens: set[str] = set()
    for key in ("step_waivers", "default_units"):
        for raw in (cfg.get(key) or {}).keys():
            tokens.add(str(raw).split("-")[-1].lower().replace("_", ""))
    return tokens


def unowned_stages(flow_text: str, owned: set[str]) -> list[str]:
    """新增/调整阶段必须能在 contract 自身产物（hld_define / 流程宏）里找到承接；复用阶段豁免。"""
    missing: list[str] = []
    for row in step_rows(flow_text):
        token = row.get("Step") or ""
        token = token.split("{")[0].strip().split()[0] if token.split() else ""
        if not token:
            continue
        reuse = (row.get("复用/差异") or row.get("复用") or "").strip()
        if reuse.startswith("复用"):
            continue
        key = token.lower().replace("_", "")
        if key in owned:
            continue
        missing.append(token)
    return missing


def declared_stages(module: Path) -> set[str]:
    """contract 自身的承接声明：hld_define 状态枚举 + hld_flow 流程宏开窗条件里点名的阶段。"""
    out: set[str] = set()
    arch = module / "contract"
    define = arch / "hld_define.md"
    if define.is_file():
        out.update(re.findall(r"[A-Za-z_][A-Za-z0-9_]{1,}", read_text(define)))
    flow = arch / "hld_flow.md"
    if flow.is_file():
        text = read_text(flow)
        for row in step_rows(text):
            pass
        # 流程宏定义表：宏名 / 开窗条件里出现的阶段 token 视为已承接
        for line in text.splitlines():
            if "|" not in line or "宏名" in line:
                continue
            cells = [c.strip().strip("`") for c in line.strip().strip("|").split("|")]
            for cell in cells:
                out.update(re.findall(r"[A-Za-z_][A-Za-z0-9_]{1,}", cell))
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--module-dir", required=True)
    ap.add_argument("--gate", action="store_true")
    args = ap.parse_args()

    module = Path(args.module_dir)
    arch = module / "contract"
    flow = arch / "hld_flow.md"
    runtime = arch / "runtime"
    runtime.mkdir(parents=True, exist_ok=True)
    report = runtime / "hld_owner_check.md"

    if not flow.is_file():
        report.write_text("# hld 阶段承接校验\n\n结果：失败\n\n- 缺 hld_flow.md\n", encoding="utf-8")
        print("FAIL missing hld_flow.md")
        return 1 if args.gate else 0

    owned = {x.lower().replace("_", "") for x in declared_stages(module)}
    owned |= owned_tokens(profile_yaml.profile_data())
    missing = unowned_stages(read_text(flow), owned)

    lines = ["# hld 阶段承接校验", "", "结果：%s" % ("通过" if not missing else "失败"), "",
             "| 指标 | 数量 |", "| --- | --- |",
             "| 承接声明 | %d |" % len(owned), "| 未承接阶段 | %d |" % len(missing), ""]
    if missing:
        lines += ["## 未承接阶段（新增/调整必须有 owner）", ""]
        lines += ["- %s" % x for x in missing]
        lines += ["", "> 修法：在 contract 补 hld 阶段承接（unit.yaml step_waivers / default_units），禁止在详设阶段回改 hld。"]
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")

    if missing:
        print("FAIL unowned=%d" % len(missing))
        for x in missing:
            print("- " + x)
        print("report=%s" % report)
        return 1 if args.gate else 0
    print("OK owned=%d report=%s" % (len(owned), report))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:  # noqa: BLE001
        print("FAIL %s" % exc)
        sys.exit(1)
