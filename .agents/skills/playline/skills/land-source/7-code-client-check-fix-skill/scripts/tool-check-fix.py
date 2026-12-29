# -*- coding: utf-8 -*-

# @xc.asset id: tool-check-fix
# @layer: tool
# @stage: ci
# @profile: -
# @purpose: land-source 客户端 TS 代码检测与自动修复
# @owners: tools
# @xc.role: generic-engine

"""land-source 客户端 TS 代码检测与自动修复。

检测项：
  RU_01 — flatMap ES2015 不兼容（auto-fix）
  RU_02 — as unknown as Record<string, fgui.GComponent> 不安全泛型 cast
  NULL_01 — GameData 中可空容器被逐字段写入（必须整对象重建）

Usage:
  py -3 tool-check-fix.py --scan-dir assets/<client_res_id>/script --auto-fix
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

if sys.platform == "win32" and hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def check_flatmap(fpath: Path, lines: list[str]) -> list[dict]:
    findings: list[dict] = []
    for i, line in enumerate(lines, 1):
        m = re.search(r'\.flatMap\s*\(\s*\((\w+)\)\s*=>\s*(\w+)\.(\w+)', line)
        if m:
            var_name, obj_name, prop_name = m.group(1), m.group(2), m.group(3)
            findings.append({
                "id": "RU_01",
                "desc": "flatMap ES2015 不兼容",
                "file": str(fpath),
                "line": i,
                "original": line.strip(),
                "var": var_name,
                "obj": obj_name,
                "prop": prop_name,
                "fixable": True,
            })
    return findings


def check_unsafe_fgui_cast(fpath: Path, lines: list[str]) -> list[dict]:
    findings: list[dict] = []
    for i, line in enumerate(lines, 1):
        if "as unknown as Record<string, fgui.GComponent>" in line:
            findings.append({
                "id": "RU_02",
                "desc": "不安全的泛型 FGUI cast (as unknown as Record<string, fgui.GComponent>)",
                "file": str(fpath),
                "line": i,
                "original": line.strip(),
                "fixable": False,
                "suggestion": "应替换为对应的 FGUI_xxx_Declare 类型",
            })
    return findings


ALL_CHECKS = [check_flatmap, check_unsafe_fgui_cast]

# GameData 中声明为 `| null` 或在 init() 中被置 null 的容器；按包隔离，scan_dir 启动时收集
NULLABLE_FIELDS: dict[str, set[str]] = {}
SCAN_ROOT: Path | None = None
_NULLABLE_DECL = re.compile(r"public\s+(\w+)\s*:\s*[^;\n]*\|\s*null")
_NULL_ASSIGN = re.compile(r"this\.(\w+)\s*=\s*null\b")
_NULL_FIELD_WRITE = re.compile(r"\bgameData\.(\w+)\.\w+\s*=")
_PKG_SUBDIRS = {"data", "protocol", "control", "controller", "layer", "config", "server", "view", "util", "tool"}


def _pkg_key(root: Path, fpath: Path) -> str:
    """同一资源包内 data/ 与 protocol/ 的前缀保持一致；用于隔离不同包的字段名冲突。"""
    try:
        parts = fpath.resolve().relative_to(root.resolve()).parts
    except Exception:
        return "."
    for i, part in enumerate(parts):
        if part in _PKG_SUBDIRS:
            return "/".join(parts[:i]) or "."
    return "." if len(parts) <= 2 else "/".join(parts[:-2])


def collect_nullable_fields(scan_dir: Path) -> dict[str, set[str]]:
    """从 data/*.ts 收集可空容器字段名：`public x: T | null` 或 `this.x = null`，按包分组。"""
    fields: dict[str, set[str]] = {}
    for fpath in scan_dir.rglob("*.ts"):
        if fpath.parent.name != "data":
            continue
        try:
            text = fpath.read_text(encoding="utf-8")
        except Exception:
            continue
        found: set[str] = set()
        for m in _NULLABLE_DECL.finditer(text):
            found.add(m.group(1))
        for m in _NULL_ASSIGN.finditer(text):
            found.add(m.group(1))
        if found:
            fields.setdefault(_pkg_key(scan_dir, fpath), set()).update(found)
    return fields


def check_nullable_container_write(fpath: Path, lines: list[str]) -> list[dict]:
    """Cmd 中对可空容器写字段（gameData.x.y = ...）会在首条消息到达时 null 崩溃。"""
    findings: list[dict] = []
    if not NULLABLE_FIELDS or not fpath.name.endswith("Cmd.ts"):
        return findings
    scope = set(NULLABLE_FIELDS.get(".", set()))
    if SCAN_ROOT is not None:
        scope |= NULLABLE_FIELDS.get(_pkg_key(SCAN_ROOT, fpath), set())
    for i, line in enumerate(lines, 1):
        m = _NULL_FIELD_WRITE.search(line)
        if not m:
            continue
        field = m.group(1)
        if field not in scope:
            continue
        findings.append({
            "id": "NULL_01",
            "desc": f"可空容器 gameData.{field} 被逐字段写入，首条消息会 null 崩溃；必须整对象重建",
            "file": str(fpath),
            "line": i,
            "original": line.strip(),
            "fixable": False,
            "suggestion": f"gameData.{field} = {{ ... }}",
        })
    return findings


ALL_CHECKS.append(check_nullable_container_write)


def fix_flatmap(fpath: Path, findings: list[dict]) -> int:
    if not findings:
        return 0
    content = fpath.read_text(encoding="utf-8")
    fixed = 0
    for f in findings:
        var, obj, prop = f["var"], f["obj"], f["prop"]
        pattern = rf'\.flatMap\s*\(\s*\({var}\)\s*=>\s*{obj}\.{prop}'
        replacement = f'.reduce<typeof {obj}.{prop}>((acc, {var}) => acc.concat({obj}.{prop}), [])'
        new_content, n = re.subn(pattern, replacement, content)
        if n > 0:
            content = new_content
            fixed += n
    if fixed:
        fpath.write_text(content, encoding="utf-8")
    return fixed


def fix_unsafe_fgui_cast(_fpath: Path, _findings: list[dict]) -> int:
    return 0


FIXERS = {"RU_01": fix_flatmap, "RU_02": fix_unsafe_fgui_cast}


def scan_dir(scan_dir: Path, allow: set[Path] | None = None) -> dict[str, list[dict]]:
    global NULLABLE_FIELDS, SCAN_ROOT
    SCAN_ROOT = scan_dir
    NULLABLE_FIELDS = collect_nullable_fields(scan_dir)
    results: dict[str, list[dict]] = {}
    for fpath in scan_dir.rglob("*.ts"):
        allowed = allow is None or fpath.resolve() in allow
        try:
            lines = fpath.read_text(encoding="utf-8").splitlines()
        except Exception:
            continue
        for check_fn in ALL_CHECKS:
            # 可空容器写数据是崩溃级问题，no-change 文件也必须扫描
            if not allowed and check_fn is not check_nullable_container_write:
                continue
            for f in check_fn(fpath, lines):
                results.setdefault(f["id"], []).append(f)
    return results


def _allow_from_plan(scan_path: Path, plan_path: Path) -> set[Path]:
    """读 client_action_plan.json，取 edit/create 的文件，按 script 相对路径匹配。"""
    try:
        plan = json.loads(plan_path.read_text(encoding="utf-8"))
    except Exception:
        return set()
    allow: set[Path] = set()
    for item in plan.get("entries") or []:
        if item.get("action") not in ("edit", "create", "regenerate"):
            continue
        rel = str(item.get("file") or "").replace("\\", "/")
        if "/script/" in rel:
            rel = rel.split("/script/", 1)[1]
        candidate = scan_path / rel
        if candidate.is_file():
            allow.add(candidate.resolve())
    return allow


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--scan-dir", required=True)
    p.add_argument("--auto-fix", action="store_true")
    p.add_argument("--out", default=None)
    p.add_argument("--gate", action="store_true", help="存在未修复问题时返回非 0")
    p.add_argument("--from-plan", default="", help="client_action_plan.json；只检查 edit/create 文件")
    p.add_argument("--allow-files", default="", help="逗号分隔的允许文件（相对 scan-dir 或绝对路径）")
    args = p.parse_args(argv)

    scan_path = Path(args.scan_dir).resolve()
    if not scan_path.is_dir():
        print(f"[ERROR] 扫描目录不存在: {scan_path}", flush=True)
        return 1

    allow: set[Path] | None = None
    if args.from_plan:
        plan_path = Path(args.from_plan)
        if plan_path.is_file():
            allow = _allow_from_plan(scan_path, plan_path)
        else:
            print(f"[WARN] --from-plan 不存在，退回全目录扫描: {plan_path}", flush=True)
    if args.allow_files:
        allow = set(allow or set())
        for item in args.allow_files.split(","):
            item = item.strip()
            if not item:
                continue
            candidate = Path(item)
            if not candidate.is_absolute():
                candidate = scan_path / candidate
            if candidate.is_file():
                allow.add(candidate.resolve())

    results = scan_dir(scan_path, allow)
    total_findings = sum(len(v) for v in results.values())
    total_fixed = 0

    if args.auto_fix:
        for rule_id, findings in results.items():
            fixer = FIXERS.get(rule_id)
            if not fixer:
                continue
            by_file: dict[str, list[dict]] = {}
            for f in findings:
                if f.get("fixable"):
                    by_file.setdefault(f["file"], []).append(f)
            for fpath_str, file_findings in by_file.items():
                n = fixer(Path(fpath_str), file_findings)
                if n > 0:
                    total_fixed += n
                    for f in file_findings:
                        f["fixed"] = True

    report = {
        "status": "PASS" if total_findings == 0 or total_fixed == total_findings else "FAIL",
        "total_findings": total_findings,
        "total_fixed": total_fixed,
        "fixable_count": sum(1 for v in results.values() for f in v if f.get("fixable")),
        "results": results,
    }

    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    for rule_id in sorted(results):
        findings = results[rule_id]
        fixed = sum(1 for f in findings if f.get("fixed"))
        print(f"[{rule_id}] 发现 {len(findings)} 处, 已修复 {fixed} 处")
        for f in findings:
            tag = "FIXED" if f.get("fixed") else "TODO"
            print(f"  {tag} {f['file']}:{f['line']}  {f.get('desc', '')}")
    print(f"\n总计: {total_findings} 处问题, {total_fixed} 处已修复", flush=True)
    if args.gate and report["status"] != "PASS":
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())