#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""需求原文卫生闸门：只写业务规则，禁止流水线产物编号与线上字段名。

用法：
  py -3 check_source_hygiene.py --input <source.md|dir>

退出码：0 干净；2 命中禁式。
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Iterable

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    except (AttributeError, ValueError):
        pass

# 流水线起号产物（1-spec-clarify 才赋）；原文编号 X01/T03 不在此列。
ARTIFACT_RE = re.compile(
    r"\b((?:CFG|BASE|FLOW|OP|FAN|HU|SETTLE|REQ|ENTER|RULE|STATE|REWARD|UI|TRACK)-\d{3})\b"
)
SRC_RE = re.compile(r"\b(SRC-\d+(?:\.\d+)?-R\d+)\b")
# JSON/proto 风格线上字段：反引号内的 snake_case。
SNAKE_FIELD_RE = re.compile(r"`([a-z][a-z0-9]*_[a-z0-9_]+)`")
ALIGN_ONLINE_RE = re.compile(
    r"对齐线上\s*[`'\"“]([A-Za-z][A-Za-z0-9_]*)[`'\"”]"
)


def scan_text(text: str, where: str) -> list[dict]:
    out: list[dict] = []
    for i, line in enumerate(text.splitlines(), 1):
        loc = "%s:%d" % (where, i)
        for mid in ARTIFACT_RE.findall(line):
            out.append(
                {
                    "code": "SRC-HYG-ARTIFACT-ID",
                    "where": loc,
                    "msg": "需求原文出现产物编号 `%s`；只写业务规则，编号由 1-spec-clarify 起"
                    % mid,
                }
            )
        for mid in SRC_RE.findall(line):
            out.append(
                {
                    "code": "SRC-HYG-ARTIFACT-ID",
                    "where": loc,
                    "msg": "需求原文出现产物编号 `%s`；只写业务规则，锚点由 split 赋"
                    % mid,
                }
            )
        for field in SNAKE_FIELD_RE.findall(line):
            out.append(
                {
                    "code": "SRC-HYG-ONLINE-FIELD",
                    "where": loc,
                    "msg": "需求原文出现线上/协议字段名 `%s`；改写业务名（字段名留给 hld 冻结）"
                    % field,
                }
            )
        for field in ALIGN_ONLINE_RE.findall(line):
            if SNAKE_FIELD_RE.search("`%s`" % field) or ARTIFACT_RE.search(field):
                continue
            out.append(
                {
                    "code": "SRC-HYG-ONLINE-FIELD",
                    "where": loc,
                    "msg": "需求原文用「对齐线上」引用标识 `%s`；只写业务规则"
                    % field,
                }
            )
    return out


def _iter_md(path: Path) -> Iterable[Path]:
    if path.is_file():
        yield path
        return
    if path.is_dir():
        yield from sorted(path.rglob("*.md"))


def scan_path(path: Path) -> list[dict]:
    out: list[dict] = []
    root = path if path.is_dir() else path.parent
    for fp in _iter_md(path):
        try:
            text = fp.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        rel = fp.as_posix()
        try:
            rel = fp.relative_to(root).as_posix()
        except ValueError:
            pass
        out.extend(scan_text(text, rel))
    return out


def format_hits(hits: list[dict]) -> str:
    lines = [
        "⛔ 需求原文卫生失败：只写业务规则，禁止产物编号（CFG-018）与线上字段名。",
        "",
    ]
    for h in hits:
        lines.append("- [%s] %s  %s" % (h["code"], h["where"], h["msg"]))
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="需求原文卫生闸门")
    ap.add_argument("--input", required=True, help="需求原文 md 或目录")
    args = ap.parse_args(argv)
    src = Path(args.input)
    if not src.exists():
        print("⛔ 找不到输入：%s" % src, flush=True)
        return 2
    hits = scan_path(src)
    if hits:
        print(format_hits(hits), flush=True)
        return 2
    print("OK source hygiene %s" % src.as_posix(), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
