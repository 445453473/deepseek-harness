#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""@purpose 3-design 能力对照（advisory）：只报告，不失败。

对账只认本系列目录 game_<series>。game_simple 和其他系列不是对账标准，整段 SKIP。
--reference-root 仅调试覆盖，也必须落到 game_<series>。缺本系列参考时整段 SKIP。
基线回归不在本脚本，归 4-code 的 baseline-parity 闸门。

用法：
  py -3 tool-reference-parity.py --dd-init 3-design/server/dd_init.md \
    --series <s> --code-root <c> --out 3-design/runtime/reference_parity.md
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

_COMMON = next(
    (x / "xc" / "tools" / "common" for x in Path(__file__).resolve().parents
     if (x / "xc" / "tools" / "common").is_dir()),
    None,
)
if _COMMON and str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))

import reference_scan as scan  # noqa: E402
from profile_yaml import reference_root  # noqa: E402
from path_guard import module_dir_from_path, resolve_module_artifact  # noqa: E402


def series_dir(root: Path, series: str) -> Path | None:
    return scan.series_root(root, series)


def expected_series(cls: str, ref_classes: dict[str, dict]) -> str | None:
    if cls.endswith("Step"):
        for cand in ("CommonGame" + cls[:-4], "CommonGame" + cls):
            if cand in ref_classes:
                return cand
    return None


def design_rows(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    header: list[str] = []
    rows: list[dict[str, str]] = []
    for line in scan.read_text(path).splitlines():
        s = line.strip()
        if not s.startswith("|"):
            if header and rows:
                break
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if not header:
            if "StepKey" in cells:
                header = cells
            continue
        if all(set(c) <= set("-: ") for c in cells):
            continue
        rows.append({h: (cells[i] if i < len(cells) else "").strip().strip("`") for i, h in enumerate(header)})
    return rows


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reference-root", default="")
    ap.add_argument("--code-root", default="")
    ap.add_argument("--dd-init", default="")
    ap.add_argument("--series", required=True)
    ap.add_argument("--out", required=True, help="绝对路径 / .xflow 开头=仓库根相对；其余相对 module-dir")
    ap.add_argument("--module-dir", default="", help="产物根；相对 --out 以它为基准，禁止二次拼接")
    args = ap.parse_args(argv)

    module_dir = Path(args.module_dir).resolve() if args.module_dir else (
        module_dir_from_path(args.dd_init) if args.dd_init else None
    )
    if module_dir is None:
        print("[ERR] 需要 --module-dir（或由 --dd-init 推导）；禁止把产物写到 CWD", file=sys.stderr)
        return 2
    if args.dd_init and not Path(args.dd_init).is_absolute():
        args.dd_init = str(module_dir / args.dd_init)
    raw_out = Path(args.out)
    try:
        if raw_out.is_absolute():
            out = raw_out.resolve()
        elif str(args.out).replace("\\", "/").startswith("xtemp/"):
            from bootstrap import workspace_root
            out = (workspace_root() / args.out).resolve()
        else:
            out = resolve_module_artifact(module_dir, args.out)
    except ValueError as exc:
        print("[ERR] %s" % exc, file=sys.stderr)
        return 2

    code_root = Path(args.code_root) if args.code_root else None
    cur = series_dir(code_root, args.series) if code_root else None
    configured_ref, _ = reference_root(code_root)
    ref_root = Path(args.reference_root) if args.reference_root else configured_ref
    ref = series_dir(ref_root, args.series) if ref_root else None

    if ref is None and cur is None:
        print(f"[ERR] series dir not found (ref={ref} cur={cur})", file=sys.stderr)
        return 2

    ref_common = scan.resolve_common_dir(ref) if ref is not None else None
    cur_common = scan.resolve_common_dir(cur) if cur is not None else None
    ref_cls = scan.scan_classes(ref_common) if ref_common is not None else {}
    cur_cls = scan.scan_classes(cur_common) if cur_common is not None else {}

    reuse: list[tuple] = []
    if args.dd_init:
        for row in design_rows(Path(args.dd_init)):
            step = row.get("StepKey", "")
            series = row.get("系列类", "")
            if not step or series in ("", "-", "—", "无"):
                continue
            exp = expected_series(step, ref_cls)
            if exp and series != exp:
                info = ref_cls[exp]
                if exp.endswith("Step") and info["base"] == step:
                    continue
                reuse.append(("%s -> %s" % (step, series), exp, info["file"], info["base"],
                              ", ".join(info.get("methods") or [])))
    elif cur is not None:
        for cls in scan.scan_init_steps(cur_common):
            exp = expected_series(cls, ref_cls)
            if exp and exp not in cur_cls:
                info = ref_cls[exp]
                reuse.append((cls, exp, info["file"], info["base"], ", ".join(info.get("methods") or [])))

    def relevant_missing(cls: str, info: dict) -> bool:
        base = info.get("base") or ""
        if cls == "CommonGame" + base:
            return False
        return base == "Step" or base.endswith("Step")

    missing_classes = sorted(
        k for k, v in ref_cls.items()
        if cur is not None and k.startswith("CommonGame") and k not in cur_cls and relevant_missing(k, v)
    ) if cur is not None else []

    ref_msgs: set[str] = set()
    cur_msgs: set[str] = set()
    ref_props: set[str] = set()
    cur_props: set[str] = set()
    if ref_common is not None:
        ref_msgs = set(scan.scan_proto(scan.resolve_proto_dir(ref_common))[0])
        ref_props = set(scan.scan_auto_props(ref_common))
    if cur_common is not None:
        cur_msgs = set(scan.scan_proto(scan.resolve_proto_dir(cur_common))[0])
        cur_props = set(scan.scan_auto_props(cur_common))

    lines = [
        "# Reference parity",
        "",
        "> 现场读参考实现，不维护能力表；只报告，不阻断。",
        "",
        "## 可能该用系列类",
        "",
    ]
    if ref is None:
        lines += ["- skip (no same-series reference; game_simple and other series are not the standard)"]
    elif reuse:
        lines += ["| 当前使用 | 参考系列类 | 参考文件 | 基类 | 声明方法 |",
                  "| --- | --- | --- | --- | --- |"]
        lines += ["| `%s` | `%s` | `%s` | `%s` | %s |" % r for r in reuse]
    else:
        lines.append("- 无")

    lines += ["", "## 参考 CommonGame* 类当前缺失", ""]
    if ref is None:
        lines += ["- skip (no same-series reference; game_simple and other series are not the standard)"]
    else:
        lines += [("- `%s`" % x) for x in missing_classes[:60]] or ["- 无"]
        if len(missing_classes) > 60:
            lines.append("- ... 共 %d 个" % len(missing_classes))

    if ref is not None and cur is not None:
        missing_msgs = sorted(ref_msgs - cur_msgs)
        extra_msgs = sorted(cur_msgs - ref_msgs)
        missing_props = sorted(ref_props - cur_props)
        extra_props = sorted(cur_props - ref_props)
        lines += ["", "## proto message", ""]
        lines += ["- 参考有、当前缺：%s" % (", ".join(missing_msgs) or "无")]
        lines += ["- 当前有、参考无：%s" % (", ".join(extra_msgs) or "无")]
        lines += ["", "## Data 字段", ""]
        lines += ["- 参考有、当前缺：%s" % (", ".join(missing_props) or "无")]
        lines += ["- 当前有、参考无：%s" % (", ".join(extra_props) or "无")]
    else:
        reason = "no same-series reference; game_simple and other series are not the standard" if ref is None else "no --code-root"
        lines += ["", "## proto message", "", f"- skip ({reason})"]
        lines += ["## Data 字段", "", f"- skip ({reason})"]

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[OK] reference parity -> {out} reuse={len(reuse)} missing_classes={len(missing_classes)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
