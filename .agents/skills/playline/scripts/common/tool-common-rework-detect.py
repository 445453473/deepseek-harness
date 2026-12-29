#!/usr/bin/env python3
"""返工埋点自动检测：对比产物快照，把变更落成 rework 事件。

用法：
    py -3 tool-common-rework-detect.py --module-dir <dir> [--write-baseline]

首次运行只建快照；再次运行对变更文件写 rework 事件（jsonl）并更新快照。
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import flow_log

STAGES = {"brief": 1, "contract": 2, "blueprint": 3, "land-source": 4, "replay-table": 5, "accept-build": 6}


def _scan(module: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    for name in STAGES:
        stage_dir = module / name
        if not stage_dir.exists():
            continue
        for p in stage_dir.rglob("*"):
            if p.is_file() and p.suffix in (".md", ".json", ".yaml", ".yml"):
                out[p.relative_to(module).as_posix()] = hashlib.sha256(p.read_bytes()).hexdigest()[:16]
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--module-dir", required=True)
    ap.add_argument("--write-baseline", action="store_true")
    args = ap.parse_args()

    module = Path(args.module_dir)
    snap_path = module / "runtime" / "rework_baseline.json"
    events_path = module / "runtime" / "rework_events.jsonl"
    current = _scan(module)

    if args.write_baseline or not snap_path.exists():
        snap_path.parent.mkdir(parents=True, exist_ok=True)
        snap_path.write_text(json.dumps({"files": current}, ensure_ascii=False, indent=2), encoding="utf-8")
        print("baseline written files=%d" % len(current))
        return 0

    old = json.loads(snap_path.read_text(encoding="utf-8")).get("files", {})
    changed = [k for k in current if k in old and old[k] != current[k]]
    added = [k for k in current if k not in old]
    removed = [k for k in old if k not in current]

    events = []
    for path in changed + added + removed:
        stage = path.split("/")[0]
        kind = "changed" if path in changed else ("added" if path in added else "removed")
        events.append({"stage": STAGES.get(stage, 0), "kind": "patch",
                       "name": "artifact %s: %s" % (kind, path), "source": "auto"})

    if events:
        for event in events:
            flow_log.append_rework(module, event)
    snap_path.write_text(json.dumps({"files": current}, ensure_ascii=False, indent=2), encoding="utf-8")
    print("rework_detect: changed=%d added=%d removed=%d" % (len(changed), len(added), len(removed)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
