#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""@purpose land-source 基线闸门：参考能力缺失 + 冻结快照回归。

判定：
  - 对账标准只认本系列目录 game_<series>，以及该系列自己的冻结快照。
  - game_simple 和其他系列目录不参与类名或协议对账。
  - 本系列参考有、本系列缺 → fail。步骤类按职责对齐（CommonGame / Box / Game 前缀不算另一项）。
  - 冻结快照有、本轮符号消失 → BASELINE_REGRESSION，fail。
  - 无参考 / 无快照 → 对应段 SKIP，不伪装成通过。

冻结（只在验收通过后）：
  --freeze 写 run/stable/<series>/<module>/baseline_capabilities.json；
  新符号集比旧集小则拒绝覆盖，--force 仅限人工确认。

waiver：只认 land-source/runtime/waivers.yaml（scope + expires）；旧 waiver 文件名不再生效。
过期 waiver 不算数，报告单列永久 waiver。

用法：
  py -3 tool-ci-check-baseline-parity.py --module-dir <m> --code-root <c> --series <s>
  py -3 tool-ci-check-baseline-parity.py --module-dir <m> --code-root <c> --series <s> --freeze
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import yaml

_COMMON = next(
    (x / "scripts" / "common" for x in Path(__file__).resolve().parents
     if (x / "scripts" / "common").is_dir()),
    None,
)
if _COMMON and str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))

import reference_scan as scan  # noqa: E402
import waivers as waiver_lib  # noqa: E402
from profile_yaml import reference_root  # noqa: E402

SHORT = {
    "init_steps": "init",
    "context_methods": "context",
    "protocol_messages": "proto",
    "protocol_fields": "proto",
    "classes": "class",
    "data_config_props": "data",
}


def reference_dir(code_root: Path, series: str, explicit_base: str) -> tuple[Path | None, bool]:
    if explicit_base:
        cand = code_root / "src" / explicit_base
        return (cand if cand.is_dir() else None), True
    return reference_root(code_root)


def baseline_path(args, module: Path, series: str) -> Path:
    if args.baseline:
        return Path(args.baseline)
    return module.parent / "stable" / series / module.name / "baseline_capabilities.json"


def load_waivers(module: Path):
    return waiver_lib.load(module / "land-source" / "runtime" / "waivers.yaml")


def legacy_waivers(module: Path) -> list[Path]:
    runtime = module / "land-source" / "runtime"
    names = ("baseline_parity_waiver.yaml", "contract_waiver.yaml", "compile_waiver.yaml")
    return [runtime / name for name in names if (runtime / name).is_file()]


def short_id(row: str) -> str:
    cat, rest = row.split(":", 1)
    return "%s:%s" % (SHORT.get(cat, cat), rest)


def freeze(args, target: Path, series: str, path: Path) -> int:
    if not target.is_dir():
        print(f"[ERR] target series not found: {target}", file=sys.stderr)
        return 2
    entries, waiver_problems = load_waivers(Path(args.module_dir))
    active, invalid, permanent = waiver_lib.select(entries, "capability")
    if permanent:
        print("[WARN] freeze 前有 %d 条永久 waiver，需人工确认：%s" % (len(permanent), ", ".join(sorted(permanent))),
              file=sys.stderr)
    if invalid or waiver_problems:
        print("[WARN] freeze 前有失效 waiver，禁止把失效豁免当依据：%s" % "; ".join([*waiver_problems, *invalid]),
              file=sys.stderr)
    data = scan.scan_contract(target)
    data["series"] = series
    if path.is_file() and not args.force:
        try:
            old = json.loads(scan.read_text(path))
        except (OSError, ValueError):
            old = {}
        lost = scan.flatten_lost(scan.diff_contract(old, data))
        if lost:
            print(f"[FAIL] BASELINE_REGRESSION refuse to overwrite {path}", file=sys.stderr)
            for row in lost:
                print(f"  - {row}", file=sys.stderr)
            print("  use --force only after human waiver", file=sys.stderr)
            return 1
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"[OK] freeze baseline -> {path}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--module-dir", required=True)
    ap.add_argument("--code-root", required=True)
    ap.add_argument("--series", required=True)
    ap.add_argument("--base-series", default="")
    ap.add_argument("--baseline", default="")
    ap.add_argument("--freeze", action="store_true")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    module = Path(args.module_dir)
    code_root = Path(args.code_root)
    target = code_root / "src" / f"game_{args.series}"
    snapshot = baseline_path(args, module, args.series)

    if args.freeze:
        return freeze(args, target, args.series, snapshot)

    base, base_declared = reference_dir(code_root, args.series, args.base_series)
    entries, waiver_problems = load_waivers(module)
    waived, invalid, permanent = waiver_lib.select(entries, "capability")

    errors: list[str] = []
    skipped: list[str] = []
    reference_label = ""

    for legacy in legacy_waivers(module):
        errors.append(f"旧 waiver 文件不再生效，请合并到 land-source/runtime/waivers.yaml：{legacy.name}")

    if not target.is_dir():
        skipped.append(f"target series not found: {target}")
    elif base is None and base_declared:
        errors.append("reference_root 声明了但目录不存在")
    elif base is None:
        skipped.append("reference dir not found (not declared)")
    else:
        if base.name != "game_%s" % args.series:
            reference_label = "拒绝（%s 不是本系列 game_%s 的对账标准）" % (base.name, args.series)
            skipped.append(
                "对账标准只认本系列 game_%s。%s 不参与类名或协议对账"
                % (args.series, base.name)
            )
            base = None
        else:
            base_common = scan.resolve_common_dir(base)
            target_common = scan.resolve_common_dir(target)

            base_steps = {scan.step_key(x): x for x in scan.scan_init_steps(base_common)}
            target_steps = {scan.step_key(x) for x in scan.scan_init_steps(target_common)}
            for key, cls in sorted(base_steps.items()):
                ident = f"init:{cls}"
                if key in target_steps or ident in waived:
                    continue
                errors.append(f"{ident}: 参考 init 创建、本系列 init 缺失")

            base_methods = set(scan.scan_context_methods(base_common)) & set(scan.scan_context_calls(base_common))
            target_methods = set(scan.scan_context_methods(target_common))
            for name in sorted(base_methods):
                ident = f"context:{name}"
                if name in target_methods or ident in waived:
                    continue
                errors.append(f"{ident}: 参考 Context 提供且被参考代码调用，本系列缺失")

            base_msgs, _ = scan.scan_proto(scan.resolve_proto_dir(base_common))
            used_msgs = set(scan.referenced_messages(base_common))
            target_msgs, _ = scan.scan_proto(scan.resolve_proto_dir(target_common))
            for name in sorted(set(base_msgs) & used_msgs):
                ident = f"proto:{name}"
                if name in target_msgs or ident in waived:
                    continue
                errors.append(f"{ident}: 参考协议消息被参考代码引用，本系列 proto 缺失")

    regression_state = "SKIP (no snapshot)"
    if snapshot.is_file() and not target.is_dir():
        errors.append("baseline snapshot 存在但目标系列缺失，无法判定回归")
        regression_state = "FAIL (no target)"
    elif snapshot.is_file() and target.is_dir():
        try:
            old = json.loads(scan.read_text(snapshot))
        except (OSError, ValueError):
            errors.append("baseline snapshot 不可解析")
            regression_state = "FAIL (invalid snapshot)"
        else:
            if old.get("schema") != scan.SCHEMA:
                errors.append("baseline snapshot schema 不匹配：%s" % old.get("schema"))
                regression_state = "FAIL (schema mismatch)"
            elif old.get("series") and old.get("series") != args.series:
                errors.append("baseline snapshot series 不匹配：%s" % old.get("series"))
                regression_state = "FAIL (series mismatch)"
            else:
                lost = scan.diff_contract(old, scan.scan_contract(target))
                rows = scan.flatten_lost(lost)
                regression_state = "PASS" if not rows else "FAIL"
                for row in rows:
                    if row in waived or short_id(row) in waived:
                        continue
                    errors.append(f"baseline:{row}")

    ref_evaluated = target.is_dir() and base is not None
    reg_evaluated = regression_state in ("PASS", "FAIL")
    if errors:
        verdict = "失败"
    elif ref_evaluated or reg_evaluated:
        verdict = "通过"
    else:
        verdict = "SKIP（无判定源）"

    report_dir = module / "land-source" / "runtime"
    report_dir.mkdir(parents=True, exist_ok=True)
    report = report_dir / "baseline_parity_check.md"
    lines = [
        "# 基线能力对账",
        "",
        f"- reference: `{base}`" if base else (
            "- reference: %s" % reference_label if reference_label else "- reference: SKIP (no reference dir)"),
        f"- target: `{target}`",
        f"- baseline: `{snapshot}`",
        f"- waivers: active={len(waived)} permanent={len(permanent)} invalid={len(invalid)}",
        f"- baseline_regression: {regression_state}",
        "",
        "## 结果",
        "",
        f"结果：{verdict}",
        "",
    ]
    lines += [f"- {e}" for e in errors] if errors else ["- 无"]
    lines += [f"- SKIP {s}" for s in skipped]
    if invalid or waiver_problems:
        lines += ["", "## waiver 问题", ""]
        lines += [f"- {x}" for x in [*waiver_problems, *invalid]]
    if waived:
        lines += ["", "## waiver 明细", "", "| id | reason | scope | expires | review_at | status |",
                  "| --- | --- | --- | --- | --- | --- |"]
        for ident, entry in sorted(waived.items()):
            scope = entry.get("scope")
            if isinstance(scope, list):
                scope = "/".join(str(x) for x in scope)
            lines.append("| %s | %s | %s | %s | %s | %s |" % (
                ident, str(entry.get("reason") or "").replace("|", "\\|"),
                scope or "all", entry.get("expires") or "永久",
                entry.get("review_at") or "—",
                "permanent" if ident in permanent else "active"))
    if permanent:
        lines += ["", f"- freeze_readiness: 有 {len(permanent)} 条永久 waiver，冻结前需人工确认"]
    if invalid or waiver_problems:
        lines += [f"- freeze_readiness: 有失效 waiver，禁止冻结"]
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")

    if errors:
        print(f"FAIL baseline_parity={len(errors)} report={report}")
        for e in errors:
            print(f"- {e}")
        return 1
    print(f"OK baseline_parity report={report} regression={regression_state}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
