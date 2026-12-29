#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# @xc.asset id: tool-dd-check-symbols
# @layer: tool
# @stage: blueprint
# @profile: -
# @purpose: dd 点名的类 / 方法 / 字段必须在本轮源码或框架里存在，交卷前拦截自造符号
# @owners: 6-blueprint-check-skill
"""blueprint 交卷前符号存在性预检：dd 点名的类 / 方法 / 字段必须在本轮源码或框架里存在。

用法：
  py -3 tool-dd-check-symbols.py --module-dir run/<module> [--code-root <src>] [--series <series>] [--gate]

只读 dd_*.md 与 code_root/src；不改任何产物。默认只报告，--gate 才 exit 1。
"""

from __future__ import annotations

import sys as _xc_sys
from pathlib import Path as _xc_Path
_xc_common = _xc_Path(__file__).resolve()
for _xc_parent in [_xc_common.parent, *_xc_common.parents]:
    _xc_boot = _xc_parent / "common" / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
    _xc_boot = _xc_parent / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
    _xc_boot = _xc_parent / "scripts" / "common" / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
from bootstrap import resolve_workspace_path, workspace_root  # noqa: E402

import argparse
import sys
import json
import re
import sys
from pathlib import Path

_COMMON = next(
    (x / 'scripts' / 'common' for x in Path(__file__).resolve().parents
     if (x / 'scripts' / 'common').is_dir()),
    None,
)
if _COMMON and str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
from profile_yaml import profile_data  # noqa: E402

SYMBOL_COLS = ("符号", "字段", "访问器", "方法")
SKIP = {
    "CommonGame", "CommonGameStep", "GameLogic", "BaseData", "BaseConfig",
    "BaseContext", "Step", "Context", "Result", "Data", "Config",
}
TOKEN = re.compile(r"[A-Za-z_][A-Za-z0-9_:]{3,}")
HEAD = re.compile(r"(?m)^###\s+`([^`]+)`")
ROW = re.compile(r"(?m)^\|(.*)\|$")


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def find_repo_root() -> Path:
    here = Path(__file__).resolve()
    for p in here.parents:
        if ((p / "SKILL.md").is_file() and (p / "scripts").is_dir()):
            return p
    raise SystemExit("[ERR] cannot find repo root")


def read_change(repo: Path) -> dict:
    p = workspace_root() / "run" / "change.yaml"
    if not p.is_file():
        return {}
    try:
        import yaml
        return yaml.safe_load(read_text(p)) or {}
    except Exception:
        return {}


def dd_symbols(dd_dir: Path) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for path in sorted(dd_dir.glob("dd_*.md")):
        text = read_text(path)
        found: list[str] = []
        for m in HEAD.finditer(text):
            found.extend(TOKEN.findall(m.group(1)))
        in_table = False
        header: list[str] = []
        for line in text.splitlines():
            s = line.strip()
            if not s.startswith("|"):
                in_table = False
                header = []
                continue
            cells = [c.strip().strip("`") for c in s.strip("|").split("|")]
            if not in_table:
                header = cells
                in_table = any(c in SYMBOL_COLS for c in cells)
                continue
            for i, name in enumerate(header):
                if name in SYMBOL_COLS and i < len(cells):
                    found.extend(TOKEN.findall(cells[i]))
        keep = []
        for tok in found:
            tok = tok.strip("` ")
            if not tok or tok in SKIP:
                continue
            keep.append(tok)
        if keep:
            out[path.name] = sorted(set(keep))
    return out


def _strip_comments(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return re.sub(r"//[^\n]*", "", text)


def code_blob(src: Path) -> str:
    chunks: list[str] = []
    for pat in ("**/*.h", "**/*.cpp", "**/*.proto"):
        for p in src.glob(pat):
            if ".pb." in p.name:
                continue
            chunks.append(_strip_comments(read_text(p)))
    return "\n".join(chunks)


def _stem(name: str) -> str:
    return re.sub(r"^(?:Get|Set|Add|Del|Is|Has|Count|Make|Reset|Clear)(?=[A-Z])", "", name) or name


def _has(name: str, blob: str) -> bool:
    return bool(re.search(r"(?<![A-Za-z0-9_])%s(?![A-Za-z0-9_])" % re.escape(name), blob))


def exists(sym: str, blob: str) -> bool:
    if sym.startswith("Msg"):
        return _has(sym, blob)
    parts = [p for p in sym.split("::") if p]
    if not parts:
        return False
    for part in parts:
        if _has(part, blob) or _has(_stem(part), blob):
            return True
        if part.endswith("Step"):
            if _has("CommonGame" + part, blob) or _has("CommonGame" + _stem(part), blob):
                return True
    return False



CALL_SIG_RE = re.compile(r"(?m)^\s*(?:virtual\s+|static\s+|inline\s+)*(?:[\w:<>]+\s+)+[*&\s]*([A-Za-z_]\w*)\s*\(([^;{\n]*)\)\s*(?:const\s*)?(?:override\s*)?[;{]")
MACRO_SIG_RE = re.compile(r"(?m)^\s*#\s*define\s+([A-Za-z_]\w*)\s*\(([^)]*)\)")
CALL_SITE_RE = re.compile(r"\b(?:[A-Za-z_]\w*::)?([A-Za-z_]\w*)\s*\(")


def _split_args(text: str) -> list[str]:
    parts: list[str] = []
    depth = 0
    quote = ""
    buf: list[str] = []
    for ch in text:
        if quote:
            buf.append(ch)
            if ch == quote:
                quote = ""
            continue
        if ch in "\"'":
            quote = ch
            buf.append(ch)
            continue
        if ch in "([{<":
            depth += 1
        elif ch in ")]}>":
            depth = max(0, depth - 1)
        if ch == "," and depth == 0:
            parts.append("".join(buf).strip())
            buf = []
            continue
        buf.append(ch)
    tail = "".join(buf).strip()
    if tail:
        parts.append(tail)
    return parts


def _param_count(params: str) -> int | None:
    body = (params or "").strip()
    if not body:
        return 0
    parts = _split_args(body)
    if len(parts) == 1 and parts[0] in ("void", ""):
        return 0
    return len(parts)


def _scan_dirs(src: Path) -> list[Path]:
    """签名扫描目录：优先 profile 的 frame_dir / series_dir，避免跨玩法同名函数污染。"""
    try:
        repo = find_repo_root()
        change = read_change(repo)
        series = str((change.get("game_info") or {}).get("logic_series") or "")
        prof = profile_data() or {}
        layout = prof.get("layout") or {}
        root = str(prof.get("code_root") or "")
        base = (Path(root) / "src") if root else src
        dirs: list[Path] = []
        for key in ("frame_dir", "series_dir"):
            rel = str(layout.get(key) or "").format(series=series)
            d = base / rel if rel else None
            if d is not None and d.is_dir():
                dirs.append(d)
        return dirs or [src]
    except Exception:  # noqa: BLE001
        return [src]


def signature_index(src: Path) -> dict[str, int]:
    out: dict[str, set[int]] = {}
    generated: set[str] = set()
    files: list[Path] = []
    for d in _scan_dirs(Path(src)):
        files.extend(sorted(d.rglob("*.h")))
    for fp in files:
        text = _strip_comments(read_text(fp))
        for stem in re.findall(
            r"AutoProperty(?:BySeat)?\s*\(\s*[^,]+,\s*[A-Za-z_]\w*\s*,\s*([A-Za-z_]\w*)",
            text,
        ):
            generated.update({"Get" + stem, "Set" + stem})
        for name, params in CALL_SIG_RE.findall(text):
            # 跳过注释残留/跨表达式误匹配：参数里不应再有括号或箭头
            if "..." in params or "(" in params or ")" in params or "->" in params:
                continue
            n = _param_count(params)
            if n is None:
                continue
            out.setdefault(name, set()).add(n)
        for name, params in MACRO_SIG_RE.findall(text):
            n = _param_count(params)
            if n is not None:
                out.setdefault(name, set()).add(n)
    return {k: (next(iter(v)) if len(v) == 1 and k not in generated else -1)
            for k, v in out.items()}


def call_arity_issues(dd_dir: Path, src: Path) -> list[str]:
    idx = signature_index(src)
    issues: list[str] = []
    for path in sorted(Path(dd_dir).glob("dd_*.md")):
        text = read_text(path)
        for lineno, line in enumerate(text.splitlines(), 1):
            for m in CALL_SITE_RE.finditer(line):
                name = m.group(1)
                want = idx.get(name)
                if not want or want < 0:
                    continue
                i = m.end() - 1
                depth = 0
                j = i
                while j < len(line):
                    if line[j] == "(":
                        depth += 1
                    elif line[j] == ")":
                        depth -= 1
                        if depth == 0:
                            break
                    j += 1
                if depth != 0:
                    continue
                args = line[i + 1:j]
                if "..." in args or "…" in args:
                    continue
                got = _param_count(args)
                # 空括号是入口点名（how-step-hook：Method()），不是 0 参调用。
                # 头文件有形参时不拿它跟声明对个数；写出了实参才对。
                if got == 0 and want > 0:
                    continue
                if got is not None and got != want:
                    issues.append("%s:%d %s 参数个数 %d != 头文件 %d" % (path.name, lineno, name, got, want))
    return issues


OWNER_DOCS = {
    "dd_define.md", "dd_config.md", "dd_data.md",
    "dd_algorithm.md", "dd_fantype.md", "dd_context.md", "dd_logic.md", "dd_init.md",
}
CONSUMER_PREFIX = ("dd_step_",)
IFACE_RE = re.compile(
    r"^(?:Get|Set|Add|Del|Clear|Calc|Is|Has|Count|Make|Reset|Build|Fill|Send|Select|Merge|Test|Push|Update|Start|End|On)[A-Z]\w*$"
)


def _iface_like(tok: str) -> bool:
    return "::" in tok or bool(IFACE_RE.match(tok)) or bool(re.match(r"^Msg[A-Z]\w*$", tok))


def _owner_of(name: str) -> str:
    if name.startswith("dd_step_"):
        return name
    return name if name in OWNER_DOCS else ""


def _baseline_tokens(module_dir: Path) -> set[str]:
    p = module_dir / "contract" / "runtime" / "baseline_manifest.yaml"
    if not p.is_file():
        return set()
    return set(TOKEN.findall(read_text(p)))


def _proto_messages(module_dir: Path) -> set[str]:
    p = module_dir / "contract" / "hld_proto.md"
    if not p.is_file():
        return set()
    return set(re.findall(r"\bMsg[A-Z][A-Za-z0-9_]*\b", read_text(p)))


def cross_check(module_dir: Path, dd_dir: Path, src: Path | None) -> tuple[dict, dict]:
    """定义→引用：每个被 step/logic 引用的接口必须能落到某份 dd 定义、baseline 或协议。"""
    syms = dd_symbols(dd_dir)
    defs: dict[str, str] = {}
    for doc, names in syms.items():
        if _owner_of(doc):
            for name in names:
                defs.setdefault(name, doc)
    allowed = set(defs) | _baseline_tokens(module_dir) | _proto_messages(module_dir)
    blob = code_blob(src) if src is not None and Path(src).is_dir() else ""
    consumers: dict[str, set[str]] = {}
    unresolved: list[dict] = []
    for path in sorted(dd_dir.glob("dd_*.md")):
        if not (_owner_of(path.name).startswith("dd_step_") or path.name in ("dd_logic.md", "dd_init.md", "dd_context.md")):
            continue
        own = set(syms.get(path.name, []))
        refs = set()
        for m in re.finditer(r"`([^`]+)`", read_text(path)):
            for tok in TOKEN.findall(m.group(1)):
                if tok in own or not _iface_like(tok) or "Xxx" in tok or "xxx" in tok:
                    continue
                refs.add(tok)
        for tok in sorted(refs):
            parts = [p for p in tok.split("::") if p] or [tok]
            hit = next((p for p in parts if p in defs), "")
            if hit:
                consumers.setdefault(hit, set()).add(path.name)
                continue
            if any(p in allowed for p in parts):
                continue
            if blob and any(_has(p, blob) for p in parts):
                continue
            unresolved.append({"doc": path.name, "symbol": tok})
    registry = {
        "version": 1,
        "definitions": {
            sym: {"owner": owner, "consumers": sorted(consumers.get(sym, set()))}
            for sym, owner in sorted(defs.items())
        },
        "unresolved": unresolved,
    }
    return registry, syms


def _write_cross(module_dir: Path, registry: dict) -> Path:
    runtime = module_dir / "blueprint" / "runtime"
    runtime.mkdir(parents=True, exist_ok=True)
    import yaml
    (runtime / "interface_registry.yaml").write_text(
        yaml.safe_dump(registry, allow_unicode=True, sort_keys=False), encoding="utf-8")
    lines = ["# 接口定义→引用校验", "",
             "| 指标 | 数量 |", "| --- | --- |",
             "| 定义 | %d |" % len(registry["definitions"]),
             "| 未解析引用 | %d |" % len(registry["unresolved"]), ""]
    if registry["unresolved"]:
        lines += ["## 未解析引用", "", "| 使用方 | 符号 |", "| --- | --- |"]
        lines += ["| `%s` | `%s` |" % (u["doc"], u["symbol"]) for u in registry["unresolved"]]
    path = runtime / "interface_registry.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--module-dir", required=True)
    ap.add_argument("--code-root", default="")
    ap.add_argument("--series", default="")
    ap.add_argument("--gate", action="store_true")
    ap.add_argument("--declared-only", action="store_true", help="only validate dd declarations; skip source existence")
    ap.add_argument("--calls", action="store_true", help="also check dd call arity against headers/macros")
    ap.add_argument("--cross", action="store_true", help="check step/logic references resolve to dd definitions / baseline / proto")
    args = ap.parse_args(argv)

    repo = find_repo_root()
    module_dir = Path(args.module_dir)
    if not module_dir.is_absolute():
        module_dir = resolve_workspace_path(str(module_dir)).resolve()
    dd_dir = module_dir / "blueprint" / "server"
    if not dd_dir.is_dir():
        print("[ERR] missing %s" % dd_dir)
        return 2

    if args.cross:
        change = read_change(repo)
        raw_root = args.code_root or str((change.get("project_info") or {}).get("server_code_root") or "")
        if not raw_root:
            raw_root = str(profile_data().get("code_root") or "")
        src = None
        if raw_root:
            p = Path(raw_root)
            src = (p if p.is_absolute() else resolve_workspace_path(str(p))) / "src"
        registry, syms = cross_check(module_dir, dd_dir, src)
        report = _write_cross(module_dir, registry)
        print("cross definitions=%d unresolved=%d report=%s"
              % (len(registry["definitions"]), len(registry["unresolved"]), report))
        for u in registry["unresolved"][:30]:
            print("- %s: %s" % (u["doc"], u["symbol"]))
        return 1 if (args.gate and registry["unresolved"]) else 0

    if args.declared_only:
        syms = dd_symbols(dd_dir)
        total = sum(len(v) for v in syms.values())
        call_issues: list[str] = []
        if args.calls:
            change = read_change(repo)
            raw_root = args.code_root or str((change.get("project_info") or {}).get("server_code_root") or "")
            if not raw_root:
                raw_root = str(profile_data().get("code_root") or "")
            if raw_root:
                src = Path(raw_root) / "src"
                if src.is_dir():
                    call_issues = call_arity_issues(dd_dir, src)
        report = module_dir / "blueprint" / "runtime" / "dd_symbol_check.md"
        lines = ["# dd 符号立项检查", "", "| 指标 | 数量 |", "| --- | --- |",
                 "| 扫描 dd | %d |" % len(syms), "| 声明符号 | %d |" % total,
                 "| 调用签名不符 | %d |" % len(call_issues), ""]
        if call_issues:
            lines += ["## 调用签名不符", ""] + ["- %s" % x for x in call_issues]
        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print("declared=%d arity_issues=%d report=%s" % (total, len(call_issues), report))
        if call_issues:
            for x in call_issues[:20]:
                print("- " + x)
            return 1 if args.gate else 0
        return 0

    change = read_change(repo)
    info = change.get("game_info") or {}
    series = args.series or str(info.get("logic_series") or "")
    raw_root = args.code_root or str((change.get("project_info") or {}).get("server_code_root") or "")
    if not raw_root:
        raw_root = str(profile_data().get("code_root") or "")
    code_root = Path(raw_root)
    if not code_root.is_absolute():
        code_root = resolve_workspace_path(str(code_root)).resolve()
    src = code_root / "src"
    if not src.is_dir():
        print("[ERR] missing src %s" % src)
        return 2

    blob = code_blob(src)
    missing: list[dict] = []
    total = 0
    for doc, syms in dd_symbols(dd_dir).items():
        for sym in syms:
            total += 1
            if not exists(sym, blob):
                missing.append({"file": doc, "symbol": sym})

    report = module_dir / "blueprint" / "runtime" / "dd_symbol_check.md"
    lines = ["# dd 符号存在性预检", "", "结果：%s" % ("通过" if not missing else "失败"), ""]
    lines.append("| 指标 | 数量 |")
    lines.append("| --- | --- |")
    lines.append("| 扫描 dd | %d |" % len(dd_symbols(dd_dir)))
    lines.append("| 点名符号 | %d |" % total)
    lines.append("| 未落地 | %d |" % len(missing))
    lines.append("")
    if missing:
        lines.append("## 未落地符号")
        lines.append("")
        lines.append("| dd | 符号 |")
        lines.append("| --- | --- |")
        for m in missing:
            lines.append("| `%s` | `%s` |" % (m["file"], m["symbol"]))
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print("symbols=%d missing=%d report=%s" % (total, len(missing), report))
    if missing:
        for m in missing[:30]:
            print("- %s: %s" % (m["file"], m["symbol"]))
        return 1 if args.gate else 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
