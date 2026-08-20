# @xc.asset id: tool-da-validate-config-xlsx
# @layer: tool
# @stage: da
# @profile: -
# @purpose: tool-da-validate-config-xlsx
# @owners: tools
# @xc.role: generic-engine

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""校验 GM 活动配置 excel 是否符合 .xflow/xc/knowledge/frameworks/gm/config/config-style.md 规范。

用法:
    py -3 validate_config_xlsx.py <path/to/ActivityKey.xlsx> [--main <主表Sheet名>]

不传 --main 时默认第 1 张 sheet 为主表，其余为子表。
校验项（对齐 config-style.md）:
  1. 每张 sheet 至少 4 行表头（第1行字段名/第2行类型/第3行分类/第4行描述）+ 数据从第 5 行起。
  2. A 列第 3 行必须为 key；每张 sheet 有且仅有一列 key。
  3. 第 3 行分类只能取 key/server/client/all/null。
  4. sheet 类型列仅主表可用；子表不得出现 sheet 类型列。
  5. 主表每个 sheet 类型列：单元格留空须有同名默认子表（Sheet 名 = 列字段名）；
     单元格非空须存在同名子表（Sheet 名 = 单元格值）。
  6. json 类型单元格须为合法 JSON。
  7. 批注仅允许出现在第 1 行；数据行（第 5 行起）不得含批注。

退出码: 0 = 通过, 1 = 存在违规, 2 = 用法/加载错误。
"""
import argparse
import json
import sys

try:
    from openpyxl import load_workbook
except ImportError:
    print("需要 openpyxl: pip install openpyxl", file=sys.stderr)
    raise SystemExit(2)

VALID_CATEGORIES = {"key", "server", "client", "all", "null"}
HEADER_ROWS = 4


def validate(path, main_name=None):
    try:
        wb = load_workbook(path)
    except Exception as exc:  # noqa: BLE001
        print(f"无法加载 {path}: {exc}", file=sys.stderr)
        raise SystemExit(2)

    sheet_names = set(wb.sheetnames)
    main_name = main_name or wb.sheetnames[0]
    print("=== file:", path)
    print("=== sheets:", wb.sheetnames)
    print("=== main :", main_name)
    errors = []

    for name in wb.sheetnames:
        ws = wb[name]
        is_main = name == main_name
        ncols = ws.max_column
        nrows = ws.max_row
        print(f"\n--- sheet '{name}': {nrows} rows x {ncols} cols (main={is_main}) ---")

        if nrows < HEADER_ROWS:
            errors.append(f"[{name}] 行数 {nrows} < 4，表头不完整")
            continue

        fields = [ws.cell(1, c).value for c in range(1, ncols + 1)]
        types = [ws.cell(2, c).value for c in range(1, ncols + 1)]
        cats = [ws.cell(3, c).value for c in range(1, ncols + 1)]
        descs = [ws.cell(4, c).value for c in range(1, ncols + 1)]
        print("  row1 field:", fields)
        print("  row2 type :", types)
        print("  row3 categ:", cats)
        print("  row4 desc :", descs)

        if cats and cats[0] != "key":
            errors.append(f"[{name}] A列第3行分类应为 key，实为 {cats[0]!r}")
        key_count = sum(1 for c in cats if c == "key")
        if key_count != 1:
            errors.append(f"[{name}] key 列数量应为 1，实为 {key_count}")
        for i, c in enumerate(cats):
            if c not in VALID_CATEGORIES:
                errors.append(f"[{name}] 第{i+1}列分类非法: {c!r}（字段 {fields[i]!r}）")

        for i, t in enumerate(types):
            if t == "sheet" and not is_main:
                errors.append(f"[{name}] 子表不得出现 sheet 类型列（第{i+1}列 {fields[i]!r}）")

        for i, t in enumerate(types):
            col = i + 1
            for r in range(5, nrows + 1):
                val = ws.cell(r, col).value
                if t == "sheet" and is_main:
                    if val in (None, ""):
                        if fields[i] not in sheet_names:
                            errors.append(
                                f"[{name}] sheet 列 {fields[i]!r} 单元格 r{r} 留空但缺同名默认子表 '{fields[i]}'")
                    else:
                        if str(val) not in sheet_names:
                            errors.append(
                                f"[{name}] sheet 列 {fields[i]!r} r{r} 引用子表 '{val}' 不存在")
                if t == "json" and val not in (None, ""):
                    try:
                        json.loads(val)
                    except (ValueError, TypeError):
                        errors.append(f"[{name}] json 单元格 r{r}c{col}（{fields[i]!r}）非合法 JSON: {val!r}")

        for row in ws.iter_rows(min_row=5):
            for cell in row:
                if cell.comment is not None:
                    errors.append(f"[{name}] 数据行 {cell.coordinate} 含批注，违规")

        print("  data rows:")
        for r in range(5, nrows + 1):
            print(f"    r{r}:", [ws.cell(r, c).value for c in range(1, ncols + 1)])
        cmts = {ws.cell(1, c).value: ws.cell(1, c).comment.text
                for c in range(1, ncols + 1) if ws.cell(1, c).comment}
        if cmts:
            print("  row1 comments:")
            for k, v in cmts.items():
                print(f"    {k}: {v}")

    print("\n=== VALIDATION RESULT ===")
    if errors:
        for e in errors:
            print("  FAIL:", e)
        raise SystemExit(1)
    print("  ALL CHECKS PASSED")


def main():
    ap = argparse.ArgumentParser(description="校验 GM 活动配置 excel 是否符合 config-style.md")
    ap.add_argument("xlsx", help="待校验的 .xlsx 路径")
    ap.add_argument("--main", default=None, help="主表 Sheet 名（默认第 1 张 sheet）")
    args = ap.parse_args()
    validate(args.xlsx, args.main)


if __name__ == "__main__":
    main()
