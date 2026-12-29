#!/usr/bin/env python3
"""模拟器配置自检：config/<series>/<game>/simulator_client.json 的消息映射必须与 proto 一致。

用法：
    py -3 tool-ci-check-simulator.py --code-root <code_root> --series <series> --game <game> [--gate]
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

MSG_RE = re.compile(r"message\s+(Msg\w+)\s*\{(?:(?!\n\s*message\s).)*?ID\s*=\s*(\d+);", re.S)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--code-root", required=True)
    ap.add_argument("--series", required=True)
    ap.add_argument("--game", required=True)
    ap.add_argument("--gate", action="store_true")
    args = ap.parse_args()

    root = Path(args.code_root)
    proto = root / "src" / ("game_%s" % args.series) / "common_game" / "protocol" / ("%s_protocol.proto" % args.series)
    cfg = root / "proj_win32" / "simulator" / "config" / args.series / ("%s_server" % args.game) / "simulator_client.json"

    problems: list[str] = []
    if not proto.exists():
        problems.append("缺 proto: %s" % proto)
    if not cfg.exists():
        problems.append("缺模拟器配置: %s" % cfg)

    if not problems:
        expected = {str(int(i)): ("%s_protocol.%%s" % args.series) % n for n, i in MSG_RE.findall(proto.read_text(encoding="utf-8", errors="replace"))}
        try:
            actual = json.loads(cfg.read_text(encoding="utf-8", errors="replace")).get("messages") or {}
        except Exception as exc:  # noqa: BLE001
            problems.append("配置无法解析: %s" % exc)
            actual = {}
        for mid, name in expected.items():
            got = actual.get(mid)
            if got is None:
                problems.append("配置缺消息 %s(%s)" % (mid, name))
            elif str(got).split(".")[-1] != name.split(".")[-1]:
                problems.append("消息名不一致 %s: 配置=%s proto=%s" % (mid, got, name))

    report = root / "proj_win32" / "simulator" / "config" / args.series / ("%s_server" % args.game) / "simulator_check.md"
    lines = ["# 模拟器配置自检", "", "结果：%s" % ("通过" if not problems else "失败"), ""]
    lines += ["- " + p for p in problems]
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("simulator_check: %s problems=%d" % ("OK" if not problems else "FAIL", len(problems)))
    return 0 if not problems or not args.gate else 1


if __name__ == "__main__":
    raise SystemExit(main())
