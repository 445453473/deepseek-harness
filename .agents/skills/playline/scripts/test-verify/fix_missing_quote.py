# -*- coding: utf-8 -*-
"""
补救脚本：上一次迁移把 import 语句结尾的引号吞掉了（regex 用 \\2 匹配闭引号但没回写）。
本脚本给所有 "from \"<...>common_game/<...>;" 形式（缺闭引号）补齐闭合的 "。

用法：
  py -3 fix_missing_quote.py --root <client>/assets/42272 [--apply]
"""
import argparse
import io
import os
import re
import sys

BROKEN = re.compile(r'(from\s+"[^"\n;]*common_game/[^"\n;]*);')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()

    root = os.path.abspath(args.root)
    files = 0
    hits = 0
    for dirpath, _dirs, names in os.walk(root):
        for name in names:
            if not name.endswith(".ts"):
                continue
            fp = os.path.join(dirpath, name)
            with io.open(fp, "r", encoding="utf-8") as f:
                text = f.read()
            new_text, n = BROKEN.subn(r'\1";', text)
            if n == 0:
                continue
            files += 1
            hits += n
            print("  %s x%d" % (os.path.relpath(fp, os.path.dirname(root)), n))
            if args.apply:
                with io.open(fp, "w", encoding="utf-8", newline="") as f:
                    f.write(new_text)
    print("[%s] 修复文件 %d 个，补引号 %d 处"
          % ("APPLY" if args.apply else "DRY-RUN", files, hits))
    return 0


if __name__ == "__main__":
    sys.exit(main())
