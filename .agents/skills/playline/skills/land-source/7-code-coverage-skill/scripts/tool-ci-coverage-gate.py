# -*- coding: utf-8 -*-

# @xc.asset id: tool-ci-coverage-gate
# @layer: skill
# @stage: code
# @profile: -
# @purpose: 产物质量仍是脚本占位则失败；记账脚本通过不算完成
# @owners: 7-code-coverage-skill

"""闸门：产物质量必须由主 Agent 改写。"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

PLACEHOLDER = ("脚本占位", "人工说明")
NEEDLES = ("真漏", "第五步", "不进本步补跑")


def _ensure_utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconf = getattr(stream, "reconfigure", None)
        if reconf is None:
            continue
        try:
            reconf(encoding="utf-8", errors="replace")
        except (OSError, ValueError):
            pass


def _section(text: str, head: str) -> str:
    lines = text.splitlines()
    start = None
    for i, line in enumerate(lines):
        if line.strip() == head:
            start = i + 1
            break
    if start is None:
        return ""
    end = len(lines)
    for i in range(start, len(lines)):
        if lines[i].startswith("## ") and lines[i].strip() != head:
            end = i
            break
    return "\n".join(lines[start:end]).strip()


def main(argv: list[str] | None = None) -> int:
    _ensure_utf8()
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", required=True)
    args = parser.parse_args(argv)
    path = Path(args.report)
    if not path.is_file():
        print("FAIL missing report %s" % path.as_posix(), file=sys.stderr)
        return 2
    text = path.read_text(encoding="utf-8", errors="replace")
    body = _section(text, "## 产物质量")
    if not body:
        print("FAIL no ## 产物质量", file=sys.stderr)
        return 2
    if any(mark in body for mark in PLACEHOLDER):
        print("FAIL 产物质量仍是脚本占位，主 Agent 必须全量核对改写", file=sys.stderr)
        return 2
    if len(body) < 300:
        print("FAIL 产物质量过短，不像全量核对", file=sys.stderr)
        return 2
    missing = [n for n in NEEDLES if n not in body]
    if missing:
        print("FAIL 产物质量缺：%s" % "、".join(missing), file=sys.stderr)
        return 2
    if ".cpp:" not in body and ".h:" not in body:
        print("FAIL 产物质量没有代码证据（需要 文件:行，含 .cpp: 或 .h:）", file=sys.stderr)
        return 2
    if "抽检" in body:
        print("FAIL 产物质量出现『抽检』：已点名必须全量核对", file=sys.stderr)
        return 2

    metrics = _section(text, "## 数据总览")
    if not metrics:
        print("FAIL 缺 ## 数据总览", file=sys.stderr)
        return 2
    rows = [ln for ln in metrics.splitlines() if ln.strip().startswith("|")]
    numeric = [ln for ln in rows if re.search(r"\|\s*\d", ln)]
    if len(rows) < 10 or len(numeric) < 8:
        print("FAIL 数据总览不足：需要 ≥10 行指标、≥8 行带数字", file=sys.stderr)
        return 2

    concl = _section(text, "## 结论")
    if not concl:
        print("FAIL 缺 ## 结论", file=sys.stderr)
        return 2
    bullets = [ln.strip() for ln in concl.splitlines() if ln.strip().startswith("-")]
    if len(bullets) < 3:
        print("FAIL 结论不足 3 条", file=sys.stderr)
        return 2
    if not all(re.search(r"\d", b) for b in bullets):
        print("FAIL 结论必须有数字", file=sys.stderr)
        return 2

    classified = _section(text, "## 未点名归类")
    if not classified:
        print("FAIL 缺 ## 未点名归类", file=sys.stderr)
        return 2
    if "脚本占位" in classified:
        print("FAIL 未点名归类仍是占位", file=sys.stderr)
        return 2
    cat_lines = [ln.strip() for ln in classified.splitlines() if ln.strip().startswith("- ")]
    if cat_lines:
        keys = ("客户端", "房间层", "框架", "基类", "服务端")
        if not all(any(k in ln for k in keys) for ln in cat_lines):
            print("FAIL 未点名归类每条必须标归属（客户端/房间层/框架/基类/服务端）", file=sys.stderr)
            return 2

    print("OK gate report=%s" % path.as_posix())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
