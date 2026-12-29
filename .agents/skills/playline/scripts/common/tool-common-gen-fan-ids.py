#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从 contract/hld_fan.md 动态生成玩法层番型 ID 头，避免手写/写进框架层。"""
from __future__ import annotations

import argparse
import re
from pathlib import Path


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--module-dir", required=True)
    ap.add_argument("--game-dir", required=True, help="玩法实现目录（生成 game_fan_ids.h）")
    args = ap.parse_args()

    module = Path(args.module_dir)
    fan_md = module / "contract" / "hld_fan.md"
    if not fan_md.is_file():
        print("[ERR] missing %s" % fan_md)
        return 2
    text = fan_md.read_text(encoding="utf-8-sig", errors="replace")
    pairs = re.findall(r"\|\s*`?(kGftid[A-Za-z0-9_]+)`?\s*\|\s*(\d+)\s*\|", text)
    if not pairs:
        print("[ERR] no kGftid rows in hld_fan.md")
        return 2
    lines = [
        "// Generated from contract/hld_fan.md. Do not edit manually.",
        "#ifndef _GAME_FAN_IDS_H_",
        "#define _GAME_FAN_IDS_H_",
        "",
        "namespace ziframe {",
        "enum GftidFanId : int32_t {",
    ]
    for name, value in pairs:
        lines.append("    %s = %s," % (name, value))
    lines += ["};", "}  // namespace ziframe", "", "#endif  // _GAME_FAN_IDS_H_", ""]
    out = Path(args.game_dir) / "game_fan_ids.h"
    out.write_text("\n".join(lines), encoding="utf-8")
    print("OK fan_ids=%d -> %s" % (len(pairs), out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
