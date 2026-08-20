#!/usr/bin/env python3
"""
覆盖比对脚本：机械核对原文切分的三层覆盖（L0 段落 / L1 锚点 / 业务类），输出漏项。

用法：
    py -3 coverage_check.py <spec_dir>
    py -3 coverage_check.py --source spec_source.md --index spec_index.md

口径：
    - 检查 1（L0→L1）：spec_source.md 第 1 节登记的每个段落 ID（S-xxx），
      都应在第 2 节（L1 明细）出现（有锚点或显式「无功能点」）。
    - 检查 2（锚点→业务类）：spec_source.md 第 2 节中必须认领的锚点全集，
      减去 spec_index.md 引用到的锚点集合 = 无人认领的锚点。
    - 检查 3（软）：同一锚点被 ≥2 业务类认领 → WARN（默认不阻断）。
    - 检查 4（软）：L1 摘录过短 → WARN（浅切嫌疑）。

锚点 ID 形态（game-mahjong 锚点制 A'）：
    - 原文编号：X01 / T09 等
    - 结构锚点：SRC-06.4-R03
    - 历史兼容：REQ-001

免认领：类型为 GLOSSARY / EXAMPLE，或备注含「免认领」。

退出码：硬缺口返回 1；仅 WARN 仍 0；参数错误 2。
"""

from __future__ import annotations

import argparse
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Set, Tuple

_COMMON = Path(__file__).resolve().parents[1] / "common"
if str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
from bootstrap import layout_path  # noqa: E402

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    except (AttributeError, ValueError):
        pass

ANCHOR_RE = re.compile(
    r"\b(?:REQ-\d{1,4}|SRC-[0-9A-Za-z.\-]+|X\d{2}|T\d{2})\b",
    re.IGNORECASE,
)
SEG_RE = re.compile(r"\bS-[0-9A-Za-z.\-]+")
EXEMPT_TYPES = {"GLOSSARY", "EXAMPLE"}
EXEMPT_NOTE_TOKENS = ("免认领",)
NO_FP_TOKENS = ("无功能点", "—（无功能点）")


def _split_sections(text: str) -> List[Tuple[str, str]]:
    sections: List[Tuple[str, str]] = []
    current_head = ""
    buf: List[str] = []
    for line in text.splitlines():
        if line.startswith("## "):
            sections.append((current_head, "\n".join(buf)))
            current_head = line[3:].strip()
            buf = []
        else:
            buf.append(line)
    sections.append((current_head, "\n".join(buf)))
    return sections


def _section_body(text: str, keyword: str) -> str:
    for head, body in _split_sections(text):
        if keyword in head:
            return body
    return ""


def _table_rows(body: str) -> List[List[str]]:
    rows: List[List[str]] = []
    for line in body.splitlines():
        line = line.strip()
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if not cells:
            continue
        if all(set(c) <= set("-: ") for c in cells):
            continue
        rows.append(cells)
    return rows


def _norm_anchor(a: str) -> str:
    a = a.strip()
    if re.match(r"^[XxTt]\d{2}$", a):
        return a[0].upper() + a[1:]
    if a.upper().startswith("SRC-"):
        return "SRC-" + a.split("-", 1)[1]
    if a.upper().startswith("REQ-"):
        return "REQ-" + a.split("-", 1)[1]
    return a.upper()


def _is_exempt_row(row: List[str]) -> bool:
    joined = " ".join(row)
    joined_upper = joined.upper()
    if any(tok in joined for tok in EXEMPT_NOTE_TOKENS):
        return True
    for cell in row:
        token = cell.strip().strip("`").upper()
        if token in EXEMPT_TYPES:
            return True
        if token.startswith("EXAMPLE") or token.startswith("GLOSSARY"):
            return True
    if "EXAMPLE" in joined_upper and "SRC-" in joined_upper and "-E" in joined_upper:
        return True
    return False


def parse_source(path: Path) -> Tuple[Set[str], Set[str], Set[str]]:
    """返回 (L0 段落全集, 必须认领锚点全集, L1 覆盖到的段落集合)。"""
    text = path.read_text(encoding="utf-8")

    l0_body = _section_body(text, "L0")
    l0_segments: Set[str] = set()
    for row in _table_rows(l0_body):
        l0_segments.update(SEG_RE.findall(" ".join(row[:1])))

    l1_body = ""
    for head, body in _split_sections(text):
        if "L1" in head and "样例" not in head:
            l1_body = body
            break
    if not l1_body:
        l1_body = _section_body(text, "L1")

    must_claim: Set[str] = set()
    covered_segments: Set[str] = set()
    for row in _table_rows(l1_body):
        joined = " ".join(row)
        if "锚点 ID" in joined or ("编号" in joined and "原文摘录" in joined):
            continue
        if any(tok in joined for tok in NO_FP_TOKENS):
            covered_segments.update(SEG_RE.findall(joined))
            continue
        anchors = [_norm_anchor(a) for a in ANCHOR_RE.findall(joined)]
        covered_segments.update(SEG_RE.findall(joined))
        if not anchors:
            continue
        if _is_exempt_row(row):
            continue
        first = row[0].strip().strip("`") if row else ""
        first_match = ANCHOR_RE.search(first)
        if first_match:
            must_claim.add(_norm_anchor(first_match.group(0)))
        else:
            must_claim.update(anchors)

    return l0_segments, must_claim, covered_segments


def parse_index_covered_anchors(path: Path) -> Set[str]:
    text = path.read_text(encoding="utf-8")
    return {_norm_anchor(a) for a in ANCHOR_RE.findall(text)}


def parse_index_claims_by_class(path: Path) -> Dict[str, Set[str]]:
    """章节名 → 该类表格中出现的锚点集合（用于多类重复认领）。"""
    text = path.read_text(encoding="utf-8")
    claims: Dict[str, Set[str]] = {}
    for head, body in _split_sections(text):
        if not head or "总览" in head or "分配" in head:
            continue
        anchors: Set[str] = set()
        for row in _table_rows(body):
            joined = " ".join(row)
            if "编号" in joined and ("实现功能" in joined or "来源" in joined):
                continue
            # 来源列优先：通常在末列
            src_cell = row[-1] if row else ""
            found = ANCHOR_RE.findall(src_cell) or ANCHOR_RE.findall(joined)
            anchors.update(_norm_anchor(a) for a in found)
        if anchors:
            claims[head.strip()] = anchors
    return claims


def find_multi_claims(claims: Dict[str, Set[str]]) -> Dict[str, List[str]]:
    inv: Dict[str, List[str]] = defaultdict(list)
    for cls, anchors in claims.items():
        for a in anchors:
            # 类自身编号（CFG-001）不算「来源锚点」重复；只盯 REQ/SRC/X/T
            if re.match(r"^(CFG|BASE|FLOW|OP|FAN|HU|SETTLE|STATE|RULE|REWARD|ENTRY|UI|TRACK)-", a):
                continue
            inv[a].append(cls)
    return {a: sorted(set(cs)) for a, cs in inv.items() if len(set(cs)) >= 2}


def find_thin_excerpts(source_path: Path, min_chars: int = 4) -> List[str]:
    """L1 行摘录过短 → 浅切嫌疑（软告警）。中文短句常见，阈值 4。"""
    text = source_path.read_text(encoding="utf-8")
    l1_body = ""
    for head, body in _split_sections(text):
        if "L1" in head and "样例" not in head:
            l1_body = body
            break
    if not l1_body:
        l1_body = _section_body(text, "L1")
    warns: List[str] = []
    for row in _table_rows(l1_body):
        joined = " ".join(row)
        if "锚点 ID" in joined or ("编号" in joined and "原文摘录" in joined):
            continue
        if any(tok in joined for tok in NO_FP_TOKENS):
            continue
        if _is_exempt_row(row):
            continue
        anchors = ANCHOR_RE.findall(joined)
        if not anchors:
            continue
        # 启发式：取最长单元格当摘录
        cells = [c for c in row if c and not ANCHOR_RE.fullmatch(c.strip("`"))]
        excerpt = max(cells, key=len) if cells else ""
        if len(re.sub(r"\s+", "", excerpt)) < min_chars:
            warns.append("%s 摘录过短(%d): %s" % (anchors[0], len(excerpt), excerpt[:40]))
    return warns


def main(argv: List[str]) -> int:
    parser = argparse.ArgumentParser(description="原文锚点三层覆盖比对")
    parser.add_argument("spec_dir", nargs="?", help=".xflow/xc/xtemp/<module>/ 目录")
    parser.add_argument("--source", help="spec_source.md 路径")
    parser.add_argument("--index", help="spec_index.md 路径")
    parser.add_argument(
        "--strict-dup",
        action="store_true",
        help="多类重复认领也当失败（默认仅 WARN）",
    )
    args = parser.parse_args(argv)

    if args.source:
        source_path = layout_path(args.source)
    elif args.spec_dir:
        source_path = layout_path(args.spec_dir) / "spec_source.md"
    else:
        parser.error("需提供 spec_dir 或 --source/--index")
        return 2

    index_path = layout_path(args.index) if args.index else (
        layout_path(args.spec_dir) / "spec_index.md" if args.spec_dir else None
    )
    if index_path is None:
        parser.error("需提供 --index 或 spec_dir")
        return 2

    if not source_path.exists():
        print(f"⛔ 找不到 {source_path}（split 阶段未产出？）")
        return 2
    if not index_path.exists():
        print(f"⛔ 找不到 {index_path}（enumerate 阶段未合并？）")
        return 2

    l0_segments, must_claim, covered_segments = parse_source(source_path)
    covered = parse_index_covered_anchors(index_path)
    claims = parse_index_claims_by_class(index_path)
    multi = find_multi_claims(claims)
    thin = find_thin_excerpts(source_path)

    missing_segments = sorted(l0_segments - covered_segments)
    unclaimed = sorted(must_claim - covered, key=_anchor_key)

    print("=== 原文锚点三层覆盖比对 ===")
    print(f"L0 段落数              : {len(l0_segments)}")
    print(f"L1 必须认领锚点        : {len(must_claim)}")
    print(f"业务类已认领锚点       : {len(must_claim & covered)}/{len(must_claim)}")
    print()

    ok = True
    soft_lines: List[str] = []

    print("[检查 1] L0→L1 段不漏")
    if missing_segments:
        ok = False
        print(f"  ⛔ {len(missing_segments)} 个段落未在 L1 出现（整段被跳过）：")
        for seg in missing_segments:
            print(f"     - {seg}")
    else:
        print("  ✅ 每个段落都有 L1 产出或显式无功能点")
    print()

    print("[检查 2] 锚点→业务类 全归类")
    if unclaimed:
        ok = False
        print(f"  ⛔ {len(unclaimed)} 个必须认领锚点无人认领：")
        for a in unclaimed:
            print(f"     - {a}")
    else:
        print("  ✅ 每个必须认领锚点至少被一类认领")
    print()

    print("[检查 3] 多类重复认领（软）")
    if multi:
        print(f"  ⚠️ {len(multi)} 个锚点被 ≥2 类认领（请人复核归类，不默认阻断）：")
        for a, cs in sorted(multi.items(), key=lambda x: x[0]):
            line = "%s → %s" % (a, " | ".join(cs))
            print("     - " + line)
            soft_lines.append("DUP " + line)
        if args.strict_dup:
            ok = False
    else:
        print("  ✅ 无多类重复认领")
    print()

    print("[检查 4] L1 摘录厚度（软 · 浅切抽查）")
    if thin:
        print(f"  ⚠️ {len(thin)} 行摘录过短（疑似浅切，请抽查原文）：")
        for w in thin[:30]:
            print("     - " + w)
            soft_lines.append("THIN " + w)
        if len(thin) > 30:
            print("     … 另有 %d 条省略" % (len(thin) - 30))
    else:
        print("  ✅ 未见明显过短摘录")
    print()

    # 软告警落盘，供下游/人复核
    if args.spec_dir:
        gap_dir = layout_path(args.spec_dir) / "runtime"
        gap_dir.mkdir(parents=True, exist_ok=True)
        soft_fp = gap_dir / "spec_coverage_soft_warn.md"
        if soft_lines:
            soft_fp.write_text(
                "# 覆盖软告警（不阻断）\n\n"
                + "\n".join("- `%s`" % x for x in soft_lines)
                + "\n",
                encoding="utf-8",
            )
        elif soft_fp.exists():
            soft_fp.write_text("# 覆盖软告警（不阻断）\n\n无\n", encoding="utf-8")

    if ok:
        if soft_lines:
            print("结论：✅ 硬缺口为空（可进 cross-ref）；⚠️ 有软告警见 runtime/spec_coverage_soft_warn.md")
        else:
            print("结论：✅ 三层覆盖无缺口，可进入第二遍 cross-ref")
        return 0
    print("结论：⛔ 存在缺口，阻断进入第二遍——回补后重跑并重新核对")
    return 1


def _anchor_key(a: str) -> Tuple[int, int, str]:
    m = re.search(r"(\d+)$", a)
    kind = 0 if re.match(r"^[XT]\d+", a) else 1
    return (kind, int(m.group(1)) if m else 0, a)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
