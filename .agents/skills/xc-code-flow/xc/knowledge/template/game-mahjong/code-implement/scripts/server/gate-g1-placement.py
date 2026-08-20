# @xc.asset id: gate-g1-placement
# @layer: gate
# @stage: ci
# @profile: game-mahjong
# @purpose: gate-g1-placement
# @owners: template/game-mahjong

# -*- coding: utf-8 -*-
"""G1 Placement：touched 文件必须落在 may_edit，且不得命中 forbidden。"""
from __future__ import annotations

import argparse
import fnmatch
import json
import sys
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None


def _norm(p: str) -> str:
    # 禁 lstrip("./")：会误剥 ".xflow" → "xflow"
    n = p.replace("\\", "/").lstrip("\ufeff")
    while n.startswith("./"):
        n = n[2:]
    return n


def _match_any(path: str, patterns: list[str]) -> bool:
    path = _norm(path)
    for pat in patterns or []:
        pat_n = _norm(pat)
        if pat_n.endswith("/**"):
            prefix = pat_n[:-3].rstrip("/")
            if path == prefix or path.startswith(prefix + "/"):
                return True
        elif "*" in pat_n or "?" in pat_n:
            if fnmatch.fnmatch(path, pat_n):
                return True
        elif path == pat_n or path.endswith("/" + pat_n):
            return True
        elif path.startswith(pat_n.rstrip("/") + "/"):
            return True
    return False


def check_task(task: dict, touched: list[str]) -> list[str]:
    errors = []
    may_edit = task.get("may_edit") or []
    forbidden = task.get("forbidden") or []
    for f in touched:
        if _match_any(f, forbidden):
            errors.append(f"FORBIDDEN_HIT: {f}")
        if may_edit and not _match_any(f, may_edit):
            errors.append(f"NOT_IN_MAY_EDIT: {f}")
    return errors


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--task-card", required=True, help="单任务 yaml 或含 tasks 的片段")
    p.add_argument("--touched", required=True, help="改动文件列表，每行一个路径")
    p.add_argument("--out", default=None, help="可选 gate_result json")
    args = p.parse_args(argv)
    if yaml is None:
        print("ERROR: PyYAML required", file=sys.stderr)
        return 1
    data = yaml.safe_load(Path(args.task_card).read_text(encoding="utf-8")) or {}
    task = data["tasks"][0] if "tasks" in data else data
    touched = [
        ln.strip()
        for ln in Path(args.touched).read_text(encoding="utf-8").splitlines()
        if ln.strip()
    ]
    errors = check_task(task, touched)
    result = {
        "gate_id": "G1",
        "status": "FAIL" if errors else "PASS",
        "task_id": task.get("task_id"),
        "errors": [{"code": "G1", "message": e} for e in errors],
        "next_action": "fix_task" if errors else "continue",
    }
    if args.out:
        Path(args.out).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    if errors:
        print("FAIL G1:\n- " + "\n- ".join(errors), file=sys.stderr)
        return 2
    print("OK G1")
    return 0


if __name__ == "__main__":
    sys.exit(main())
