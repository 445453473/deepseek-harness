#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""机械切 L0：按 Markdown 标题拆段落，写 l0_skeleton + source_slices。

用法：
  py -3 extract_l0_slices.py --input <source.md> --out-dir .xflow/xc/xtemp/<module>/runtime

产出：
  - l0_skeleton.md          L0 段落表（机械，不经 LLM）
  - source_slices/S-xxx.md  每段原文切片（供 split 逐段切 REQ / cross-ref 投喂）

退出码：0 成功；2 参数/输入错误/原文卫生失败。
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import List, Tuple

_COMMON = Path(__file__).resolve().parents[1] / "common"
_HERE = Path(__file__).resolve().parent
for _p in (_COMMON, _HERE):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
from bootstrap import layout_path  # noqa: E402
from check_source_hygiene import format_hits, scan_path  # noqa: E402

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    except (AttributeError, ValueError):
        pass

HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")


def _slug_seg(level: int, counters: List[int]) -> str:
    # S-1 / S-1.2 / S-1.2.3 …
    parts = [str(counters[i]) for i in range(level) if counters[i] > 0]
    if not parts:
        parts = ["1"]
    return "S-" + ".".join(parts)


def split_by_headings(text: str) -> List[Tuple[str, str, str, int]]:
    """返回 [(seg_id, title, body, level), …]。无标题时整篇为 S-1。"""
    lines = text.splitlines()
    headings: List[Tuple[int, int, str]] = []  # (line_idx, level, title)
    for i, ln in enumerate(lines):
        m = HEADING_RE.match(ln)
        if m:
            headings.append((i, len(m.group(1)), m.group(2).strip()))

    if not headings:
        body = text.strip()
        return [("S-1", "(全文)", body, 1)] if body else []

    # 只取 level<=3 作为 L0，避免过碎；若全是更深标题则用最浅层
    levels = sorted({h[1] for h in headings})
    max_l0 = min(3, levels[0] + 1) if levels else 3
    l0_heads = [h for h in headings if h[1] <= max_l0]
    if not l0_heads:
        l0_heads = headings

    counters = [0] * 8
    out: List[Tuple[str, str, str, int]] = []
    for idx, (line_i, level, title) in enumerate(l0_heads):
        counters[level - 1] += 1
        for j in range(level, len(counters)):
            counters[j] = 0
        seg = _slug_seg(level, counters)
        end = l0_heads[idx + 1][0] if idx + 1 < len(l0_heads) else len(lines)
        # 正文从标题下一行到下一段标题前
        body = "\n".join(lines[line_i + 1 : end]).strip()
        out.append((seg, title, body, level))
    return out


def main(argv: List[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="extract_l0_slices")
    p.add_argument("--input", required=True, help="需求原文 Markdown（仓库相对或绝对路径）")
    p.add_argument("--out-dir", required=True, help="通常 xtemp/<module>/runtime")
    args = p.parse_args(argv)

    src = layout_path(args.input)
    if not src.is_file():
        print("⛔ 找不到输入：%s" % src, flush=True)
        return 2
    dirty = scan_path(src)
    if dirty:
        print(format_hits(dirty), flush=True)
        return 2
    text = src.read_text(encoding="utf-8", errors="replace")
    segs = split_by_headings(text)
    if not segs:
        print("⛔ 原文为空，无法切 L0", flush=True)
        return 2

    out_dir = layout_path(args.out_dir)
    slice_dir = out_dir / "source_slices"
    slice_dir.mkdir(parents=True, exist_ok=True)

    rows = ["| 段落 ID | 标题 | 切片路径 | 字数 |", "| --- | --- | --- | --- |"]
    for seg, title, body, _lv in segs:
        fp = slice_dir / ("%s.md" % seg)
        fp.write_text(
            "# %s %s\n\n%s\n" % (seg, title, body if body else "（本节无正文）"),
            encoding="utf-8",
        )
        rows.append(
            "| `%s` | %s | `runtime/source_slices/%s.md` | %d |"
            % (seg, title.replace("|", "/"), seg, len(body))
        )

    skeleton = out_dir / "l0_skeleton.md"
    skeleton.write_text(
        "\n".join(
            [
                "# L0 段落骨架（机械切片 · 非 LLM）",
                "",
                "> 由 `extract_l0_slices.py` 从原文标题生成。split **必须**按此表逐段切 REQ；",
                "> 每段 ≥1 个 REQ 或显式「无功能点」。禁止一次通读全文浅切。",
                "",
                *rows,
                "",
            ]
        ),
        encoding="utf-8",
    )
    print("OK L0 segments=%d → %s" % (len(segs), out_dir.as_posix()), flush=True)
    for seg, title, body, _ in segs:
        print("  %s\t%d\t%s" % (seg, len(body), title[:60]), flush=True)
    return 0


if __name__ == "__main__":
    # self-check
    sample = "# A\n\naaa\n\n## B\n\nbbb\n\n## C\n\nccc\n"
    got = split_by_headings(sample)
    assert [g[0] for g in got] == ["S-1", "S-1.1", "S-1.2"], got
    if len(sys.argv) > 1:
        sys.exit(main())
    print("self-check OK", flush=True)
    sys.exit(0)
