#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从生成后的代码反抽 actual IR（通用，按 InitStep / CreateStep / AddNext / proto）。

用法：
  py -3 skills/land-source/7-code-coverage-skill/scripts/tool-ir-extract.py --module <module>
  py -3 skills/land-source/7-code-coverage-skill/scripts/tool-ir-extract.py --module-dir run/<module> --code-root <repo>/src --compare
  py -3 skills/land-source/7-code-coverage-skill/scripts/tool-ir-extract.py --module <module> --out run/<module>/accept-build/ir/actual.yaml

输出：
  actual.yaml：steps（id/class/state/next/next_set）+ messages（series proto 的 message 名）
  --compare：对照 dd_init.md 焊装表与实际代码；依据无法解析时失败。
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
from profile_yaml import layout_path  # noqa: E402
from server import dd_wiring as dw  # noqa: E402

try:
    import yaml
except ImportError:  # pragma: no cover
    print("[ERR] need PyYAML", file=sys.stderr)
    raise SystemExit(2)

ID_RE = re.compile(r"(?m)^\s*(?:game_id|id)\s*:\s*['\"]?([A-Za-z0-9_][\w-]*)")
CREATE_RE = re.compile(r"(\w+)\s*=\s*(?:[^;=]*?\?\s*)?CreateStep\s*<\s*([A-Za-z_][\w:]*)\s*>")
CREATE_ANY_RE = re.compile(r"CreateStep\s*<\s*([A-Za-z_][\w:]*)\s*>")
ADD_NEXT_RE = re.compile(r"(\w+)\s*->\s*AddNext\s*\(\s*(\w+)\s*\)")
ADD_NEXTS_RE = re.compile(r"(\w+)\s*->\s*AddNexts\s*\(\s*(\w+)\s*,\s*(?:std::vector\s*<\s*Step\s*\*\s*>\s*)?\{([^}]*)\}")
CHANGE_RE = re.compile(r"ChangeNextStep\s*\(\s*[^,]+,\s*(\w+)\s*\)")


def _strip_comments(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return re.sub(r"//[^\n]*", "", text)

STATE_RE = re.compile(
    r"(?:(\w+)::)?GetStateEnum\(\)\s*(?:const\s*)?(?:override\s*)?\{[^}]*?return\s+"
    r"(?:static_cast\s*<[^>]*>\s*\(\s*)?(?:GameState(?:Ex)?::)?(\w+)",
    re.S,
)
CLASS_DECL_RE = re.compile(r"\bclass\s+(\w+)[^;{]*\{")
CLASS_RE = re.compile(
    r"\bclass\s+(\w+)\s*(?:final\s*)?(?::\s*(?:public|protected|private)\s+([\w:]+))?"
)
ENUM_RE = re.compile(r"\benum(?:\s+class)?\s*(\w+)?\s*(?::[^{]+)?\{([^}]*)\}", re.S)
# 扩展状态（GameStateEx 段）也按常量名识别，避免 5xx 一律 TBD
STATE_TOKEN_RE = re.compile(r"^k[A-Z]\w*$")
MSG_RE = re.compile(r"(?m)^\s*message\s+([A-Za-z_]\w*)\s*\{")


def find_root() -> Path:
    here = Path(__file__).resolve()
    for p in [here, *here.parents]:
        if ((p / "SKILL.md").is_file() and (p / "scripts").is_dir()):
            return p
    for p in [Path.cwd(), *Path.cwd().parents]:
        if ((p / "SKILL.md").is_file() and (p / "scripts").is_dir()):
            return p
    raise SystemExit("[ERR] cannot find skill package root containing xc/")


def module_id(root: Path) -> str:
    change = workspace_root() / "run" / "change.yaml"
    if change.is_file():
        m = ID_RE.search(change.read_text(encoding="utf-8", errors="replace"))
        if m:
            return m.group(1)
    return ""


def read_field(root: Path, key: str) -> str:
    change = workspace_root() / "run" / "change.yaml"
    if not change.is_file():
        return ""
    m = re.search(r"(?m)^\s*%s\s*:\s*['\"]?([A-Za-z0-9_][\w-]*)" % re.escape(key),
                  change.read_text(encoding="utf-8", errors="replace"))
    return m.group(1) if m else ""


def load(path: Path) -> dict:
    if not path.is_file():
        return {}
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return data if isinstance(data, dict) else {}


def series_dir(src: Path, series: str) -> Path:
    return layout_path(src.parent, "series_dir", series=series) or (src / ("game_%s" % series))


def game_dir(src: Path, series: str, game: str) -> Path:
    return layout_path(src.parent, "game_dir", series=series, game=game) or (src / ("game_%s" % series))


def find_init_file(src: Path, series: str) -> Path | None:
    sdir = series_dir(src, series) if series else src
    cand = sdir / "common_game" / "common_game_init.cpp"
    if cand.is_file():
        return cand
    cand = game_dir(src, series, series) / "game_init.cpp" if series else None
    if cand is not None and cand.is_file():
        return cand
    for name in ("common_game_init.cpp", "game_init.cpp"):
        hits = sorted(sdir.rglob(name))
        if hits:
            return hits[0]
    return None


def find_code_root(root: Path, explicit: str) -> Path | None:
    if explicit:
        p = Path(explicit)
        return resolve_workspace_path(explicit) if not p.is_absolute() else p.resolve()
    bases = [workspace_root() / "xcodeDev"]
    for base in bases:
        if not base.is_dir():
            continue
        for name in ("common_game_init.cpp", "game_init.cpp"):
            for p in base.rglob(name):
                if (p.parents[1] / "src").is_dir() or "src" in p.parts:
                    return p
    return None


def find_src_dir(code_root: Path) -> Path:
    if (code_root / "src").is_dir():
        return code_root / "src"
    for p in [code_root, *code_root.parents]:
        if (p / "src").is_dir():
            return p / "src"
    return code_root


def _class_at(text: str, pos: int) -> str:
    """返回 pos 所在的最内层 class 名（用于头文件里的内联 GetStateEnum）。"""
    best = ""
    for m in CLASS_DECL_RE.finditer(text):
        start = m.end() - 1
        if start > pos:
            break
        depth = 0
        i = start
        while i < pos:
            if text[i] == "{":
                depth += 1
            elif text[i] == "}":
                depth -= 1
            i += 1
        if depth > 0:
            best = m.group(1)
    return best


def scan_roots(src: Path, series: str) -> list[Path]:
    """state/base/enum 只在本系列 + frame 内扫，禁止跨系列同名类互相覆盖。"""
    if not series:
        return [src]
    series_root = series_dir(src, series)
    if not series_root.is_dir():
        raise ValueError("系列目录不可读取：%s" % series_root)
    roots = [series_root]
    frame = layout_path(src.parent, "frame_dir")
    if frame:
        roots.append(frame)
    else:
        roots.extend(p for p in src.iterdir() if p.is_dir() and p.name.endswith("_frame"))
    return [r for r in roots if r and r.is_dir()]


def parse_states(src: Path, series: str = "") -> dict[str, str]:
    out: dict[str, str] = {}
    for root in scan_roots(src, series):
        for p in list(root.rglob("*.cpp")) + list(root.rglob("*.h")):
            try:
                text = _strip_comments(p.read_text(encoding="utf-8", errors="replace"))
            except OSError:
                continue
            for m in STATE_RE.finditer(text):
                cls = m.group(1) or _class_at(text, m.start())
                if not cls:
                    continue
                out.setdefault(cls, m.group(2).split("::")[-1])
    return out


def parse_bases(src: Path, series: str = "") -> dict[str, str]:
    """class -> 直接基类（最后一段），用于解析继承来的 GetStateEnum。"""
    out: dict[str, str] = {}
    for root in scan_roots(src, series):
        for p in root.rglob("*.h"):
            try:
                text = _strip_comments(p.read_text(encoding="utf-8", errors="replace"))
            except OSError:
                continue
            for m in CLASS_RE.finditer(text):
                base = (m.group(2) or "").split("::")[-1]
                if base:
                    out.setdefault(m.group(1), base)
    return out


def parse_enum_values(src: Path, series: str = "") -> dict[str, int]:
    """常量名 -> 数值；无法静态求值的项跳过。"""
    out: dict[str, int] = {}
    files = []
    for root in scan_roots(src, series):
        files.extend(root.rglob("*.h"))
        files.extend(root.rglob("*.cpp"))
    for p in files:
        try:
            text = _strip_comments(p.read_text(encoding="utf-8", errors="replace"))
        except OSError:
            continue
        for m in ENUM_RE.finditer(text):
            next_val = 0
            for item in m.group(2).split(","):
                item = item.strip()
                if not item:
                    continue
                name, _, expr = item.partition("=")
                name = name.strip()
                if not re.match(r"^[A-Za-z_]\w*$", name):
                    continue
                if expr:
                    try:
                        val = int(expr.strip(), 0)
                    except ValueError:
                        val = None
                else:
                    val = next_val
                if isinstance(val, int):
                    out.setdefault(name, val)
                    next_val = val + 1
                else:
                    next_val += 1
    return out


def resolve_state(
    cls: str,
    states: dict[str, str],
    bases: dict[str, str],
    values: dict[str, int],
) -> tuple[str, int | None]:
    seen: set[str] = set()
    while cls and cls not in seen:
        seen.add(cls)
        token = states.get(cls)
        if token:
            return token, values.get(token)
        cls = bases.get(cls, "")
    return "", None


def parse_init(init_file: Path, strict: bool = False) -> tuple[dict, dict[str, str]]:
    text = _strip_comments(init_file.read_text(encoding="utf-8", errors="replace"))
    var_class: dict[str, str] = {}
    for m in CREATE_RE.finditer(text):
        if strict and m.group(1) in var_class:
            raise ValueError("步骤变量重复创建：%s" % m.group(1))
        var_class[m.group(1)] = m.group(2)
    if strict:
        if not var_class or len(CREATE_ANY_RE.findall(text)) != len(CREATE_RE.findall(text)):
            raise ValueError("代码 CreateStep 无法解析或缺步骤变量")
        for token, pattern in (("AddNexts", ADD_NEXTS_RE), ("AddNext", ADD_NEXT_RE)):
            calls = re.findall(r"\b(\w+)\s*->\s*" + token + r"\s*\(", text)
            relevant = sum(receiver in var_class for receiver in calls)
            matched = sum(match.group(1) in var_class for match in pattern.finditer(text))
            if relevant != matched:
                raise ValueError("代码 %s 调用无法解析" % token)

    edges: dict[str, dict] = {v: {"next": [], "next_set": [], "child": []} for v in var_class}
    for m in ADD_NEXT_RE.finditer(text):
        a, b = m.group(1), m.group(2)
        if strict and a in var_class and b not in var_class:
            raise ValueError("焊装边引用未声明变量")
        if a in edges:
            edges[a]["next"].append(b)
    for m in ADD_NEXTS_RE.finditer(text):
        a = m.group(1)
        hub = m.group(2)
        targets = [x.strip() for x in m.group(3).split(",") if x.strip()]
        if strict and a in var_class and (hub not in var_class or any(x not in var_class for x in targets)):
            raise ValueError("焊装候选引用未声明变量")
        if a in edges:
            edges[a]["next"].append(hub)
            edges[a]["next_set"].extend(targets)
    return var_class, edges


def parse_design_init(path: Path) -> tuple[dict, dict[str, dict]]:
    """焊装与直接跳转解析统一走公共实现。"""
    design = dw.load(path)
    return design["classes"], design["edges"]


def compare_design(expected_classes: dict, expected_edges: dict, actual_classes: dict, actual_edges: dict) -> list[str]:
    return dw.compare_design(
        {"classes": expected_classes, "edges": expected_edges}, actual_classes, actual_edges
    )


def compare_first_step(design: str, code: str) -> list[str]:
    pattern = r"\bSetFirstStep\s*\(\s*([A-Za-z_]\w*)\s*\)"
    expected = re.findall(pattern, _strip_comments(design))
    actual = re.findall(pattern, _strip_comments(code))
    if len(expected) != 1 or len(actual) != 1:
        raise ValueError("首步骤声明缺失或不唯一")
    return [] if expected[0] == actual[0] else [f"首步骤不一致：详设={expected[0]} 代码={actual[0]}"]


def compare_result_step(design: str, code: str) -> list[str]:
    pattern = r"\bSetResultStep\s*\(\s*([A-Za-z_]\w*)\s*\)"
    expected = re.findall(pattern, _strip_comments(design))
    actual = re.findall(pattern, _strip_comments(code))
    if len(expected) != 1 or len(actual) != 1:
        raise ValueError("结果步骤声明缺失或不唯一")
    return [] if expected[0] == actual[0] else [f"结果步骤不一致：详设={expected[0]} 代码={actual[0]}"]


def jump_targets(text: str) -> list[str]:
    """解析调用参数的括号嵌套；普通 GetNextStep 由焊装边覆盖。"""
    found = []
    source = _strip_comments(text)
    for match in re.finditer(r"(?<![:\w])ChangeNextStep\s*\(", source):
        start, depth, comma, end = match.end(), 1, None, None
        for pos in range(start, len(source)):
            ch = source[pos]
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    end = pos
                    break
            elif ch == "," and depth == 1:
                if comma is not None:
                    raise ValueError("ChangeNextStep 参数无法解析")
                comma = pos
        if comma is None or end is None:
            raise ValueError("ChangeNextStep 参数无法解析")
        target = source[comma + 1:end].strip()
        if re.fullmatch(r"GetNextStep\s*\(\s*\)", target):
            continue
        if not re.fullmatch(r"[A-Za-z_]\w*", target):
            raise ValueError("ChangeNextStep 目标无法解析：" + target)
        found.append(target)
    return found


def parse_design_jumps(path: Path) -> dict[str, list[str]]:
    return dw.parse_jumps(path)


def compare_jumps(expected: dict, actual: dict) -> list[str]:
    return [f"{cls} 直接跳转不一致：详设={sorted(expected.get(cls, []))} 代码={sorted(actual.get(cls, []))}"
            for cls in sorted(set(expected) | set(actual))
            if sorted(expected.get(cls, [])) != sorted(actual.get(cls, []))]


def _definition_prefix(text: str, start: int) -> bool:
    """Class::Method 前面是返回类型或行首才是定义。`if (!BoxPungStep::Judge())` 是调用。"""
    i = start - 1
    while i >= 0 and text[i] in " \t\r":
        i -= 1
    if i < 0 or text[i] in "\n;{}":
        return True
    return text[i].isalnum() or text[i] in "_>*&"


def _closing_delimiter(text: str, open_at: int, open_ch: str, close_ch: str) -> int | None:
    depth = 0
    for i in range(open_at, len(text)):
        ch = text[i]
        if ch == open_ch:
            depth += 1
        elif ch == close_ch:
            depth -= 1
            if depth == 0:
                return i
        elif open_ch == "(" and ch in "{};":
            return None
    return None


def _method_bodies(text: str) -> list[tuple[str, str, str]]:
    """只收方法定义。调用 `Foo::Bar()) {` 的花括号属于外层语句，不是定义。"""
    found: list[tuple[str, str, str]] = []
    for match in re.finditer(r"\b([A-Za-z_]\w*)::([A-Za-z_]\w*)\s*\(", text):
        if not _definition_prefix(text, match.start()):
            continue
        close = _closing_delimiter(text, match.end() - 1, "(", ")")
        if close is None:
            continue
        qual = re.match(r"\s*(?:const\s*)?(?:override\s*)?\{", text[close + 1:])
        if not qual:
            continue
        brace = close + 1 + qual.end() - 1
        end = _closing_delimiter(text, brace, "{", "}")
        if end is None:
            raise ValueError("方法体括号无法解析：%s" % match.group(1))
        found.append((match.group(1), match.group(2), text[brace + 1:end]))
    return found


def parse_direct_jumps(src: Path, class_to_id: dict[str, str], series: str = "", bases: dict[str, str] | None = None) -> dict[str, list[str]]:
    """扫描已登记类的方法体；无法定位方法边界的调用不得静默丢弃。"""
    out: dict[str, list[str]] = {}
    bases = bases or {}
    owners: dict[str, set[str]] = {}
    for concrete in class_to_id:
        current, visited = concrete, set()
        while current and current not in visited:
            visited.add(current)
            owners.setdefault(current, set()).add(concrete)
            current = bases.get(current, "")
    implementations: dict[tuple[str, str], str] = {}
    roots = scan_roots(src, series) if series else [src]
    seen_cpp: set[str] = set()
    for p in (path for root in roots for path in root.rglob("*.cpp")):
        resolved = str(p.resolve())
        if resolved in seen_cpp:
            continue
        seen_cpp.add(resolved)
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            raise ValueError("源码不可读取：%s" % p) from exc
        text = _strip_comments(text)
        for cls, method_name, body in _method_bodies(text):
            if cls not in owners:
                continue
            key = (cls, method_name)
            if key in implementations:
                raise ValueError("同名方法存在多个实现，无法确认跳转归属：%s::%s" % key)
            implementations[key] = body
    for p in (path for root in roots for path in root.rglob("*.h")):
        try:
            text = _strip_comments(p.read_text(encoding="utf-8", errors="replace"))
        except OSError as exc:
            raise ValueError("头文件不可读取：%s" % p) from exc
        for match in re.finditer(r"(?<![:\w])ChangeNextStep\s*\(", text):
            cls = _class_at(text, match.start())
            if cls in owners:
                tail = text[match.start():]
                end = tail.find(";")
                if end < 0:
                    raise ValueError("内联跳转缺少结束符：%s" % cls)
                if jump_targets(tail[:end]):
                    raise ValueError("内联跳转无法可靠确定方法与继承关系：%s" % cls)
    for (cls, method_name), body in implementations.items():
        for concrete in owners[cls]:
            current = concrete
            overridden = False
            while current and current != cls:
                child_body = implementations.get((current, method_name))
                if child_body is not None:
                    parent = bases.get(current, "")
                    if not parent or not re.search(r"\b" + re.escape(parent) + r"::" + re.escape(method_name) + r"\s*\(", child_body):
                        overridden = True
                        break
                current = bases.get(current, "")
            if overridden:
                continue
            for target in jump_targets(body):
                if re.search(r"\b" + re.escape(target) + r"\s*=", body):
                    raise ValueError(f"{cls}: 目标来源未静态确认：{target}")
                out.setdefault(concrete, [])
                if target not in out[concrete]:
                    out[concrete].append(target)
    return out


def parse_messages(src: Path, series: str = "") -> list[str]:
    out: set[str] = set()
    root = series_dir(src, series) if series else src
    if not root.is_dir():
        root = src
    for p in root.rglob("*_protocol.proto"):
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        out.update(MSG_RE.findall(text))
    return sorted(out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--module", default="")
    ap.add_argument("--module-dir", default="")
    ap.add_argument("--code-root", default="")
    ap.add_argument("--series", default="")
    ap.add_argument("--init", default="")
    ap.add_argument("--out", default="")
    ap.add_argument("--compare", action="store_true")
    ap.add_argument("--check-state", action="store_true", help="只校验 Step state 唯一性（可与 --compare 同用）")
    ap.add_argument("--gate", action="store_true", help="有 diff 时 exit 1；默认只报告，供补跑")
    args = ap.parse_args(argv)

    root = find_root()
    if args.module_dir:
        module_dir = Path(args.module_dir)
        if not module_dir.is_absolute():
            module_dir = resolve_workspace_path(str(args.module_dir))
    else:
        mid = args.module.strip() or module_id(root)
        if not mid:
            print("[ERR] need --module / --module-dir", file=sys.stderr)
            return 2
        module_dir = workspace_root() / "run" / mid

    code_root = find_code_root(root, args.code_root)
    if code_root is None:
        print("[ERR] code_root not found; pass --code-root", file=sys.stderr)
        return 2
    src = find_src_dir(code_root)
    series = args.series or read_field(root, "logic_series")
    init_file: Path | None = None
    if args.init:
        init_file = Path(args.init)
        if not init_file.is_absolute():
            init_file = resolve_workspace_path(str(args.init))
    else:
        init_file = find_init_file(src, series)
    if init_file is None or not init_file.is_file():
        print("[ERR] no common_game_init.cpp under %s; pass --init" % src, file=sys.stderr)
        return 2

    try:
        var_class, edges = parse_init(init_file, strict=args.compare)
    except (OSError, ValueError) as exc:
        print("[FAIL] 代码焊装不可对账：%s" % exc)
        return 1
    states = parse_states(src, series)
    bases = parse_bases(src, series)
    values = parse_enum_values(src, series)

    class_to_id = {cls: re.sub(r"_step$", "", var) for var, cls in var_class.items()}
    var_to_id = {
        var: class_to_id.get(cls, re.sub(r"_step$", "", var))
        for var, cls in var_class.items()
    }

    steps = {}
    for var, cls in var_class.items():
        sid = var_to_id[var]
        state_token, _ = resolve_state(cls, states, bases, values)
        steps[sid] = {
            "class": cls,
            "state": state_token or "TBD",
            "next": [var_to_id.get(x, x) for x in edges.get(var, {}).get("next", [])],
            "next_set": [var_to_id.get(x, x) for x in edges.get(var, {}).get("next_set", [])],
            "child": [var_to_id.get(x, x) for x in edges.get(var, {}).get("child", [])],
        }

    # Step state 唯一性：DragonMah 以 state 为 map key，重复 key 会析构前一个 Step
    owners: dict[object, list[tuple[str, str, str]]] = {}
    for var, cls in var_class.items():
        token, val = resolve_state(cls, states, bases, values)
        if not token:
            continue
        key = val if isinstance(val, int) else token
        owners.setdefault(key, []).append((var, cls, token))
    state_dups: list[str] = []
    for key, rows in owners.items():
        if len(rows) < 2:
            continue
        names = ", ".join("%s:%s" % (var, cls) for var, cls, _ in rows)
        token = rows[0][2]
        label = "%s(%s)" % (token, key) if isinstance(key, int) else token
        state_dups.append("duplicate step state: %s -> %s" % (label, names))
    jumps = {}
    if args.compare:
        try:
            jumps = parse_direct_jumps(src, class_to_id, series, bases)
        except ValueError as exc:
            print("[FAIL] 代码跳转不可对账：%s" % exc)
            return 1
    for cls, targets in jumps.items():
        sid = class_to_id[cls]
        if sid in steps:
            for tgt in targets:
                target_id = var_to_id.get(tgt, tgt)
                if target_id not in steps[sid]["child"]:
                    steps[sid]["child"].append(target_id)

    actual = {
        "version": 1,
        "stage": "accept-build",
        "source": str(init_file),
        "steps": steps,
        "messages": parse_messages(src, series),
    }
    out = Path(args.out) if args.out else module_dir / "land-source" / "ir" / "actual.yaml"
    if not out.is_absolute():
        out = resolve_workspace_path(str(args.out))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(yaml.safe_dump(actual, allow_unicode=True, sort_keys=False), encoding="utf-8")
    print("[OK] actual -> %s steps=%d messages=%d" % (out, len(steps), len(actual["messages"])))
    for line in state_dups:
        print("[DIFF] " + line)
    if not state_dups:
        print("[OK] step state unique owners=%d" % len(owners))

    if args.check_state and not args.compare:
        return 1 if (state_dups and args.gate) else 0
    if not args.compare:
        return 0
    try:
        expected_classes, expected_edges = parse_design_init(module_dir / "blueprint/server/dd_init.md")
        differences = compare_design(expected_classes, expected_edges, var_class, edges)
        dd_text = (module_dir / "blueprint/server/dd_init.md").read_text(encoding="utf-8-sig")
        wiring = re.split(r"(?m)^#{2,3}\s+", dd_text.split("### 焊装", 1)[1], maxsplit=1)[0]
        differences.extend(compare_first_step(wiring, init_file.read_text(encoding="utf-8-sig")))
        differences.extend(compare_result_step(wiring, init_file.read_text(encoding="utf-8-sig")))
        expected_jumps = parse_design_jumps(module_dir / "blueprint/server/dd_init.md")
        for cls, targets in expected_jumps.items():
            if cls not in expected_classes.values() or any(target not in expected_classes for target in targets):
                raise ValueError("直接跳转引用未声明的步骤类或目标变量：%s" % cls)
        differences.extend(compare_jumps(expected_jumps, jumps))
    except (OSError, ValueError) as exc:
        print("[FAIL] 详设焊装不可对账：%s" % exc)
        return 1
    for line in differences:
        print("[DIFF] " + line)
    print("[%s] compare differences=%d state_dup=%d" % (
        "OK" if not (differences or state_dups) else "DIFF", len(differences), len(state_dups)))
    if not (differences or state_dups):
        return 0
    return 1 if args.gate else 0


if __name__ == "__main__":
    raise SystemExit(main())
