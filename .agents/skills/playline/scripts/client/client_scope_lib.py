# -*- coding: utf-8 -*-

# @xc.asset id: client-scope-lib
# @layer: tool
# @stage: dd
# @profile: -
# @purpose: 客户端「基座 / 新玩法」双键归属共享库
# @owners: tools

"""客户端归属共享库。

双键：
  base_key = (play_key, client_res_id)   —— 基座客户端
  new_key  = (game_key, game_id)          —— 新玩法游戏扩展

本库只做路径/身份/索引/Markdown 表格等机械解析，不写业务判断。
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Iterable, Optional

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None


# ---------------------------------------------------------------- paths

def repo_root(start: Optional[Path] = None) -> Path:
    here = (start or Path(__file__)).resolve()
    for parent in [here, *here.parents]:
        if ((parent / "SKILL.md").is_file() and (parent / "scripts").is_dir()):
            return parent
    raise RuntimeError("找不到技能包根（缺 xc/）: %s" % here)


def module_dir(value: str) -> Path:
    import sys
    common = Path(__file__).resolve().parent.parent / "common"
    if str(common) not in sys.path:
        sys.path.insert(0, str(common))
    from bootstrap import resolve_module_dir, workspace_root
    p = Path(value)
    if not p.is_absolute():
        p = resolve_module_dir(value)
    resolved = p.resolve()
    run = (workspace_root() / "run").resolve()
    try:
        rel = resolved.relative_to(run)
    except ValueError:
        raise SystemExit(
            "FAIL module-dir 必须位于 run/<module> 下：%s" % resolved.as_posix())
    if not rel.parts:
        raise SystemExit(
            "FAIL module-dir 必须位于 run/<module> 下：%s" % resolved.as_posix())
    return resolved


def change_path(mod: Path) -> Path:
    for candidate in (mod / "change.yaml", mod.parent / "change.yaml"):
        if candidate.is_file():
            return candidate
    return mod.parent / "change.yaml"


def read_yaml(path: Path) -> dict:
    if yaml is None or not path.is_file():
        return {}
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8-sig", errors="replace"))
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig", errors="replace")


# ---------------------------------------------------------------- identity

_ENV_KEYS = {
    "game_id": ("game_info", "game_id"),
    "client_res_id": ("game_info", "client_res_id"),
    "game_key": ("game_info", "game_key"),
    "play_key": ("game_info", "play_key"),
    "play_mode_id": ("game_info", "play_mode_id"),
    "logic_series": ("game_info", "logic_series"),
    "logic_game": ("game_info", "logic_game"),
    "baseline_game_id": ("project_info", "baseline_game_id"),
    "baseline_label": ("project_info", "baseline_label"),
    "game_name": ("game_info", "game_name"),
    "client_code_root": ("project_info", "client_code_root"),
    "template_client_code": ("project_info", "template_client_code"),
}


def _dig(data: dict, section: str, key: str) -> str:
    value = (data.get(section) or {}).get(key)
    return str(value).strip() if value is not None else ""


def _str_list(value) -> list[str]:
    if isinstance(value, str):
        return [x.strip() for x in value.split(",") if x.strip()]
    if isinstance(value, list):
        return [str(x).strip() for x in value if str(x).strip()]
    return []


def identity(mod: Path) -> dict:
    """读 change.yaml；缺失字段再读 req/xc_spce_info.json。"""
    change = read_yaml(change_path(mod))
    out = {name: _dig(change, sec, key) for name, (sec, key) in _ENV_KEYS.items()}
    guard_symbols = _str_list((change.get("game_info") or {}).get("guard_symbols"))

    game_id = out["game_id"] or mod.name
    try:
        import sys
        common = Path(__file__).resolve().parent.parent / "common"
        if str(common) not in sys.path:
            sys.path.insert(0, str(common))
        from game_identity import load_spce
        spce = load_spce()
    except Exception:  # noqa: BLE001
        spce = {}
    if spce:
        merged = {
            "game_info": {
                **(spce.get("client") or {}),
                **(spce.get("server") or {}),
                **(spce.get("game_info") or {}),
                "game_name": spce.get("game_name") or (spce.get("game_info") or {}).get("game_name") or "",
            },
            "project_info": spce.get("project_info") or {},
        }
        for name, (sec, key) in _ENV_KEYS.items():
            if not out[name]:
                out[name] = _dig(merged, sec, key)
        if not guard_symbols:
            guard_symbols = _str_list((merged.get("game_info") or {}).get("guard_symbols"))

    if guard_symbols:
        out["guard_symbols"] = guard_symbols

    out["game_id"] = out["game_id"] or game_id
    client_res_id = out["client_res_id"] or out["game_id"]
    baseline_game_id = out["baseline_game_id"] or client_res_id
    out["client_res_id"] = client_res_id
    out["baseline_game_id"] = baseline_game_id
    out["bundle_relation"] = "shared" if client_res_id == baseline_game_id else "separate"
    out["client_bundle"] = "assets/%s" % client_res_id
    out["baseline_bundle"] = "assets/%s" % baseline_game_id
    client_root = out["client_code_root"]
    if not client_root:
        client_root = "xcodeDev/game/client"
    import sys
    common = Path(__file__).resolve().parent.parent / "common"
    if str(common) not in sys.path:
        sys.path.insert(0, str(common))
    from bootstrap import resolve_workspace_path
    out["client_code_root"] = str(resolve_workspace_path(client_root))
    if not out["template_client_code"]:
        out["template_client_code"] = str(
            resolve_workspace_path("%s/%s" % (client_root, out["baseline_bundle"]))
        )
    elif not Path(out["template_client_code"]).is_absolute():
        out["template_client_code"] = str(resolve_workspace_path(out["template_client_code"]))
    out["base_key"] = {"play_key": out["play_key"], "client_res_id": client_res_id}
    out["new_key"] = {"game_key": out["game_key"], "game_id": out["game_id"]}
    return out


def worktree_list_ts(client_root: Path, prefix: str, excludes: Iterable[str] = ()) -> list[str]:
    base = client_root / prefix
    if not base.is_dir():
        return []
    skip = set(excludes)
    out = []
    for path in sorted(base.rglob("*.ts")):
        rel = path.relative_to(client_root).as_posix()
        if any(part in skip for part in Path(rel).parts):
            continue
        if "/script/" not in "/" + rel and "/base_mahjong/" not in "/" + rel:
            continue
        out.append(rel)
    return out


def is_dirty(client_root: Path, prefix: str) -> bool:
    del client_root, prefix
    return False


# ---------------------------------------------------------------- TS parser

_RE_CLASS = re.compile(r"^[ \t]*(?:export\s+)?(?:abstract\s+)?class\s+([A-Za-z_]\w*)", re.M)
_RE_ENUM = re.compile(r"^[ \t]*(?:export\s+)?enum\s+([A-Za-z_]\w*)", re.M)
_RE_INTERFACE = re.compile(r"^[ \t]*(?:export\s+)?interface\s+([A-Za-z_]\w*)", re.M)
_RE_CONST = re.compile(r"^[ \t]*(?:export\s+)?const\s+([A-Za-z_]\w*)\s*[:=]", re.M)
_RE_FUNCTION = re.compile(r"^[ \t]*(?:export\s+)?(?:async\s+)?function\s+([A-Za-z_]\w*)", re.M)
_RE_METHOD = re.compile(
    r"^[ \t]*(?:(?:public|private|protected|static|override|async|readonly|abstract|declare)\s+)*"
    r"(?:(get|set)\s+)?"
    r"(constructor|[A-Za-z_]\w*)\s*(?:\?|!)?\s*(?:<[^>]*>)?\s*"
    r"\(([^;{}]*)\)\s*(?::\s*([^;{]+))?\s*([;{])",
    re.M,
)
_RE_FIELD = re.compile(
    r"^[ \t]*(?:(?:public|private|protected|static|readonly|override|declare|abstract)\s+)*"
    r"([A-Za-z_]\w*)\s*[?!]?\s*:\s*[^;=]+[;=]",
    re.M,
)
_RE_FIELD_DEF = re.compile(
    r"^[ \t]*(?:(?:public|private|protected|static|readonly|override|declare|abstract)\s+)*"
    r"([A-Za-z_]\w*)\s*([?!])?\s*:\s*([^;=]+)(?:=\s*([^;]+))?;",
    re.M,
)
_RE_DECORATOR = re.compile(r"^[ \t]*@([A-Za-z_][\w.]*)\s*(?:\((.*)\))?\s*$", re.M)
_RE_LISTEN = re.compile(r"@gf\.listen\s*\(([^)]*)\)\s*\n\s*(?:public\s+|private\s+|protected\s+)?([A-Za-z_]\w*)\s*\(", re.M)
_RE_ADD_CMD = re.compile(r"add(XY|Recover)Cmd\s*\(\s*new\s+([A-Za-z_]\w*)")
_RE_XYID = re.compile(r"(?:this\.)?xyid\s*[:=]\s*(?:number\s*=\s*)?([A-Za-z_]\w*\.)?([A-Za-z_]\w*)")
_RE_ENUM_MEMBER = re.compile(r"^[ \t]*([A-Za-z_]\w*)\s*=\s*([^,\n]+)", re.M)

_SKIP_METHODS = {
    "if", "for", "while", "switch", "catch", "function", "return", "new",
    "typeof", "delete", "void", "await", "yield", "else", "do", "try",
}


def _line_of(source: str, index: int) -> int:
    return source.count("\n", 0, max(0, index)) + 1


def _brace_body(source: str, start: int) -> tuple[str, int]:
    """从 start（应为 '{' 之后）取配对花括号内容；跳过注释/字符串。"""
    depth = 1
    i = start
    while i < len(source):
        ch = source[i]
        if ch == "/" and i + 1 < len(source):
            if source[i + 1] == "/":
                nxt = source.find("\n", i + 2)
                i = len(source) if nxt < 0 else nxt + 1
                continue
            if source[i + 1] == "*":
                nxt = source.find("*/", i + 2)
                i = len(source) if nxt < 0 else nxt + 2
                continue
        if ch in ("'", '"', "`"):
            quote = ch
            i += 1
            while i < len(source):
                if source[i] == "\\":
                    i += 2
                    continue
                if source[i] == quote:
                    i += 1
                    break
                i += 1
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return source[start:i], i + 1
        i += 1
    return source[start:], len(source)


def _brace_depth(source: str, end: int) -> int:
    """计算 end 位置的顶层花括号深度；跳过注释与字符串。"""
    depth = 0
    i = 0
    while i < end:
        ch = source[i]
        if ch == "/" and i + 1 < end and source[i + 1] == "/":
            nxt = source.find("\n", i + 2, end)
            i = end if nxt < 0 else nxt + 1
            continue
        if ch == "/" and i + 1 < end and source[i + 1] == "*":
            nxt = source.find("*/", i + 2, end)
            i = end if nxt < 0 else nxt + 2
            continue
        if ch in ("'", '"', "`"):
            quote = ch
            i += 1
            while i < end:
                if source[i] == "\\":
                    i += 2
                    continue
                if source[i] == quote:
                    i += 1
                    break
                i += 1
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth = max(0, depth - 1)
        i += 1
    return depth


def _top_level(source: str, index: int) -> bool:
    return _brace_depth(source, index) == 0



def parse_ts(source: str, rel: str) -> dict:
    """轻量解析 TS：类/枚举/接口/常量/字段/方法/@gf.listen/Cmd 注册。

    只做符号存在性索引；解析歧义写 warnings，不中断。
    """
    result = {
        "file": rel,
        "classes": {}, "enums": {}, "interfaces": {}, "consts": {}, "functions": {},
        "cmd_registrations": [], "listeners": [], "warnings": [],
        "method_defs": [], "field_defs": [],
    }
    for m in _RE_CLASS.finditer(source):
        if not _top_level(source, m.start()):
            continue
        name = m.group(1)
        class_start = m.start()
        brace = source.find("{", m.end())
        if brace < 0:
            result["warnings"].append("%s: class %s 无 body" % (rel, name))
            continue
        body, body_end = _brace_body(source, brace + 1)
        body_start = brace + 1
        field_defs = []
        for fm in _RE_FIELD_DEF.finditer(body):
            if not _top_level(body, fm.start()):
                continue
            name_f = fm.group(1)
            if name_f in _SKIP_METHODS:
                continue
            field_defs.append({
                "class": name,
                "name": name_f,
                "optional": bool(fm.group(2)),
                "type": (fm.group(3) or "").strip(),
                "default": (fm.group(4) or "").strip(),
                "line": _line_of(source, body_start + fm.start()),
            })
        fields = sorted({f["name"] for f in field_defs})
        method_defs = []
        for mm in _RE_METHOD.finditer(body):
            if not _top_level(body, mm.start()):
                continue
            kind = mm.group(1) or ""
            method_name = mm.group(2)
            if method_name in _SKIP_METHODS:
                continue
            terminator = mm.group(5)
            abs_start = body_start + mm.start()
            start_line = _line_of(source, abs_start)
            body_text = ""
            end_line = start_line
            if terminator == "{":
                brace_abs = body_start + mm.end() - 1
                body_text, body_after = _brace_body(source, brace_abs + 1)
                end_line = _line_of(source, max(brace_abs, body_after - 1))
            # 收集紧邻方法上方的装饰器
            prefix = body[:mm.start()]
            decorators = []
            for prev in reversed(prefix.splitlines()):
                line = prev.strip()
                if not line:
                    if decorators:
                        break
                    continue
                if line.startswith("@"):
                    decorators.append(line)
                    continue
                break
            decorators.reverse()
            events = []
            for dec in decorators:
                for dm in re.finditer(r"@gf\.listen\s*\((.*?)\)", dec, re.S):
                    event = dm.group(1).strip()
                    event = re.sub(r"\s+", "", event)
                    if event:
                        events.append(event)
            method_defs.append({
                "class": name,
                "name": method_name,
                "start_line": start_line,
                "end_line": end_line,
                "params": (mm.group(3) or "").strip(),
                "return_type": (mm.group(4) or "").strip(),
                "body_hash": hashlib.sha1(body_text.encode("utf-8")).hexdigest() if body_text else "",
                "body": body_text,
                "events": events,
                "decorators": decorators,
                "is_getter": kind == "get",
                "is_setter": kind == "set",
                "is_overload": terminator == ";",
            })
        methods = sorted({mm["name"] for mm in method_defs})
        listeners = []
        for mm in method_defs:
            for event in mm["events"]:
                listeners.append({"event": event, "method": mm["name"], "line": mm["start_line"]})
        for kind, cls in _RE_ADD_CMD.findall(body):
            result["cmd_registrations"].append({
                "class": name, "method": "add%sCmd" % kind, "cmd": cls,
            })
        result["classes"][name] = {
            "kind": "class", "fields": fields, "methods": methods,
            "listeners": listeners, "field_defs": field_defs, "method_defs": method_defs,
            "start_line": _line_of(source, class_start),
            "end_line": _line_of(source, max(body_end - 1, brace)),
        }
        result.setdefault("method_defs", []).extend(method_defs)
        result.setdefault("field_defs", []).extend(field_defs)
        result["listeners"].extend(
            {"class": name, **item} for item in listeners
        )
    for m in _RE_ENUM.finditer(source):
        if not _top_level(source, m.start()):
            continue
        name = m.group(1)
        brace = source.find("{", m.end())
        body, _ = _brace_body(source, brace + 1) if brace >= 0 else ("", len(source))
        pairs = _RE_ENUM_MEMBER.findall(body)
        result["enums"][name] = {
            "kind": "enum",
            "members": [p[0] for p in pairs],
            "values": sorted({p[1].strip().strip("\"'") for p in pairs
                              if p[1].strip().startswith(("\"", "'"))}),
        }
    for m in _RE_INTERFACE.finditer(source):
        if not _top_level(source, m.start()):
            continue
        name = m.group(1)
        brace = source.find("{", m.end())
        body, _ = _brace_body(source, brace + 1) if brace >= 0 else ("", len(source))
        result["interfaces"][name] = {
            "kind": "interface",
            "fields": sorted({x for x in _RE_FIELD.findall(body) if x not in _SKIP_METHODS}),
            "methods": sorted({
                m.group(2) for m in _RE_METHOD.finditer(body)
                if m.group(2) not in _SKIP_METHODS
            }),
        }
    for m in _RE_FUNCTION.finditer(source):
        if not _top_level(source, m.start()):
            continue
        name = m.group(1)
        result["functions"][name] = {"kind": "function"}
    for m in _RE_CONST.finditer(source):
        if not _top_level(source, m.start()):
            continue
        name = m.group(1)
        semi = source.find(";", m.end())
        limit = semi if semi >= 0 else len(source)
        members, values = [], []
        best = (0, [], [])
        pos = m.end()
        while pos < limit:
            brace = source.find("{", pos, limit)
            if brace < 0:
                break
            body, end = _brace_body(source, brace + 1)
            cand_members = re.findall(r"^\s*([A-Za-z_]\w*)\s*:", body, re.M)
            cand_members += re.findall(r"^\s*\[(\d+)\]\s*:", body, re.M)
            cand_values = [v for v in re.findall(
                r"^\s*(?:\[?\d+\]?|[A-Za-z_]\w*)\s*:\s*[\"']([^\"']+)[\"']",
                body, re.M)]
            if len(cand_members) > best[0]:
                best = (len(cand_members), cand_members, cand_values)
            pos = brace + 1
        if best[0] >= 3:
            members, values = best[1], best[2]
        result["consts"][name] = {
            "kind": "const", "members": sorted(set(members)),
            "values": sorted(set(values)),
        }
    return result


def symbol_occurrences(parsed: dict, symbol: str) -> list[dict]:
    """返回 Class.member 在单文件解析结果中的全部 occurrence（保留重复实现）。"""
    text = str(symbol or "").replace("`", "").strip()
    if "." not in text:
        cls = text.split("[", 1)[0]
        info = (parsed.get("classes") or {}).get(cls)
        if info:
            return [{"class": cls, "kind": "class", "line": info.get("start_line")}]
        return []
    cls, member = text.split(".", 1)
    info = (parsed.get("classes") or {}).get(cls)
    if info:
        out = []
        for method in info.get("method_defs") or []:
            if method.get("name") == member:
                out.append({
                    "class": cls,
                    "name": member,
                    "kind": "method",
                    "line": method.get("start_line"),
                    "events": list(method.get("events") or []),
                    "body_hash": method.get("body_hash") or "",
                    "is_getter": bool(method.get("is_getter")),
                    "is_setter": bool(method.get("is_setter")),
                    "is_overload": bool(method.get("is_overload")),
                })
        if out:
            return out
    enum = (parsed.get("enums") or {}).get(cls) or {}
    if member in (enum.get("members") or []):
        return [{"class": cls, "name": member, "kind": "enum_member",
                 "line": 0, "events": [], "body_hash": ""}]
    const = (parsed.get("consts") or {}).get(cls) or {}
    if member in (const.get("members") or []):
        return [{"class": cls, "name": member, "kind": "const_member",
                 "line": 0, "events": [], "body_hash": ""}]
    return []


def parse_target_refs(text: str) -> list[dict]:
    """把一行/多行目标代码拆成 [{raw, file_raw, symbol}]。

    支持：
      - assets/42320#script/layer/Foo.ts#FooView.onTest
      - script/layer/Foo.ts#FooView.onTest
      - FooView.onTest, BarView.onTest
      - HuFanId2String.2429
    多目标分隔：、 , ， ; ； 换行 <br>
    """
    raw = str(text or "").replace("`", "").replace("<br>", "\n")
    out: list[dict] = []
    for part in re.split(r"[、,，;；\n]+", raw):
        part = part.strip()
        if not part or part in ("—", "-", "无", "无。"):
            continue
        m = re.search(r"(.+?\.ts)(?:#(.+))?$", part)
        if m:
            file_raw = m.group(1).strip()
            symbol = (m.group(2) or "").strip().rstrip("。；;")
        else:
            file_raw = ""
            symbol = part.strip().rstrip("。；;")
        out.append({"raw": part, "file_raw": file_raw, "symbol": symbol})
    return out


# ---------------------------------------------------------------- index

def build_index(parsed_files: list[dict], ident: dict, source: dict) -> dict:
    files: dict[str, dict] = {}
    symbols: dict[str, list[dict]] = {}
    cmd_regs: list[dict] = []
    listeners: list[dict] = []
    warnings: list[str] = []

    for item in parsed_files:
        rel = item["file"]
        files[rel] = {
            "classes": item["classes"], "enums": item["enums"],
            "interfaces": item["interfaces"], "consts": item["consts"],
            "functions": item.get("functions") or {},
            "method_defs": item.get("method_defs") or [],
            "field_defs": item.get("field_defs") or [],
        }
        for name, info in item["classes"].items():
            symbols.setdefault(name, []).append({"file": rel, "kind": "class"})
        for name, info in item["enums"].items():
            symbols.setdefault(name, []).append({"file": rel, "kind": "enum"})
        for name, info in item["interfaces"].items():
            symbols.setdefault(name, []).append({"file": rel, "kind": "interface"})
        for name, info in (item.get("functions") or {}).items():
            symbols.setdefault(name, []).append({"file": rel, "kind": "function"})
        for name, info in item["consts"].items():
            symbols.setdefault(name, []).append({"file": rel, "kind": "const"})
            for member in info.get("members") or []:
                symbols.setdefault(member, []).append(
                    {"file": rel, "kind": "const_member", "const": name})
            for value in info.get("values") or []:
                symbols.setdefault(value, []).append(
                    {"file": rel, "kind": "const_value", "const": name})
        for cls, info in item["classes"].items():
            for field in info["fields"]:
                symbols.setdefault(field, []).append({"file": rel, "kind": "field", "class": cls})
            for method in info["methods"]:
                symbols.setdefault(method, []).append({"file": rel, "kind": "method", "class": cls})
        for iface, info in item["interfaces"].items():
            for field in info["fields"]:
                symbols.setdefault(field, []).append({"file": rel, "kind": "field", "interface": iface})
            for method in info["methods"]:
                symbols.setdefault(method, []).append({"file": rel, "kind": "method", "interface": iface})
        for name, info in item["enums"].items():
            for member in info["members"]:
                symbols.setdefault(member, []).append({"file": rel, "kind": "enum_member", "enum": name})
            for value in info.get("values") or []:
                symbols.setdefault(value, []).append({"file": rel, "kind": "enum_value", "enum": name})
        for reg in item["cmd_registrations"]:
            # addXYCmd / addRecoverCmd 不是类方法定义，但归属证据需要能命中
            symbols.setdefault(reg["method"], []).append(
                {"file": rel, "kind": "method", "class": reg["class"]})
        cmd_regs.extend(item["cmd_registrations"])
        listeners.extend(item["listeners"])
        warnings.extend(item["warnings"])

    return {
        "version": 1,
        "source": source,
        "identity": ident,
        "files": files,
        "symbols": symbols,
        "cmd_registrations": cmd_regs,
        "listeners": listeners,
        "parse_warnings": warnings,
    }


def lookup(index: dict, symbol: str) -> list[dict]:
    return list((index.get("symbols") or {}).get(symbol) or [])


# ---------------------------------------------------------------- markdown

_RE_HEADING = re.compile(r"^(#{1,6})\s")
_RE_SEPARATOR = re.compile(r"^\|[\s\-:|]+\|$")


def read_lines(path: Path) -> list[str]:
    return read_text(path).splitlines()


def heading_level(line: str) -> int:
    m = _RE_HEADING.match(line)
    return len(m.group(1)) if m else 0


def slice_section(lines: list[str], keyword: str) -> Optional[list[str]]:
    for i, line in enumerate(lines):
        if _RE_HEADING.match(line) and keyword in line:
            level = heading_level(line)
            body = []
            for nxt in lines[i + 1:]:
                nxt_level = heading_level(nxt)
                if nxt_level and nxt_level <= level:
                    break
                body.append(nxt)
            return body
    return None


def table_rows(body: list[str]) -> list[list[str]]:
    rows = []
    for line in body:
        s = line.strip()
        if not s.startswith("|") or _RE_SEPARATOR.match(s):
            continue
        rows.append([c.strip() for c in s.strip("|").split("|")])
    return rows


def header_index(rows: list[list[str]], cols: Iterable[str]) -> Optional[dict]:
    if not rows:
        return None
    header = rows[0]
    if any(name not in header for name in cols):
        return None
    return {name: header.index(name) for name in cols}


def cell(cells: list[str], index: Optional[dict], name: str) -> str:
    if not index or name not in index:
        return ""
    i = index[name]
    return cells[i].strip() if i < len(cells) else ""


def backticked(value: str) -> list[str]:
    return re.findall(r"`([^`]+)`", value)


# ---------------------------------------------------------------- spec atoms

# 与 requirement_cards.CARD 同一套原卡 ID。不认 AT-ST / FP-ST。
CARD_ID = r"(?!AT-ST-|FP-ST-)[A-Z][A-Z0-9]*-[A-Z0-9]+(?:-[A-Z0-9]+)*-\d+"
_RE_ATOM_HEAD = re.compile(rf"^####\s+`?({CARD_ID})`?(?:\s+(.*?))?\s*$")
_RE_DUTY = re.compile(r"^-\s+\*\*职责域\*\*[：:]\s*(\S+)")
_RE_SIDE_DUTY = re.compile(r"^-\s+\*\*(客户端职责|服务端职责)\*\*[：:]\s*(.*)$")
# 整行只表示“这一侧没有活”，不把“不持有记录，但要展示”算进去。
_NONE_SIDE = re.compile(
    r"^(?:无|—|-|不涉及|不适用|无职责|纯服务端|客户端不参与|无客户端职责|无客户端实现)"
    r"(?:[（(][^）)]*[）)])?[。．]?$"
)


def side_duty_present(text: str) -> bool:
    """客户端职责 / 服务端职责有实质内容。空行和纯“无”不算。"""
    text = (text or "").strip()
    return bool(text) and _NONE_SIDE.fullmatch(text) is None


def resolve_card_duty(explicit: str, client_text: str = "", server_text: str = "") -> str:
    """有职责域时以职责域为准。没有时用两侧职责判定，缺字段不算服务端。"""
    duty = re.split(r"[（(]", (explicit or "").strip(), maxsplit=1)[0].strip()
    if duty in ("client", "both", "server"):
        return duty
    has_client = side_duty_present(client_text)
    has_server = side_duty_present(server_text)
    if has_client and has_server:
        return "both"
    if has_client:
        return "client"
    if has_server:
        return "server"
    return ""


def _close_card(card: Optional[dict]) -> None:
    if not card:
        return
    card["duty"] = resolve_card_duty(
        card.get("duty") or "", card.get("client_duty") or "", card.get("server_duty") or "",
    )


def spec_atoms(mod: Path) -> list[dict]:
    """只扫 brief 阶段文件里的原卡标题。"""
    out = []
    root = mod / "brief/stages"
    if not root.is_dir():
        return out
    for path in sorted(root.glob("*.md")):
        current = None
        for line in read_lines(path):
            stripped = line.strip()
            atom = _RE_ATOM_HEAD.match(stripped)
            if atom:
                _close_card(current)
                current = {
                    "id": atom.group(1), "fp_id": "", "file": path.name,
                    "title": (atom.group(2) or "").strip(),
                    "duty": "", "client_duty": "", "server_duty": "",
                }
                out.append(current)
                continue
            if current is None:
                continue
            if stripped.startswith("#"):
                _close_card(current)
                current = None
                continue
            duty = _RE_DUTY.match(stripped)
            if duty and not current["duty"]:
                current["duty"] = duty.group(1).strip()
                continue
            side = _RE_SIDE_DUTY.match(stripped)
            if side:
                key = "client_duty" if side.group(1) == "客户端职责" else "server_duty"
                if not current.get(key):
                    current[key] = side.group(2).strip()
        _close_card(current)
    return out


# ---------------------------------------------------------------- io

def read_json(path: Path) -> dict:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def scope_paths(mod: Path) -> dict:
    design = mod / "blueprint"
    runtime = design / "runtime"
    return {
        "design": design,
        "client": design / "client",
        "runtime": runtime,
        "index": runtime / "client_baseline_index.json",
        "scope_yaml": runtime / "client_scope.yaml",
        "scope_md": design / "runtime" / "M-client-scope.md",
        "scope_check": runtime / "client_scope_check.md",
        "scope_json": runtime / "client_scope_check.json",
        "scope_dir": runtime / "scope",
    }


def evidence_path(mod: Path, doc: str) -> Path:
    return scope_paths(mod)["scope_dir"] / ("%s.evidence.json" % doc)


def docs(mod: Path) -> dict:
    client = mod / "blueprint" / "client"
    return {
        "define": client / "M-client-define.md",
        "game-data": client / "M-client-game-data.md",
        "protocol": client / "M-client-protocol.md",
        "cmd": client / "M-client-cmd.md",
        "interaction": client / "M-client-interaction.md",
    }


DOC_NAMES = ("define", "game-data", "protocol", "cmd", "interaction")
OWNER_LABELS = ("基座+新玩法", "纯服务端", "缺口")


def owner_ok(owner: str, ident: dict) -> bool:
    """归属键必须是真实值：基座(<play_key>/<client_res_id>)、新玩法(<game_key>/<game_id>)。"""
    import re as _re
    owner = (owner or "").replace("`", "").strip()
    if owner in OWNER_LABELS:
        return True
    m = _re.fullmatch(r"基座\(([^/]+)/([^)]+)\)", owner)
    if m:
        return m.group(1) == str(ident.get("play_key", "")) and m.group(2) == str(ident.get("client_res_id", ""))
    m = _re.fullmatch(r"新玩法\(([^/]+)/([^)]+)\)", owner)
    if m:
        return m.group(1) == str(ident.get("game_key", "")) and m.group(2) == str(ident.get("game_id", ""))
    m = _re.fullmatch(r"基座\(([^/]+)/([^)]+)\)\+新玩法\(([^/]+)/([^)]+)\)", owner)
    if m:
        return (m.group(1) == str(ident.get("play_key", "")) and m.group(2) == str(ident.get("client_res_id", ""))
                and m.group(3) == str(ident.get("game_key", "")) and m.group(4) == str(ident.get("game_id", "")))
    m = _re.fullmatch(r"基座\+新玩法\(([^/]+)/([^+)]+)\+([^/]+)/([^)]+)\)", owner)
    if m:
        return (m.group(1) == str(ident.get("play_key", "")) and m.group(2) == str(ident.get("client_res_id", ""))
                and m.group(3) == str(ident.get("game_key", "")) and m.group(4) == str(ident.get("game_id", "")))
    return False
ACTIONS = ("no-change", "edit", "create", "regenerate", "delete", "none")
