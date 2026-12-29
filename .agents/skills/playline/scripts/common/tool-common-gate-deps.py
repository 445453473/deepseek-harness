#!/usr/bin/env python3
"""闸门依赖查询：某个产物路径会影响哪些闸门检查。

用法：
    py -3 tool-common-gate-deps.py --stage blueprint --path blueprint/runtime/bindings.yaml
    py -3 tool-common-gate-deps.py --stage blueprint --list
"""

from __future__ import annotations

import argparse
import fnmatch
from pathlib import Path

import yaml

GATE_DIR = Path(__file__).with_name("phase_gates")


def load(stage: str) -> list[dict]:
    p = GATE_DIR / (stage + ".yaml")
    if not p.exists():
        raise SystemExit("gate missing: %s" % p)
    return yaml.safe_load(p.read_text(encoding="utf-8")).get("checks", [])


def match(path: str, pattern: str, module_dir: str) -> bool:
    p = pattern.replace("{module_dir}", module_dir).replace("\\", "/")
    q = path.replace("\\", "/")
    return fnmatch.fnmatch(q, p) or fnmatch.fnmatch(p, q)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", required=True)
    ap.add_argument("--path", default="")
    ap.add_argument("--module-dir", default="run/<module>")
    ap.add_argument("--list", action="store_true")
    args = ap.parse_args()

    checks = load(args.stage)
    if args.list or not args.path:
        for c in checks:
            print("%-18s inputs=%s" % (c.get("id"), ", ".join(c.get("inputs") or []) or "-"))
        return 0

    hits = [c["id"] for c in checks
            if any(match(args.path, i, args.module_dir) for i in (c.get("inputs") or []))]
    print("path=%s checks=%s" % (args.path, ",".join(hits) or "-"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
