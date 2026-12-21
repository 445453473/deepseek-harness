#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""扫描现有实现基线：协议消息 / Step 类 / 状态，产出 baseline_scan.md。只读，不判业务。"""
from __future__ import annotations
import sys
import argparse
import re
from pathlib import Path

_DA_COMMON_DIR = next((p / "xc" / "tools" / "common" for p in Path(__file__).resolve().parents if (p / "xc" / "tools" / "common").is_dir()), None)
if _DA_COMMON_DIR and str(_DA_COMMON_DIR) not in sys.path:
    sys.path.insert(0, str(_DA_COMMON_DIR))
from tool_da_common import read_text as read  # noqa: E402
def messages(proto: Path) -> list[tuple[str, str]]:
    if not proto.is_file():
        return []
    text = read(proto)
    return [(n, i) for n, i in re.findall(r"message\s+(\w+)\s*\{(?:(?!\n\s*message\s).)*?ID\s*=\s*(\d+);", text, re.S)]


def classes(root: Path) -> list[tuple[str, str]]:
    out = []
    for p in root.rglob("*"):
        if p.suffix not in (".h", ".cpp"):
            continue
        for m in re.finditer(r"class\s+(\w+)\s*(?::\s*public\s+([\w:]+))?", read(p)):
            out.append((m.group(1), m.group(2) or "", str(p)))
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--code-root", required=True)
    ap.add_argument("--series", required=True)
    ap.add_argument("--game", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    root = Path(args.code_root) / "src" / ("game_%s" % args.series)
    proto = root / "common_game" / "protocol" / ("%s_protocol.proto" % args.series)
    msgs = messages(proto)
    cls = [c for c in classes(root) if c[0].endswith("Step") or args.game in str(c[2])]
    lines = ["# 基线扫描", "", "- series: %s" % args.series, "- game: %s" % args.game,
             "- proto: %s" % proto, "", "## 协议消息", ""]
    lines += ["- `%s` = %s" % (n, i) for n, i in msgs] or (["- 未识别带 ID 的消息"] if proto.is_file() else ["- 来源缺失：协议文件不可用"])
    lines += ["", "## Step / 玩法类", ""]
    lines += ["- `%s` : `%s` %s" % (n, b, p) for n, b, p in cls] or (["- 未识别匹配的类"] if root.is_dir() else ["- 来源缺失：系列目录不可用"])
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("OK messages=%d classes=%d -> %s" % (len(msgs), len(cls), out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
