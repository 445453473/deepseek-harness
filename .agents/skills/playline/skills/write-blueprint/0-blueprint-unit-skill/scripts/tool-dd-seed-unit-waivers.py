#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成 unit_overrides.seed.yaml 草稿：hld_flow 阶段 - units.yaml 已有单元。

只出草稿（reason 留空），不写正式 unit_overrides.yaml；由 Agent/人补 reason 后另存。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import yaml

ALIAS = {
    "takefirst": "take_first",
    "zhuangselftake": "zhuang_self",
    "nexttake": "next_take",
    "selftake": "self_take",
    "mkong": "m_kong",
    "ckong": "c_kong",
    "tkong": "t_kong",
    "huchoose": "hu_choose",
    "buyhorse": "buy_horse",
    "mixcard": "mix_card",
}


def hld_steps(path: Path) -> list[str]:
    header: list[str] | None = None
    out: list[str] = []
    for line in path.read_text(encoding="utf-8-sig", errors="replace").splitlines():
        s = line.strip()
        if not s.startswith("|"):
            if header is not None and out:
                break
            continue
        cells = [c.strip().strip("`") for c in s.strip("|").split("|")]
        if header is None:
            if "Step" in cells and ("前一步" in cells or "后一步" in cells):
                header = cells
            continue
        if all(set(c) <= set("-: ") for c in cells):
            continue
        idx = header.index("Step")
        if idx < len(cells):
            t = cells[idx].split("{")[0].strip().lower()
            if t and t not in out:
                out.append(t)
    return out


def unit_keys(path: Path) -> set[str]:
    data = yaml.safe_load(path.read_text(encoding="utf-8-sig")) or {}
    return {str(k) for k in (data.get("units") or {}).keys()}


def unit_of(step: str) -> str:
    raw = ALIAS.get(step, step)
    return "UNIT-S-" + raw.replace("_", "").upper()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--module-dir", required=True)
    args = ap.parse_args()

    module = Path(args.module_dir)
    flow = module / "contract" / "hld_flow.md"
    units = module / "blueprint" / "server" / "units.yaml"
    if not flow.is_file():
        print("FAIL 缺 %s" % flow, file=sys.stderr)
        return 2
    if not units.is_file():
        print("FAIL 缺 %s（先跑 merge_unit_routes）" % units, file=sys.stderr)
        return 2

    have = unit_keys(units)
    missing = [s for s in hld_steps(flow) if unit_of(s) not in have]
    out = module / "blueprint" / "runtime" / "unit_overrides.seed.yaml"
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = ["# 由 tool-dd-seed-unit-waivers 生成：仅草稿，reason 待补",
             "# 补完 reason 后另存为 unit_overrides.yaml（不要直接改家族 unit.yaml）",
             "step_waivers:"]
    for step in missing:
        lines += ["  %s:" % step, "    reason: ''"]
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("OK missing=%d -> %s" % (len(missing), out))
    if missing:
        print("待补: %s" % ",".join(missing))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
