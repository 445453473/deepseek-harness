#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""输出本玩法实际要派的 step type（唯一来源：step_roster.md）。

用法：
  py -3 tool-dd-list-steps.py --module-dir xtemp/<module>

stdout 为 JSON 数组；step.yaml 只是模板库，不是派发清单。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

COMMON = next(p / "xc/tools/common" for p in Path(__file__).resolve().parents
              if (p / "xc/tools/common").is_dir())
sys.path.insert(0, str(COMMON))
from profile_yaml import step_forms, step_waived  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--module-dir", required=True)
    ap.add_argument("--partial", action="store_true", help="输出名单及逐项校验问题，供主 Agent 裁定后隔离")
    args = ap.parse_args()
    module_dir = Path(args.module_dir)
    roster = module_dir / "3-design" / "runtime" / "step_roster.md"
    if not roster.is_file():
        print("缺 step_roster：%s（先跑 --owned-ids）" % roster, file=sys.stderr)
        return 2
    types: list[str] = []
    header: list[str] | None = None
    for line in roster.read_text(encoding="utf-8-sig").splitlines():
        s = line.strip()
        if not s.startswith("|"):
            if header is not None:
                break
            continue
        cells = [c.strip().strip("`") for c in s.strip("|").split("|")]
        if header is None:
            if "type" in cells:
                header = cells
            continue
        if all(set(c) <= set("-: ") for c in cells):
            continue
        idx = header.index("type")
        if idx < len(cells):
            t = cells[idx].strip()
            if t and t not in types and not step_waived(t, module_dir):
                types.append(t)
    if not types:
        print("step_roster 没有 type 行", file=sys.stderr)
        return 1

    # 与 hld_flow 交叉校验：roster 不能出现流程里没有的 Step
    flow = module_dir / "2-arch" / "hld_flow.md"
    flow_steps: set[str] = set()
    if flow.is_file():
        header = None
        for line in flow.read_text(encoding="utf-8-sig").splitlines():
            s = line.strip()
            if not s.startswith("|"):
                header = None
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
                name = cells[idx].split("{")[0].strip().lower()
                if name:
                    flow_steps.add(name)

    def same_step(left: str, right: str) -> bool:
        return bool(step_forms(left) & step_forms(right))

    unknown = []
    for t in types:
        if not flow_steps:
            break
        if not any(same_step(t, name) for name in flow_steps):
            unknown.append(t)
    if unknown and not args.partial:
        print("step_roster 有流程里不存在的 type：%s" % ",".join(unknown), file=sys.stderr)
        return 1

    # 反向：hld_flow 流程宏表里的自建阶段必须在 roster
    required_types: set[str] = set()
    if flow.is_file():
        header = None
        for line in flow.read_text(encoding="utf-8-sig").splitlines():
            s = line.strip()
            if not s.startswith("|"):
                header = None
                continue
            cells = [c.strip().strip("`") for c in s.strip("|").split("|")]
            if header is None:
                if "宏名" in cells:
                    header = cells
                continue
            if all(set(c) <= set("-: ") for c in cells):
                continue
            idx = header.index("宏名")
            if idx >= len(cells):
                continue
            m = re.search(r"kGameExState([A-Za-z0-9]+)", cells[idx])
            if m:
                required_types.add(re.sub(r"(?<!^)(?=[A-Z])", "_", m.group(1)).lower())
    missing = sorted(
        t for t in required_types
        if not any(same_step(t, name) for name in types) and not step_waived(t, module_dir)
    )
    if missing and not args.partial:
        print("step_roster 缺 hld_flow 自建阶段：%s（先跑 --owned-ids 补 roster）" % ",".join(missing),
              file=sys.stderr)
        return 1

    if args.partial:
        print(json.dumps({"types": types, "unexpected": unknown, "missing": missing}, ensure_ascii=False))
    else:
        print(json.dumps(types, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
