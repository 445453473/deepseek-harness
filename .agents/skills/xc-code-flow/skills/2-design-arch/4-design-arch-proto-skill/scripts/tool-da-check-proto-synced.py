#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""只读校验：2-arch/protocol/*.proto 是否与 code_root 对应文件一致。

不写代码根；sync 是入口步骤的写操作，本脚本只做收口核对。
"""

from __future__ import annotations

import argparse
import importlib.util
import sys
from pathlib import Path

_COMMON = next(
    (p / "xc" / "tools" / "common" for p in Path(__file__).resolve().parents
     if (p / "xc" / "tools" / "common").is_dir()),
    None,
)
if _COMMON and str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))

_SYNC_SPEC = importlib.util.spec_from_file_location("proto_sync", Path(__file__).with_name("tool-da-sync-proto-to-code-root.py"))
_SYNC = importlib.util.module_from_spec(_SYNC_SPEC)
_SYNC_SPEC.loader.exec_module(_SYNC)


def read_bytes(path: Path) -> bytes:
    data = path.read_bytes()
    return data[3:] if data.startswith(b"\xef\xbb\xbf") else data


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--module-dir", required=True, help="module 2-arch dir")
    ap.add_argument("--code-root", required=True)
    ap.add_argument("--series", required=True)
    ap.add_argument("--game", required=True)
    ap.add_argument("--report", default="")
    args = ap.parse_args(argv)

    module_dir = Path(args.module_dir).resolve()
    code_root = Path(args.code_root).resolve()
    series = args.series
    game = args.game
    src_dir = module_dir / "protocol"

    errors: list[str] = []
    rows: list[str] = []
    if not src_dir.is_dir():
        errors.append("缺 %s" % src_dir)
    else:
        files = sorted(src_dir.glob("*.proto"))
        if not files:
            errors.append("缺 proto 文件：%s" % src_dir)
        for fp in files:
            dest, _ = _SYNC.proto_destination(code_root, series, game, fp)
            if not dest.is_file():
                errors.append("%s 未同步到 code_root：%s" % (fp.name, dest))
                rows.append("- `%s`：缺目标 `%s`" % (fp.name, dest))
                continue
            if read_bytes(fp) != read_bytes(dest):
                errors.append("%s 与 code_root 不一致：%s" % (fp.name, dest))
                rows.append("- `%s`：内容不一致 `%s`" % (fp.name, dest))
            else:
                rows.append("- `%s`：一致" % fp.name)

    if args.report:
        out = Path(args.report)
        if not out.is_absolute():
            out = Path.cwd() / out
        out.parent.mkdir(parents=True, exist_ok=True)
        lines = ["# proto 同步校验", "", "结果：%s" % ("通过" if not errors else "失败"), ""]
        lines += rows or ["- 无"]
        if errors:
            lines += ["", "## 错误"] + ["- %s" % e for e in errors]
        out.write_text("\n".join(lines) + "\n", encoding="utf-8")

    for e in errors:
        print("[ERR] %s" % e)
    print("[%s] errors=%d" % ("OK" if not errors else "FAIL", len(errors)))
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
