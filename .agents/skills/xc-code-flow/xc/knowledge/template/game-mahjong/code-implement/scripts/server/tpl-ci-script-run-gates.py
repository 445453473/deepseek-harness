# @xc.asset id: tpl-ci-script-run-gates
# @layer: tpl
# @stage: ci
# @profile: game-mahjong
# @purpose: tpl-ci-script-run-gates
# @owners: template/game-mahjong

# -*- coding: utf-8 -*-
"""game-mahjong 写码闸门入口（G1–G8/G10 + 可选 smoke；可选 G9 终检）。

由通用调度器调用：
  py -3 .xflow/xc/tools/code-implement/tool-ci-check-gates.py --entry <本文件> …
其它牌类/profile 各自提供自己的 tpl-ci-script-run-gates.py，不必改 tools。

G9 最终功能点覆盖：默认不跑（非每卡）。全量收尾用：
  --final-coverage --module-dir … --code-root …
G10 权限分层：每卡可跑（触及 action/hu/chow/pung/kong 时）。
"""
from __future__ import annotations

import argparse
import importlib.util
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _find_smoke() -> Path | None:
    for parent in [HERE, *HERE.parents]:
        cand = parent / ".xflow" / "xc" / "tools" / "code-implement" / "check_unit_smoke.py"
        if cand.is_file():
            return cand
        cand2 = parent / "tools" / "code-implement" / "check_unit_smoke.py"
        if cand2.is_file():
            return cand2
    return None


def _load(path: Path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader
    spec.loader.exec_module(mod)
    return mod


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="tpl-ci-script-run-gates(game-mahjong)")
    p.add_argument("--task-card", required=True)
    p.add_argument("--touched", required=True)
    p.add_argument("--repo-root", default=".")
    p.add_argument("--allow-common-game", action="store_true")
    p.add_argument("--series", default=None)
    p.add_argument(
        "--series-mode",
        choices=("auto", "new", "existing"),
        default="auto",
    )
    p.add_argument("--compile-cmd", default=None)
    p.add_argument("--skip-g3", action="store_true", help="跳过 compile smoke")
    p.add_argument("--skip-context-shape", action="store_true")
    p.add_argument("--skip-config-parent", action="store_true")
    p.add_argument("--skip-fan-weld", action="store_true", help="跳过 G6 番型焊装")
    p.add_argument("--skip-const-accessors", action="store_true", help="跳过 G7 accessor const 重载")
    p.add_argument("--skip-codegen-hygiene", action="store_true", help="跳过 G8 生成卫生")
    p.add_argument("--skip-power-layer", action="store_true", help="跳过 G10 权限分层")
    p.add_argument(
        "--final-coverage",
        action="store_true",
        help="追加 G9 最终功能点覆盖（需 --module-dir + --code-root；非每卡默认）",
    )
    p.add_argument("--module-dir", default=None, help="G9：xtemp/<module>")
    p.add_argument("--code-root", default=None, help="G9：系列代码根，如 .../game_hzmj")
    p.add_argument("--coverage-map", default=None, help="G9：feature_coverage_map.yaml")
    p.add_argument(
        "--coverage-strict",
        action="store_true",
        help="G9：hard 前缀缺口失败（全量收尾建议打开）",
    )
    p.add_argument(
        "--coverage-report-only",
        action="store_true",
        help="G9：只出报告不失败",
    )
    p.add_argument("--gates-dir", default=None)
    args = p.parse_args(argv)

    g1_p = HERE / "gate-g1-placement.py"
    g2_p = HERE / "gate-g2-forbidden-paths.py"
    g3c_p = HERE / "gate-g3-context-shape.py"
    g4_p = HERE / "gate-g4-id-registry.py"
    g5_p = HERE / "gate-g5-config-parent-fields.py"
    g6_p = HERE / "gate-g6-fan-weld.py"
    g7_p = HERE / "gate-g7-const-accessors.py"
    g8_p = HERE / "gate-g8-codegen-hygiene.py"
    g9_p = HERE / "gate-g9-final-feature-coverage.py"
    g10_p = HERE / "gate-g10-power-layer.py"

    if not g1_p.is_file():
        print("[ERR] missing %s" % g1_p.as_posix(), flush=True)
        return 2

    gates_dir = Path(args.gates_dir) if args.gates_dir else None
    if gates_dir:
        gates_dir.mkdir(parents=True, exist_ok=True)

    codes: list[int] = []
    out1 = str(gates_dir / "G1.json") if gates_dir else None
    out2 = str(gates_dir / "G2.json") if gates_dir else None
    out3c = str(gates_dir / "G3_CONTEXT.json") if gates_dir else None
    out3 = str(gates_dir / "G3S_SMOKE.json") if gates_dir else None
    out4 = str(gates_dir / "G4_ID_REGISTRY.json") if gates_dir else None
    out5 = str(gates_dir / "G5_CONFIG_PARENT.json") if gates_dir else None
    out6 = str(gates_dir / "G6_FAN_WELD.json") if gates_dir else None
    out7 = str(gates_dir / "G7_CONST_ACCESSORS.json") if gates_dir else None
    out8 = str(gates_dir / "G8_CODEGEN_HYGIENE.json") if gates_dir else None
    out9 = str(gates_dir / "G9_FINAL_FEATURE_COVERAGE.json") if gates_dir else None
    out9_md = str(gates_dir / "G9_FINAL_FEATURE_COVERAGE.md") if gates_dir else None
    out10 = str(gates_dir / "G10_POWER_LAYER.json") if gates_dir else None

    g1 = _load(g1_p)
    codes.append(
        g1.main(
            ["--task-card", args.task_card, "--touched", args.touched]
            + (["--out", out1] if out1 else [])
        )
    )

    if g2_p.is_file():
        g2 = _load(g2_p)
        g2_args = ["--touched", args.touched]
        if args.allow_common_game:
            g2_args.append("--allow-common-game")
        if args.series:
            g2_args += ["--series", args.series]
        if args.series_mode:
            g2_args += ["--series-mode", args.series_mode]
        if out2:
            g2_args += ["--out", out2]
        codes.append(g2.main(g2_args))

    if not args.skip_context_shape and g3c_p.is_file():
        g3c = _load(g3c_p)
        g3c_args = [
            "--task-card",
            args.task_card,
            "--touched",
            args.touched,
            "--repo-root",
            args.repo_root,
        ]
        if out3c:
            g3c_args += ["--out", out3c]
        codes.append(g3c.main(g3c_args))

    if g4_p.is_file():
        g4 = _load(g4_p)
        g4_args = [
            "--task-card",
            args.task_card,
            "--touched",
            args.touched,
            "--repo-root",
            args.repo_root,
        ]
        if out4:
            g4_args += ["--out", out4]
        codes.append(g4.main(g4_args))

    if not args.skip_config_parent and g5_p.is_file():
        g5 = _load(g5_p)
        g5_args = [
            "--task-card",
            args.task_card,
            "--touched",
            args.touched,
            "--repo-root",
            args.repo_root,
        ]
        if out5:
            g5_args += ["--out", out5]
        codes.append(g5.main(g5_args))

    if not args.skip_fan_weld and g6_p.is_file():
        g6 = _load(g6_p)
        g6_args = [
            "--task-card",
            args.task_card,
            "--touched",
            args.touched,
            "--repo-root",
            args.repo_root,
        ]
        if out6:
            g6_args += ["--out", out6]
        codes.append(g6.main(g6_args))

    if not args.skip_const_accessors and g7_p.is_file():
        g7 = _load(g7_p)
        g7_args = [
            "--task-card",
            args.task_card,
            "--touched",
            args.touched,
            "--repo-root",
            args.repo_root,
        ]
        if out7:
            g7_args += ["--out", out7]
        codes.append(g7.main(g7_args))

    if not args.skip_codegen_hygiene and g8_p.is_file():
        g8 = _load(g8_p)
        g8_args = [
            "--task-card",
            args.task_card,
            "--touched",
            args.touched,
            "--repo-root",
            args.repo_root,
        ]
        if out8:
            g8_args += ["--out", out8]
        codes.append(g8.main(g8_args))

    if not args.skip_power_layer and g10_p.is_file():
        g10 = _load(g10_p)
        g10_args = [
            "--task-card",
            args.task_card,
            "--touched",
            args.touched,
            "--repo-root",
            args.repo_root,
        ]
        if out10:
            g10_args += ["--out", out10]
        codes.append(g10.main(g10_args))

    smoke = _find_smoke()
    if not args.skip_g3 and smoke is not None:
        g3 = _load(smoke)
        g3_args = [
            "--touched",
            args.touched,
            "--repo-root",
            args.repo_root,
        ]
        if args.compile_cmd:
            g3_args += ["--compile-cmd", args.compile_cmd]
        if out3:
            g3_args += ["--out", out3]
        codes.append(g3.main(g3_args))

    if args.final_coverage:
        if not g9_p.is_file():
            print("[ERR] missing %s" % g9_p.as_posix(), flush=True)
            codes.append(2)
        elif not args.module_dir or not args.code_root:
            print("[ERR] --final-coverage requires --module-dir and --code-root", flush=True)
            codes.append(2)
        else:
            g9 = _load(g9_p)
            g9_args = [
                "--module-dir",
                args.module_dir,
                "--code-root",
                args.code_root,
            ]
            if args.coverage_map:
                g9_args += ["--map", args.coverage_map]
            if args.coverage_report_only:
                g9_args.append("--report-only")
            elif args.coverage_strict:
                g9_args.append("--strict")
            else:
                g9_args.append("--report-only")
            if out9:
                g9_args += ["--out", out9]
            if out9_md:
                g9_args += ["--out-md", out9_md]
            codes.append(g9.main(g9_args))

    if any(c != 0 for c in codes):
        return 2 if any(c == 2 for c in codes) else 1
    print("OK gates")
    return 0


if __name__ == "__main__":
    sys.exit(main())
