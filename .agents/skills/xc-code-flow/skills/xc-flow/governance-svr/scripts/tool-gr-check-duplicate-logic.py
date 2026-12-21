#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# @xc.asset id: tool-gr-check-duplicate-logic
# @layer: tool
# @stage: governance
# @profile: -
# @purpose: 同一逻辑多处实现检测：函数体指纹分组，报 copy-paste 与仅改名两种重复
# @owners: template

"""重复逻辑探针（single source of truth）。

背景：同一判定（如「这条消息是否为系列已有」「分层归属」）在多个工具里各写一遍，
改一处漏一处，闸门逐条红、生成一轮改一堆脚本。本探针把这类重复显性化。

判定两档：
  DUP_LOGIC_EXACT     P0：函数体（含常量）归一后完全相同 → 必须收敛到一处
  DUP_LOGIC_SHAPE     P1：仅标识符/常量不同、结构相同 → 需人工确认是否同职责

用法：
  py -3 tool-gr-check-duplicate-logic.py [--root .opencode/skills] \
      [--baseline references/yaml/duplicate_logic_baseline.yaml] \
      [--min-stmts 6] [--report duplicate_logic.md] [--gate]

口径：
  - 只扫 *.py，跳过 __pycache__ / test_*.py / *_Example.py
  - 只看函数（含方法），丢掉 docstring；语句数 < min-stmts 不判
  - baseline 里 allow 的配对视为已登记，不再报
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import io
import os
import re
import sys
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

SKIP_DIRS = {"__pycache__", ".pytest_cache", ".git"}
SKIP_NAME = re.compile(r"^(test_.*\.py|.*_Example\.py)$")


def read_text(p: Path) -> str:
    return p.read_text(encoding="utf-8", errors="replace")


def iter_files(root: Path):
    for base, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for f in sorted(files):
            if not f.endswith(".py") or SKIP_NAME.match(f):
                continue
            yield Path(base) / f


def _strip_doc(body: list) -> list:
    if body and isinstance(body[0], ast.Expr) and isinstance(getattr(body[0], "value", None), ast.Constant) \
            and isinstance(body[0].value.value, str):
        return body[1:]
    return body


class _Shape(ast.NodeTransformer):
    """标识符与常量值归一，只留结构。"""

    def visit_Name(self, node):  # noqa: N802
        return ast.copy_location(ast.Name(id="_v", ctx=node.ctx), node)

    def visit_arg(self, node):  # noqa: N802
        return ast.copy_location(ast.arg(arg="_v", annotation=None), node)

    def visit_Attribute(self, node):  # noqa: N802
        self.generic_visit(node)
        return ast.copy_location(ast.Name(id="_v", ctx=ast.Load()), node)

    def visit_Constant(self, node):  # noqa: N802
        return ast.copy_location(ast.Constant(value=type(node.value).__name__), node)


def _dump(body: list, shape: bool) -> str:
    module = ast.Module(body=body, type_ignores=[])
    if shape:
        module = _Shape().visit(module)
    try:
        text = ast.unparse(module)
    except Exception:  # noqa: BLE001
        return ""
    return re.sub(r"\s+", " ", text).strip()


def fingerprint_funcs(path: Path, rel: str, min_stmts: int) -> list[dict]:
    try:
        tree = ast.parse(read_text(path))
    except SyntaxError:
        return []
    out = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        body = _strip_doc(node.body)
        stmts = sum(1 for x in ast.walk(ast.Module(body=body, type_ignores=[])) if isinstance(x, ast.stmt))
        if stmts < min_stmts:
            continue
        exact = _dump(body, shape=False)
        shape = _dump(body, shape=True)
        if not exact and not shape:
            continue
        out.append({
            "file": rel,
            "func": node.name,
            "line": node.lineno,
            "stmts": stmts,
            "exact": hashlib.sha256(exact.encode("utf-8")).hexdigest(),
            "shape": hashlib.sha256(shape.encode("utf-8")).hexdigest(),
            "preview": (exact or shape)[:90],
        })
    return out


def load_baseline(path: Path | None) -> tuple[set[tuple[str, str]], set[str]]:
    if not path or not path.is_file() or yaml is None:
        return set(), set()
    try:
        doc = yaml.safe_load(read_text(path)) or {}
    except yaml.YAMLError:
        return set(), set()
    allow = set()
    for pair in (doc.get("allow") or []):
        if isinstance(pair, (list, tuple)) and len(pair) == 2:
            a, b = sorted(str(x).strip() for x in pair)
            allow.add((a, b))
    funcs = {str(x).strip() for x in (doc.get("allow_funcs") or []) if str(x).strip()}
    return allow, funcs


def _key(item: dict) -> str:
    return "%s::%s" % (item["file"], item["func"])


def group(funcs: list[dict], field: str) -> list[list[dict]]:
    buckets: dict[str, list[dict]] = {}
    for item in funcs:
        buckets.setdefault(item[field], []).append(item)
    return [v for v in buckets.values() if len(v) > 1]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="skills")
    ap.add_argument("--baseline", default="skills/xc-flow/governance-svr/references/yaml/duplicate_logic_baseline.yaml")
    ap.add_argument("--min-stmts", type=int, default=6)
    ap.add_argument("--report", default="xtemp/governance/duplicate_logic.md")
    ap.add_argument("--gate", action="store_true", help="有 P0 重复时 exit 1")
    args = ap.parse_args(argv)

    root = Path(args.root)
    if not root.is_dir():
        print("FAIL 缺目录：%s" % root)
        return 2
    allow_pairs, allow_funcs = load_baseline(Path(args.baseline) if args.baseline else None)

    funcs: list[dict] = []
    for path in iter_files(root):
        rel = path.as_posix().replace(root.as_posix().rstrip("/") + "/", "")
        for item in fingerprint_funcs(path, rel, args.min_stmts):
            if _key(item) in allow_funcs:
                continue
            funcs.append(item)

    exact_groups = group(funcs, "exact")
    shape_groups = group(funcs, "shape")

    p0, p1 = [], []
    exact_keys = set()
    for g in exact_groups:
        keys = [_key(x) for x in g]
        exact_keys.update(keys)
        if len({x["file"] for x in g}) < 2:
            continue
        pairs = [(a, b) for i, a in enumerate(keys) for b in keys[i + 1:] if a != b]
        if pairs and all(tuple(sorted(p)) in allow_pairs for p in pairs):
            continue
        p0.append(g)
    for g in shape_groups:
        keys = [_key(x) for x in g]
        if len({x["file"] for x in g}) < 2:
            continue
        if set(keys) & exact_keys:
            continue
        pairs = [(a, b) for i, a in enumerate(keys) for b in keys[i + 1:] if a != b]
        if pairs and all(tuple(sorted(p)) in allow_pairs for p in pairs):
            continue
        p1.append(g)

    lines = [
        "# 重复逻辑检测",
        "",
        "| 指标 | 数量 |",
        "| --- | --- |",
        "| 扫描函数（语句≥%d） | %d |" % (args.min_stmts, len(funcs)),
        "| 完全相同组（P0） | %d |" % len(p0),
        "| 仅改名同构组（P1） | %d |" % len(p1),
        "",
        "## P0 完全相同（必须收敛到一处）",
        "",
    ]
    if not p0:
        lines.append("- 无")
    for g in p0:
        lines.append("- 组：%s" % g[0]["preview"])
        for x in g:
            lines.append("  - `%s:%d %s`（%d 句）" % (x["file"], x["line"], x["func"], x["stmts"]))
    lines += ["", "## P1 仅改名同构（确认是否同职责）", ""]
    if not p1:
        lines.append("- 无")
    for g in p1:
        lines.append("- 组：%s" % g[0]["preview"])
        for x in g:
            lines.append("  - `%s:%d %s`（%d 句）" % (x["file"], x["line"], x["func"], x["stmts"]))
    lines += ["", "> 收敛口径：同职责只留一处实现，其余改为引用/调用；确属不同职责写进 baseline `allow`。", ""]

    report = Path(args.report)
    if not report.is_absolute():
        common = next(p / "xc" / "tools" / "common" for p in Path(__file__).resolve().parents if (p / "xc" / "tools" / "common").is_dir())
        import sys
        if str(common) not in sys.path:
            sys.path.insert(0, str(common))
        from bootstrap import workspace_root
        report = workspace_root() / report
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text("\n".join(lines), encoding="utf-8")
    print("duplicate-logic: P0=%d P1=%d funcs=%d report=%s" % (len(p0), len(p1), len(funcs), report))
    if args.gate and p0:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
