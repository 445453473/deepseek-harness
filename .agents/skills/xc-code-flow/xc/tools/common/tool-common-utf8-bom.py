# -*- coding: utf-8 -*-
"""把人类阅读产物统一为 UTF-8 with BOM（默认只处理 .md）。

用法：
  py -3 tool-common-utf8-bom.py --root xtemp/<module> [--ext .md] [--dry-run]

规则：
- .md 加 BOM（PowerShell 5.1 的 Get-Content 默认按 ANSI 解码，无 BOM 会乱码）
- yaml/json/proto/代码 不加 BOM（机器文件保持无 BOM，避免工具不兼容）
- 已是 BOM / 非 UTF-8 的文件跳过并告警
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

BOM = b"\xef\xbb\xbf"


def repo_root() -> Path:
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "xc" / "knowledge").is_dir() or (parent / "opencode.json").is_file():
            return parent
    return here.parents[3]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="")
    ap.add_argument("--module", default="")
    ap.add_argument("--ext", action="append", default=[".md"])
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    common = Path(__file__).resolve().parent
    if str(common) not in sys.path:
        sys.path.insert(0, str(common))
    from bootstrap import workspace_root
    root = workspace_root()
    if args.root:
        target = Path(args.root)
        if not target.is_absolute():
            target = (root / target).resolve()
    elif args.module:
        target = root / "xtemp" / args.module
    else:
        print("缺 --root / --module", file=sys.stderr)
        return 2

    if not target.is_dir():
        print("目录不存在：%s" % target, file=sys.stderr)
        return 2

    exts = {e.lower() if e.startswith(".") else "." + e.lower() for e in args.ext}
    added = skipped = bad = 0
    for path in sorted(target.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in exts:
            continue
        data = path.read_bytes()
        if data.startswith(BOM):
            skipped += 1
            continue
        try:
            data.decode("utf-8")
        except UnicodeDecodeError:
            bad += 1
            print("[skip] 非 UTF-8：%s" % path, flush=True)
            continue
        if not args.dry_run:
            path.write_bytes(BOM + data)
        added += 1

    print(
        "OK ext=%s added=%d already_bom=%d skipped_non_utf8=%d%s"
        % (",".join(sorted(exts)), added, skipped, bad, " (dry-run)" if args.dry_run else ""),
        flush=True,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
