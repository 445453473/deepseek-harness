#!/usr/bin/env python3
"""环境冻结：记录/校验本轮 skill 与关键模板的哈希，模板漂移即停。

用法：
    py -3 tool-common-env-lock.py --module-dir xtemp/<module> --action write
    py -3 tool-common-env-lock.py --module-dir xtemp/<module> --action check

`check` 在缺锁文件时自动建基线并返回 0；检测到漂移返回 1。
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from path_guard import assert_under_xtemp

DEFAULT_SKILLS = "skills"


def _hash_tree(root: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    for p in sorted(root.rglob("*")):
        if p.suffix not in (".md", ".yaml", ".yml", ".py"):
            continue
        out[p.relative_to(root).as_posix()] = hashlib.sha256(p.read_bytes()).hexdigest()[:16]
    return out


def _load(path: Path) -> dict[str, str]:
    return json.loads(path.read_text(encoding="utf-8")).get("files", {})


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--module-dir", required=True)
    ap.add_argument("--skills-dir", default=DEFAULT_SKILLS)
    ap.add_argument("--action", choices=["write", "check"], default="check")
    args = ap.parse_args()

    skills = Path(args.skills_dir)
    if not skills.exists():
        print("skills dir missing: %s" % skills)
        return 1

    module = assert_under_xtemp(args.module_dir, "--module-dir")
    lock = module / "runtime" / "env_lock.json"
    current = _hash_tree(skills)

    if args.action == "write" or not lock.exists():
        lock.parent.mkdir(parents=True, exist_ok=True)
        lock.write_text(json.dumps({"skills_dir": str(skills), "files": current}, ensure_ascii=False, indent=2),
                        encoding="utf-8")
        print("env_lock written files=%d" % len(current))
        return 0

    old = _load(lock)
    changed = [k for k in current if k in old and old[k] != current[k]]
    added = [k for k in current if k not in old]
    removed = [k for k in old if k not in current]

    report = module / "runtime" / "env_lock_check.md"
    lines = ["# 环境冻结校验", "", "结果：%s" % ("通过" if not (changed or added or removed) else "漂移"), ""]
    for name, items in (("变更", changed), ("新增", added), ("删除", removed)):
        if items:
            lines.append("## %s（%d）" % (name, len(items)))
            lines.extend("- `%s`" % x for x in items)
            lines.append("")
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")

    drift = len(changed) + len(added) + len(removed)
    print("env_lock: %s drift=%d" % ("OK" if drift == 0 else "FAIL", drift))
    return 0 if drift == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
