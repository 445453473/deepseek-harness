#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# @xc.asset id: tool-ci-check-step-code
# @layer: tool
# @stage: 4-code
# @purpose: 步骤代码落盘后的机械检查：include 必须存在、同一类不得多文件定义
"""Check generated step code for missing includes and duplicate class definitions.

Usage:
  py -3 tool-ci-check-step-code.py --code-root <root> --series <series> --game <game>
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

_COMMON = next(
    (p / "xc" / "tools" / "common" for p in Path(__file__).resolve().parents
     if (p / "xc" / "tools" / "common").is_dir()),
    None,
)
if _COMMON and str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
from profile_yaml import layout_path  # noqa: E402

INCLUDE_RE = re.compile(r'#include\s+"([^"]+)"')
CLASS_RE = re.compile(r"(?m)^\s*class\s+([A-Za-z_]\w*)")
DECL_RE = re.compile(r"\b([A-Za-z_]\w*)\s*\(([^;{}]*)\)\s*(?:const)?\s*(?:[;{])")
MACRO_GETTER_RE = re.compile(r"AutoProperty(?:BySeat)?\s*\(\s*[^,]+,\s*\w+,\s*(\w+)\s*\)")
CALL_RE = re.compile(r"->\s*([A-Za-z_]\w*)\s*\(")
RECEIVERS = {"GetSvrData", "GetSvrCfg", "GetContext", "GetAlgorithm"}


def _split_args(text: str) -> list[str]:
    parts: list[str] = []
    depth = 0
    cur: list[str] = []
    for ch in text:
        if ch in "(<[{":
            depth += 1
        elif ch in ")>]}":
            depth = max(0, depth - 1)
        if ch == "," and depth == 0:
            parts.append("".join(cur).strip())
            cur = []
            continue
        cur.append(ch)
    tail = "".join(cur).strip()
    if tail:
        parts.append(tail)
    return parts


def _argc(text: str) -> int:
    if not text.strip() or text.strip() == "void":
        return 0
    return len(_split_args(text))


def _matching_paren(text: str, start: int) -> int:
    depth = 0
    for i in range(start, len(text)):
        if text[i] == "(":
            depth += 1
        elif text[i] == ")":
            depth -= 1
            if depth == 0:
                return i
    return -1


def declaration_index(code_root: Path, series: str, game: str) -> tuple[dict[str, set[int]], set[str]]:
    dirs = []
    for key in ("frame_dir", "common_dir", "game_dir"):
        p = layout_path(code_root, key, series=series, game=game)
        if p is not None:
            dirs.append(p)
    decls: dict[str, set[int]] = {}
    macros: set[str] = set()
    for directory in dirs:
        if not directory.is_dir():
            continue
        for path in directory.rglob("*.h"):
            text = path.read_text(encoding="utf-8", errors="replace")
            macros.update(MACRO_GETTER_RE.findall(text))
            for name, args in DECL_RE.findall(text):
                decls.setdefault(name, set()).add(_argc(args))
    return decls, macros


def api_issues(files: list[Path], decls: dict[str, set[int]], macros: set[str]) -> list[str]:
    out: list[str] = []
    for path in files:
        text = path.read_text(encoding="utf-8", errors="replace")
        for match in CALL_RE.finditer(text):
            name = match.group(1)
            if name in RECEIVERS:
                continue
            open_at = text.find("(", match.start())
            close_at = _matching_paren(text, open_at)
            if close_at < 0:
                continue
            argc = _argc(text[open_at + 1:close_at])
            line = text.count("\n", 0, match.start()) + 1
            if name not in decls:
                if name.startswith("Get") and name not in macros:
                    out.append("%s:%d: 未找到声明 %s" % (path.name, line, name))
                continue
            if argc not in decls[name]:
                out.append("%s:%d: %s 参数个数 %d 不在声明 %s" %
                           (path.name, line, name, argc, sorted(decls[name])))
    return out


def include_exists(path: Path, inc: str, src: Path) -> bool:
    if "/" in inc or "\\" in inc:
        return (src / inc).is_file()
    return (path.parent / inc).is_file() or (path.parent.parent / inc).is_file()


def step_dirs(code_root: Path, series: str, game: str) -> list[Path]:
    common = layout_path(code_root, "common_dir", series=series)
    game_dir = layout_path(code_root, "game_dir", series=series, game=game)
    out = []
    if common is not None:
        out.append(common / "com_game")
    if game_dir is not None:
        out.append(game_dir / "com_game")
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--code-root", required=True)
    ap.add_argument("--series", required=True)
    ap.add_argument("--game", required=True)
    ap.add_argument("--report", default="")
    ap.add_argument("--skip-api", action="store_true", help="只查 include/重复类")
    ap.add_argument("--api-check", action="store_true",
                    help="额外做启发式 API 校验（可能因重载/宏误报，默认关闭）")
    args = ap.parse_args(argv)
    code_root = Path(args.code_root).resolve()
    src = code_root / "src"
    issues: list[str] = []
    owners: dict[str, list[str]] = {}

    for directory in step_dirs(code_root, args.series, args.game):
        if not directory.is_dir():
            continue
        for path in sorted(list(directory.glob("*.h")) + list(directory.glob("*.cpp"))):
            text = path.read_text(encoding="utf-8", errors="replace")
            for inc in INCLUDE_RE.findall(text):
                if not inc.startswith("game_"):
                    continue
                if inc.endswith(".pb.h") or "/protocol/" in inc:
                    continue
                if not include_exists(path, inc, src):
                    issues.append("%s: include 不存在 %s" % (path.name, inc))
            if path.suffix == ".h":
                for cls in CLASS_RE.findall(text):
                    owners.setdefault(cls, []).append(path.as_posix())

    for cls, files in sorted(owners.items()):
        if len(files) > 1:
            issues.append("类 %s 多文件定义：%s" % (cls, ", ".join(sorted(set(files)))))

    if args.api_check and not args.skip_api:
        scan_files = []
        for directory in step_dirs(code_root, args.series, args.game):
            if directory.is_dir():
                scan_files += sorted(list(directory.glob("*.h")) + list(directory.glob("*.cpp")))
        decls, macros = declaration_index(code_root, args.series, args.game)
        issues.extend(api_issues(scan_files, decls, macros))

    if issues:
        print("FAIL step-code issues=%d" % len(issues))
        for item in issues:
            print("- " + item)
        if args.report:
            report = Path(args.report)
            report.parent.mkdir(parents=True, exist_ok=True)
            report.write_text("# 步骤代码检查\n\n结果：失败\n\n" + "\n".join("- " + x for x in issues) + "\n", encoding="utf-8")
        return 1
    print("OK step-code")
    if args.report:
        report = Path(args.report)
        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_text("# 步骤代码检查\n\n结果：通过\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
