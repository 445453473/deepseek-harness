# -*- coding: utf-8 -*-
"""检查 .md 是否被按错误编码写入（中文变成 ?）。

用法：
  py -3 tool-common-check-md-encoding.py --file <path>
非 0 = 编码损坏，必须用 UTF-8 重写。
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", default="")
    ap.add_argument("--root", default="")
    args = ap.parse_args()
    paths: list[Path] = []
    if args.file:
        paths.append(Path(args.file))
    elif args.root:
        paths = sorted(Path(args.root).rglob("*.md"))
    else:
        print("缺 --file / --root", file=sys.stderr)
        return 2
    if not paths:
        print("没有 .md：%s" % (args.root or args.file), file=sys.stderr)
        return 2

    bad: list[str] = []
    for p in paths:
        if not p.is_file():
            bad.append("%s: 缺文件" % p)
            continue
        data = p.read_bytes()
        if data.startswith(b"\xef\xbb\xbf"):
            data = data[3:]
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            bad.append("%s: 非 UTF-8" % p)
            continue
        q = text.count("?")
        cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
        if q >= 20 and cjk == 0:
            bad.append("%s: 中文丢失(?×%d)" % (p, q))
    if bad:
        print("FAIL 编码闸门 %d 个文件：" % len(bad), file=sys.stderr)
        for x in bad[:20]:
            print("- " + x, file=sys.stderr)
        return 1
    print("OK encoding utf-8 files=%d" % len(paths))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
