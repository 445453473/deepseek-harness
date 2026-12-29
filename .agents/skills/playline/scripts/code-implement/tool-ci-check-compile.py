# -*- coding: utf-8 -*-

# @xc.asset id: tool-ci-check-compile
# @layer: tool
# @stage: ci
# @profile: -
# @purpose: tool-ci-check-compile
# @owners: tools
# @xc.role: generic-engine

"""Lane-end compile gate (before mark source_landed). Not per-card G3S.

`--compile-cmd` comes from the lane bundle (profile layer). Empty/missing →
degrade, exit 0, do not block mark_phase. Non-zero compile → exit 2.
"""
from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--code-root", default=".")
    p.add_argument("--compile-cmd", default=None)
    p.add_argument("--out", default=None)
    args = p.parse_args(argv)

    cmd = (args.compile_cmd or "").strip()
    errors: list[str] = []
    degraded = False

    if not cmd:
        degraded = True
        print(
            "[WARN] compile_cmd 未配置：收尾编译降级放行（不挡 mark_phase）",
            flush=True,
        )
    else:
        root = Path(args.code_root)
        try:
            proc = subprocess.run(
                cmd,
                shell=True,
                cwd=str(root),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            if proc.returncode != 0:
                errors.append(
                    "compile-cmd 失败(rc=%s): %s"
                    % (proc.returncode, (proc.stderr or proc.stdout)[:500])
                )
        except OSError as exc:
            errors.append("compile-cmd 无法执行: %s" % exc)

    result = {
        "gate_id": "CI_COMPILE",
        "status": "FAIL" if errors else "PASS",
        "errors": errors,
        "degraded": degraded,
        "next_action": "fix_task" if errors else "continue",
    }
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    print(json.dumps(result, ensure_ascii=False), flush=True)
    return 2 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
