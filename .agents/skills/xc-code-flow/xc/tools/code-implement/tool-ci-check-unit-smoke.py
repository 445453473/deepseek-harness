# -*- coding: utf-8 -*-

# @xc.asset id: tool-ci-check-unit-smoke
# @layer: tool
# @stage: ci
# @profile: -
# @purpose: tool-ci-check-unit-smoke
# @owners: tools
# @xc.role: generic-engine

"""G3S（烟雾检查，非 G3 context-shape）：touched 文件存在且非空；可选 compile-cmd。

注意：本闸门的 gate_id 是 `G3S`（smoke），与 `gate-g3-context-shape.py` 的 `G3`
（RC-PROTO-OUTLET）是两个不同闸门，历史上曾共用 "G3" 字面量造成 gate_id 撞号，
已拆开，勿再复用 "G3" 给本文件。
"""
from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--touched", required=True)
    p.add_argument("--repo-root", default=".")
    p.add_argument("--compile-cmd", default=None)
    p.add_argument("--out", default=None)
    args = p.parse_args(argv)

    root = Path(args.repo_root)
    touched = [
        l.strip().replace("\\", "/")
        for l in Path(args.touched).read_text(encoding="utf-8").splitlines()
        if l.strip() and not l.strip().startswith("#")
    ]

    errors = []
    degraded = False
    for rel in touched:
        path = root / rel
        if not path.is_file():
            errors.append(f"缺失文件: {rel}")
            continue
        if path.stat().st_size == 0:
            errors.append(f"空文件: {rel}")

    if args.compile_cmd:
        try:
            proc = subprocess.run(
                args.compile_cmd,
                shell=True,
                cwd=str(root),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            if proc.returncode != 0:
                errors.append(
                    f"compile-cmd 失败(rc={proc.returncode}): "
                    f"{(proc.stderr or proc.stdout)[:500]}"
                )
        except OSError as exc:
            errors.append(f"compile-cmd 无法执行: {exc}")
    else:
        degraded = True

    result = {
        "gate_id": "G3S",
        "status": "FAIL" if errors else "PASS",
        "errors": errors,
        "degraded": degraded,
        "next_action": "fix_task" if errors else "continue",
    }
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    print(json.dumps(result, ensure_ascii=False))
    return 2 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
