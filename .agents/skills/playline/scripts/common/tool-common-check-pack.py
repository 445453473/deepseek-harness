#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Validate the active workspace content pack against pack-standard."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bootstrap import workspace_root  # noqa: E402
from pack import check_active_pack, check_pack, discover_types, pack_root  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="检查工作区内容包是否符合规范")
    parser.add_argument("--type", default="", help="只检查 packs/<type>/；缺省检查当前身份对应的包")
    parser.add_argument("--list", action="store_true", help="列出工作区已有内容包类型")
    args = parser.parse_args()
    workspace = workspace_root()
    if args.list:
        types = discover_types(workspace)
        print("workspace: %s" % workspace)
        print("packs: %s" % (", ".join(types) if types else "(none)"))
        return 0 if types else 2
    if args.type:
        errors = check_pack(pack_root(args.type, workspace))
        label = args.type
    else:
        errors = check_active_pack(workspace)
        label = "active"
    if errors:
        print("FAIL %s" % label)
        for item in errors:
            print("  - %s" % item)
        return 2
    print("PASS %s" % label)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
