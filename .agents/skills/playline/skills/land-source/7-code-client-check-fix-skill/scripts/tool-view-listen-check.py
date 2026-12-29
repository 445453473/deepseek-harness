# -*- coding: utf-8 -*-

# @xc.asset id: tool-view-listen-check
# @layer: tool
# @stage: ci
# @profile: -
# @purpose: land-source 客户端 view 监听实现校验
# @owners: tools
# @xc.role: generic-engine

"""land-source 客户端 view 监听实现校验。

校验 @gf.listen 监听方法是否真正实现（非空实现 / 非 void 空操作 / 非甩锅占位注释）。

检测项：
  VL_01 — 空方法体（去注释去空白后为空）
  VL_02 — void 空操作（方法体只剩 `void xxx;` 这类无意义语句）
  VL_03 — 甩锅注释（方法体含「由 ... 负责」，功能疑似未在本监听内实现）

Usage:
  py -3 tool-view-listen-check.py --scan-dir assets/<client_res_id>/script --out report.json
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

if sys.platform == "win32" and hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# 甩锅占位注释：「由 XXX 负责」把功能推给别处，暗示本监听未完整实现
SHIRK_RE = re.compile(r"由[^\n]*?负责")
# void 空操作语句：void gd.config; / void foo.bar;
VOID_STMT_RE = re.compile(r"(?:void[\w.\[\]]*;?)+")

# 方法名提取：装饰器下一行 `on<Event>(...)`
METHOD_NAME_RE = re.compile(r"^\s*(?:public\s+|private\s+|protected\s+)?(\w+)\s*\(")


def strip_comments(text: str) -> str:
    """去除 // 与 /* */ 注释。"""
    text = re.sub(r"//[^\n]*", "", text)
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)
    return text


def _line_endswith_brace(line: str) -> bool:
    """去注释后行尾是否以 { 结束（视为方法体开始行）。"""
    return strip_comments(line).rstrip().endswith("{")


def find_listen_bodies(text: str) -> list[dict]:
    """定位所有 @gf.listen 方法，返回 [{deco_line, name, body}]。"""
    lines = text.splitlines()
    line_starts = [0]
    for ln in lines:
        line_starts.append(line_starts[-1] + len(ln) + 1)

    results: list[dict] = []
    idx = 0
    n = len(lines)
    while idx < n:
        if "@gf.listen(" not in lines[idx]:
            idx += 1
            continue
        deco_line = idx + 1

        # 方法名（装饰器下一行）
        name = ""
        for k in range(idx + 1, min(idx + 3, n)):
            m = METHOD_NAME_RE.match(lines[k])
            if m:
                name = m.group(1)
                break

        # 找方法体开始行（去注释后行尾是 {）
        j = idx + 1
        brace_line = None
        while j < n and j <= idx + 30:
            if _line_endswith_brace(lines[j]):
                brace_line = j
                break
            j += 1
        if brace_line is None:
            idx += 1
            continue

        # 方法体开始 { 的绝对位置（行尾的 {）
        line_text = lines[brace_line]
        brace_col = line_text.rstrip().rfind("{")
        if brace_col < 0:
            idx += 1
            continue
        abs_brace = line_starts[brace_line] + brace_col

        # 括号匹配到方法体结束 }
        depth = 0
        pos = abs_brace
        while pos < len(text):
            ch = text[pos]
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    break
            pos += 1
        body = text[abs_brace + 1:pos]

        results.append({"deco_line": deco_line, "name": name, "body": body})
        idx = brace_line + 1

    return results


def check_body(body: str, deco_line: int, name: str, fpath: str) -> list[dict]:
    """分析单个方法体，返回 findings。"""
    findings: list[dict] = []
    compact = re.sub(r"\s+", "", strip_comments(body))

    # VL_01 空方法体
    if compact == "":
        findings.append({
            "id": "VL_01",
            "desc": f"监听方法 {name or '?'} 方法体为空（去注释后无任何语句）",
            "file": fpath,
            "line": deco_line,
            "method": name,
            "fixable": False,
        })
        return findings

    # VL_02 void 空操作
    if VOID_STMT_RE.fullmatch(compact):
        findings.append({
            "id": "VL_02",
            "desc": f"监听方法 {name or '?'} 方法体只剩 void 空操作，无实际 UI 逻辑",
            "file": fpath,
            "line": deco_line,
            "method": name,
            "fixable": False,
        })
        return findings

    # VL_03 甩锅注释（方法体把功能推给别处实现，需确认别处是否真的实现）
    if SHIRK_RE.search(body):
        findings.append({
            "id": "VL_03",
            "desc": f"监听方法 {name or '?'} 含「由 ... 负责」甩锅注释，功能疑似未在本监听内实现",
            "file": fpath,
            "line": deco_line,
            "method": name,
            "fixable": False,
        })

    return findings


def scan_dir(scan_dir: Path) -> dict[str, list[dict]]:
    results: dict[str, list[dict]] = {}
    for fpath in scan_dir.rglob("*.ts"):
        try:
            text = fpath.read_text(encoding="utf-8")
        except Exception:
            continue
        for item in find_listen_bodies(text):
            for f in check_body(item["body"], item["deco_line"], item["name"], str(fpath)):
                results.setdefault(f["id"], []).append(f)
    return results


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--scan-dir", required=True)
    p.add_argument("--out", default=None)
    p.add_argument("--gate", action="store_true", help="存在未实现监听时返回非 0")
    args = p.parse_args(argv)

    scan_path = Path(args.scan_dir).resolve()
    if not scan_path.is_dir():
        print(f"[ERROR] 扫描目录不存在: {scan_path}", flush=True)
        return 1

    results = scan_dir(scan_path)
    total = sum(len(v) for v in results.values())

    report = {
        "status": "PASS" if total == 0 else "FAIL",
        "total_findings": total,
        "results": results,
    }
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    for rule_id in sorted(results):
        findings = results[rule_id]
        print(f"[{rule_id}] 发现 {len(findings)} 处")
        for f in findings:
            print(f"  [TODO] {f['file']}:{f['line']}  {f.get('desc', '')}")

    if total == 0:
        print("\nview 监听实现校验通过（无空实现/占位监听）", flush=True)
    else:
        print(f"\nview 监听实现校验未通过: {total} 处待修复", flush=True)
    if args.gate and total > 0:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
