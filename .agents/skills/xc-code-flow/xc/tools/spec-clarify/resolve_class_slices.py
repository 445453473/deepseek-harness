#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""按业务类解析应投喂的 L0 原文切片（供 cross-ref 降 token）。

用法：
  py -3 resolve_class_slices.py --module-dir .xflow/xc/xtemp/<module> --template-id hu
  py -3 resolve_class_slices.py --module-dir … --template-id hu --write

逻辑：
  1) 从 spec_index.md（或 runtime/spec_index.<id>.md）取该类认领的锚点
  2) 在 spec_source.md L1 中反查锚点所属 S-xxx
  3) 列出 runtime/source_slices/S-xxx.md；--write 时写 runtime/slices/<id>.manifest.txt

退出码：0 正常；1 无切片可喂（仍可退回读摘要）；2 参数错误。
"""
from __future__ import annotations

import argparse
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Optional, Set

_COMMON = Path(__file__).resolve().parents[1] / "common"
if str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
from bootstrap import layout_path  # noqa: E402

# reuse helpers from coverage_check
_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))
from coverage_check import (  # type: ignore
    ANCHOR_RE,
    SEG_RE,
    _norm_anchor,
    _section_body,
    _split_sections,
    _table_rows,
)

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    except (AttributeError, ValueError):
        pass

# template_id → 编号清单章节关键词 / 前缀
CLASS_HINTS = {
    "config": ("配置", "CFG-"),
    "basic": ("基础", "BASE-"),
    "flow": ("流程", "FLOW-"),
    "play": ("操作", "OP-"),
    "fan": ("番", "FAN-"),
    "hu": ("胡", "HU-"),
    "settle": ("结算", "SETTLE-"),
    "state": ("状态", "STATE-"),
    "rule": ("规则", "RULE-"),
    "reward": ("奖励", "REWARD-"),
    "entry": ("入口", "ENTRY-"),
    "ui": ("UI", "UI-"),
    "track": ("埋点", "TRACK-"),
}


def _anchors_for_class(index_text: str, template_id: str) -> Set[str]:
    hint_kw, prefix = CLASS_HINTS.get(template_id, (template_id, ""))
    body = ""
    for head, b in _split_sections(index_text):
        if hint_kw in head or (prefix and prefix.rstrip("-") in head.upper()):
            body = b
            break
    if not body:
        # fallback: fragment file content already class-scoped
        body = index_text
    out: Set[str] = set()
    for row in _table_rows(body):
        joined = " ".join(row)
        if "编号" in joined and "实现功能" in joined:
            continue
        out.update(_norm_anchor(a) for a in ANCHOR_RE.findall(joined))
    # also keep class own ids as keys into source via REQ only
    return out


def _anchor_to_segments(source_text: str) -> Dict[str, Set[str]]:
    """锚点 → 所属 S-xxx（来自 L1 同行）。"""
    l1_body = ""
    for head, body in _split_sections(source_text):
        if "L1" in head and "样例" not in head:
            l1_body = body
            break
    if not l1_body:
        l1_body = _section_body(source_text, "L1")
    m: Dict[str, Set[str]] = defaultdict(set)
    for row in _table_rows(l1_body):
        joined = " ".join(row)
        segs = SEG_RE.findall(joined)
        anchors = [_norm_anchor(a) for a in ANCHOR_RE.findall(joined)]
        for a in anchors:
            for s in segs:
                m[a].add(s)
    return m


def resolve(module_dir: Path, template_id: str) -> List[Path]:
    index = module_dir / "spec_index.md"
    frag = module_dir / "runtime" / ("spec_index.%s.md" % template_id)
    source = module_dir / "spec_source.md"
    slice_root = module_dir / "runtime" / "source_slices"

    if frag.is_file():
        index_text = frag.read_text(encoding="utf-8", errors="replace")
    elif index.is_file():
        index_text = index.read_text(encoding="utf-8", errors="replace")
    else:
        return []

    anchors = _anchors_for_class(index_text, template_id)
    segs: Set[str] = set()
    if source.is_file():
        a2s = _anchor_to_segments(source.read_text(encoding="utf-8", errors="replace"))
        for a in anchors:
            segs.update(a2s.get(a, set()))
    # 若反查失败：退回全部切片（仍优于整篇原文）
    paths: List[Path] = []
    if segs and slice_root.is_dir():
        for s in sorted(segs):
            fp = slice_root / ("%s.md" % s)
            if fp.is_file():
                paths.append(fp)
    elif slice_root.is_dir():
        paths = sorted(slice_root.glob("S-*.md"))
    return paths


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(prog="resolve_class_slices")
    p.add_argument("--module-dir", required=True)
    p.add_argument("--template-id", required=True)
    p.add_argument("--write", action="store_true", help="写 runtime/slices/<id>.manifest.txt")
    args = p.parse_args(argv)

    module = layout_path(args.module_dir)
    paths = resolve(module, args.template_id)
    # 输出相对 module 的正斜杠路径（注入 prompt 用，避免 Windows 反斜杠）
    rels = []
    for fp in paths:
        try:
            rels.append(fp.relative_to(module).as_posix())
        except ValueError:
            rels.append(fp.as_posix().replace("\\", "/"))

    if args.write:
        out = module / "runtime" / "slices"
        out.mkdir(parents=True, exist_ok=True)
        man = out / ("%s.manifest.txt" % args.template_id)
        man.write_text("\n".join(rels) + ("\n" if rels else ""), encoding="utf-8")
        print("wrote %s (%d)" % (man.as_posix(), len(rels)), flush=True)

    for r in rels:
        print(r, flush=True)
    if not rels:
        print("WARN no slices for template_id=%s" % args.template_id, flush=True)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
