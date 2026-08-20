# @xc.asset id: gate-g9-final-feature-coverage
# @layer: gate
# @stage: ci
# @profile: game-mahjong
# @purpose: gate-g9-final-feature-coverage
# @owners: template/game-mahjong

# -*- coding: utf-8 -*-
"""G9 最终功能点覆盖校验（终检，不进每卡 G1–G8）。

对照 module 的 spec_index.md 编号清单，扫描 code_root 中的：
  1) 字面锚点：代码/注释中的 `FAN-021` / `CFG-003` …
  2) 可选 map：`feature_coverage_map.yaml` 的符号/正则证据

用途：server 全量写码收尾、写 phase=implemented 之前。
系列通用：路径/前缀可配；禁写死某一玩法规则正文。

退出码：
  0 = 通过（或 --report-only）
  1 = --strict 下 hard 前缀有缺口
  2 = 参数/输入错误
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Set, Tuple

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

ID_RE = re.compile(r"\b((?:CFG|BASE|FLOW|OP|FAN|HU|SETTLE)-\d{3})\b")
SPEC_ROW_RE = re.compile(
    r"^\|\s*`?((?:CFG|BASE|FLOW|OP|FAN|HU|SETTLE)-\d{3})`?\s*\|",
    re.M,
)

CODE_SUFFIXES = {".h", ".hpp", ".hh", ".c", ".cc", ".cpp", ".cxx", ".proto", ".md"}


def _norm(p: str) -> str:
    n = p.replace("\\", "/").lstrip("\ufeff")
    while n.startswith("./"):
        n = n[2:]
    return n


def _read(fp: Path) -> str:
    if not fp.is_file():
        return ""
    return fp.read_text(encoding="utf-8", errors="replace")


def parse_spec_index(text: str) -> Set[str]:
    ids = set(SPEC_ROW_RE.findall(text))
    if not ids:
        ids = set(ID_RE.findall(text))
    return ids


def iter_code_files(code_root: Path) -> Iterable[Path]:
    if not code_root.is_dir():
        return
    skip_parts = {"__pycache__", ".git", "build", "out", "CMakeFiles"}
    for p in code_root.rglob("*"):
        if not p.is_file():
            continue
        if p.suffix.lower() not in CODE_SUFFIXES:
            continue
        if any(part in skip_parts for part in p.parts):
            continue
        yield p


def scan_literal_ids(code_root: Path) -> Tuple[Set[str], Dict[str, List[str]]]:
    found: Set[str] = set()
    where: Dict[str, List[str]] = defaultdict(list)
    for fp in iter_code_files(code_root):
        text = _read(fp)
        hits = set(ID_RE.findall(text))
        if not hits:
            continue
        rel = _norm(str(fp))
        for hid in hits:
            found.add(hid)
            if len(where[hid]) < 5:
                where[hid].append(rel)
    return found, where


def load_map(path: Optional[Path]) -> Dict:
    if path is None or not path.is_file():
        return {}
    if yaml is None:
        print("[WARN] PyYAML missing; ignore feature_coverage_map.yaml", flush=True)
        return {}
    data = yaml.safe_load(_read(path)) or {}
    if not isinstance(data, dict):
        return {}
    return data


def map_covered(code_blob: str, evidence: Dict) -> Set[str]:
    """evidence: {ID: {any:[pat...]} or {all:[pat...]}}"""
    covered: Set[str] = set()
    if not evidence:
        return covered
    for fid, rule in evidence.items():
        if not isinstance(rule, dict):
            continue
        any_pats = rule.get("any") or []
        all_pats = rule.get("all") or []
        ok_any = True
        if any_pats:
            ok_any = any(re.search(p, code_blob) for p in any_pats)
        ok_all = True
        if all_pats:
            ok_all = all(re.search(p, code_blob) for p in all_pats)
        if (not any_pats and not all_pats) or (ok_any and ok_all):
            if any_pats or all_pats:
                covered.add(str(fid))
    return covered


def load_code_blob(code_root: Path) -> str:
    parts: List[str] = []
    for fp in iter_code_files(code_root):
        parts.append(_read(fp))
    return "\n".join(parts)


def classify(
    required: Set[str],
    covered: Set[str],
    deferred: Set[str],
    hard_prefixes: Set[str],
    soft_prefixes: Set[str],
) -> Dict[str, List[str]]:
    missing = sorted(required - covered - deferred)
    hard_miss: List[str] = []
    soft_miss: List[str] = []
    other_miss: List[str] = []
    for mid in missing:
        pref = mid.split("-", 1)[0]
        if pref in hard_prefixes:
            hard_miss.append(mid)
        elif pref in soft_prefixes:
            soft_miss.append(mid)
        else:
            other_miss.append(mid)
    return {
        "missing_hard": hard_miss,
        "missing_soft": soft_miss,
        "missing_other": other_miss,
        "covered": sorted(covered & required),
        "deferred": sorted(deferred & required),
        "unknown_in_code": sorted(covered - required),
    }


def resolve_map_path(module_dir: Path, explicit: Optional[str]) -> Optional[Path]:
    if explicit:
        p = Path(explicit)
        return p if p.is_file() else None
    for cand in (
        module_dir / "feature_coverage_map.yaml",
        module_dir / "runtime" / "feature_coverage_map.yaml",
    ):
        if cand.is_file():
            return cand
    return None


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(prog="gate-g9-final-feature-coverage")
    p.add_argument("--module-dir", required=True, help="xtemp/<module>，含 spec_index.md")
    p.add_argument("--code-root", required=True, help="系列代码根，如 .../src/game_hzmj")
    p.add_argument("--spec-index", default=None, help="默认 <module-dir>/spec_index.md")
    p.add_argument("--map", default=None, help="feature_coverage_map.yaml 路径")
    p.add_argument(
        "--hard-prefixes",
        default="FAN,CFG,OP,HU,SETTLE",
        help="缺口则 --strict 失败的前缀，逗号分隔",
    )
    p.add_argument(
        "--soft-prefixes",
        default="BASE,FLOW",
        help="缺口仅警告的前缀，逗号分隔",
    )
    p.add_argument(
        "--strict",
        action="store_true",
        help="hard 前缀有缺口则 exit 1（全量收尾应用）",
    )
    p.add_argument(
        "--report-only",
        action="store_true",
        help="只出报告，始终 exit 0（与 --strict 互斥时以 report-only 为准）",
    )
    p.add_argument("--out", default=None, help="写 JSON 报告")
    p.add_argument("--out-md", default=None, help="写 Markdown 摘要")
    args = p.parse_args(argv)

    module_dir = Path(args.module_dir)
    code_root = Path(args.code_root)
    spec_fp = Path(args.spec_index) if args.spec_index else module_dir / "spec_index.md"

    if not module_dir.is_dir():
        print("[ERR] module-dir missing: %s" % module_dir, flush=True)
        return 2
    if not code_root.is_dir():
        print("[ERR] code-root missing: %s" % code_root, flush=True)
        return 2
    if not spec_fp.is_file():
        print("[ERR] spec_index missing: %s" % spec_fp, flush=True)
        return 2

    required = parse_spec_index(_read(spec_fp))
    if not required:
        print("[ERR] no SPEC ids parsed from %s" % spec_fp, flush=True)
        return 2

    literal, where = scan_literal_ids(code_root)
    map_path = resolve_map_path(module_dir, args.map)
    map_data = load_map(map_path)
    evidence = map_data.get("evidence") or {}
    deferred_raw = map_data.get("deferred") or {}
    deferred = set(str(k) for k in deferred_raw.keys()) if isinstance(deferred_raw, dict) else set()

    blob = load_code_blob(code_root) if evidence else ""
    by_map = map_covered(blob, evidence) if evidence else set()
    covered = set(literal) | by_map

    hard = {x.strip() for x in args.hard_prefixes.split(",") if x.strip()}
    soft = {x.strip() for x in args.soft_prefixes.split(",") if x.strip()}
    buckets = classify(required, covered, deferred, hard, soft)

    by_pref_req: Dict[str, int] = defaultdict(int)
    by_pref_cov: Dict[str, int] = defaultdict(int)
    for i in required:
        by_pref_req[i.split("-")[0]] += 1
    for i in buckets["covered"]:
        by_pref_cov[i.split("-")[0]] += 1

    report = {
        "gate_id": "G9_FINAL_FEATURE_COVERAGE",
        "module_dir": _norm(str(module_dir)),
        "code_root": _norm(str(code_root)),
        "spec_index": _norm(str(spec_fp)),
        "map": _norm(str(map_path)) if map_path else None,
        "required_count": len(required),
        "covered_count": len(buckets["covered"]),
        "deferred_count": len(buckets["deferred"]),
        "literal_count": len(literal & required),
        "map_count": len(by_map & required),
        "prefix_required": dict(by_pref_req),
        "prefix_covered": dict(by_pref_cov),
        "missing_hard": buckets["missing_hard"],
        "missing_soft": buckets["missing_soft"],
        "missing_other": buckets["missing_other"],
        "deferred": buckets["deferred"],
        "sample_evidence": {k: where.get(k, [])[:3] for k in buckets["covered"][:20]},
        "strict": bool(args.strict) and not args.report_only,
    }

    if args.out:
        outp = Path(args.out)
        outp.parent.mkdir(parents=True, exist_ok=True)
        outp.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    if args.out_md:
        md_lines = [
            "# G9 最终功能点覆盖",
            "",
            "- spec: `%s`（%d）" % (_norm(str(spec_fp)), len(required)),
            "- code: `%s`" % _norm(str(code_root)),
            "- map: `%s`" % (_norm(str(map_path)) if map_path else "(none)"),
            "- covered: **%d / %d**（literal=%d map=%d deferred=%d）"
            % (
                len(buckets["covered"]),
                len(required),
                len(literal & required),
                len(by_map & required),
                len(buckets["deferred"]),
            ),
            "",
            "## 前缀",
            "",
            "| 前缀 | 需求 | 已覆盖 |",
            "| --- | ---: | ---: |",
        ]
        for pref in sorted(by_pref_req.keys()):
            md_lines.append(
                "| %s | %d | %d |" % (pref, by_pref_req[pref], by_pref_cov.get(pref, 0))
            )
        md_lines += ["", "## missing_hard（%d）" % len(buckets["missing_hard"]), ""]
        if buckets["missing_hard"]:
            md_lines.append(", ".join("`%s`" % x for x in buckets["missing_hard"][:80]))
            if len(buckets["missing_hard"]) > 80:
                md_lines.append("… +%d" % (len(buckets["missing_hard"]) - 80))
        else:
            md_lines.append("(none)")
        md_lines += ["", "## missing_soft（%d）" % len(buckets["missing_soft"]), ""]
        if buckets["missing_soft"]:
            md_lines.append(", ".join("`%s`" % x for x in buckets["missing_soft"][:80]))
        else:
            md_lines.append("(none)")
        mdp = Path(args.out_md)
        mdp.parent.mkdir(parents=True, exist_ok=True)
        mdp.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    print(
        "G9 coverage %d/%d hard_miss=%d soft_miss=%d map=%s"
        % (
            len(buckets["covered"]),
            len(required),
            len(buckets["missing_hard"]),
            len(buckets["missing_soft"]),
            _norm(str(map_path)) if map_path else "-",
        ),
        flush=True,
    )
    if buckets["missing_hard"]:
        sample = ", ".join(buckets["missing_hard"][:12])
        more = "" if len(buckets["missing_hard"]) <= 12 else " …"
        print("  missing_hard: %s%s" % (sample, more), flush=True)

    if args.report_only:
        print("OK G9 (report-only)", flush=True)
        return 0
    if args.strict and buckets["missing_hard"]:
        print(
            "FAIL G9_FINAL_FEATURE_COVERAGE (%d hard missing)" % len(buckets["missing_hard"]),
            flush=True,
        )
        return 1
    print("OK G9_FINAL_FEATURE_COVERAGE", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
