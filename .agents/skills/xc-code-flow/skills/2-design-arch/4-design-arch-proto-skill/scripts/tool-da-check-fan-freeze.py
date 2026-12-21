#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""番型冻结表闸门：枚举唯一、号连续、倍率非空、落点合法。只校验，不改产物。"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

_DA_COMMON_DIR = next((p / "xc" / "tools" / "common" for p in Path(__file__).resolve().parents if (p / "xc" / "tools" / "common").is_dir()), None)
if _DA_COMMON_DIR and str(_DA_COMMON_DIR) not in sys.path:
    sys.path.insert(0, str(_DA_COMMON_DIR))
from tool_da_common import read_text, cells, write_report  # noqa: E402
from bootstrap import workspace_root  # noqa: E402
from server import fan_ident  # noqa: E402


def repo_root() -> Path:
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "xc" / "knowledge").is_dir() or (parent / "opencode.json").is_file():
            return parent
    return here.parents[4]
def norm(value) -> str:
    return "" if value is None else str(value).strip().strip("`").strip()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--module-dir", default=None)
    args = parser.parse_args()
    data_root = workspace_root()
    arch = Path(args.module_dir) if args.module_dir else data_root / "xtemp"
    arch = arch if arch.name == "2-arch" else arch / "2-arch"
    if not arch.is_absolute():
        arch = (data_root / arch).resolve()
    runtime = arch / "runtime"
    fan = arch / "hld_fan.md"
    errors: list[str] = []
    if not fan.is_file():
        errors.append("缺文件：%s" % fan)
        return report(runtime, errors, {})

    try:
        cfg = fan_ident.config()
    except fan_ident.FanIdentConfigError as exc:
        errors.append(str(exc))
        return report(runtime, errors, {})

    lines = read_text(fan).splitlines()
    idx = None
    for i, line in enumerate(lines):
        if line.strip().startswith("|") and cfg["columns"][0] in line and cfg["columns"][2] in line:
            idx = i
            break
    if idx is None:
        errors.append("hld_fan 缺番型冻结表（表头含 %s / %s）"
                      % (cfg["columns"][0], cfg["columns"][2]))
        return report(runtime, errors, {})

    header = cells(lines[idx])
    missing = [name for name in cfg["columns"] if name not in header]
    if missing:
        errors.append("hld_fan 冻结表缺列：%s" % " / ".join(missing))
        return report(runtime, errors, {})
    col = {name: header.index(name) for name in cfg["columns"]}
    rows = []
    i = idx + 2
    while i < len(lines) and lines[i].strip().startswith("|"):
        row = cells(lines[i])
        i += 1
        if len(row) <= max(col.values()):
            continue
        rows.append({k: norm(row[v]) for k, v in col.items()})

    if not rows:
        errors.append("hld_fan 冻结表为空")

    errors.extend(validate_freeze_rows(rows, cfg))
    return report(runtime, errors, {"rows": len(rows)})


def validate_freeze_rows(rows: list[dict], cfg: dict) -> list[str]:
    """冻结表结构校验：前缀、唯一、连续、倍率、落点。前缀与列只认 cfg（家族 yaml）。"""
    errors: list[str] = []
    columns = list(cfg["columns"])
    name_col, ident_col, value_col = columns[0], columns[1], columns[2]
    mult_col = columns[3] if len(columns) > 3 else ""
    landing_col = columns[4] if len(columns) > 4 else ""
    prefixes = tuple(cfg["prefixes"])
    markers = tuple(cfg["landing_markers"])
    names, idents, values = set(), set(), []
    for row in rows:
        name = row.get(name_col, "")
        ident = row.get(ident_col, "")
        raw = row.get(value_col, "")
        if not name or not ident or not raw:
            errors.append("冻结表存在空单元格：%s" % (name or ident or "?"))
            continue
        if not ident.startswith(prefixes) or not re.fullmatch(r"[A-Za-z_]\w*", ident):
            errors.append("%s: 枚举字段必须是番型枚举 ident（前缀 %s / 合法标识符，当前 %s）"
                          % (name, "/".join(prefixes), ident))
        if ident in idents:
            errors.append("%s: 枚举字段重复 %s" % (name, ident))
        idents.add(ident)
        if not re.fullmatch(r"\d+", raw):
            errors.append("%s: 枚举值非数字 %s" % (name, raw))
            continue
        values.append((name, int(raw)))
        if mult_col and not str(row.get(mult_col, "")).startswith("×"):
            errors.append("%s: 倍率列必须以 × 开头（当前 %s）" % (name, row.get(mult_col, "")))
        if landing_col and row.get(landing_col, "") not in markers:
            errors.append("%s: 落点只能是 %s（当前 %s）"
                          % (name, "".join(markers), row.get(landing_col, "")))
        if name in names:
            errors.append("番型名称重复：%s" % name)
        names.add(name)

    if cfg.get("enum_contiguous", True):
        for (na, va), (nb, vb) in zip(values, values[1:]):
            if vb != va + 1:
                errors.append("枚举号不连续：%s=%d 之后是 %s=%d" % (na, va, nb, vb))
    return errors


def report(runtime: Path, errors: list[str], stats: dict) -> int:
    path = write_report(runtime / "fan_freeze_check.md", "番型冻结表校验", errors, stats)
    if errors:
        print("FAIL %d issue(s)" % len(errors))
        for e in errors:
            print("- %s" % e)
        print("report=%s" % path)
        return 1
    print("OK rows=%s" % stats.get("rows"))
    print("report=%s" % path)
    return 0



if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:  # noqa: BLE001
        print("FAIL %s" % exc)
        sys.exit(1)
