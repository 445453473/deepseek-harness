# @xc.asset id: gate-g7-const-accessors
# @layer: gate
# @stage: ci
# @profile: game-mahjong
# @purpose: gate-g7-const-accessors
# @owners: template/game-mahjong

# -*- coding: utf-8 -*-
"""G7 accessors：DEFINE_*_ACCESSORS 必须对齐框架宏 —— 仅非 const，禁止 const 双份重载。

背景：框架 GetGameInterface() 非 const；已有系列宏只有非 const GetSvrData/GetSvrCfg/…
const 双份会诱使 const_cast / 与短卡分叉。Step 辅助勿标 const。
见 api-signatures-short §1.1。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import List, Optional, Set

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

REQUIRED_NONCONST = (
    "GetSvrData()",
    "GetSvrCfg()",
    "GetContext()",
    "GetAlgorithm()",
)

FORBIDDEN_CONST = (
    "GetSvrData() const",
    "GetSvrCfg() const",
    "GetContext() const",
    "GetAlgorithm() const",
)

MACRO_NAMES = (
    "DEFINE_COMMON_GAME_ACCESSORS",
    "DEFINE_GAME_ACCESSORS",
)


def _norm(p: str) -> str:
    n = p.replace("\\", "/").lstrip("\ufeff")
    while n.startswith("./"):
        n = n[2:]
    return n


def _read(path: Path) -> str:
    if not path.is_file():
        return ""
    return path.read_text(encoding="utf-8", errors="replace")


def _resolve(repo: Path, rel: str) -> Path:
    fp = Path(rel)
    return fp if fp.is_absolute() else (repo / rel)


def _touched_list(path: Path) -> List[str]:
    return [
        _norm(ln.strip())
        for ln in path.read_text(encoding="utf-8").splitlines()
        if ln.strip()
    ]


def _extract_macro_body(text: str, macro: str) -> Optional[str]:
    m = re.search(r"#\s*define\s+%s\s*\(\s*\)" % re.escape(macro), text)
    if not m:
        return None
    rest = text[m.end() :]
    lines = rest.splitlines()
    if not lines:
        return ""
    body_lines: List[str] = [lines[0]]
    if not lines[0].rstrip().endswith("\\"):
        return lines[0]
    for ln in lines[1:]:
        body_lines.append(ln)
        if not ln.rstrip().endswith("\\"):
            break
    return "\n".join(body_lines)


def _normalize_sig(body: str) -> str:
    return re.sub(r"\s+", " ", body)


STEP_CAST_IN_ACCESSOR = re.compile(
    r"const_cast\s*<\s*Step\s*\*\s*>|static_cast\s*<\s*const\s*Step\s*\*\s*>",
    re.I,
)


def check_macro_body(body: str, macro: str, rel: str, errs: List[str]) -> None:
    norm = _normalize_sig(body)
    # 先拦 const 双份（焊死对齐框架宏）
    bad_const = [sig for sig in FORBIDDEN_CONST if sig in norm]
    if bad_const:
        errs.append(
            "G7_ACCESSOR_HAS_CONST: %s macro %s() has const overload(s): %s "
            "— forbid; match non-const-only accessors; Step helpers must "
            "not be const (api-signatures-short §1.1)"
            % (rel, macro, ", ".join(bad_const))
        )
    # 必备非 const（注意：归一化后 GetSvrData() const 也含 GetSvrData() 子串，
    # 所以用更严的检测：出现 virtual … GetSvrData() { 且无 const 版即可）
    for name in ("GetSvrData", "GetSvrCfg", "GetContext", "GetAlgorithm"):
        if not re.search(r"\b%s\s*\(\s*\)\s*\{" % name, body):
            # 允许写成 GetSvrData() { 跨行
            if not re.search(r"\b%s\s*\(\s*\)" % name, body):
                errs.append(
                    "G7_ACCESSOR_MISSING: %s macro %s() missing %s() "
                    "(non-const-only pattern; api-signatures-short §1.1)"
                    % (rel, macro, name)
                )
    if STEP_CAST_IN_ACCESSOR.search(body):
        errs.append(
            "G7_ACCESSOR_STEP_CAST: %s macro %s() casts this to Step*; "
            "delete const accessor path entirely (api-signatures-short §1.1)"
            % (rel, macro)
        )


def check_com_base_includes(text: str, rel: str, errs: List[str]) -> None:
    low = text.lower().replace("\\", "/")
    if "define_common_game_accessors" in low or "common_game_com_base" in rel.lower():
        need = [
            ("server_data.h", "G7_COM_BASE_NO_DATA_INCLUDE"),
            ("server_config.h", "G7_COM_BASE_NO_CFG_INCLUDE"),
            ("context.h", "G7_COM_BASE_NO_CONTEXT_INCLUDE"),
            ("algorithm.h", "G7_COM_BASE_NO_ALGO_INCLUDE"),
        ]
        for needle, code in need:
            if needle not in low:
                errs.append(
                    "%s: %s missing #include for *%s (macro return types must be "
                    "complete; else 'does not name a type' / BaseData* fallback; "
                    "see api-signatures-short 1.1 / com_base)"
                    % (code, rel, needle)
                )
    if "define_game_accessors" in low and "game_com_base" in rel.lower():
        for needle, code in (
            ("server_data.h", "G7_GAME_COM_BASE_NO_DATA_INCLUDE"),
            ("server_config.h", "G7_GAME_COM_BASE_NO_CFG_INCLUDE"),
            ("game_context.h", "G7_GAME_COM_BASE_NO_CONTEXT_INCLUDE"),
            ("game_algorithm.h", "G7_GAME_COM_BASE_NO_ALGO_INCLUDE"),
        ):
            if needle not in low:
                errs.append("%s: %s missing #include for %s" % (code, rel, needle))


def check_com_base_file(path: Path, rel: str, errs: List[str]) -> None:
    text = _read(path)
    if not text:
        return
    found_any = False
    for macro in MACRO_NAMES:
        body = _extract_macro_body(text, macro)
        if body is None:
            continue
        found_any = True
        check_macro_body(body, macro, rel, errs)
    if found_any:
        check_com_base_includes(text, rel, errs)
    if not found_any and "ACCESSORS" in text:
        errs.append(
            "G7_ACCESSOR_MACRO_UNPARSED: %s mentions ACCESSORS but no "
            "DEFINE_*_ACCESSORS() body parsed" % rel
        )


def _series_root_from_path(fp: Path) -> Optional[Path]:
    cur = fp if fp.is_dir() else fp.parent
    while cur != cur.parent:
        if cur.name.startswith("game_"):
            if (cur / "common_game").is_dir() or any(cur.glob("*_server")):
                return cur
        cur = cur.parent
    return None


def _find_sibling_com_bases(touched: List[str], repo: Path) -> List[Path]:
    roots: Set[Path] = set()
    for rel in touched:
        root = _series_root_from_path(_resolve(repo, rel))
        if root is not None:
            roots.add(root)
    found: List[Path] = []
    for root in roots:
        for p in root.rglob("*com_base.h"):
            if "com_game" in _norm(str(p)):
                found.append(p)
    return found


def check(touched: List[str], repo: Path) -> List[str]:
    errs: List[str] = []
    if not touched:
        return []

    sensitive = [
        p
        for p in touched
        if re.search(r"com_base\.h$", p, re.I) or re.search(r"/com_game/", p, re.I)
    ]
    if not sensitive:
        return []

    checked: Set[str] = set()

    for rel in touched:
        if not re.search(r"com_base\.h$", rel, re.I):
            continue
        fp = _resolve(repo, rel)
        nrel = _norm(rel)
        if nrel in checked:
            continue
        checked.add(nrel)
        check_com_base_file(fp, nrel, errs)

    for fp in _find_sibling_com_bases(touched, repo):
        try:
            nrel = _norm(str(fp.relative_to(repo.resolve())))
        except ValueError:
            try:
                nrel = _norm(str(fp.relative_to(repo)))
            except ValueError:
                nrel = _norm(str(fp))
        if nrel in checked:
            continue
        checked.add(nrel)
        check_com_base_file(fp, nrel, errs)

    seen: Set[str] = set()
    uniq: List[str] = []
    for e in errs:
        if e not in seen:
            seen.add(e)
            uniq.append(e)
    return uniq


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(prog="gate-g7-const-accessors")
    p.add_argument("--task-card", required=True)
    p.add_argument("--touched", required=True)
    p.add_argument("--repo-root", default=".")
    p.add_argument("--out", default=None)
    args = p.parse_args(argv)

    task_id = None
    if yaml is not None and Path(args.task_card).is_file():
        try:
            data = yaml.safe_load(Path(args.task_card).read_text(encoding="utf-8")) or {}
            task = data["tasks"][0] if "tasks" in data else data
            task_id = task.get("task_id") or task.get("id")
        except Exception:
            pass

    touched = _touched_list(Path(args.touched))
    repo = Path(args.repo_root)
    errors = check(touched, repo)
    result = {
        "gate_id": "G7",
        "status": "FAIL" if errors else "PASS",
        "task_id": task_id,
        "errors": [{"code": "G7", "message": e} for e in errors],
        "next_action": "rewrite_task" if errors else "continue",
    }
    if args.out:
        Path(args.out).write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    for e in errors:
        print("[FAIL] %s" % e, flush=True)
    if errors:
        print("FAIL G7_CONST_ACCESSORS (%d)" % len(errors), flush=True)
        return 1
    print("OK G7_CONST_ACCESSORS", flush=True)
    return 0


if __name__ == "__main__":
    # bad = 带 const 双份（应 FAIL）
    bad = (
        "#define DEFINE_COMMON_GAME_ACCESSORS() \\\n"
        "    virtual CommonGameServerData* const GetSvrData() { return nullptr; } \\\n"
        "    virtual CommonGameServerData* const GetSvrData() const { return nullptr; } \\\n"
        "    virtual CommonGameServerConfig* const GetSvrCfg() { return nullptr; } \\\n"
        "    virtual CommonGameServerConfig* const GetSvrCfg() const { return nullptr; } \\\n"
        "    virtual CommonGameContext* const GetContext() { return nullptr; } \\\n"
        "    virtual CommonGameContext* const GetContext() const { return nullptr; } \\\n"
        "    virtual CommonGameAlgorithm* const GetAlgorithm() { return nullptr; } \\\n"
        "    virtual CommonGameAlgorithm* const GetAlgorithm() const { return nullptr; }\n"
    )
    # good = 仅非 const
    good = (
        "#define DEFINE_COMMON_GAME_ACCESSORS() \\\n"
        "    virtual CommonGameServerData* const GetSvrData() { return nullptr; } \\\n"
        "    virtual CommonGameServerConfig* const GetSvrCfg() { return nullptr; } \\\n"
        "    virtual CommonGameContext* const GetContext() { return nullptr; } \\\n"
        "    virtual CommonGameAlgorithm* const GetAlgorithm() { return nullptr; }\n"
    )
    e1: List[str] = []
    check_macro_body(
        _extract_macro_body(bad, "DEFINE_COMMON_GAME_ACCESSORS") or "",
        "DEFINE_COMMON_GAME_ACCESSORS",
        "bad.h",
        e1,
    )
    e2: List[str] = []
    check_macro_body(
        _extract_macro_body(good, "DEFINE_COMMON_GAME_ACCESSORS") or "",
        "DEFINE_COMMON_GAME_ACCESSORS",
        "good.h",
        e2,
    )
    if not any("G7_ACCESSOR_HAS_CONST" in x for x in e1) or e2:
        print("self-check FAILED e1=%s e2=%s" % (e1, e2), file=sys.stderr)
        sys.exit(2)
    print("self-check OK", flush=True)
    if len(sys.argv) > 1:
        sys.exit(main())
    sys.exit(0)
