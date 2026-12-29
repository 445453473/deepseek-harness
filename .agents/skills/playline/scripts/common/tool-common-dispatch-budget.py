#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""同一子 Agent 的派出次数上限。达到上限后拒绝继续派发。

take     派出前占用 1 次
release  创建失败且子 Agent 未启动时退回 1 次
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
for parent in [HERE, *HERE.parents]:
    boot = parent / "common" / "bootstrap.py"
    if boot.is_file():
        if str(boot.parent) not in sys.path:
            sys.path.insert(0, str(boot.parent))
        break
    boot = parent / "bootstrap.py"
    if boot.is_file():
        if str(boot.parent) not in sys.path:
            sys.path.insert(0, str(boot.parent))
        break
from bootstrap import workspace_root  # noqa: E402

STAGE_DIR = {
    "brief": "brief",
    "contract": "contract",
    "blueprint": "blueprint",
    "land-source": "land-source",
    "replay-table": "replay-table",
    "accept-build": "accept-build",
}
DEFAULT_LIMIT = 5


def budget_path(module_dir: Path, stage: str) -> Path:
    stage_dir = STAGE_DIR.get(stage, stage)
    return module_dir / stage_dir / "runtime" / "dispatch_budget.json"


def load_budget(path: Path) -> dict:
    if not path.is_file():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {}


def resolve_module_dir(raw: str) -> Path:
    path = Path(raw)
    if not path.is_absolute():
        from bootstrap import resolve_module_dir as bootstrap_module_dir
        path = bootstrap_module_dir(raw)
    resolved = path.resolve()
    run = (workspace_root() / "run").resolve()
    resolved.relative_to(run)
    return resolved


def stage_counts(data: dict, stage: str) -> dict:
    stage_map = data.setdefault(stage, {})
    if not isinstance(stage_map, dict):
        stage_map = {}
        data[stage] = stage_map
    return stage_map


def save_budget(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def take(module_dir: Path, stage: str, key: str, limit: int) -> int:
    path = budget_path(module_dir, stage)
    data = load_budget(path)
    stage_map = stage_counts(data, stage)
    current = int(stage_map.get(key) or 0)
    if current >= limit:
        print("FAIL dispatch key=%s count=%d limit=%d" % (key, current, limit))
        return 1
    stage_map[key] = current + 1
    save_budget(path, data)
    print("OK dispatch key=%s count=%d limit=%d" % (key, current + 1, limit))
    return 0


def release(module_dir: Path, stage: str, key: str) -> int:
    path = budget_path(module_dir, stage)
    data = load_budget(path)
    stage_map = stage_counts(data, stage)
    current = int(stage_map.get(key) or 0)
    if current <= 0:
        print("FAIL release key=%s count=0" % key)
        return 1
    stage_map[key] = current - 1
    save_budget(path, data)
    print("OK release key=%s count=%d" % (key, current - 1))
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=("take", "release"))
    ap.add_argument("--module-dir", required=True)
    ap.add_argument("--stage", required=True)
    ap.add_argument("--key", required=True, help="同一任务的稳定标识，如 check:ST-006-行牌")
    ap.add_argument("--limit", type=int, default=DEFAULT_LIMIT)
    args = ap.parse_args(argv)
    if args.limit < 1:
        print("FAIL limit 必须 >= 1")
        return 2
    try:
        module_dir = resolve_module_dir(args.module_dir)
    except ValueError:
        print("FAIL module-dir 必须位于工作区 run 下")
        return 2
    key = args.key.strip()
    if args.cmd == "release":
        return release(module_dir, args.stage, key)
    return take(module_dir, args.stage, key, args.limit)


if __name__ == "__main__":
    raise SystemExit(main())
