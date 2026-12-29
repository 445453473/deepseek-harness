#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""proto 只增不削：对比 baseline / current 的 message 与字段。

用法（对账只认 game_<series> 的协议；game_simple 和其他系列直接 SKIP）：
  py -3 skills/land-source/7-code-coverage-skill/scripts/tool-proto-only-add.py \
    --reference-root <reference_root> --code-root <code_root> --series <series> \
    --out land-source/runtime/proto_diff.md [--gate]

显式路径（兼容）：
  ... --baseline <proto> --current <proto> --out ... [--gate]

规则：新增允许；删 message / 删字段 / 改字段类型或 tag = violation。
--gate 时 violation exit 1，否则只报告。
--waiver 认 land-source/runtime/waivers.yaml（scope=proto，支持 expires），兼容旧单条格式；
id 用 `message:<Msg>` / `field:<Msg.field>`，按违规逐项匹配。
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

_COMMON = next(
    (x / "scripts" / "common" for x in Path(__file__).resolve().parents
     if (x / "scripts" / "common").is_dir()),
    None,
)
if _COMMON and str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
import reference_scan as scan  # noqa: E402
import waivers as waiver_lib  # noqa: E402

MSG_RE = re.compile(r"(?m)^\s*message\s+([A-Za-z_]\w*)\s*\{")
FIELD_RE = re.compile(r"(?m)^\s*(?:(repeated|optional|required)\s+)?([\w.]+)\s+(\w+)\s*=\s*(\d+)\s*;")


def series_dir(code_root: Path, series: str) -> Path | None:
    return scan.series_root(code_root, series)


def proto_in(root: Path, series: str) -> Path | None:
    proto_dir = root / "common_game" / "protocol"
    if not proto_dir.is_dir():
        proto_dir = root / "protocol"
    cands = sorted(p for p in proto_dir.glob("*.proto") if p.is_file()) if proto_dir.is_dir() else []
    for name in ("%s_protocol.proto" % series, "common_protocol.proto"):
        hit = next((p for p in cands if p.name == name), None)
        if hit:
            return hit
    return cands[0] if len(cands) == 1 else None


def parse(path: Path) -> dict[str, dict[str, tuple[str, str, str]]]:
    text = path.read_text(encoding="utf-8", errors="replace")
    out: dict[str, dict[str, tuple[str, str, str]]] = {}
    matches = list(MSG_RE.finditer(text))
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        body = text[m.end():end]
        fields = {}
        for f in FIELD_RE.finditer(body):
            label, typ, name, tag = f.group(1) or "", f.group(2), f.group(3), f.group(4)
            fields[name] = (label, typ, tag)
        out[m.group(1)] = fields
    return out



def waive_key(violation: str) -> str:
    if violation.startswith("message removed: "):
        return "message:" + violation.split(": ", 1)[1]
    head = violation.split(" ", 1)[0]
    if "." in head:
        return "field:" + head
    return violation


def waiver_cover(path: Path | None, scope: str, violations: list[str]) -> tuple[list[str], list[str], str]:
    rows, problems = waiver_lib.load(path)
    if problems:
        return [], violations, problems[0]
    if not rows:
        return [], violations, "need id/reason"
    active, invalid, _ = waiver_lib.select(rows, scope)
    matched = [v for v in violations if waive_key(v) in active]
    unmatched = [v for v in violations if waive_key(v) not in active]
    why = "" if not unmatched else (invalid[0] if invalid else "unmatched waiver ids")
    return matched, unmatched, why

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--baseline", default="")
    ap.add_argument("--current", default="")
    ap.add_argument("--reference-root", default="")
    ap.add_argument("--code-root", default="")
    ap.add_argument("--series", default="")
    ap.add_argument("--out", required=True)
    ap.add_argument("--gate", action="store_true")
    ap.add_argument("--waiver", default="")
    args = ap.parse_args(argv)

    if args.baseline:
        baseline: Path | None = Path(args.baseline)
    elif args.reference_root:
        ref = Path(args.reference_root)
        series_base = series_dir(ref, args.series) if args.series else None
        baseline = proto_in(series_base, args.series) if series_base else None
        if baseline is None:
            print("[SKIP] 对账标准只认本系列 game_%s 的协议，不使用 %s" % (args.series or "?", ref.name))
            return 0
    else:
        print("[ERR] need --baseline or --reference-root", file=sys.stderr)
        return 2

    if args.current:
        current: Path | None = Path(args.current)
    elif args.code_root and args.series:
        new_dir = series_dir(Path(args.code_root), args.series)
        current = proto_in(new_dir, args.series) if new_dir else None
        if current is None:
            print("[ERR] current proto not found for series %s" % args.series, file=sys.stderr)
            return 2
    else:
        print("[ERR] need --current or --code-root + --series", file=sys.stderr)
        return 2

    base = parse(baseline)
    cur = parse(current)
    violations: list[str] = []
    for msg, fields in base.items():
        if msg not in cur:
            violations.append("message removed: %s" % msg)
            continue
        for name, (label, typ, tag) in fields.items():
            if name not in cur[msg]:
                violations.append("%s.%s removed" % (msg, name))
                continue
            clabel, ctyp, ctag = cur[msg][name]
            if (label, typ, tag) != (clabel, ctyp, ctag):
                violations.append("%s.%s changed: %s %s=%s -> %s %s=%s" % (
                    msg, name, label, typ, tag, clabel, ctyp, ctag))

    lines = ["# proto diff", "", "> baseline=%s" % baseline, "> current=%s" % current, ""]
    lines += [("- " + v) for v in violations] or ["- 无删除/改名/类型变更"]
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    waiver = Path(args.waiver) if args.waiver else None
    if violations and waiver is not None:
        matched, unmatched, why = waiver_cover(waiver, "proto", violations)
        if not unmatched:
            lines += ["", "- WAIVER: %s（匹配 %d 项）" % (waiver, len(matched))]
            out.write_text("\n".join(lines) + "\n", encoding="utf-8")
            print("[WAIVED] proto diff violations=%d -> %s" % (len(violations), out))
            return 0
        lines += ["", "- WAIVER PARTIAL: %s（匹配 %d / 未匹配 %d）%s" % (
            waiver, len(matched), len(unmatched), ("；" + why) if why else "")]
        lines += [("- 未匹配: " + v) for v in unmatched]
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("[%s] proto diff violations=%d -> %s" % ("FAIL" if violations else "OK", len(violations), out))
    return (1 if violations else 0) if args.gate else 0


if __name__ == "__main__":
    raise SystemExit(main())
